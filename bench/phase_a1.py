"""CPU-only Phase A.1. No fitting. Refuse to overwrite any existing manifest."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import os
import re
import tempfile
from baselines import dump
from protocol import (ROOT, V2, CORPUS, PINS, ENGLISH, LENGTH, sha, verify_pins,
                      read_pages, readjson, require, cases, match, loop, stats)
from predictors import Empirical
from replay_phase_a import PIN
from runner import Jobs, limits
from score import v2_decoder

PRIMARY = ('1','4','8','16','24','29','30','64_fixed','flip','delete','double','stress','english')
DIAGNOSTIC = ('64','flip_literal','flip_letters','flip_one_based')
CONTROL = ('30_paired',)
DEV = ('16','30','flip','delete')
MODELS = ('k8','k12','k20','k30','longest','v2')
CLAIMS = ('16','30','flip','delete','double','stress')
SEED = 'STARK-2018-046/Tier0v3/dev-200/v1'
START = rb'(?m)(?:^|(?<=[.!?] ))[A-Za-z0-9]'
FILES = {
    'results/openings.json': PINS['results/openings.json'],
    'reference/v2/results/stress.json': PINS['reference/v2/results/stress.json'],
    'bench/results.json': PIN,
    'bench/baselines.py':'951a59341ab958527b5b383efeaa251ef15b9fdddacb471134bc5a398135e362',
    'bench/protocol.py':'823b045c119ef6b8e411202ddec1b05705af22975777bb0e656cbc0d48e75060'
}

def check_inputs():
    verify_pins()
    for path, digest in FILES.items():
        require(sha((ROOT/path).read_bytes())==digest,'input drift: '+path)
    return readjson(ROOT/'bench/results.json')

def conflict(pages, prompt, target, origin):
    """First differing byte of each matching occurrence witnesses exactly one j.
    Truncation at a page boundary does not count as a disagreement.
    """
    best=None
    for page,b in enumerate(pages,1):
        start=b.find(prompt)
        while start>=0:
            if (page,start)!=origin:
                follow=start+len(prompt)
                limit=best['j'] if best else 100
                for j,byte in enumerate(b[follow:follow+limit]):
                    if byte!=target[j]:
                        best=dict(j=j,page=page,offset=start)
                        if j==0:
                            return best
                        break
            start=b.find(prompt,start+1)
    return best

def annotate(pages,groups):
    records={}
    for suite,group in groups.items():
        records[suite]=[]
        for i,(prompt,target,m) in enumerate(group):
            page,o=m['page'],m['sourceStart']
            require(len(target)==LENGTH and m['promptSha256']==sha(prompt)
                    and m['referenceSha256']==sha(target),'bad case')
            w=conflict(pages,prompt,target,(page,o))
            records[suite].append(dict(suite=suite,index=i,page=page,offset=o,
                targetOffset=m['targetOffset'],promptLength=len(prompt),editIndex=m['editIndex'],
                promptSha256=sha(prompt),targetSha256=sha(target),ambiguityApplicable=True,
                ambiguous=w is not None,witness=w))
    return records

def counts(records):
    return {s:dict(n=len(rows),applicable=sum(r['ambiguityApplicable'] for r in rows),
                   ambiguous=sum(r['ambiguous'] for r in rows)) for s,rows in records.items()}

def freeze_test(pages,groups,old):
    require(set(groups)==set(old['cases'])==set(PRIMARY[:-1]+DIAGNOSTIC+CONTROL),'suite list')
    for s,rows in groups.items():
        require([m for _,_,m in rows]==old['cases'][s]['positions'],'manifest mismatch '+s)
    archive=readjson(V2/'results/stress.json')['checks']
    for name in ('8','16','24','29','30','stress'):
        items=archive['arbitraryOffsets' if name=='stress' else name]['rows']
        for (_,_,m),src in zip(groups[name],items,strict=True):
            require((m['page'],m['sourceStart'],m['promptSha256'])==
                    (src['page'],src['offset'],src['promptSha256']),'archived prompt mismatch')
    rec=annotate(pages,groups)
    require(list(ENGLISH)==old['englishPrompts'],'English prompt drift')
    rec['english']=[dict(suite='english',index=i,page=None,offset=None,targetOffset=None,
                       promptLength=len(s),editIndex=None,promptSha256=sha(s.encode('ascii')),
                       targetSha256=None,ambiguityApplicable=False,ambiguous=False,witness=None)
                    for i,s in enumerate(ENGLISH)]
    for p,o in [(78,0),(45,57)]:
        require(any((r['page'],r['offset'])==(p,o) and r['ambiguous'] for r in rec['30']),
                'known ambiguous target missing')
    return dict(status='LOCAL',version='Tier0v3/A.1/freeze/1',sha256={'corpus':CORPUS,**FILES},
                primary=PRIMARY,diagnostics=DIAGNOSTIC,pairedControl=CONTROL,
                protocol=dict(ceilingBytes=LENGTH,successExactNewBytes=100,offsetBase=0,pageBase=1,
                    offset='first source byte of the variant before edits',targetOffset='first reference byte',
                    shortened='rightmost prompt bytes, fixed target',flip='first ASCII letter at or after index 3',
                    delete='index 15',double='first ASCII space',contextComparison=['30_paired','64_fixed'],
                    historicalShifted='64',editableOnly='flip_letters',english='mechanical corruption screen only',
                    ambiguity='A different in-page start agrees through prompt + target[:j] and differs at byte j, 0 <= j < 100. Earliest j, then page and offset. English has no target.'),
                counts=counts(rec),cases=rec)

def select(pages,groups):
    blocks=defaultdict(set)
    for group in groups.values():
        for _,_,m in group:
            blocks[m['page']].add((m['sourceStart'],m['targetOffset']+LENGTH))
    def touches(o,windows):
        return sum(o<end and begin<o+190 for begin,end in windows)
    candidates=[]
    audit=Counter(raw=0,excludedTest=0,excludedNoFlip=0,fallbackPages=0)
    for p,b in enumerate(pages,1):
        starts=[m.start() for m in re.finditer(START,b) if m.start()+190<=len(b)]
        if not starts and len(b)>=190:
            starts=[0]
            audit['fallbackPages']+=1
        audit['raw']+=len(starts)
        for o in starts:
            if touches(o,blocks[p]):
                audit['excludedTest']+=1
                continue
            if re.search(rb'[a-zA-Z]',b[o+3:o+30]) is None:
                audit['excludedNoFlip']+=1
                continue
            rank=sha(SEED.encode('ascii')+p.to_bytes(2,'big')+o.to_bytes(4,'big'))
            candidates.append((rank,p,o))
    audit['eligible']=len(candidates)
    chosen=defaultdict(list)
    positions=[]
    for rank,p,o in sorted(candidates):
        if touches(o,chosen[p]):
            audit['skippedDevOverlap']+=1
            continue
        chosen[p].append((o,o+190))
        positions.append(dict(page=p,offset=o,rankSha256=rank))
        if len(positions)==200:
            break
    require(len(positions)==200,'insufficient nonoverlapping positions')
    test_overlap=sum(touches(r['offset'],blocks[r['page']]) for r in positions)
    dev_overlap=sum(touches(r['offset'],chosen[r['page']])-1 for r in positions)//2
    require(test_overlap==dev_overlap==0,'overlap')
    return positions,dict(seed=SEED,regex=START.decode(),windowBytes=190,
        rule='Rank SHA-256(seed ASCII || page u16be || offset u32be) ascending with page, offset tie break. Greedy disjoint windows. Exclude all source test spans, including both 64 variants. Require a real case flip.',
        candidates=dict(audit),positions=len(positions),pages=len(chosen),
        testOverlapCount=test_overlap,devPairOverlapCount=dev_overlap)

def development(pages,positions):
    groups={s:[] for s in DEV}
    for r in positions:
        p,o=r['page'],r['offset']
        b=pages[p-1]
        q=b[o:o+30]
        ref=b[o+30:o+190]
        j=next(i for i in range(3,30) if q[i:i+1].isalpha())
        flipped=q[:j]+q[j:j+1].swapcase()+q[j+1:]
        require(flipped!=q and len(ref)==LENGTH,'invalid development prompt')
        for s,prompt,start,edit in [('16',q[14:],o+14,None),('30',q,o,None),
                                    ('flip',flipped,o,j),('delete',q[:15]+q[16:],o,15)]:
            groups[s].append((prompt,ref,dict(page=p,sourceStart=start,targetOffset=o+30,
                promptSha256=sha(prompt),referenceSha256=sha(ref),editIndex=edit)))
    return groups

def score_dev(pages,groups):
    # The frozen predictors require no optimization. English is test-only.
    emp=Empirical(pages)
    v2=v2_decoder()
    results={}
    for name in MODELS:
        cap=int(name[1:]) if name.startswith('k') else None
        suites={}
        for s,group in groups.items():
            lens,loops,outputs=[],[],[]
            for prompt,ref,_ in group:
                generated=v2(prompt,LENGTH) if name=='v2' else emp.generate(prompt,LENGTH,cap)
                lens.append(match(generated,ref))
                loops.append(loop(generated))
                outputs.append(sha(generated))
            suites[s]=dict(**stats(lens),ge50=sum(n>=50 for n in lens),loops=sum(loops),
                loopPct=round(100*sum(loops)/len(lens),6),matched=lens,loopFlags=loops,
                outputSha256=outputs)
        results[name]=dict(suites=suites)
        print('LOCAL dev',name,'16/30/flip/delete',*[suites[s]['ge100'] for s in DEV],flush=True)
    return results

def histogram(data,records):
    summary={}
    for name,model in data['predictors'].items():
        summary[name]={}
        for s,row in model['suites'].items():
            v=row['matched']
            flags=[x['ambiguous'] for x in records[s]]
            hist=Counter(v)
            require(sum(hist.values())==len(flags)==row['n'],'length count')
            passed=sum(n>=100 for n in v)
            require(passed==row['ge100'] and hist[LENGTH]==row['full160'],'threshold drift')
            summary[name][s]=dict(n=len(v),ge50=sum(n>=50 for n in v),ge100=passed,
                full160=hist[LENGTH],ambiguous=sum(flags),
                ge100Ambiguous=sum(n>=100 and f for n,f in zip(v,flags,strict=True)),
                histogram=[hist[i] for i in range(LENGTH+1)])
    return summary

def gates(old,freeze_sha,dev_sha):
    def baseline(name):
        d=old['predictors'][name]
        return {s:(dict(metric='ge100',count=d['suites'][s]['ge100'],n=d['suites'][s]['n'])
                    if s!='english' else dict(metric='printableAndNondegenerate',count=d['english']['both'],n=10))
                for s in PRIMARY+CONTROL}
    return dict(status='LOCAL',source='Original and A.1 brief requirements, frozen Phase A counts',
        resultsSha256=PIN,freezeSha256=freeze_sha,devResultsSha256=dev_sha,
        pkmTargets={s:dict(metric='ge100',operator='>=',count=n,n=50)
                    for s,n in [('30',40),('16',30),('flip',30)]},
        baselines={name:baseline(name) for name in ('k30','longest')},
        claimRules=dict(suites=list(CLAIMS),metric='ge100',operator='>=',aggregation='all suites separately',
            checkpoint='One middle seed of three complete integer models, ordered by dev only. No mixing seeds.',
            devRank=['ge100@16 desc','ge100@30 desc','mean@30 desc','MACs per token asc','seed ID asc'],
            requiresCompleteTriple=True,requiresIntegerQatParity=True,
            requires={'beats n-gram baselines':'k30','beats retrieval':'longest'},
            ifRetrievalGateFails='below retrieval',ties='Report equal counts as ties.',
            incomplete='Withhold positive claims and report incomplete results.',
            immutableAfterResults=True))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pages',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True,help='new or empty output directory')
    args=parser.parse_args()
    require(os.geteuid()!=0,'unprivileged user required')
    limits()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    require(not any(out.iterdir()),'use a new empty directory')
    with tempfile.TemporaryDirectory() as work:
        jobs=Jobs(Path(work))
        old=check_inputs()
        pages=read_pages(args.pages.resolve())
        groups=cases(pages)
        frozen=freeze_test(pages,groups,old)
        dump(out/'freeze.json',frozen)
        pos,selection=select(pages,groups)
        print('LOCAL selection',selection,flush=True)
        dg=development(pages,pos)
        rec=annotate(pages,dg)
        dev=dict(status='LOCAL',label='held-out positions, in-sample text',corpusSha256=CORPUS,
                 selection=selection,positions=pos,counts=counts(rec),cases=rec,predictors=score_dev(pages,dg))
        dump(out/'dev_results.json',dev)
        digests=[sha((out/name).read_bytes()) for name in ['freeze.json','dev_results.json']]
        dump(out/'phaseB-gates.json',gates(old,*digests))
        extra=dict(status='LOCAL',histogramIndex='exact matched bytes from 0 to 160 inclusive',
                   english='No reference. Corruption screen only. See results.json.',
                   test=histogram(old,frozen['cases']),dev=histogram(dev,rec))
        dump(out/'matched_lengths.json',extra)
        print('LOCAL ambiguity per suite',frozen['counts'],dev['counts'])
        dump(out/'build.resources.json',jobs.report())
if __name__=='__main__':
    main()
