"""Recompute displayed score counts from the release records without the paper."""
import json, sys, hashlib
from pathlib import Path
from statistics import median
from protocol import readjson, require, verify_pins, CORPUS, NAMES, LENGTH, ENGLISH

def audit(file):
    verify_pins()
    d=readjson(file)
    require(d['corpusSha256']==CORPUS and d['generatedBytes']==160,'corpus or ceiling changed')
    require(d['englishPrompts']==list(ENGLISH),'out of paper prompt drift')
    require(len(d['cases']['30']['positions'])==50 and len(d['cases']['stress']['positions'])==249,'denominators')
    require(list(d['predictors'])==list(NAMES) and len(d['table'])==len(NAMES),'roster')
    for sname in ['1','4','8','16','24','29','30','flip','flip_literal','flip_one_based','delete','double']:
        group=d['cases'][sname]['positions']
        for original,row in zip(d['cases']['30']['positions'],group,strict=True):
            require(all(original[v]==row[v] for v in ('referenceSha256','page','targetOffset')),'target changed')
            if sname in ('flip','flip_one_based','delete','double'):
                require(original['promptSha256']!=row['promptSha256'],'no-op mutation')
    for key in ('64','64_fixed'):
        require(all(a['promptLength']==64 for a in d['cases'][key]['positions']),'bad 64-byte case')
    for name,row in zip(NAMES,d['table'],strict=True):
        t=d['predictors'][name]
        require(row['predictor']==name and t['suites'].keys()==d['cases'].keys(),'test set')
        for key,m in t['suites'].items():
            matches=m['matched']
            n= d['cases'][key]['n']
            require(all(type(v)==int and 0<=v<=160 for v in matches),'prefix length')
            require(n==len(matches)==len(m['outputSha256'])==len(m['loopFlags'])==row['denominators'][key]==m['n'],'row count')
            require(m['ge100']==row['ge100'][key]==sum(v>=100 for v in matches),'threshold score')
            require(m['full160']==matches.count(160) and m['zero']==matches.count(0),'boundary score')
            require(m['mean']==round(sum(matches)/n,6) and m['median']==median(matches) and m['maximum']==max(matches),'summary')
            require(m['loops']==sum(m['loopFlags']) and m['loopPct']==round(100*m['loops']/n,6),'loop')
            require(m['pct100']==round(100*m['ge100']/n,6),'percentage')
        clean=t['suites']['30']
        for a,b in [('mean','mean30'),('median','median30'),('maximum','maximum30'),('full160','full160at30'),('loops','loops30')]:
            require(clean[a]==row[b],b)
        require(len(t['english']['rows'])==row['english']['n']==10,'English denominator')
        for label in ('printable','printableOrLF','nondegenerate','both','bothOrLF','loop'):
            require(row['english'][label]==t['english'][label]==sum(x[label] for x in t['english']['rows']),'English metric')
    require(all(v['roundTrip'] for v in d['compression'].values()),'codec check')
    require(d['checks']['suffixArrayOracle']['disagreements']==0,'suffix replay')
    print('PASS score, target, perturbation, English prompt and aggregation checks')
if __name__=='__main__':
    audit(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('results.json'))
