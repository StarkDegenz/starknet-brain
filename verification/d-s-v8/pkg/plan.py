from pathlib import Path
import json,sys,struct,hashlib
def H(b):return hashlib.blake2s(b).digest()
def words(w):return struct.pack('<8I',*w)
def meta(p):
 layout,cfg,root,out=json.load(open(p+'.meta'))
 d=dict(layout)
 if 'qm31_ops_add_flag' in d:d['qm_31_ops_add_flag']=d['qm31_ops_add_flag']
 sizes=[d[s] for s in ('eq_in0_address','qm_31_ops_add_flag','triple_xor_input_addr_0','m31_to_u32_input_addr','blake_g_gate_input_addr_a')]
 h=H(bytes([cfg.get('fri_params',cfg.get('fri_config'))['log_blowup_factor']]+sizes+[16,20,8,14,18,16])+words(root))
 return sizes,h,words(out)
if not __debug__: raise RuntimeError('No -O')
raw=Path("claim.bin").read_bytes()
p,n=raw[:2]
assert len(raw)==26 and p>=1 and n>=1 and p+n<=24 and not any(raw[2+p+n:]) and max(raw[2:])<128
PROMPT,OUTPUT=raw[2:2+p],raw[2+p:2+p+n]
def public_digest(model,prompt,out):
 data=[*b'DSV8',*model,len(prompt),len(out),*(prompt+out).ljust(24,bytes(1))]
 return H(struct.pack('<'+'I'*len(data),*data))
def audit():
 m=hashlib.sha256(b''.join(Path('ds-final',f).read_bytes() for f in ('manifest.json','weights.bin','scales.bin','tables.bin'))).digest()
 assert m.hex()=='8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1'
 sizes,rh,ro=meta('root')
 assert rh.hex()=='99f7632e1cda651b555d9091dc7ca0821e36a45ae8b08b83f9966d77f8c816d6'
 assert public_digest(m,PROMPT,OUTPUT)==ro
 assert public_digest(m,PROMPT+OUTPUT[:1],OUTPUT[1:])!=ro
 for a,b,c in [(bytes(32),PROMPT,OUTPUT),(m,b'X'+PROMPT[1:],OUTPUT),(m,PROMPT,OUTPUT[:-1]+b'x')]:
    assert public_digest(a,b,c)!=ro
 assert json.load(open('root.json'))[:33]==[hex(8)]+[hex(z) for w in struct.unpack('<8I',ro) for z in [w&65535,w>>16,0,0]]
 print('DSV8',sizes,rh.hex(),ro.hex(),flush=True)
 return sizes
if __name__=='__main__':
 sizes=audit()
 if len(sys.argv)>1:
    sys.path.insert(0,'../verifier/tools')
    from verify_proof import plan
    calls,fact=plan('root.json',int(sys.argv[1],16),int(sys.argv[2]) if len(sys.argv)>2 else 825417,sizes)
    assert calls[0][0]=='start' and all(x[0]=='step' for x in calls[1:])
    Path('calls.json').write_text(json.dumps(dict(fact=hex(fact),calls=[[name,list(map(hex,data))] for name,data in calls])))
    print(hex(fact),len(calls),sum(len(d) for _,d in calls))
