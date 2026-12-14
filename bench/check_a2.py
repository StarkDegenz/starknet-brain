"""Read-only check of the A.2 pins, ceiling diagnostics and saved evidence."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import math
import sys
ROOT=Path(__file__).resolve().parents[1]
FROZEN={
 'bench/results.json':'4bcc37ae63fb6424b0e023fb79b81fd1b3ae8d19c40ba74631e6eba9458800e9',
 'bench/freeze.json':'7cfb9f0aed41b1c4be240594afebc2a0c61a0b06a5d90f17e6bf4b997e193ed1',
 'bench/dev_results.json':'0cc09a617d17c0c227f1e260a3e26e57df54dfcec54036a45e1920e8c6bc1e0d',
 'bench/phaseB-gates.json':'b33e43eb1615d55685eae61ffef6a933f67f89302eca443ed7b0064a0c1219a6',
 'bench/matched_lengths.json':'6cba8734f322394e162473437b2928245bd3a6a4f8e09750a1a24f8ebd3eeeb6'
}
CORPUS='e1b28270e2ab7a8f1ebf50b2413f6d269bdc9db6f60191a2aead67f92c8f0ccd'
PLAN_OLD='317e6d14f8c0762f30cd1264ef0c04b3671b055ff56637d739ae67c48075f74d'

def require(cond,why):
    if not cond:
        raise ValueError(why)
def digest(rel):
    return sha256((ROOT/rel).read_bytes()).hexdigest()
def read(rel):
    return json.loads((ROOT/rel).read_bytes())
def log(tag):
    return (ROOT/'evidence/a2'/tag).read_text()
def inventory():
    files=set(FROZEN)|{'bench/prompt_conflicts.json','bench/phaseB-claims-amendment.json',
        'model/wheels.json','model/PLAN.md','model/SCHEDULE.md','model/COST.md'}
    for sub in ('bench/*.py','corpus/*.py','model/*.py','model/*.lock'):
        files.update(p.relative_to(ROOT).as_posix() for p in ROOT.glob(sub))
    return sorted(files)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pages',type=Path,help='Optional private v2 page directory to check corpus digest')
    args=parser.parse_args()
    for path,pinned in FROZEN.items():
        require(digest(path)==pinned,'frozen input mismatch '+path)
        print('LOCAL PASS',path,pinned)
    if args.pages:
        pages=[args.pages/f'{i:03}.txt' for i in range(1,84)]
        require(all(p.is_file() and not p.is_symlink() for p in pages),'page files missing')
        require(sha256(b''.join(p.read_bytes() for p in pages)).hexdigest()==CORPUS,'corpus mismatch')
        print('LOCAL PASS corpus',CORPUS)
    else:
        print('Private pages not supplied. Corpus replay skipped.')
    add=read('bench/freeze-addendum.json')
    require(add['corpusSha256']==CORPUS and add['previousPlanSha256']==PLAN_OLD,'anchor drift')
    require(sorted(add['sha256'])==inventory(),'addendum coverage')
    for path,pin in add['sha256'].items():
        require(digest(path)==pin,path+' changed')
    print('LOCAL PASS',len(inventory()),'addendum SHA-256 values')
    print('LOCAL previous PLAN',PLAN_OLD)
    print('LOCAL current PLAN',digest('model/PLAN.md'))
    f=read('bench/prompt_conflicts.json')
    require(f['label']=='prompt conflict' and not any(f['crossSuite'].values()),'cross-suite')
    require(f['textSharing']['sharedDevWindows']==45,'shared text count')
    total=0
    for split,manifest in [('test','bench/freeze.json'),('dev','bench/dev_results.json')]:
        frozen=read(manifest)['cases']
        require(f[split].keys()==frozen.keys(),'case suite coverage')
        for s,row in f[split].items():
            size=len(frozen[s])
            total+=size
            expected=(199,1) if split=='dev' else {'1':(24,12),'stress':(248,1)}.get(s,(size,0))
            require(size==row['n']==len(row['cases']),'denominator')
            require((row['distinctPrompts'],row['conflictGroups'])==expected,'groups')
            require(row['ceilings']==dict.fromkeys(['ge50','ge100','full160'],expected[0]),'ceilings')
            groups=row['groups']
            require(len(groups)==expected[1],'number of groups')
            members={i:g['id'] for g in groups for i in g['caseIndices']}
            require(len(members)==row['conflictCases'],'group total')
            for i,entry in enumerate(row['cases']):
                require(entry['index']==i and entry['conflictGroup']==members.get(i),'conflict membership')
            if split=='dev' or s=='stress':
                pair,j=([7,36],12) if split=='dev' else ([4,8],18)
                require(groups[0]['caseIndices']==pair and groups[0]['firstDifferingTargetByte']==j,
                        'known conflict')
    require(total==1838,'coverage')
    print('LOCAL PASS 1,838 cases. Ceilings 24, 248 and 199 x 4. Cross-suite conflicts 0.')
    amend=read('bench/phaseB-claims-amendment.json')
    require(amend['gatesSha256']==FROZEN['bench/phaseB-gates.json'],'gate anchor')
    require('matches k30' in log('claims.log') and 'matches retrieval' in log('claims.log')
            and log('claims.log').strip().endswith('OK'),'claim tests')
    require('LOCAL total 11028' in log('parity.log') and 'LOCAL PASS all frozen suites' in log('parity.log'),'parity')
    rows=[json.loads(line.split(' ',3)[3]) for line in log('parity.log').splitlines()
          if line.startswith(('LOCAL test ','LOCAL dev '))]
    require(len(rows)==12 and sum(r['references'] for r in rows)==10968
        and sum(r['english'] for r in rows)==60
        and all(value==0 for r in rows for k,value in r.items() if k.endswith('Diff')),'parity counts')
    print('LOCAL PASS wording tests and zero differences across 11,028 case comparisons')
    sys.path.insert(0,str(ROOT/'model'))
    import schedule_calc as sc
    require(sc.budget(300)==4445 and sc.budget(1000)==14817,'budget')
    p=read('evidence/a2/probe.json')
    require(p['wallSeconds']<900 and p['rlimitASBytes']<=8_000_000_000 and
            p['checkpointsWritten']==p['gpuHours']==p['gpuCostUSD']==0,'probe scope')
    require([r['config'] for r in p['configs']]==['D-S','PKM-T'],'probe configs')
    for row in p['configs']:
        require(row['cpuOnly'] and row['guards']['rejected']==0 and row['peakRSSKiB']*1024<8_000_000_000
             and row['warmupSteps']==5 and row['timedSteps']==len(row['sampleSeconds'])==30
             and row['batch']==64 and row['context']==256 and row['devBatch']==800
             and row['devGreedyBytesPerPrompt']==160 and row['devEvaluationSeconds']>0
             and math.isclose(sum(row['sampleSeconds'])/30,row['secondsPerStep'])
             and math.isclose(row['tokensPerSecond']*row['secondsPerStep'],16384),'probe counts')
    print('LOCAL PASS synthetic records and reference budgets 4445 and 14817. No model run in this checker.')
if __name__=='__main__':
    main()
