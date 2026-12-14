"""Dyadic fake quantization with straight-through training on CPU.
The exported integer implementation is independent of this PyTorch simulator.
"""
from functools import lru_cache
import math
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

if __package__:
    from .model import Decoder, ProductMemory
else:
    from model import Decoder, ProductMemory

@lru_cache(maxsize=1)
def table_arrays():
    return {
        'exp2':np.array([math.floor(32767*2**(-i/16)+0.5) for i in range(256)],dtype=np.int16),
        'rsqrt':np.array([math.floor(16384/math.sqrt(1+(192*i+96)/16384)+0.5)
                          for i in range(256)],dtype=np.int32)
    }

@torch.no_grad()
def quantized_rows(w):
    peak=w.abs()
    if w.ndim>1:
        peak=peak.amax(-1)
    exp=(peak/127).log2().ceil().clamp(-16,4).to(torch.int32)
    factor=torch.exp2(-exp.float())
    q=(w*(factor if w.ndim==1 else factor.unsqueeze(-1))+0.5).floor_().clamp_(-127,127)
    return q,exp

def _exp(tensor):
    # Fixed after a single independent training-only calibration batch.
    peak=tensor.detach().abs().amax().item()
    if not math.isfinite(peak):
        raise ValueError('nonfinite calibration')
    return max(-16,min(2,math.ceil(math.log2(max(peak,1.e-12)/127))))

@torch.no_grad()
def calibrate(model,inputs):
    act={}
    x=model.token(inputs)+model.position(torch.arange(inputs.size(1)))
    act['embed']=ex=_exp(x)
    for i,block in enumerate(model.blocks):
        base=f'blocks.{i}.'
        act['eps:'+base+'n1']=math.floor(256.e-5*2**(-2*ex)+.5)
        norm=block.n1(x)
        act[base+'n1']=_exp(norm)
        act[base+'attn.qkv']=_exp(block.attn.qkv(norm))
        x=x+block.attn(norm)
        act[base+'attn.out']=ex=_exp(x)
        act['eps:'+base+'n2']=math.floor(256.e-5*2**(-2*ex)+.5)
        norm=block.n2(x)
        act[base+'n2']=_exp(norm)
        ff=block.ff
        if isinstance(ff,ProductMemory):
            act[base+'ff.query']=_exp(ff.query(norm))
            act[base+'ff.subkeys']=_exp(ff.subkeys)
            act[base+'ff.values']=_exp(ff.values.weight)
            x=x+ff(norm)
            act[base+'ff.project']=ex=_exp(x)
        else:
            up=ff.up(norm)
            act[base+'ff.up']=_exp(up)
            sq=F.relu(up).square()
            act[base+'ff.square']=_exp(sq)
            x=x+ff.down(sq)
            act[base+'ff.down']=ex=_exp(x)
    act['eps:norm']=math.floor(256.e-5*2**(-2*ex)+.5)
    act['norm']=_exp(model.norm(x))
    return act

class _Replace(torch.autograd.Function):
    """Use the exact forward tensor and the surrogate's derivative, with no cancellation."""
    @staticmethod
    def forward(ctx,surrogate,actual):
        return actual
    @staticmethod
    def backward(ctx,grad):
        return grad,None

def ste(x,y):
    if torch.is_grad_enabled() and x.requires_grad:
        return _Replace.apply(x,y)
    return y

def fake(x,e,clip=True):
    with torch.no_grad():
        y=(x*float(2**-e)+0.5).floor_()
        if clip:
            y.clamp_(-127,127)
        y.mul_(float(2**e))
    return ste(x,y)

def shifted(x,k):
    r=(-k).clamp_min(0)
    return ((x+((1<<r)>>1))>>r)<<k.clamp_min(0)

def fake_weights(net):
    fw={}
    for name,p in net.named_parameters():
        q,e=quantized_rows(p)
        with torch.no_grad():
            scale=torch.exp2(e.float())
            if q.ndim>1:
                scale=scale.unsqueeze(-1)
            real=q*scale
        fw[name]=(ste(p,real),q,e)
    return fw

