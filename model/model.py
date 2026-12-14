"""Real causal D-S and PKM-T float models for the synthetic CPU probe only."""
import torch
from torch import nn
import torch.nn.functional as F

D, H, HEAD, V, CONTEXT = 128, 4, 32, 128, 256

def parameter_cost(name, context):
    """Unique scalar accesses in a cached next-token forward pass (all logits).
    MAC count covers linear maps, attention dot products and memory reduction.
    """
    if name not in ('D-S', 'PKM-T') or not 1 <= context <= CONTEXT:
        raise ValueError('unsupported configuration')
    dense = name == 'D-S'
    layers = 4 if dense else 2
    projections = layers*4*D*D
    ff = (4 if dense else 1)*2*D*512
    norms = (2*layers+1)*D
    routed = 0 if dense else D*128+2*256*64+64*D
    memory = 0 if dense else 65536*64
    read = 0 if dense else 16*64
    common = V*D+projections+ff+routed
    return dict(storedParameters=common+norms+memory+CONTEXT*D,
                uniqueParametersPerToken=common+norms+read+D,
                memoryParameters=memory, memoryValuesRead=read,
                denseAndRoutingMACs=common, memoryReductionMACs=read,
                attentionMACs=layers*2*D*context,
                totalMACs=common+read+layers*2*D*context,contextIncludingCurrent=context)

class Attention(nn.Module):
    def __init__(self):
        super().__init__()
        self.qkv=nn.Linear(D,3*D,bias=False)
        self.out=nn.Linear(D,D,bias=False)

    def forward(self,x,cache=None,at=0,mask=None):
        b,t,_=x.shape
        q,k,v=self.qkv(x).view(b,t,3,H,HEAD).permute(2,0,3,1,4).unbind(0)
        if cache is not None:
            kc,vc=cache
            kc[:,:,at:at+t].copy_(k)
            vc[:,:,at:at+t].copy_(v)
            k,v=kc[:,:,:at+t],vc[:,:,:at+t]
        y=F.scaled_dot_product_attention(q,k,v,attn_mask=mask,
                    is_causal=(mask is None and t>1),dropout_p=0.)
        return self.out(y.transpose(1,2).reshape(b,t,D))

class FeedForward(nn.Module):
    def __init__(self):
        super().__init__()
        self.up=nn.Linear(D,512,bias=False)
        self.down=nn.Linear(512,D,bias=False)

    def forward(self,x):
        return self.down(F.relu(self.up(x)).square())

class ProductMemory(nn.Module):
    """Factorized routing. Select subkeys and then 16 of their 256 combinations."""
    def __init__(self):
        super().__init__()
        self.query=nn.Linear(D,128,bias=False)
        self.subkeys=nn.Parameter(torch.empty(2,256,64))
        nn.init.normal_(self.subkeys,std=0.125)
        self.values=nn.Embedding(65536,64)
        self.project=nn.Linear(64,D,bias=False)

    @staticmethod
    def select(scores):
        # Earlier candidate wins exact ties. No gradient through discrete indices.
        idx=torch.argsort(scores.detach(),dim=-1,descending=True,stable=True)[...,:16].contiguous()
        return scores.gather(-1,idx),idx

    def route(self,x):
        a,b=self.query(x).chunk(2,dim=-1)
        sa,ia=self.select(F.linear(a,self.subkeys[0]))
        sb,ib=self.select(F.linear(b,self.subkeys[1]))
        joint=(sa.unsqueeze(-1)+sb.unsqueeze(-2)).flatten(-2)
        logits,ij=self.select(joint)
        slots=256*ia.gather(-1,ij//16)+ib.gather(-1,ij%16)
        return slots,logits.softmax(-1)

    def forward(self,x):
        slots,prob=self.route(x)
        rows=self.values(slots)
        return self.project((rows*prob.unsqueeze(-1)).sum(-2))

class Block(nn.Module):
    def __init__(self,memory):
        super().__init__()
        self.n1=nn.RMSNorm(D,eps=1e-5)
        self.attn=Attention()
        self.n2=nn.RMSNorm(D,eps=1e-5)
        self.ff=ProductMemory() if memory else FeedForward()

    def forward(self,x,cache=None,at=0,mask=None):
        x=x+self.attn(self.n1(x),cache,at,mask)
        return x+self.ff(self.n2(x))

class Decoder(nn.Module):
    def __init__(self,name):
        super().__init__()
        if name not in ('D-S','PKM-T'):
            raise ValueError('unknown decoder')
        self.name=name
        self.token=nn.Embedding(V,D)
        self.position=nn.Embedding(CONTEXT,D)
        self.blocks=nn.ModuleList(Block(name=='PKM-T' and i==1)
                                   for i in range(4 if name=='D-S' else 2))
        self.norm=nn.RMSNorm(D,eps=1e-5)
        self.apply(self.init)
        if sum(p.numel() for p in self.parameters())!=parameter_cost(name,1)['storedParameters']:
            raise RuntimeError('parameter count mismatch')

    @staticmethod
    def init(module):
        if isinstance(module,(nn.Linear,nn.Embedding)):
            nn.init.normal_(module.weight,std=0.02)

    def forward(self,ids,*,positions=None,caches=None,at=0,mask=None,last=False):
        if positions is None:
            positions=torch.arange(ids.size(1),device=ids.device)+at
        x=self.token(ids)+self.position(positions)
        for i,block in enumerate(self.blocks):
            x=block(x,None if caches is None else caches[i],at,mask)
        return F.linear(self.norm(x[:,-1:] if last else x),self.token.weight)

    @torch.inference_mode()
    def generate(self,padded,lengths,steps):
        """One left-padded batch, causal prefill and cached single-token decoding."""
        b,width=padded.shape
        if steps<1 or width+steps-1>CONTEXT or lengths.min()<1 or lengths.max()>width:
            raise ValueError('invalid lengths')
        dev=padded.device
        total=width+steps-1
        caches=[tuple(self.token.weight.new_empty((b,H,total,HEAD)) for _ in range(2))
                for _ in self.blocks]
        start=(width-lengths).view(b,1)
        pos=torch.arange(total,device=dev).view(1,-1)-start
        valid=(pos>=0)[:,None,None,:]
        causal=torch.ones(width,width,dtype=torch.bool,device=dev).tril()
        prefill=valid[...,:width]&causal
        # Avoid all-masked padding queries. Real queries never see padding keys.
        prefill=prefill | torch.eye(width,dtype=torch.bool,device=dev)
        z=self(padded,positions=pos[:,:width].clamp_min(0),caches=caches,
               mask=prefill,last=True).argmax(-1)
        outputs=[z]
        for j in range(width,total):
            z=self(z,positions=pos[:,j:j+1],caches=caches,at=j,
                   mask=valid[...,:j+1],last=True).argmax(-1)
            outputs.append(z)
        return torch.cat(outputs,dim=1)

def optimizer(model):
    split={'dense':[],'no_decay':[],'values':[]}
    for key,p in model.named_parameters():
        if key.endswith('values.weight'):
            split['values'].append(p)
        elif p.ndim==1 or key in ('token.weight','position.weight') or key.endswith('subkeys'):
            split['no_decay'].append(p)
        else:
            split['dense'].append(p)
    return torch.optim.AdamW([dict(params=group,lr=0.01 if key=='values' else 0.003,
                       weight_decay=0.01 if key=='dense' else 0.)
                       for key,group in split.items() if group],
                       betas=(0.9,0.95),foreach=False,fused=False)
