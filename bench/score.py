"""Score one predictor, retaining metrics and digests only."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import argparse
import json
from protocol import (NAMES,V2,ENGLISH,LENGTH,read_pages,readjson,verify_pins,require,sha,
                      cases,stats,match,loop,english_flags)
from predictors import Empirical

def v2_decoder():
    sys.path.insert(0,str(V2/'model'))
    from infer import Brain
    return Brain((V2/'model/weights.bin').read_bytes()).generate

def check_v2(name,i,matched,output,marks,regression):
    if name not in regression:
        return
    row=regression[name]['rows'][i]
    require(matched==row['matched'] and sha(output)==row['generationSha256'] and
            marks['page']==row['page'] and marks['promptSha256']==row['promptSha256']
            and loop(output)==row['loop'],'release replay drift '+name)

def score(generate,groups,validate=False):
    regressions={}
    if validate:
        regressions=readjson(V2/'results/stress.json')['checks']
        regressions['stress']=regressions.pop('arbitraryOffsets')
        original=readjson(V2/'results/evaluation.json')
        require(original['scores']==regressions['30']['scores'],'inconsistent v2')
        for r,q in zip(original['rows'],regressions['30']['rows'],strict=True):
            require(r['generationSha256']==q['generationSha256'],'inconsistent v2 output')
    summary={}
    cache={}
    for name,tests in groups.items():
        scores=[]
        flags=[]
        digests=[]
        for i,(prompt,ref,marks) in enumerate(tests):
            if prompt not in cache:
                cache[prompt]=generate(prompt,LENGTH)
            out=cache[prompt]
            matched=match(out,ref)
            scores.append(matched)
            flags.append(loop(out))
            digests.append(sha(out))
            if validate:
                check_v2(name,i,matched,out,marks,regressions)
        summary[name]=dict(**stats(scores),loops=sum(flags),loopPct=round(100*sum(flags)/len(scores),6),
                           matched=scores,loopFlags=flags,outputSha256=digests)
    rows=[english_flags(generate(prompt.encode(),LENGTH)) for prompt in ENGLISH]
    english={f:sum(r[f] for r in rows) for f in ('printable','printableOrLF','nondegenerate','both','bothOrLF','loop')}
    return dict(suites=summary,english=dict(n=len(rows),**english,rows=rows))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('pages',type=Path)
    parser.add_argument('predictor',choices=NAMES)
    opt=parser.parse_args()
    verify_pins()
    pages=read_pages(opt.pages)
    if opt.predictor=='v2':
        fn=v2_decoder()
    else:
        model=Empirical(pages)
        k=None if opt.predictor=='longest' else int(opt.predictor[1:])
        fn=lambda q,n: model.generate(q,n,k)
    print(json.dumps(score(fn,cases(pages),opt.predictor=='v2'),separators=(',',':')))
if __name__=='__main__':
    main()
