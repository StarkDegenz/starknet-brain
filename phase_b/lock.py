"""Consume *only* training evidence. Exclusively create a final selection before tests."""
from pathlib import Path
import hashlib, json, os, sys, time
from budget import ROOT,B,select,read,sha,sc

def need(cond,msg):
    if not cond: raise RuntimeError(msg)

def check_one(cfg,s,budget):
    name=f'{cfg}-{s}'
    folder=ROOT/'results/runs'/name
    info=read(folder/'summary.json')
    manifest=read(folder/'manifest.json')
    monitor=read(B/f'train-{name}.resources.json')
    need(info['completed'] and info['parityPassed'] and info['parity']['bytesCompared']==128000
         and info['parity']['mismatchBytes']==0,'incomplete dev or discrepancy')
    need(monitor['exitCode']==0 and monitor['wallSeconds']<7200 and monitor['peakRSSKiB']<12*1024**2,'resource gate')
    for x in [info,manifest]:
        need((x['config'],x['seed'],x['epochs'])==(cfg,s,budget['decision']['E']),'run identity')
    need(sha(folder/'manifest.json')==info['manifestSha256'],'manifest drift')
    for p,h in manifest['sourceSha256'].items():
        need(sha(ROOT/p)==h,'frozen source drift '+p)
    hashes=info['filesSha256']
    for p,h in hashes.items():
        f=folder/p
        need(f.is_file() and not f.is_symlink() and sha(f)==h,'seed artifact drift '+p)
    data=read(folder/'dev_integer.json')['suites']
    rank=[data['16']['ge100'],data['30']['ge100'],sum(data['30']['matched'])]
    need(rank==info['integerRank'],'rank drift')
    history=[json.loads(line) for line in (folder/'evaluations.jsonl').read_text().splitlines()]
    need([r['stage'] for r in history[-3:]]==['float','qat','integer'],'bad endpoint')
    need(history[-1]['rank']==rank and history[-1]['checkpointSha256']==info['integerExportSha256'],'endpoint drift')
    need(history[-2]['checkpointSha256']==hashes['qat.pt'] and history[-3]['checkpointSha256']==hashes['float.pt'],'float/QAT drift')
    T=budget['decision']['T']
    F=sc.plateau(T,[tuple(r['rank']) for r in history[:-2]])
    sched=sc.schedule(T,F)
    need(all(info['schedule'][k]==v for k,v in sched.items()),'schedule drift')
    need([r['step'] for r in history[:-2]]==sched['devEvaluationSteps'],'eval cadence')
    steps=[json.loads(line) for line in (folder/'steps.jsonl').read_text().splitlines()]
    need(len(steps)==info['steps']==sched['integerRankAfterStep'],'step count')
    for i,r in enumerate(steps,1):
        need(r['step']==i and r['stage']==('float' if i<=F else 'qat'),'stage drift')
        need(r['groupLR']==[sc.lr(i,T,F,peak) for peak in manifest['optimizer']['groupPeaks']],'LR drift')
    m=read(folder/'integer/manifest.json')
    es=(folder/'integer/scales.bin').read_bytes()
    token=next(t for t in m['tensors'] if t['name']=='token.weight')
    start=token['exponentOffset']
    emax=max(v if v<128 else v-256 for v in es[start:start+128])
    bound=emax+m['act']['norm']
    need(bound<=0,'readout bound exceeded')
    need(m['config']==cfg and hashes['integer/tables.bin']==manifest['tablesSha256'],'tables/config drift')
    for p,desc in m['files'].items():need(hashes['integer/'+p]==desc['sha256'],'binary digest drift')
    return dict(id=name,config=cfg,seed=s,integerRank=rank,MACs=manifest['access']['totalMACs'],
                readoutExponentSumMax=bound,summarySha256=sha(folder/'summary.json'),
                checkpoints={k:hashes[k] for k in ('float.pt','qat.pt','integer/manifest.json',
                    'integer/weights.bin','integer/scales.bin','integer/tables.bin')})

def key(r):
    return (*[-i for i in r['integerRank']],r['MACs'],r['seed'])

def choose(rows):
    order={}
    medians={}
    picked=[]
    for config in ('D-S','PKM-T'):
        rs=sorted((r for r in rows if r['config']==config),key=key)
        need(len(rs)==3 and {r['seed'] for r in rs}=={1,2,3},'incomplete triple')
        order[config]=[r['id'] for r in rs]
        medians[config]=rs[1]['id']
        picked.append(rs[1])
    need(key(picked[0])!=key(picked[1]),'exact tie needs disclosure before test')
    pick=min(picked,key=key)
    return dict(ordered=order,medians=medians,headline=pick['id'],
                tiedMedianRanks=picked[0]['integerRank']==picked[1]['integerRank'],
                rule='Dev ge100@16, ge100@30, sumMatched@30 descending, then MACs@256, seed ascending. Whole median seed then best median.')

def main():
    os.umask(0o077)
    result=ROOT/'results'
    lock=result/'selection.json'
    check='--check' in sys.argv
    if not check:
        need(not lock.exists() and not (result/'tests').exists() and not any(result.glob('test-access*')),'selection is closed')
    cfgs=select()
    rows=[check_one(cfg,s,cfgs[cfg]) for cfg in ('D-S','PKM-T') for s in (1,2,3)]
    payload=dict(status='LOCAL',locked=True,lockedUnixNs=read(lock)['lockedUnixNs'] if check else time.time_ns(),
                 runs=rows,**choose(rows))
    sink=result/'selection.sha256'
    if check:
        need(read(lock)==payload and sha(lock)==sink.read_text().split()[0],'selection drift')
    else:
        with lock.open('x') as out:
            json.dump(payload,out,indent=2,sort_keys=True)
            out.write('\n')
        with sink.open('x') as out:out.write(sha(lock)+'  results/selection.json\n')
        lock.chmod(0o400)
        sink.chmod(0o400)
    print('LOCAL locked',payload['medians'],payload['headline'],'tied median dev ranks',payload['tiedMedianRanks'],sha(lock))
if __name__=='__main__':main()
