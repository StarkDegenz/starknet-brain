"""Small reference checks for the DSV8 statement format. No proof verification."""
from pathlib import Path
import struct,hashlib
m=hashlib.sha256(b''.join(Path('pkg/ds-final',x).read_bytes() for x in ('manifest.json','weights.bin','scales.bin','tables.bin'))).digest()
assert m.hex()=='8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1'
def digest(raw):
 p,n=raw[:2]
 if not (len(raw)==26 and p>=1 and n>=1 and p+n<=24 and max(raw[2:])<128 and not any(raw[2+p+n:])):return None
 return hashlib.blake2s(struct.pack('<62I',*b'DSV8',*m,*raw)).digest()
seen=set()
for p in range(256):
 for n in range(256):
    raw=bytes((p,n))+bytes(24)
    h=digest(raw)
    if p and n and p+n<=24:
        assert h and h not in seen
        seen.add(h)
        mask=[int(i>=p)-int(i>=p+n) for i in range(24)]
        assert mask==[0]*p+[1]*n+[0]*(24-p-n)
        if p+n<24:assert digest(raw[:-1]+bytes([1])) is None
    else:assert h is None
assert len(seen)==276
print('Reference encoding OK: 276 valid length pairs and 65260 invalid pairs')
