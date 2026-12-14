"""Sensitivity checks on selected release. Does not change the main 50 trials."""
from evaluate import *
def evaluation(pages, model, cases):
    rows=[]
    for p,i,n in cases:
        b=pages[p-1]
        prompt=b[i-n:i]
        ref=b[i:i+LIMIT]
        assert len(prompt)==n and len(ref)==LIMIT
        out=model.generate(prompt,LIMIT)
        k=next((k for k in range(LIMIT) if out[k]!=ref[k]),LIMIT)
        rows.append(dict(page=p,offset=i-n,promptLength=n,promptSha256=sha(prompt),matched=k,loop=loop(out),sourceLoop=loop(ref),generationSha256=sha(out)))
    return dict(scores=stats(rows),rows=rows)
def audit(data,pages):
    model=Brain(data)
    checks={}
    for n in (8,16,24,29,30):
        cases=[(i,o+30,n) for i,o in openings(pages)]
        checks[str(n)]=evaluation(pages,model,cases)
    # Disjoint prompt positions picked by deterministic per-page hash.
    # This is an in-sample stress test including mid-word prompts.
    original=set(openings(pages))
    candidates=[]
    for p,page in enumerate(pages,1):
        m=len(page)-LIMIT-30+1
        used=set()
        c=0
        while len(used)<3:
            start=int(sha(f'v2-stress:{p}:{c}'.encode()),16)%m
            if (p,start) not in original:used.add(start)
            c+=1
        candidates.extend((p,i+30,30) for i in sorted(used))
    checks["arbitraryOffsets"]=evaluation(pages,model,candidates)
    return dict(status="LOCAL",weightsSha256=sha(data),checks=checks)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('--pages',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    res=audit((BASE/'weights.bin').read_bytes(),corpus(args.pages))
    args.out.write_text(json.dumps(res,indent=2)+'\n')
    print({k:v['scores'] for k,v in res['checks'].items()})
