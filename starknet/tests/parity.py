"""Run from starknet/ after simulate.mjs, using Python 3.12."""
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys
os.environ.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
import numpy as np
from poseidon_py.poseidon_hash import poseidon_hash_many
sys.path.insert(0, str(Path('..').resolve()))
from model.int_ref import Reference

if not __debug__:
    raise RuntimeError('Assertions must be enabled')
base = Path('../exports/ds-final')
web = Path('../web/reader')
plan = json.loads((web/'anchor.json').read_bytes())
data = b''.join((base/name).read_bytes() for name in
                ('manifest.json','weights.bin','scales.bin','tables.bin'))
manifest = (base/'manifest.json').read_bytes()
def halves(raw):
    h = hashlib.sha256(raw).digest()
    return [int.from_bytes(h[:16],'big'), int.from_bytes(h[16:],'big')]
page = plan['classes'][0]
words = [int.from_bytes(manifest[i:i+31].ljust(31,b'\0'),'big')
         for i in range(0,len(manifest),31)]
pre = [int.from_bytes(b'BRAIN','big'),1,int.from_bytes(b'D-S','big'),31,0,len(data),
       len(manifest),*words,*halves((web/'decoder.js').read_bytes()),1,0,len(data),
       int(page['classHash'],16),int(page['address'],16),*halves(data)]
trace = json.loads(Path('target/trace.json').read_bytes())
root = poseidon_hash_many(pre)
assert [root,len(pre),*pre] == [int(x,16) for x in trace['registry']]
assert hex(root) == plan['root']
print('PASS Python = Cairo = JS',hex(root),flush=True)
cases = json.loads((base/'REFERENCE.json').read_bytes())['cases']
prompts = [c['prompt'].encode('ascii') for c in cases]
ref = Reference(base)
outputs = ref.generate_many(prompts,160)
assert len(outputs)==5 and outputs == [c['output'].encode('ascii') for c in cases]
inputs = prompts+[b'A',bytes(range(128)),bytes(range(128))*2]
vectors = [dict(prompt=list(q),logits=ref.last_logits(np.array([list(q)],dtype=np.int32))[0].tolist())
           for q in inputs]
subprocess.run(['node','tests/check.mjs'],input=json.dumps(vectors),text=True,check=True)
