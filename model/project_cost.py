"""Read-only A.2 arithmetic. No model or framework import and no benchmark calls."""
from pathlib import Path
import math
import argparse
import json
from schedule_calc import budget, eval_count, fit_epochs, schedule

def project(row,epochs,reserve):
    T=budget(epochs)
    k=eval_count(T)
    step=T*row['secondsPerStep']
    evaluations=k*row['devEvaluationSeconds']
    duration=step+evaluations+reserve
    return dict(E=epochs,T=T,K=k,TSeconds=step,devSeconds=evaluations,
                integerSeconds=reserve,totalSeconds=duration,hours=duration/3600,
                fits=duration<=6300 and k>0,
                headroomTo6300=6300-duration,
                minimumRelativeThroughput=(step+evaluations)/(6300-reserve) if reserve<6300 else None)

def estimate(probe,reserve=900.0):
    if not math.isfinite(reserve) or reserve<=0:
        raise ValueError('integer seconds must be positive and finite')
    data=dict(status='UNVERIFIED',basis='A.2 CPU-only random-byte probe, CPU integer reservation is assumed',
              integerReserveSeconds=reserve,configs={})
    for row in probe['configs']:
        e=fit_epochs(300,row['secondsPerStep'],row['devEvaluationSeconds'],reserve)
        result=dict(reference300=project(row,300,reserve),reference1000=project(row,1000,reserve))
        if e is None:
            result['decision']='BLOCKED: no valid horizon fits'
        else:
            result['chosen']=project(row,e,reserve)
            result['schedule']=schedule(budget(e))
            if e<300:
                result['next']=project(row,e+10,reserve)
                if result['next']['fits']:
                    raise ValueError('reduction was not maximal')
            if not result['chosen']['fits']:
                raise ValueError('projection exceeds planning limit')
        data['configs'][row['config']]=result
    if all('chosen' in r for r in data['configs'].values()):
        data['sixSequentialCpuHours']=3*sum(r['chosen']['hours'] for r in data['configs'].values())
        # Sensitivity only. VRAM is not a throughput estimate.
        forSpeed={}
        for speed in [1,2,4,8]:
            times=[]
            for r in data['configs'].values():
                c=r['chosen']
                times.append(((c['TSeconds']+c['devSeconds'])/speed+reserve)/3600)
            forSpeed[str(speed)]=dict(perRunHours=times,sixSequentialHours=3*sum(times))
        data['hypotheticalSpeedSensitivity']=forSpeed
    return data

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--probe',type=Path,default=Path(__file__).resolve().parents[1]/'evidence/a2/probe.json')
    parser.add_argument('--integer-seconds',type=float,default=900.0)
    args=parser.parse_args()
    print(json.dumps(estimate(json.loads(args.probe.read_bytes()),args.integer_seconds),indent=2,allow_nan=False))