class QAT(nn.Module):
    def __init__(self,model,act):
        super().__init__()
        self.net=model
        self.act=act.copy()
        self.exp2=torch.from_numpy(table_arrays()['exp2']).int()
        self.rsqrt=torch.from_numpy(table_arrays()['rsqrt']).long()
        self.pow4=torch.tensor([4**k for k in range(1,16)],dtype=torch.long)
        self.fixed=None

    @property
    def blocks(self):
        return self.net.blocks
    @property
    def token(self):
        return self.net.token

    def params(self):
        weights=fake_weights(self.net)
        for tag in ('subkeys','values'):
            key='blocks.1.ff.'+tag
            name=key if tag=='subkeys' else key+'.weight'
            if name in weights:
                weights[key+'!']=fake(weights[name][0],self.act[key])
        return weights

    def norm(self,w,path,x,ex):
        real,q,e=w[path+'.weight']
        eo=self.act[path]
        with torch.no_grad():
            X=(x*float(2**-ex)).long()
            z=(2*(X*X).sum(-1,keepdim=True)+self.act['eps:'+path]).clamp_min_(1)
            s=torch.searchsorted(self.pow4,z,right=True)
            a=(z<<(14-2*s).clamp_min(0))>>(2*s-14).clamp_min(0)
            u=self.rsqrt[(a-16384)//192]
            v=(u*((3<<42)-a*u*u)+(1<<42))>>43
            value=shifted(X*v*q.long(),e.long()-10-s-eo).clamp_(-127,127).float()*float(2**eo)
        if not torch.is_grad_enabled():
            return value
        return ste(F.rms_norm(x,(128,),real,1e-5),value)

    def prob(self,scores,coef,mask=None):
        with torch.no_grad():
            s=scores.detach()
            if mask is not None:
                s=s.masked_fill(~mask,-torch.inf)
            idx=((s.amax(-1,keepdim=True)-s)*coef+.5).floor_().clamp_(0,255).long()
            weights=self.exp2[idx]
            if mask is not None:
                weights.masked_fill_(~mask,0)
            den=weights.sum(-1,keepdim=True,dtype=torch.int32)
            quant=((weights*512+den//2)//den).float()*(1/512)
        if not torch.is_grad_enabled():
            return quant
        scaled=scores*(1/math.sqrt(32) if mask is not None else 1.)
        if mask is not None:
            scaled=scaled.masked_fill(~mask,-torch.inf)
        return ste(scaled.softmax(-1),quant)

    def attention(self,w,path,x,cache,at,mask):
        b,t,_=x.shape
        e=self.act[path+'.qkv']
        tri=fake(F.linear(x,w[path+'.qkv.weight'][0]),e)
        q,k,v=tri.view(b,t,3,4,32).permute(2,0,3,1,4).unbind(0)
        if cache is not None:
            kc,vc=cache
            kc[:,:,at:at+t].copy_(k)
            vc[:,:,at:at+t].copy_(v)
            k,v=kc[:,:,:at+t],vc[:,:,:at+t]
        if mask is None:
            mask=torch.ones(t,t,dtype=torch.bool).tril()
        p=self.prob(q@k.transpose(-1,-2),4,mask)
        mix=fake((p@v).transpose(1,2).reshape(b,t,128),e)
        return F.linear(mix,w[path+'.out.weight'][0])

    def memory(self,w,path,x):
        key=path+'.query'
        a,b=fake(F.linear(x,w[key+'.weight'][0]),self.act[key]).chunk(2,-1)
        keys=w[path+'.subkeys!']
        sa,ia=ProductMemory.select(F.linear(a,keys[0]))
        sb,ib=ProductMemory.select(F.linear(b,keys[1]))
        logits,ij=ProductMemory.select((sa.unsqueeze(-1)+sb.unsqueeze(-2)).flatten(-2))
        slot=ia.gather(-1,ij//16)*256+ib.gather(-1,ij%16)
        p=self.prob(logits,23)
        mix=(F.embedding(slot,w[path+'.values!'])*p.unsqueeze(-1)).sum(-2)
        return F.linear(fake(mix,self.act[path+'.values']),w[path+'.project.weight'][0])

    def forward(self,ids,*,positions=None,caches=None,at=0,mask=None,last=False):
        w=self.params() if self.fixed is None else self.fixed
        if positions is None:
            positions=torch.arange(ids.size(1))+at
        ex=self.act['embed']
        tok=F.embedding(ids,w['token.weight'][0])
        pos=F.embedding(positions,w['position.weight'][0])
        x=fake(fake(tok,ex,False)+fake(pos,ex,False),ex)
        for i in range(len(self.blocks)):
            base=f'blocks.{i}.'
            q=self.norm(w,base+'n1',x,ex)
            att=self.attention(w,base+'attn',q,None if caches is None else caches[i],at,mask)
            ex=self.act[base+'attn.out']
            x=fake(fake(x,ex,False)+fake(att,ex,False),ex)
            q=self.norm(w,base+'n2',x,ex)
            ff=base+'ff'
            if self.net.name=='PKM-T' and i==1:
                term=self.memory(w,ff,q)
                ex=self.act[ff+'.project']
            else:
                up=fake(F.linear(q,w[ff+'.up.weight'][0]),self.act[ff+'.up'])
                sq=fake(F.relu(up).square(),self.act[ff+'.square'])
                term=F.linear(sq,w[ff+'.down.weight'][0])
                ex=self.act[ff+'.down']
            x=fake(fake(x,ex,False)+fake(term,ex,False),ex)
        h=self.norm(w,'norm',x[:,-1:] if last else x,ex)
        return fake(F.linear(h,w['token.weight'][0]),-10,False)

    @torch.inference_mode()
    def generate(self,padded,lengths,steps):
        self.fixed=self.params()
        try:
            return Decoder.generate(self,padded,lengths,steps)
        finally:
            self.fixed=None

@torch.inference_mode()
def generate_many(net,prompts,steps=160):
    if not prompts:
        return []
    width=max(map(len,prompts))
    if width+steps-1>256 or any(not p or not p.isascii() for p in prompts):
        raise ValueError('invalid prompt set for frozen generation')
    padded=torch.tensor([list(p.rjust(width,b'\0')) for p in prompts],dtype=torch.long)
    lengths=torch.tensor(list(map(len,prompts)))
    outputs=net.generate(padded,lengths,steps)
    return [v.tobytes() for v in outputs.to(torch.uint8).numpy()]
