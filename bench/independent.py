"""Independent page-local sorted suffix implementation for all empirical predictions.
No suffix automaton, no model code and no persisted document index.
"""
import json
from bisect import bisect_left
from functools import lru_cache
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from protocol import ENGLISH, LENGTH, ORDERS, ALT, cases, read_pages, require, sha

def oracle(pages, cap):
    # A match has at most 64+159 preceding bytes. The entire match plus
    # one successor therefore fits in each indexed suffix fragment.
    pos=0
    idx=[]
    for page in pages:
        for i in range(len(page)):
            idx.append((page[i:i+224],pos+i))
        pos+=len(page)
    idx.sort()

    @lru_cache(120000)
    def successor(q):
        # Exclude exact page-end matches which have no next byte.
        lo=bisect_left(idx,(q+b'\x00',))
        hi=bisect_left(idx,(q+b'\x80',))
        if hi==lo:
            return None
        if hi==lo+1:
            return idx[lo][0][len(q)]
        counts,earliest={},{}
        for j in range(lo,hi):
            b,start=idx[j]
            token=b[len(q)]
            counts[token]=counts.get(token,0)+1
            earliest[token]=min(earliest.get(token,start),start)
        return min(counts,key=lambda t:(-counts[t],earliest[t]))

    def predict(prompt,n):
        b=prompt
        k=len(b)
        for _ in range(n):
            # One additional byte can extend the last match by at most one.
            k=min(k,cap)
            while True:
                token=successor(b[len(b)-k:])
                if token is not None:
                    break
                k-=1
                require(k>=0,'empty corpus')
            b+=bytes([token])
            k+=1
        return b[len(prompt):]
    return predict

def main(folder,result):
    pages=read_pages(folder)
    groups=cases(pages)
    data=json.loads(result.read_bytes())
    totals={}
    for k in (*ORDERS,*ALT,None):
        name='longest' if k is None else 'k'+str(k)
        fn=oracle(pages,k or 223)
        checks=0
        for key,tests in groups.items():
            dest=data['predictors'][name]['suites'][key]
            for i,(prompt,target,_) in enumerate(tests):
                y=fn(prompt,LENGTH)
                require(sha(y)==dest['outputSha256'][i],f'{name} {key} {i} oracle output')
                length=0
                while length<LENGTH and target[length]==y[length]:
                    length+=1
                require(length==dest['matched'][i],'prefix scoring')
                checks+=1
        for i,s in enumerate(ENGLISH):
            y=fn(s.encode(),LENGTH)
            require(sha(y)==data['predictors'][name]['english']['rows'][i]['sha256'],'out of paper')
            checks+=1
        totals[name]=dict(outputs=checks,bytes=checks*LENGTH)
        del fn
    print(json.dumps(dict(status='LOCAL',compared=totals,disagreements=0)))
if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]))
