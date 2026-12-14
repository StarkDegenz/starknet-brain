#!/bin/bash
# Benchmark synthétique Linux, quatre fils CPU, aucun GPU. Hors installation, 300 s maximum.
set -euo pipefail
umask 077
[[ "$(uname -sm)" == "Linux x86_64" && "$EUID" != 0 ]] || { echo 'Linux x86-64, utilisateur sans privilèges requis.' >&2; exit 2; }
py="$(command -v python3.12)" || { echo 'CPython 3.12 avec venv requis.';exit 2; }
work="$(mktemp -d "$PWD/Starknet-Linux-Probe.XXXXXXXX")"
echo "Dossier de mesure : $work"
cd -P -- "$work"
mkdir home tmp
cat > 'export.py' <<'SRC_8fd8fa45bd65'
"""Lossless portable layout of int8 tensors, signed byte exponents and integer tables."""
from pathlib import Path
from hashlib import sha256
import json
import numpy as np

def digest(data):
    return sha256(data).hexdigest()

def export_integer(model,act,folder):
    from quant import quantized_rows, table_arrays
    folder=Path(folder)
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if any(folder.iterdir()):
        raise FileExistsError('export directory must be empty')
    records=[]
    weights,scales=bytearray(),bytearray()
    for name,p in sorted(model.named_parameters()):
        q,e=quantized_rows(p.detach())
        q=q.numpy().astype('i1')
        e=e.numpy().astype('i1')
        records.append(dict(name=name,shape=list(q.shape),exponentShape=list(e.shape),
                            offset=len(weights),exponentOffset=len(scales)))
        weights.extend(q.tobytes())
        scales.extend(e.tobytes())
    arrays=table_arrays()
    raw={'weights.bin':weights,'scales.bin':scales,'tables.bin':arrays['exp2'].astype('<i2').tobytes()+arrays['rsqrt'].astype('<i4').tobytes()}
    manifest=dict(format='brain.b1',config=model.name,logitExponent=-10,act=act,tensors=records,
                  files={k:{'bytes':len(v),'sha256':digest(v)} for k,v in raw.items()})
    for name,b in raw.items():
        (folder/name).write_bytes(b)
    (folder/'manifest.json').write_bytes((json.dumps(manifest,sort_keys=True,separators=(',',':'))+'\n').encode())
    return manifest

def load_integer(folder):
    folder=Path(folder)
    meta=json.loads((folder/'manifest.json').read_bytes())
    if meta['format']!='brain.b1' or meta['logitExponent']!=-10 or meta['config'] not in ('D-S','PKM-T'):
        raise ValueError('unsupported manifest')
    data={}
    for path in ('weights.bin','scales.bin','tables.bin'):
        b=(folder/path).read_bytes()
        if {'bytes':len(b),'sha256':digest(b)}!=meta['files'][path]:
            raise ValueError('digest mismatch '+path)
        data[path]=b
    tensors={}
    qstart=estart=0
    for desc in meta['tensors']:
        name=desc['name']
        if name in tensors or (desc['offset'],desc['exponentOffset'])!=(qstart,estart):
            raise ValueError('noncanonical offsets')
        shape,exp=desc['shape'],desc['exponentShape']
        if exp!=(shape[:-1] if len(shape)>1 else shape) or min(shape)<1:
            raise ValueError('invalid shape')
        q=np.frombuffer(data['weights.bin'],dtype='i1',count=int(np.prod(shape)),offset=qstart).reshape(shape)
        e=np.frombuffer(data['scales.bin'],dtype='i1',count=int(np.prod(exp)),offset=estart).reshape(exp).astype(np.int32)
        if q.min()<-127 or e.min()<-16 or e.max()>4:
            raise ValueError('range violation')
        tensors[name]=(q,e)
        qstart+=q.size
        estart+=e.size
    b=data['tables.bin']
    if (qstart,estart,len(b))!=(len(data['weights.bin']),len(data['scales.bin']),1536):
        raise ValueError('payload mismatch')
    tables=dict(exp2=np.frombuffer(b,dtype='<i2',count=256),rsqrt=np.frombuffer(b,dtype='<i4',count=256,offset=512))
    return meta['config'],meta['act'],tensors,tables
