"""One local B worker. Exclusive logs, external watchdog, no retry/resume."""
import argparse, hashlib, json, os, resource, signal, subprocess, sys, tempfile, time
from pathlib import Path
from budget import ROOT, B, select, read, sha

def require(cond,why):
    if not cond: raise RuntimeError(why)
def main():
    os.umask(0o077)
    require(os.geteuid()!=0,'unprivileged user required')
    os.chdir(ROOT)
    p=argparse.ArgumentParser()
    p.add_argument('kind',choices=['train','test'])
    p.add_argument('name',choices=[f'{cfg}-{seed}' for cfg in ['D-S','PKM-T'] for seed in range(1,4)])
    p.add_argument('--pages',required=True,type=Path)
    a=p.parse_args()
    cfg,seed=a.name.rsplit('-',1)
    run=ROOT/'results/runs'/a.name
    test=ROOT/'results/tests'/(a.name+'.json')
    lock=ROOT/'results/selection.json'
    src=ROOT/'bench/freeze-addendum.json'
    require(sha(src)=='416b0d5dfde7a7b0cd7750e590d3ba9c76a297a7f5080d8344e751a873411882','A.2 manifest changed')
    for file,h in read(src)['sha256'].items():
        if file.endswith(('.py','.md','.lock')) or file in ('bench/dev_results.json','model/wheels.json'):
            require(sha(ROOT/file)==h,'A.2 pin changed '+file)
    budget=read(B/'budget.json')['configs']
    require(select()==budget,'budget differs')
    E=budget[cfg]['decision']['E']
    if a.kind=='train':
        require(not lock.exists() and not run.exists() and not (ROOT/'results/tests').exists(),'training closed or seed already used')
        cmd=['model/train.py','--config',cfg,'--seed',seed,'--epochs',str(E),'--out',str(run)]
    else:
        require(sha(lock)==(ROOT/'results/selection.sha256').read_text().split()[0],'selection drift')
        require(not test.exists(),'test already exists')
        cmd=['model/eval_final.py','--lock',str(lock),'--run',str(run),'--out',str(test)]
    cmd=[sys.executable,'-B','-u']+cmd+['--threads','4','--pages',str(a.pages.resolve(strict=True))]
    prefix=B/(a.kind+'-'+a.name)
    resources=prefix.with_suffix('.resources.json')
    require(not resources.exists(),'job already launched')
    def limit():
        cap=12*1024**3
        v=Path('/sys/fs/cgroup/memory.max')
        if v.exists() and (s:=v.read_text().strip()).isdigit():cap=min(cap,int(s))
        cap=min([cap]+[v for v in resource.getrlimit(resource.RLIMIT_AS) if v>=0])
        resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))
        signal.alarm(7190)
    with tempfile.TemporaryDirectory() as home,prefix.with_suffix('.log').open('x') as out:
        env=dict(HOME=home,TMPDIR=home,PATH=str(Path(sys.executable).parent)+':/usr/bin:/bin',
                 LANG='C.UTF-8',SETUPTOOLS_USE_DISTUTILS='stdlib',OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',
                 OPENBLAS_NUM_THREADS='1',TORCH_DEVICE_BACKEND_AUTOLOAD='0',MALLOC_ARENA_MAX='2',
                 CUDA_VISIBLE_DEVICES='',PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',PYTHONHASHSEED='0')
        start=time.monotonic()
        print('LOCAL starting',a.kind,a.name,'E',E,flush=True)
        proc=subprocess.Popen(cmd,stdout=out,env=env,preexec_fn=limit,start_new_session=True)
        timed=False
        try:
            rc=proc.wait(timeout=7190)
        except subprocess.TimeoutExpired:
            timed=True
            os.killpg(proc.pid,signal.SIGKILL)
            rc=proc.wait()
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.wait()
        wall=time.monotonic()-start
        peak=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        info=dict(status='LOCAL',kind=a.kind,id=a.name,exitCode=rc,wallSeconds=wall,
                  timeout=timed or rc==-signal.SIGALRM,peakRSSKiB=peak if sys.platform!='darwin' else (peak+1023)//1024,
                  gpuSeconds=0,gpuCostUSD=0,controllerSha256=sha(Path(__file__)))
        if (run/'steps.jsonl').is_file():
            info['lastTrainingStep']=len((run/'steps.jsonl').read_text().splitlines())
        resources.write_text(json.dumps(info,indent=2)+'\n')
        print(json.dumps(info),flush=True)
        if rc or wall>=7200: raise SystemExit(2)
        if a.kind=='train':
            data=read(run/'summary.json')
            require(data['completed'] and data['parityPassed'] and data['parity']['bytesCompared']==128000,'dev parity or completion')
        else:
            data=read(test)
            require(data['completed'] and data['parity']['allMismatches']==0,'test mismatch or incomplete')
if __name__=='__main__':main()
