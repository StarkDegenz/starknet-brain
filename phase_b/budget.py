"""Recompute the cost addendum while preserving the original Phase A.2 pins."""
import json, sys, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'model'))
import schedule_calc as sc
B=ROOT/'evidence/b'
def read(path):
    return json.loads(path.read_bytes())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def select():
    cfgs={}
    ck={r['config']:r for r in map(json.loads,(B/'checkpoint.log').read_text().splitlines())}
    for ref,fn in zip(read(ROOT/'evidence/a2/probe.json')['configs'],('DS','PKM'),strict=True):
        name=ref['config']
        path=B/f'preflight-{fn}.log'
        data=json.loads(path.read_text().splitlines()[-1])
        if (data['config']!=name or data['devDifferences'] or data['devParityBytes']!=128000
             or data['syntheticLogits']!=49152 or data['weightsKept'] or not data['cpuOnly']):
            raise RuntimeError('preflight gate')
        t=data['times']
        a=max(ref['secondsPerStep'],t['float']['seconds'])
        q=max(a,max(t['qat']['timed']))
        d=max(ref['devEvaluationSeconds'],t['floatDev']['seconds'])
        i=t['integerDev']['seconds']
        g=t['qatDev']['seconds']
        c=max(ck[name]['checkpointSeconds'])
        x=ck[name]['calibrationExportLoadSeconds']
        rows=[]
        for e in range(40,301,10):
            T=sc.budget(e)
            plan=sc.schedule(T)
            k=plan['maxFloatEvaluations']
            Q=plan['Q']
            seconds=T*a+Q*(q-a)+k*d+i+g+(k+2)*c+x+30
            rows.append(dict(E=e,T=T,K=k,Fmax=plan['F_max'],Qmax=Q,seconds=seconds))
        fit=[r for r in rows if r['seconds']<=6300]
        if not fit: raise ValueError('STOP no viable budget '+name)
        cfgs[name]=dict(decision=fit[-1],floatRate=a,qatRate=q,devSeconds=d,
                       integerSeconds=i,qatDevSeconds=g,checkpointSeconds=c,calibrateExportSeconds=x,
                       sourceSha=sha(path),allHorizons=rows)
    return cfgs

def main():
    cfgs=select()
    blob=json.dumps(dict(status='UNVERIFIED',inputs='LOCAL',configs=cfgs,
                         checkpointLog=sha(B/'checkpoint.log'),oldCost=sha(ROOT/'model/COST.md')),
                    indent=2,sort_keys=True)+'\n'
    doc="""# Phase B · CPU decision before the first paper update

**LOCAL · 14 December 2026.** This addendum updates [COST.md](COST.md) while preserving its frozen A.2 digest. The A.2 forecast used a 900 second placeholder for integer scoring. The new inputs are the [original float probe](../evidence/a2/probe.json), the full dev harness on disposable random networks for [D-S](../evidence/b/preflight-DS.log) and [PKM-T](../evidence/b/preflight-PKM.log), and a [checkpoint probe](../evidence/b/checkpoint.log). See [the complete decision table](../evidence/b/budget.json) and [calculation](../phase_b/budget.py). No test input contributes to this decision.

**UNVERIFIED · Forecast policy.** Linux CPU only, four intra-op threads, three separate seeds per model, no D-L. A.2 and B were timed in different instrumentation conditions. To accommodate host variability, A and D are the larger observed float update means and larger dev times across A.2 and B. B uses six timed float updates and four timed QAT updates after two warmups each. R is the slowest timed QAT update, floored at A. I and G are the integer and QAT full dev seconds. C is the largest of four checkpoint encode/write/readback timings and X covers calibration and integer export/load. Reserve a further 30 seconds for startup, logging and bookkeeping. Times below are seconds.

| LOCAL inputs | A | R | D | I | G | C | X |
|---|---:|---:|---:|---:|---:|---:|---:|
"""
    for name,r in cfgs.items():
        doc+='| '+name+' | '+' | '.join(f'{r[k]:.6f}' for k in ('floatRate','qatRate','devSeconds','integerSeconds','qatDevSeconds','checkpointSeconds','calibrateExportSeconds'))+' |\n'
    doc+="""
**UNVERIFIED · Projections.** Use [SCHEDULE.md](SCHEDULE.md) for T, K, maximum floating steps and maximum QAT steps. Reserve full T even when fewer updates can run. Take the largest multiple of ten epochs in 40 through 300 fitting 6,300 seconds, computed before training. Each seed has its own hard kill at 7,190 seconds and a 12 GiB virtual-memory cap. No resume after interruption. Final post-lock tests and codelength calculations are independent jobs outside the training projection.

`seconds = T × A + Qmax × (R − A) + K × D + I + G + (K + 2) × C + X + 30`

| UNVERIFIED forecast | A.2 E | E | T | K | Fmax | Qmax | Seconds/seed | Next E seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
"""
    for name,r in cfgs.items():
        d=r['decision']
        nx=next((f"{h['seconds']:.2f}" for h in r['allHorizons'] if h['E']==d['E']+10),'cap')
        doc+='| '+name+' | '+('80' if name=='D-S' else '170')+' | '+' | '.join(str(d[k]) for k in ('E','T','K','Fmax','Qmax'))+f" | {d['seconds']:.2f} | {nx} |\n"
    hours=3*sum(r['decision']['seconds'] for r in cfgs.values())/3600
    doc+=f"\n**UNVERIFIED · Total.** Six sequential seed projections sum to {hours:.2f} hours before the plateau rule. Actual elapsed time depends on CPU contention. Unequal update budgets confound architecture comparisons. No GPU or paid compute is used.\n"
    for path,s in [(B/'budget.json',blob),(ROOT/'model/COST-B.md',doc)]:
        if path.exists():
            if path.read_text()!=s: raise RuntimeError('existing decision differs')
        else:
            with path.open('x') as f:f.write(s)
    print(doc.split('| UNVERIFIED forecast')[-1])
if __name__=='__main__':main()
