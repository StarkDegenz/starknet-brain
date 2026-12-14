"""Small CPU controls that exercise the chosen tie, overlap and backoff rules."""
import sys
import itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import loop, english_flags, require, match
from predictors import Empirical

def slow(pages,context,k):
    for n in range(min(k or len(context),len(context)),-1,-1):
        q=context[len(context)-n:]
        frequencies={}
        for page in pages:
            for j in range(n,len(page)):
                if page[j-n:j]==q:
                    v=page[j]
                    frequencies[v]=frequencies.get(v,0)+1
        if frequencies:
            return max(frequencies,key=frequencies.get)
    raise RuntimeError()

def check():
    count=0
    for pages in ([b'aaaaab',b'bbaa'],[b'az',b'aa',b'ba',b'bz'],[b'abb',b'a',b'bbaba'],[b'a',b'b']):
        model=Empirical(pages)
        for k in (1,2,3,8,12,20,30,None):
            for m in range(1,5):
                for vals in itertools.product(b'abx',repeat=m):
                    q=bytes(vals)
                    b=q
                    for _ in range(8):
                        b+=bytes([slow(pages,b,k)])
                    require(b[len(q):]==model.generate(q,8,k),'backoff edge case')
                    count+=1
    require(loop(b'a'*24) and not loop(b'a'*23),'repetition length')
    require(loop(b'abcdxyz1'*3) and not loop(b'abcdxyz1'*2),'periods')
    require(not english_flags(b'!'*160)['both'],'printable loop')
    require(not english_flags(b'\x00'*160)['printable'],'control')
    require(match(b'a'*160,b'a'*159+b'b')==159,'first error')
    print(count)
if __name__=='__main__':check()
