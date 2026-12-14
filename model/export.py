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
