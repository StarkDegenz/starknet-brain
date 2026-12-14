"""Reproducible, source-bound in-sample continuation test. No prompt search."""
import argparse, hashlib, json, statistics, re
from pathlib import Path
from infer import Brain, BASE
sha=lambda b:hashlib.sha256(b).hexdigest()
SEED=b"STARK-2018-046/Tier0v2/recitation-50/v1"
LIMIT=160
def corpus(folder):
    audit=json.loads((BASE.parent/'corpus/audit.json').read_bytes())
    pages=[]
    for row in audit["per_page"]:
        b=(folder/f"{row['page']:03}.txt").read_bytes()
        if sha(b)!=row["sha256"] or row["split"]!="train":raise ValueError("unexpected page")
        pages.append(b)
    if len(pages)!=83 or sha(b''.join(pages))!='e1b28270e2ab7a8f1ebf50b2413f6d269bdc9db6f60191a2aead67f92c8f0ccd':raise ValueError("wrong corpus")
    return pages
def openings(pages):
    # Stratify by physical page. Include title, bibliography, and appendices.
    options=[]
    for i,b in enumerate(pages,1):
        possible=[m.start() for m in re.finditer(rb'(?m)(?:^|(?<=[.!?] ))[A-Za-z0-9]',b) if m.start()+30+LIMIT<=len(b)]
        if not possible and len(b)>=30+LIMIT: possible=[0]
        if possible:options.append((i,possible))
    if len(options)<50:raise ValueError("too few pages")
    for j in range(50):
        i,starts=options[(j*(len(options)-1)+24)//49]
        offset=starts[int(sha(SEED+i.to_bytes(2,'big')),16)%len(starts)]
        yield i,offset
def loop(b):
    # At least 3 adjacent copies of one period, spanning at least 24 bytes.
    for p in range(1,33):
        n=max(3,(24+p-1)//p)*p
        if any(b[i:i+n-p]==b[i+p:i+n] for i in range(len(b)-n+1)):return True
    return False
def stats(rows):
    x=[r['matched'] for r in rows]
    return dict(count=len(rows),limit=LIMIT,mean=statistics.mean(x),median=statistics.median(x),maximum=max(x),atLeast100=sum(y>=100 for y in x),
        pct100=100*sum(y>=100 for y in x)/len(rows),loopPercent=100*sum(r['loop'] for r in rows)/len(rows),
        sourceLoopPercent=100*sum(r['sourceLoop'] for r in rows)/len(rows),full160=sum(y==LIMIT for y in x))
def evaluate(pages,data):
    model=Brain(data)
    rows=[]
    for page,i in openings(pages):
        p=pages[page-1][i:i+30]
        target=pages[page-1][i+30:i+30+LIMIT]
        y=model.generate(p,LIMIT)
        k=next((k for k in range(LIMIT) if y[k]!=target[k]),LIMIT)
        rows.append(dict(page=page,offset=i,promptSha256=sha(p),referenceSha256=sha(target),generationSha256=sha(y),matched=k,loop=loop(y),sourceLoop=loop(target)))
    return dict(status="LOCAL",protocol=SEED.decode(),bytes=len(data),weightsSha256=sha(data),scores=stats(rows),rows=rows)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--pages",type=Path,required=True)
    p.add_argument("--weights",type=Path,default=BASE/"weights.bin")
    p.add_argument("--out",type=Path)
    p.add_argument("--check",type=Path)
    a=p.parse_args()
    result=evaluate(corpus(a.pages),a.weights.read_bytes())
    if a.out:a.out.write_text(json.dumps(result,indent=2)+'\n')
    if a.check and result!=json.loads(a.check.read_bytes()):raise SystemExit("different evaluation")
    print(result["scores"])