SRC_8fd8fa45bd65
cat > 'int_ref.py' <<'SRC_f0d2f9304770'
"""NumPy integer reference. No PyTorch dependency and no floating activation math.

Every forward derives its states from the exported model and input bytes. A
generation batch owns its temporary KV cache. No hidden-state input is exposed.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

if __package__:
    from .export import load_integer
else:
    from export import load_integer


CONTEXT = 256
HEADS = 4
DIM = 32
VOCAB = 128
D = HEADS * DIM
_POW4 = np.array([4**n for n in range(1, 32)], dtype=np.int64)


def _check_ids(ids):
    ids = np.asarray(ids)
    if (ids.dtype.kind not in 'iu' or ids.ndim != 2 or ids.shape[0] == 0
            or not 1 <= ids.shape[1] <= CONTEXT
            or ids.min() < 0 or ids.max() >= VOCAB):
        raise ValueError('expected a nonempty integer B x T array, T<=256, IDs 0..127')
    return ids.astype(np.int32, copy=False)


class Reference:
    """The logit of class i is the output integer times 2**logit_exp."""
    logit_exp = -10

    def __init__(self, folder):
        self.config, self.act, parameters, tables = load_integer(Path(folder))
        if self.config not in ('D-S', 'PKM-T'):
            raise ValueError('unsupported architecture')
        self.layers = 4 if self.config == 'D-S' else 2
        self.exp2 = np.array(tables['exp2'], dtype=np.int32)
        self.rsqrt = np.array(tables['rsqrt'], dtype=np.int64)
        self.w = {}
        self.e = {}
        self.mat = {}
        for name, (q, exps) in parameters.items():
            w = np.asarray(q, dtype=np.int32)
            self.w[name] = w
            self.e[name] = np.asarray(exps, dtype=np.int32)
            if w.ndim == 2 and name not in ('position.weight', 'blocks.1.ff.values.weight'):
                self.mat[name] = w.T.copy()
        if self.config == 'PKM-T':
            # A row's aligned representation depends solely on the row, its
            # exponent and the common activation scale. Materialize once on
            # export load. Each generated token gathers exactly 16 value rows.
            keys = 'blocks.1.ff.subkeys'
            vals = 'blocks.1.ff.values'
            shifts = self.e[keys].reshape(2, 256, 1) - self.act[keys]
            self.bank = self._clip(self._shift(self.w[keys], shifts)).swapaxes(-1, -2).copy()
            name = vals + '.weight'
            shifts = self.e[name].reshape(-1, 1) - self.act[vals]
            self.aligned_values = self._clip(self._shift(self.w[name], shifts))

    def logits(self, ids):
        """Integer logits at all positions with causal masking and zero-based positions."""
        ids = _check_ids(ids)
        t = ids.shape[1]
        idx = np.arange(t, dtype=np.int32)
        return self._forward(ids, idx, None, 0, idx[:, None] >= idx[None, :], False)

    def last_logits(self, ids):
        """Only the final position, with identical causal semantics."""
        ids = _check_ids(ids)
        idx = np.arange(ids.shape[1], dtype=np.int32)
        return self._forward(ids, idx, None, 0, idx[:, None] >= idx[None, :], True)[:, 0]

    def _batch(self, prompts, steps):
        count = len(prompts)
        width = max(map(len, prompts))
        # Keep learned absolute positions local to the prompt, never to the pad.
        tokens = np.zeros((count, width + steps), dtype=np.int32)
        starts = np.empty((count, 1), dtype=np.int32)
        for i, prompt in enumerate(prompts):
            begin = width - len(prompt)
            starts[i, 0] = begin
            tokens[i, begin:width] = np.frombuffer(prompt, dtype=np.uint8)
        size = min(width + steps - 1, CONTEXT)
        pos = np.arange(size, dtype=np.int32)[None, :] - starts
        live = (pos >= 0)[:, None, None, :]
        caches = [np.empty((2, count, HEADS, size, DIM), dtype=np.int32)
                  for _ in range(self.layers)]
        causal = np.tri(width, dtype=np.bool_)
        # Every padded query can see its own diagonal, but no real query sees it.
        mask = (live[..., :width] & causal) | np.eye(width, dtype=np.bool_)
        y = self._forward(tokens[:, :width], np.maximum(pos[:, :width], 0), caches, 0,
                          mask, True)
        tokens[:, width] = y[:, 0].argmax(axis=-1)
        for j in range(width, size):
            y = self._forward(tokens[:, j:j+1], pos[:, j:j+1], caches, j,
                              live[..., :j+1], True)
            tokens[:, j+1] = y[:, 0].argmax(axis=-1)
        # Once the context rolls, learned positions change. Recompute the new
        # prefix instead of shifting stale keys and values. Frozen suites fit
        # entirely in the cached path.
        if size < width + steps - 1:
            del caches
            idx = np.arange(CONTEXT, dtype=np.int32)
            for j in range(CONTEXT + 1, width + steps):
                offsets = np.maximum(0, starts - (j - CONTEXT))
                positions = idx[None, :] - offsets
                mask = ((positions >= 0)[:, None, None, :] & np.tri(CONTEXT, dtype=np.bool_))
                mask |= np.eye(CONTEXT, dtype=np.bool_)
                y = self._forward(tokens[:, j-CONTEXT:j], np.maximum(positions, 0),
                                  None, 0, mask, True)
                tokens[:, j] = y[:, 0].argmax(axis=-1)
        return [v.tobytes() for v in tokens[:, width:].astype(np.uint8)]

    def generate_many(self, prompts, steps=160):
        """Greedy bytes in original order. Lower byte wins an exact tie."""
        prompts = tuple(prompts)
        if type(steps) is not int or not 1 <= steps <= CONTEXT:
            raise ValueError('expected 1..256 continuation steps')
        if any(type(q) is not bytes or not 1 <= len(q) <= CONTEXT or not q.isascii()
               for q in prompts):
            raise ValueError('expected ASCII byte prompts of length 1..256')
        if not prompts:
            return []
        width = max(map(len, prompts))
        # Bound prefills and full-width attention without changing predictions.
        chunk = min(800, 24000 // width, 2000000 // (width * width))
        if width + steps - 1 > CONTEXT:
            chunk = min(chunk, 16)
        result = []
        for i in range(0, len(prompts), chunk):
            result.extend(self._batch(prompts[i:i+chunk], steps))
        return result

    def generate(self, prompt, steps=160):
        return self.generate_many((prompt,), steps)[0]

    @staticmethod
    def _shift(values, k):
        """Scale by 2**k, with ties to +infinity on right shifts."""
        if np.isscalar(k):
            k = int(k)
            if k == 0:
                return values
            # The scalar shifts are on bounded values. Widen if left shifting.
            if k > 0:
                return values.astype(np.int64, copy=False) << k
            return (values.astype(np.int64, copy=False) + (1 << (-k - 1))) >> -k
        # The bias is zero for k >= 0. No negative shift operands.
        v = values.astype(np.int64, copy=False)
        r = np.maximum(-k, 0)
        bias = (np.int64(1) << r) >> 1
        return ((v + bias) >> r) << np.maximum(k, 0)

    @staticmethod
    def _clip(values):
        return np.clip(values, -127, 127).astype(np.int32, copy=False)

    def _embed(self, path, ids, dst):
        name = path + '.weight'
        shift = self.e[name].reshape(-1)[ids] - dst
        return self._shift(self.w[name][ids], shift[..., None])

    def _linear(self, path, x, src, *, residual=None, residual_exp=None, readout=False):
        name = path + '.weight'
        dst = self.logit_exp if readout else self.act[path]
        # Both inputs int32, OI weight transposed to contiguous IO once.
        # Absolute bound 512 × 127² = 8,258,048 before per-channel scaling.
        dot = np.einsum('...i,io->...o', x, self.mat[name], dtype=np.int32, optimize=False)
        y = self._shift(dot, self.e[name].reshape(-1) + (src - dst))
        if readout:
            return y.astype(np.int32)
        if residual is not None:
            y += self._shift(residual, residual_exp - dst)
        return self._clip(y)

    def _norm(self, path, x):
        name = path + '.weight'
        z = np.maximum(1, 2 * np.sum(x*x, axis=-1, keepdims=True, dtype=np.int64)
                       + self.act['eps:' + path])
        # Exact floor(log4(z)) using powers of four as integer boundaries.
        s = np.searchsorted(_POW4, z, side='right').astype(np.int32)
        shift = 14 - 2*s
        a = (z << np.maximum(shift, 0)) >> np.maximum(-shift, 0)
        u = self.rsqrt[(a - 16384) // 192]
        # a and u are Q14, so a*u*u is Q42. One fixed-point Newton step.
        v = (u * ((3 << 42) - a*u*u) + (1 << 42)) >> 43
        out_shift = 4 - s - 14 + self.e[name].reshape(-1) - self.act[path]
        return self._clip(self._shift(x * v * self.w[name], out_shift))

    def _prob(self, scores, shift, factor=1, mask=None):
        """Integer base-2 lookup followed by integer Q9 normalization."""
        if mask is None:
            maximum = scores.max(axis=-1, keepdims=True)
        else:
            maximum = scores.max(axis=-1, keepdims=True, where=mask, initial=-2147483648)
        delta = maximum - scores
        if factor != 1:
            delta *= factor
        index = np.clip(self._shift(delta, shift), 0, 255)
        weight = self.exp2[index]
        if mask is not None:
            weight *= mask
        den = weight.sum(axis=-1, keepdims=True, dtype=np.int32)
        return (weight * 512 + den // 2) // den

    def _attention(self, path, x, src, cache, at, mask):
        b, t, _ = x.shape
        y = self._linear(path + '.qkv', x, src)
        eq = self.act[path + '.qkv']
        q, k, v = y.reshape(b, t, 3, HEADS, DIM).transpose(2, 0, 3, 1, 4)
        if cache is not None:
            cache[0, :, :, at:at+t, :] = k
            cache[1, :, :, at:at+t, :] = v
            k, v = cache[:, :, :, :at+t, :]
        dots = np.einsum('bhtd,bhsd->bhts', q, k, dtype=np.int32, optimize=False)
        prob = self._prob(dots, 2*eq + 2, mask=mask)
        mix = np.einsum('bhts,bhsd->bhtd', prob, v, dtype=np.int32, optimize=False)
        mix = self._clip((mix + 256) >> 9)
        return mix.transpose(0, 2, 1, 3).reshape(b, t, D)

    @staticmethod
    def _select(scores):
        # Descending and stable, retaining lower original index for exact ties.
        ids = np.argsort(-scores, axis=-1, kind='stable')[..., :16].copy()
        return np.take_along_axis(scores, ids, axis=-1), ids

    def _memory(self, path, x, src):
        query = self._linear(path + '.query', x, src)
        eq = self.act[path + '.query']
        ek = self.act[path + '.subkeys']
        parts = []
        for bank, q in enumerate(np.split(query, 2, axis=-1)):
            scores = np.einsum('...i,io->...o', q, self.bank[bank], dtype=np.int32,
                               optimize=False)
            parts.append(self._select(scores))
        (a, ia), (b, ib) = parts
        joint = (a[..., :, None] + b[..., None, :]).reshape(*x.shape[:-1], 256)
        best, pair = self._select(joint)
        slots = (256 * np.take_along_axis(ia, pair // 16, axis=-1)
                 + np.take_along_axis(ib, pair % 16, axis=-1))
        prob = self._prob(best, eq + ek, factor=23)
        values = self.aligned_values[slots]
        mix = np.einsum('...i,...id->...d', prob, values, dtype=np.int32, optimize=False)
        return self._clip((mix + 256) >> 9)

    def _forward(self, ids, pos, caches, at, mask, last):
        ex = self.act['embed']
        x = self._clip(self._embed('token', ids, ex) + self._embed('position', pos, ex))
        for i in range(self.layers):
            path = 'blocks.' + str(i)
            n1 = path + '.n1'
            n2 = path + '.n2'
            att = path + '.attn'
            ff = path + '.ff'
            cache = None if caches is None else caches[i]
            y = self._attention(att, self._norm(n1, x), self.act[n1], cache, at, mask)
            x = self._linear(att + '.out', y, self.act[att + '.qkv'],
                             residual=x, residual_exp=ex)
            ex = self.act[att + '.out']
            y = self._norm(n2, x)
            if i == 1 and self.config == 'PKM-T':
                mix = self._memory(ff, y, self.act[n2])
                mid_exp = self.act[ff + '.values']
                out = ff + '.project'
            else:
                up = self._linear(ff + '.up', y, self.act[n2])
                mid_exp = self.act[ff + '.square']
                relu = np.maximum(up, 0)
                # With int8 inputs relu**2 <= 16,129, so int32 saturation
                # cannot be reached before requantizing to signed int8 range.
                mix = self._clip(self._shift(relu * relu, 2*self.act[ff + '.up'] - mid_exp))
                out = ff + '.down'
            x = self._linear(out, mix, mid_exp, residual=x, residual_exp=ex)
            ex = self.act[out]
        tail = self._norm('norm', x[:, -1:] if last else x)
        return self._linear('token', tail, self.act['norm'], readout=True)


def check(manifest):
    """Replay only the fixed synthetic canary. Do not touch the frozen test set."""
    root = Path(__file__).resolve().parents[1]
    entries = json.loads(Path(manifest).read_bytes())['exports']
    if not isinstance(entries, list) or not entries:
        raise ValueError('missing export list')
    seen = set()
    for entry in entries:
        folder = (root / entry['path']).resolve()
        if not folder.is_relative_to(root) or folder in seen:
            raise ValueError('invalid or duplicate export path')
        seen.add(folder)
        ref = Reference(folder)
        digest = hashlib.sha256(ref.generate(b'0123456789')).hexdigest()
        if digest != entry['canary']:
            raise ValueError('integer canary differs')
        print('LOCAL PASS', ref.config, folder.relative_to(root), digest)
    print('LOCAL PASS integer canaries', len(entries))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', required=True, type=Path)
    check(parser.parse_args().check)
SRC_f0d2f9304770
cat > 'model.py' <<'SRC_3c788e546e74'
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
SRC_3c788e546e74
cat > 'quant.py' <<'SRC_7406a69a380a'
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
SRC_7406a69a380a
cat > 'budget.json' <<'SRC_f827f44e4264'
{
  "checkpointLog": "37250f65fabc1f554c8564f7df015eb3d658c9394720a5339cde8e72255c359c",
  "configs": {
    "D-S": {
      "allHorizons": [
        {
          "E": 40,
          "Fmax": 350,
          "K": 1,
          "Qmax": 117,
          "T": 593,
          "seconds": 3103.082806136766
        },
        {
          "E": 50,
          "Fmax": 500,
          "K": 2,
          "Qmax": 167,
          "T": 741,
          "seconds": 3919.743443431317
        },
        {
          "E": 60,
          "Fmax": 650,
          "K": 3,
          "Qmax": 217,
          "T": 889,
          "seconds": 4736.404080725867
        },
        {
          "E": 70,
          "Fmax": 650,
          "K": 3,
          "Qmax": 217,
          "T": 1038,
          "seconds": 5376.225037057798
        },
        {
          "E": 80,
          "Fmax": 800,
          "K": 4,
          "Qmax": 267,
          "T": 1186,
          "seconds": 6192.885674352348
        },
        {
          "E": 90,
          "Fmax": 950,
          "K": 5,
          "Qmax": 317,
          "T": 1334,
          "seconds": 7009.546311646899
        },
        {
          "E": 100,
          "Fmax": 1100,
          "K": 6,
          "Qmax": 367,
          "T": 1482,
          "seconds": 7826.20694894145
        },
        {
          "E": 110,
          "Fmax": 1100,
          "K": 6,
          "Qmax": 367,
          "T": 1630,
          "seconds": 8461.733804895313
        },
        {
          "E": 120,
          "Fmax": 1250,
          "K": 7,
          "Qmax": 417,
          "T": 1778,
          "seconds": 9278.394442189863
        },
        {
          "E": 130,
          "Fmax": 1400,
          "K": 8,
          "Qmax": 467,
          "T": 1927,
          "seconds": 10099.349179862482
        },
        {
          "E": 140,
          "Fmax": 1550,
          "K": 9,
          "Qmax": 517,
          "T": 2075,
          "seconds": 10916.009817157032
        },
        {
          "E": 150,
          "Fmax": 1550,
          "K": 9,
          "Qmax": 517,
          "T": 2223,
          "seconds": 11551.536673110895
        },
        {
          "E": 160,
          "Fmax": 1700,
          "K": 10,
          "Qmax": 567,
          "T": 2371,
          "seconds": 12368.197310405445
        },
        {
          "E": 170,
          "Fmax": 1850,
          "K": 11,
          "Qmax": 617,
          "T": 2519,
          "seconds": 13184.857947699998
        },
        {
          "E": 180,
          "Fmax": 2000,
          "K": 12,
          "Qmax": 667,
          "T": 2667,
          "seconds": 14001.518584994548
        },
        {
          "E": 190,
          "Fmax": 2000,
          "K": 12,
          "Qmax": 667,
          "T": 2816,
          "seconds": 14641.339541326477
        },
        {
          "E": 200,
          "Fmax": 2150,
          "K": 13,
          "Qmax": 717,
          "T": 2964,
          "seconds": 15458.00017862103
        },
        {
          "E": 210,
          "Fmax": 2300,
          "K": 14,
          "Qmax": 767,
          "T": 3112,
          "seconds": 16274.66081591558
        },
        {
          "E": 220,
          "Fmax": 2300,
          "K": 14,
          "Qmax": 767,
          "T": 3260,
          "seconds": 16910.187671869444
        },
        {
          "E": 230,
          "Fmax": 2450,
          "K": 15,
          "Qmax": 817,
          "T": 3408,
          "seconds": 17726.848309163994
        },
        {
          "E": 240,
          "Fmax": 2600,
          "K": 16,
          "Qmax": 867,
          "T": 3556,
          "seconds": 18543.508946458544
        },
        {
          "E": 250,
          "Fmax": 2750,
          "K": 17,
          "Qmax": 917,
          "T": 3705,
          "seconds": 19364.463684131162
        },
        {
          "E": 260,
          "Fmax": 2750,
          "K": 17,
          "Qmax": 917,
          "T": 3853,
          "seconds": 19999.990540085026
        },
        {
          "E": 270,
          "Fmax": 2900,
          "K": 18,
          "Qmax": 967,
          "T": 4001,
          "seconds": 20816.651177379576
        },
        {
          "E": 280,
          "Fmax": 3050,
          "K": 19,
          "Qmax": 1017,
          "T": 4149,
          "seconds": 21633.311814674125
        },
        {
          "E": 290,
          "Fmax": 3200,
          "K": 20,
          "Qmax": 1067,
          "T": 4297,
          "seconds": 22449.972451968675
        },
        {
          "E": 300,
          "Fmax": 3200,
          "K": 20,
          "Qmax": 1067,
          "T": 4445,
          "seconds": 23085.499307922542
        }
      ],
      "calibrateExportSeconds": 0.8643273889974807,
      "checkpointSeconds": 0.08798192000176641,
      "decision": {
        "E": 80,
        "Fmax": 800,
        "K": 4,
        "Qmax": 267,
        "T": 1186,
        "seconds": 6192.885674352348
      },
      "devSeconds": 18.655907174001186,
      "floatRate": 4.29410037806665,
      "integerSeconds": 96.52279511300003,
      "qatDevSeconds": 30.381958649999433,
      "qatRate": 7.541898223000317,
      "sourceSha": "046e4af6ec32d89e2fc9be0cad3e02f25507d363a51c1bbcfd99cce9c86a4ec7"
    },
    "PKM-T": {
      "allHorizons": [
        {
          "E": 40,
          "Fmax": 350,
          "K": 1,
          "Qmax": 117,
          "T": 593,
          "seconds": 1554.8516992617128
        },
        {
          "E": 50,
          "Fmax": 500,
          "K": 2,
          "Qmax": 167,
          "T": 741,
          "seconds": 1968.922448505355
        },
        {
          "E": 60,
          "Fmax": 650,
          "K": 3,
          "Qmax": 217,
          "T": 889,
          "seconds": 2382.993197748997
        },
        {
          "E": 70,
          "Fmax": 650,
          "K": 3,
          "Qmax": 217,
          "T": 1038,
          "seconds": 2693.5278447762284
        },
        {
          "E": 80,
          "Fmax": 800,
          "K": 4,
          "Qmax": 267,
          "T": 1186,
          "seconds": 3107.59859401987
        },
        {
          "E": 90,
          "Fmax": 950,
          "K": 5,
          "Qmax": 317,
          "T": 1334,
          "seconds": 3521.669343263512
        },
        {
          "E": 100,
          "Fmax": 1100,
          "K": 6,
          "Qmax": 367,
          "T": 1482,
          "seconds": 3935.7400925071543
        },
        {
          "E": 110,
          "Fmax": 1100,
          "K": 6,
          "Qmax": 367,
          "T": 1630,
          "seconds": 4244.190614386552
        },
        {
          "E": 120,
          "Fmax": 1250,
          "K": 7,
          "Qmax": 417,
          "T": 1778,
          "seconds": 4658.261363630194
        },
        {
          "E": 130,
          "Fmax": 1400,
          "K": 8,
          "Qmax": 467,
          "T": 1927,
          "seconds": 5074.416238021669
        },
        {
          "E": 140,
          "Fmax": 1550,
          "K": 9,
          "Qmax": 517,
          "T": 2075,
          "seconds": 5488.486987265312
        },
        {
          "E": 150,
          "Fmax": 1550,
          "K": 9,
          "Qmax": 517,
          "T": 2223,
          "seconds": 5796.937509144709
        },
        {
          "E": 160,
          "Fmax": 1700,
          "K": 10,
          "Qmax": 567,
          "T": 2371,
          "seconds": 6211.008258388351
        },
        {
          "E": 170,
          "Fmax": 1850,
          "K": 11,
          "Qmax": 617,
          "T": 2519,
          "seconds": 6625.079007631994
        },
        {
          "E": 180,
          "Fmax": 2000,
          "K": 12,
          "Qmax": 667,
          "T": 2667,
          "seconds": 7039.149756875635
        },
        {
          "E": 190,
          "Fmax": 2000,
          "K": 12,
          "Qmax": 667,
          "T": 2816,
          "seconds": 7349.6844039028665
        },
        {
          "E": 200,
          "Fmax": 2150,
          "K": 13,
          "Qmax": 717,
          "T": 2964,
          "seconds": 7763.755153146509
        },
        {
          "E": 210,
          "Fmax": 2300,
          "K": 14,
          "Qmax": 767,
          "T": 3112,
          "seconds": 8177.825902390151
        },
        {
          "E": 220,
          "Fmax": 2300,
          "K": 14,
          "Qmax": 767,
          "T": 3260,
          "seconds": 8486.276424269547
        },
        {
          "E": 230,
          "Fmax": 2450,
          "K": 15,
          "Qmax": 817,
          "T": 3408,
          "seconds": 8900.34717351319
        },
        {
          "E": 240,
          "Fmax": 2600,
          "K": 16,
          "Qmax": 867,
          "T": 3556,
          "seconds": 9314.417922756831
        },
        {
          "E": 250,
          "Fmax": 2750,
          "K": 17,
          "Qmax": 917,
          "T": 3705,
          "seconds": 9730.572797148307
        },
        {
          "E": 260,
          "Fmax": 2750,
          "K": 17,
          "Qmax": 917,
          "T": 3853,
          "seconds": 10039.023319027705
        },
        {
          "E": 270,
          "Fmax": 2900,
          "K": 18,
          "Qmax": 967,
          "T": 4001,
          "seconds": 10453.094068271346
        },
        {
          "E": 280,
          "Fmax": 3050,
          "K": 19,
          "Qmax": 1017,
          "T": 4149,
          "seconds": 10867.164817514988
        },
        {
          "E": 290,
          "Fmax": 3200,
          "K": 20,
          "Qmax": 1067,
          "T": 4297,
          "seconds": 11281.23556675863
        },
        {
          "E": 300,
          "Fmax": 3200,
          "K": 20,
          "Qmax": 1067,
          "T": 4445,
          "seconds": 11589.686088638027
        }
      ],
      "calibrateExportSeconds": 0.6955928129973472,
      "checkpointSeconds": 0.1521514610030863,
      "decision": {
        "E": 160,
        "Fmax": 1700,
        "K": 10,
        "Qmax": 567,
        "T": 2371,
        "seconds": 6211.008258388351
      },
      "devSeconds": 11.671135795000737,
      "floatRate": 2.0841251478337655,
      "integerSeconds": 41.42451589600023,
      "qatDevSeconds": 15.232947855998646,
      "qatRate": 3.9600639499985846,
      "sourceSha": "f08aef8c9fe715f1a709bd669b11551243a6f97828b352e3c099007516fc7ed6"
    }
  },
  "inputs": "LOCAL",
  "oldCost": "6c173e9bb095e8abec04ee4ee5f8ba2a4651c361acbcdc419d3f2e589e76749c",
  "status": "UNVERIFIED"
}
SRC_f827f44e4264
cat > 'probe.py' <<'SRC_41c66c392d45'
"""Five-minute Linux x86_64 CPU comparison. No paper, test, wallet or network."""
import hashlib, json, os, platform, resource, signal, sys, tempfile, time
from pathlib import Path
BASE=Path(__file__).resolve().parent
START=time.monotonic()
SMOKE=sys.argv[1:] == ['--cpu-smoke']
if sys.platform!='linux' or platform.machine()!='x86_64':
    raise SystemExit('BLOCKED: Linux x86_64 required')
if os.geteuid()==0 or os.getenv('PYTORCH_ENABLE_MPS_FALLBACK','0')!='0':
    raise SystemExit('BLOCKED: use non-root account and disable MPS fallback')
out=None if SMOKE else Path(sys.argv[1])/'comparison.json'
if out and out.exists():raise SystemExit('fresh directory required')
os.umask(0o077)
signal.alarm(300)
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
caps=[12*1024**3]+[x for x in resource.getrlimit(resource.RLIMIT_AS) if x>0]
resource.setrlimit(resource.RLIMIT_AS,(min(caps),min(caps)))
def audit(event,args):
    if event in ('socket.connect','socket.bind','socket.sendto','socket.getaddrinfo'):
        raise PermissionError('offline probe')
    if event=='open' and isinstance(args[0],(bytes,str)):
        p=Path(os.fsdecode(args[0]))
        if (set(p.parts)&{'results','corpus','bench','v2pages','pages'} or p.suffix in ('.pdf','.pt','.pth') or
             p.name in ('openings.json','freeze.json','dev_results.json','stress.json','results.json') or
             (p.suffix=='.txt' and p.stem.isdigit())):
            raise PermissionError('denied data access')
sys.addaudithook(audit)
sys.path.insert(0,str(BASE))
import numpy as np
import torch
import torch.nn.functional as F
from model import Decoder,optimizer
from quant import QAT,calibrate
from export import export_integer
from int_ref import Reference
if torch.__version__.split('+')[0]!='2.8.0' or np.__version__!='2.2.6':raise RuntimeError('version drift')
torch.set_num_threads(4)
torch.set_num_interop_threads(1)
torch.use_deterministic_algorithms(True)
torch.set_float32_matmul_precision('highest')
SEED=1
DECODER='f0d2f9304770985f58a4b402d7d0c08163e9db05c6f8080e089f3b5002d0bb0a'
def sha(x):return hashlib.sha256(x).hexdigest()
def source():return sha((BASE/'int_ref.py').read_bytes())
if source()!=DECODER:raise RuntimeError('integer source drift')
B=json.loads((BASE/'budget.json').read_bytes())['configs']
A=1e-4
R=1e-3
devices=['cpu']
report=dict(test='closed',paper=False,syntheticOnly=True,seed=SEED,atol=A,rtol=R,sourceBefore=source(),
    os=platform.system(),machine=platform.machine(),macOS=platform.mac_ver()[0],python=platform.python_version(),
    torch=torch.__version__,numpy=np.__version__,batch=64,context=256,threads=4,strictDeterminism=True,
    mpsAvailable=False,mpsFallback=False,measurements={},comparisons={},errors={})
def rss():
    k=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return (k+1023)//1024 if sys.platform=='darwin' else k
def save():
    report.update(seconds=time.monotonic()-START,peakRSSKiB=rss(),sourceAfter=source())
    if out:
        p=out.with_suffix('.partial')
        p.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
        p.replace(out)
report['cpuModel']=next((s.split(':',1)[-1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines() if s.startswith('model name')), 'unknown')
report['torchCPU']=torch.backends.cpu.get_cpu_capability()
print(report['cpuModel'],report['torchCPU'])
def sync(dev):
    if dev!='cpu':raise RuntimeError('CPU only')
def model_hash(m):
    h=hashlib.sha256()
    for n,v in sorted(m.state_dict().items()):
        h.update(n.encode());h.update(v.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()
def integer(m,act):
    net=Decoder(m.name)
    net.load_state_dict({k:v.detach().cpu() for k,v in m.state_dict().items()})
    with tempfile.TemporaryDirectory() as td:
        export_integer(net,act,td)
        ref=Reference(td)
        return sha(ref.generate(b'0123456789',steps=32)),ref.logits(canary.numpy())
def compare(x,y):
    diff=np.abs(x-y)
    return dict(maxAbs=float(diff.max()),passed=bool(np.allclose(x,y,atol=A,rtol=R,equal_nan=False)),
        differingArgmax=int(np.count_nonzero(x.argmax(-1)!=y.argmax(-1))))
def work(cfg,device,mode,seconds):
    # All initial tensors and synthetic examples are generated on the CPU.
    # Host-to-device input copy and an explicit device fence are timed.
    def init():
        torch.random.default_generator.manual_seed(SEED)
        m=Decoder(cfg).to(device)
        if device!='cpu':raise RuntimeError('CPU only')
        op=optimizer(m)
        for group in op.param_groups:group['lr']/=200
        if mode=='qat':
            f=QAT(m,act)
            for k in ('exp2','rsqrt','pow4'):setattr(f,k,getattr(f,k).to(device))
            opts=dict(positions=torch.arange(256,device=device),
                      mask=torch.ones((256,256),dtype=torch.bool,device=device).tril())
        else:f=m;opts={}
        return m,f,op,opts
    def step(state,batch):
        m,f,op,opts=state
        sync(device)
        t=time.monotonic()
        x=batch.to(device)
        op.zero_grad(set_to_none=True)
        y=f(x[:,:-1],**opts)
        loss=F.cross_entropy(y.reshape(-1,128),x[:,1:].reshape(-1))
        loss.backward()
        op.step()
        sync(device)
        elapsed=time.monotonic()-t
        if not math_isfinite(float(loss.detach().cpu())):raise ValueError('nonfinite loss')
        return elapsed
    def outputs(state):
        m,f,op,opts=state
        with torch.no_grad():
            z=canary.to(device)
            if mode=='qat':
                y=f(z,positions=opts['positions'][:z.shape[1]],mask=opts['mask'][:z.shape[1],:z.shape[1]])
            else:y=f(z)
            return y.detach().cpu().numpy().copy()
    state=init()
    before=outputs(state)
    base_hash,base_logits=integer(state[0],act)
    strict=(np.array_equal(before*1024,base_logits) if mode=='qat' else None)
    warm=step(state,batches[0])
    after=outputs(state)
    first=model_hash(state[0])
    h,logits=integer(state[0],act)
    if mode=='qat':strict=bool(strict and np.array_equal(after*1024,logits))
    if not np.isfinite(before).all() or not np.isfinite(after).all():raise ValueError('nonfinite logits')
    # Repeat from scratch, identical initialization and batch. Compare full
    # state and output bytes. This is a finite perturbation check, not a proof.
    del state
    state=init()
    warm2=step(state,batches[0])
    deterministic=first==model_hash(state[0]) and np.array_equal(after,outputs(state))
    times=[]
    deadline=min(START+282,time.monotonic()+seconds)
    for i in range(1,10001):
        expected=max(times[-2:] or [warm2])
        if time.monotonic()+1.5*expected>START+286:break
        if times and time.monotonic()+expected>deadline:break
        times.append(step(state,batches[i%len(batches)]))
        if SMOKE:break
    data=dict(secondsPerUpdate=sum(times)/len(times) if times else None,timed=len(times),
        samples=times,warmups=[warm,warm2],repeatedStateAndLogits=bool(deterministic),
        firstUpdateStateSHA256=first,frozenCanarySHA256=base_hash,afterUpdateCanarySHA256=h,
        exactQATvsInt=strict)
    return data,before,after

from math import isfinite as math_isfinite
g=torch.Generator().manual_seed(SEED)
batches=[torch.randint(0,128,(64,257),generator=g) for _ in range(8)]
canary=torch.randint(0,128,(2,32),generator=g)
jobs=[('D-S','float'),('D-S','qat'),('PKM-T','float'),('PKM-T','qat')]
if SMOKE:jobs=jobs[:2]
save()
for j,(cfg,mode) in enumerate(jobs):
    torch.random.default_generator.manual_seed(SEED)
    act=calibrate(Decoder(cfg),batches[-1][:,:-1])
    cpu=None
    for i,device in enumerate(devices):
        k=cfg+'/'+mode+'/'+device
        try:
            if device=='mps' and not report['mpsAvailable']:raise RuntimeError('MPS unavailable')
            left=274-(time.monotonic()-START)
            if left<8:raise RuntimeError('time budget exhausted')
            n=(len(jobs)-j)*len(devices)-i
            seconds=max(1,left/n-7)
            data,pre,post=work(cfg,device,mode,seconds)
            report['measurements'][k]=data
            if device=='cpu':cpu=data,pre,post
            elif cpu:
                c,x,y=cpu
                report['comparisons'][cfg+'/'+mode]=dict(initial=compare(x,pre),afterUpdate=compare(y,post),
                  sameFrozenIntegerCanary=c['frozenCanarySHA256']==data['frozenCanarySHA256'],
                  sameUpdatedIntegerCanary=c['afterUpdateCanarySHA256']==data['afterUpdateCanarySHA256'])
            print(k,'sec/update',data['secondsPerUpdate'],'n',data['timed'],'repeat',data['repeatedStateAndLogits'],flush=True)
        except Exception as e:
            report['errors'][k]=type(e).__name__+' '+str(e).split('\n')[0][:200]
            print(k,'BLOCKED',report['errors'][k],flush=True)
        save()
def summarize(dev):
    metrics=report['measurements']
    get=lambda cfg,mode:metrics.get(cfg+'/'+mode+'/'+dev,{})
    rates=[get(c,m) for c,m in jobs]
    determinism='no' if any(r.get('repeatedStateAndLogits') is False for r in rates) else (
      'yes' if all(r.get('repeatedStateAndLogits') for r in rates) else 'unknown')
    total=0.
    if len(jobs)!=4 or not all(r.get('secondsPerUpdate') for r in rates):total=None
    else:
        for cfg,b in B.items():
            d=b['decision']
            total+=3*(d['Fmax']*get(cfg,'float')['secondsPerUpdate']+d['Qmax']*get(cfg,'qat')['secondsPerUpdate']
                +d['K']*b['devSeconds']+b['integerSeconds']+b['qatDevSeconds']
                +(d['K']+2)*b['checkpointSeconds']+b['calibrateExportSeconds']+30)/3600
    return dict(device=dev,dsSecondsPerUpdate=get('D-S','float').get('secondsPerUpdate'),
        sixRunHoursUnverified=total,repeatableObserved=determinism)
rows=[summarize(d) for d in devices]
report['table']=rows
report['sourceUnchanged']=source()==DECODER
def fmt(x):return 'N/A' if x is None else f'{x:.4f}'
print('device | D-S sec/update | 6 runs hours (UNVERIFIED) | deterministic (observed)')
for r in rows:print(r['device'],fmt(r['dsSecondsPerUpdate']),fmt(r['sixRunHoursUnverified']),r['repeatableObserved'],sep=' | ')
good=len(report['comparisons'])==4 and all(c['initial']['passed'] and c['afterUpdate']['passed']
    and c['sameFrozenIntegerCanary'] and c['sameUpdatedIntegerCanary'] for c in report['comparisons'].values())
accurate=all(m.get('exactQATvsInt') is not False for m in report['measurements'].values())
report['preferMPS']=bool(not SMOKE and report['sourceUnchanged'] and good and accurate and len(rows)==2
    and all(r['repeatableObserved']=='yes' and r['sixRunHoursUnverified'] is not None for r in rows)
    and rows[1]['sixRunHoursUnverified']<rows[0]['sixRunHoursUnverified'])
print('int_ref.py unchanged',report['sourceUnchanged'],source())
print('CPU QAT vs integer', {k:v['exactQATvsInt'] for k,v in report['measurements'].items() if '/qat/' in k})
save()
SRC_41c66c392d45
cat > 'requirements.lock' <<'SRC_537738452058'
MarkupSafe @ https://files.pythonhosted.org/packages/f3/f0/89e7aadfb3749d0f52234a0c8c7867877876e0a20b60e2188e9850794c17/MarkupSafe-3.0.2-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl --hash=sha256:e17c96c14e19278594aa4841ec148115f9c7615a47382ecb6b82bd8fea3ab0c8
filelock @ https://files.pythonhosted.org/packages/4d/36/2a115987e2d8c300a974597416d9de88f2444426de9571f4b59b2cca3acc/filelock-3.18.0-py3-none-any.whl --hash=sha256:c401f4f8377c4464e6db25fff06205fd89bdd83b65eb0488ed1b160f780e21de
fsspec @ https://files.pythonhosted.org/packages/2f/e0/014d5d9d7a4564cf1c40b5039bc882db69fd881111e03ab3657ac0b218e2/fsspec-2025.7.0-py3-none-any.whl --hash=sha256:8b012e39f63c7d5f10474de957f3ab793b47b45ae7d39f2fb735f8bbe25c0e21
jinja2 @ https://files.pythonhosted.org/packages/62/a1/3d680cbfd5f4b8f15abc1d571870c5fc3e594bb582bc3b64ea099db13e56/jinja2-3.1.6-py3-none-any.whl --hash=sha256:85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67
mpmath @ https://files.pythonhosted.org/packages/43/e3/7d92a15f894aa0c9c4b49b8ee9ac9850d6e63b03c9c32c0367a13ae62209/mpmath-1.3.0-py3-none-any.whl --hash=sha256:a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c
networkx @ https://files.pythonhosted.org/packages/b9/54/dd730b32ea14ea797530a4479b2ed46a6fb250f682a9cfb997e968bf0261/networkx-3.4.2-py3-none-any.whl --hash=sha256:df5d4365b724cf81b8c6a7312509d0c22386097011ad1abe274afd5e9d3bbc5f
numpy @ https://files.pythonhosted.org/packages/8c/3d/1e1db36cfd41f895d266b103df00ca5b3cbe965184df824dec5c08c6b803/numpy-2.2.6-cp312-cp312-manylinux_2_17_x86_64.manylinux2014_x86_64.whl --hash=sha256:fd83c01228a688733f1ded5201c678f0c53ecc1006ffbc404db9f7a899ac6249
setuptools @ https://files.pythonhosted.org/packages/a3/dc/17031897dae0efacfea57dfd3a82fdd2a2aeb58e0ff71b77b87e44edc772/setuptools-80.9.0-py3-none-any.whl --hash=sha256:062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922
sympy @ https://files.pythonhosted.org/packages/a2/09/77d55d46fd61b4a135c444fc97158ef34a095e5681d0a6c10b75bf356191/sympy-1.14.0-py3-none-any.whl --hash=sha256:e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5
torch @ https://download-r2.pytorch.org/whl/cpu/torch-2.8.0%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl --hash=sha256:cb9a8ba8137ab24e36bf1742cb79a1294bd374db570f09fc15a5e1318160db4e
typing-extensions @ https://files.pythonhosted.org/packages/b5/00/d631e67a838026495268c2f6884f3711a15a9a2a96cd244fdaea53b823fb/typing_extensions-4.14.1-py3-none-any.whl --hash=sha256:d1e1e3b58374dc93031d6eda2420a48ea44a36c2b4766a4fdeb3710755731d76
SRC_537738452058
cat > 'SHA256SUMS' <<'SRC_82b70b4ef926'
8fd8fa45bd651598d58bed17ac9b155cfde169e9746eca15fd27bfff0f86b974  export.py
f0d2f9304770985f58a4b402d7d0c08163e9db05c6f8080e089f3b5002d0bb0a  int_ref.py
3c788e546e74017a2e83b303e8c86e63b70cae2c83b34326159a1a30a48347a2  model.py
7406a69a380a0988f155737edf1e7847c5f5dcd9ecd6f791ccffb888024e661b  quant.py
f827f44e4264d51f1c4d6cc005c5b79b9382d47c73cb28246c6c605f37465914  budget.json
41c66c392d45a7f04ff93a4ae2c93bc61ce740adf93b7196fd4ee203fe293551  probe.py
537738452058b50295b2a7343040fd659de66e96a32c979c44c747febe893a0e  requirements.lock
SRC_82b70b4ef926
sha256sum --check SHA256SUMS
clean=(/usr/bin/env -i HOME="$work/home" TMPDIR="$work/tmp" LANG=C.UTF-8 PATH=/usr/bin:/bin PIP_CONFIG_FILE=/dev/null SETUPTOOLS_USE_DISTUTILS=stdlib OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1 MALLOC_ARENA_MAX=2 CUDA_VISIBLE_DEVICES='' TORCH_DEVICE_BACKEND_AUTOLOAD=0)
"${clean[@]}" "$py" -I -B -m venv "$work/venv"
p="$work/venv/bin/python"
"${clean[@]}" "$p" -I -B -m pip --isolated --disable-pip-version-check install --no-input --no-index --no-cache-dir --no-compile --no-deps --only-binary=:all: --require-hashes -r requirements.lock
"${clean[@]}" "$p" -I -B -m pip --isolated --disable-pip-version-check check
echo 'Test CPU hors ligne sur des octets aléatoires. Le papier et le test restent fermés.'
"${clean[@]}" timeout -s KILL 300 "$p" -I -B -u probe.py "$work" | tee output.log
echo "Résultats : $work/comparison.json"
