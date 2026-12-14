"""Portable exact integer decoder. Only model weights and prompt are used."""
from pathlib import Path
import json, hashlib, argparse
BASE=Path(__file__).resolve().parent
P=2147483647
B=257
WINDOWS=(18,23,29,255)
COEFS=(16,16,16,1)
def routes(b,M,data):
    if not b or not b.isascii():raise ValueError("nonempty ASCII prompt")
    prev=0
    s=[]
    for c in b[-256:]:
        x=c+1
        Q=data[c]-128
        K=data[128+c]-128
        Kp=data[128+prev-1]-128 if prev else 0
        s.append((51+Q*K)*x+(50+Q*Kp)*prev)
        prev=x
    q=s[-1]
    result=[]
    for head,W in enumerate(WINDOWS):
        h=0
        for a in s[max(1,len(s)-W):]:
            h=(B*h+a+q*a*a)%P
        result.append(32+head*M+((h+q)%P)%M)
    return result
class Brain:
    def __init__(self,data):
        self.M,rest=divmod(len(data)-256,32)
        if rest or self.M<=0 or any(not 121<=v<=135 for v in data[:256]): raise ValueError("invalid length")
        self.data=data
    def score(self,b):
        rows=[self.data[8*i:8*i+8] for i in routes(b,self.M,self.data)]
        return [sum(c*(row[j]-row[7]) for c,row in zip(COEFS,rows)) for j in range(7)]
    def predict(self,b):
        return sum((v>0)<<j for j,v in enumerate(self.score(b)))
    def generate(self,prompt,length=160):
        if not 1<=len(prompt)<=256:raise ValueError("initial prompt must be 1..256 bytes")
        b=bytearray(prompt)
        for _ in range(length):b.append(self.predict(b))
        return bytes(b[len(prompt):])
def released():
    meta=json.loads((BASE/'metadata.json').read_bytes())
    data=(BASE/'weights.bin').read_bytes()
    if len(data)!=meta['weightBytes'] or hashlib.sha256(data).hexdigest()!=meta['weightsSha256']:
        raise ValueError("unexpected weight file")
    return Brain(data)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument("prompt")
    a.add_argument("--length",type=int,default=16)
    p=a.parse_args()
    print(repr(released().generate(p.prompt.encode("ascii"),p.length)))
