"""Audit packaged artifacts without the paper. For full replay use verify_a1_cases.py."""
import argparse
from pathlib import Path
from statistics import median
from phase_a1 import (PRIMARY, DIAGNOSTIC, CONTROL, DEV, MODELS, FILES, SEED, PIN,
                      check_inputs, gates)
from protocol import ROOT, ENGLISH, CORPUS, require, sha, readjson
from runner import limits

PINS_A1 = {
    'freeze.json': '7cfb9f0aed41b1c4be240594afebc2a0c61a0b06a5d90f17e6bf4b997e193ed1',
    'dev_results.json': '0cc09a617d17c0c227f1e260a3e26e57df54dfcec54036a45e1920e8c6bc1e0d',
    'matched_lengths.json': '6cba8734f322394e162473437b2928245bd3a6a4f8e09750a1a24f8ebd3eeeb6',
    'phaseB-gates.json': 'b33e43eb1615d55685eae61ffef6a933f67f89302eca443ed7b0064a0c1219a6'
}

def check_scores(source,records,summary):
    require(set(source['predictors'])==set(summary),'histogram predictors')
    n=0
    for name,p in source['predictors'].items():
        require(set(p['suites'])==set(summary[name])==set(records)-{'english'},'histogram suites')
        for s,m in p['suites'].items():
            h=summary[name][s]
            lengths=m['matched']
            bins=[lengths.count(i) for i in range(161)]
            size=len(records[s])
            require(h['histogram']==bins and sum(bins)==h['n']==m['n']==size,'bins')
            require(h['ge50']==sum(bins[50:]) and h['ge100']==m['ge100']==sum(bins[100:])
                    and h['full160']==m['full160']==bins[160],'threshold counts')
            require(m.get('ge50',h['ge50'])==h['ge50'] and m['mean']==round(sum(lengths)/size,6)
                    and m['median']==median(lengths) and m['loops']==sum(m['loopFlags']),'summary')
            require(len(m['loopFlags'])==len(m['outputSha256'])==size,'per-output records')
            require(h['ambiguous']==sum(r['ambiguous'] for r in records[s])
                    and h['ge100Ambiguous']==sum(r['ambiguous'] and v>=100
                    for r,v in zip(records[s],lengths,strict=True)),'ambiguity summary')
            n+=1
    return n

def audit(folder):
    old=check_inputs()
    for path,pin in PINS_A1.items():
        require(sha((folder/path).read_bytes())==pin,'A.1 freeze changed: '+path)
    f,d,h,g=[readjson(folder/path) for path in PINS_A1]
    require(f['sha256']=={'corpus':CORPUS,**FILES} and old['corpusSha256']==CORPUS,'pins')
    require(f['primary']==list(PRIMARY) and f['diagnostics']==list(DIAGNOSTIC)
            and f['pairedControl']==list(CONTROL) and set(f['cases'])==set(PRIMARY+DIAGNOSTIC+CONTROL),'coverage')
    require(f['protocol']['ceilingBytes']==160 and f['protocol']['successExactNewBytes']==100,'criterion')
    spans=set()
    for s,src in old['cases'].items():
        for r,q in zip(f['cases'][s],src['positions'],strict=True):
            for a,b in [('page','page'),('offset','sourceStart'),('targetOffset','targetOffset'),
                       ('promptSha256','promptSha256'),('targetSha256','referenceSha256'),
                       ('promptLength','promptLength'),('editIndex','editIndex')]:
                require(r[a]==q[b],'frozen '+s+' '+a)
            spans.add((r['page'],r['offset'],r['targetOffset']+160))
    for r,text in zip(f['cases']['english'],ENGLISH,strict=True):
        require(r['promptSha256']==sha(text.encode()) and r['targetSha256'] is None
                and r['offset'] is None and r['page'] is None and not r['ambiguityApplicable'],'English')
    require([sum(len(f['cases'][s]) for s in group) for group in [PRIMARY,DIAGNOSTIC,CONTROL]]==
            [807,183,48],'record totals')
    print('LOCAL PASS Phase A unchanged',PIN)
    print('LOCAL PASS 807 primary, 183 diagnostic and 48 paired control records')
    require(d['selection']['seed']==SEED and d['label']=='held-out positions, in-sample text','dev setup')
    require(set(d['cases'])==set(DEV) and set(d['predictors'])==set(MODELS),'dev roster')
    require(len(d['positions'])==200 and all(len(v)==200 for v in d['cases'].values()),'dev size')
    taken=set()
    for i,r in enumerate(d['positions']):
        p,o=r['page'],r['offset']
        require(r['rankSha256']==sha(SEED.encode()+p.to_bytes(2,'big')+o.to_bytes(4,'big')),'seed')
        require(not any(p==page and o<end and start<o+190 for page,start,end in spans|taken),'overlap')
        taken.add((p,o,o+190))
        for s in DEV:
            v=d['cases'][s][i]
            require((v['page'],v['offset'],v['targetOffset'])==(p,o+14*(s=='16'),o+30)
                    and v['targetSha256']==d['cases']['30'][i]['targetSha256'],'dev coordinates')
    require(d['selection']['testOverlapCount']==d['selection']['devPairOverlapCount']==0,'overlap report')
    print('LOCAL PASS 200 dev positions, test overlaps 0, mutual overlaps 0, 6 predictors')
    for split,obj in [('test',f),('dev',d)]:
        for s,rows in obj['cases'].items():
            for i,r in enumerate(rows):
                require(r['suite']==s and r['index']==i and r['ambiguous']==(r['witness'] is not None),'case')
                if r['ambiguous']:
                    require(0<=r['witness']['j']<100,'ambiguity range')
            require(obj['counts'][s]==dict(n=len(rows),applicable=len(rows) if s!='english' else 0,
                    ambiguous=sum(r['ambiguous'] for r in rows)),'ambiguous count')
        print('LOCAL PASS ambiguity counts',split,{k:v['ambiguous'] if v['applicable'] else 'N/A'
              for k,v in obj['counts'].items()})
    n=check_scores(old,f['cases'],h['test'])+check_scores(d,d['cases'],h['dev'])
    require(n==194,'histogram count')
    print('LOCAL PASS 194 histograms, 161 bins each, threshold and ambiguity counts')
    expected=gates(old,PINS_A1['freeze.json'],PINS_A1['dev_results.json'])
    require(g==expected and {s:v['count'] for s,v in g['pkmTargets'].items()}==
            {'30':40,'16':30,'flip':30},'gate change')
    for name,thresholds in [('k30',[32,36,35,30,36,184]),('longest',[39,48,44,37,44,233])]:
        require([g['baselines'][name][s]['count'] for s in g['claimRules']['suites']]==thresholds,'claims')
    print('LOCAL PASS original PKM-T targets, primary baselines and both six-suite gates')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--dir',default=ROOT/'bench',type=Path)
    args=parser.parse_args()
    limits()
    audit(args.dir)
