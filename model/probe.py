"""One isolated synthetic CPU benchmark. No input arguments or checkpoint output.

Run with -I -B from a scratch directory holding ONLY probe.py and model.py.
The supervisor enforces one cumulative deadline across both isolated workers.
"""
import os
import resource
import signal
import sys
import time

START=time.monotonic()
LIMIT=8_000_000_000  # tighter than 8 GiB
TIMEOUT=885
def cap():
    hard=resource.getrlimit(resource.RLIMIT_AS)[1]
    n=LIMIT if hard==resource.RLIM_INFINITY else min(hard,LIMIT)
    resource.setrlimit(resource.RLIMIT_AS,(n,n))
    if resource.getrlimit(resource.RLIMIT_AS)[0]!=n:
        raise RuntimeError('address space cap unavailable')
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    signal.signal(signal.SIGALRM,signal.SIG_DFL)
    signal.alarm(TIMEOUT)
    os.umask(0o077)

if __name__=='__main__':
    cap()

import json
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
def peak():
    val=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return (val+1023)//1024 if sys.platform=='darwin' else val

def guard():
    # Entire probe is staged outside the project. Reject paper/benchmark access
    # even if a future import tries it via an absolute path or a symlink.
    recording={'calls':0,'rejected':0}
    def policy(event,args):
        if event=='open' and isinstance(args[0],(bytes,str)):
            path=os.path.realpath(os.fsdecode(args[0]))
            pieces=path.split(os.sep)
            base=pieces[-1].lower()
            recording['calls']+=1
            if (set(pieces)&{'bench','pages','corpus','v2pages','starknet-brain-v3','results'}
                or base.endswith(('.pdf','.pt','.safetensors','.ckpt'))
                or (base.endswith('.txt') and base[:-4].isdigit())
                or base in ('weights.bin','freeze.json','dev_results.json','openings.json',
                            'stress.json','corpus.bin','results.json','prompt_conflicts.json')):
                recording['rejected']+=1
                raise PermissionError('input or weight I/O forbidden')
        if event in ('socket.connect','socket.sendto','socket.bind','socket.getaddrinfo'):
            recording['rejected']+=1
            raise PermissionError('network disabled')
    sys.addaudithook(policy)
    return recording

def worker(name):
    trace=guard()
    sys.path.insert(0,str(HERE))
    import random
    import numpy as np
    import torch
    import torch.nn.functional as F
    from model import Decoder,parameter_cost,optimizer
    if torch.version.cuda is not None or torch.version.hip is not None:
        raise RuntimeError('requires CPU wheel on Linux or native Apple wheel')
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    random.seed(1)
    np.random.seed(1)
    torch.random.default_generator.manual_seed(1)
    gen=torch.Generator(device='cpu').manual_seed(1)
    def rand(*shape):
        return torch.randint(0,128,shape,dtype=torch.long,generator=gen,device='cpu')
    model=Decoder(name).cpu().float()
    # Synthetic causal, batched/cached and routing checks on random weights.
    with torch.inference_mode():
        model.eval()
        tiny=rand(3,10)
        before=model(tiny)
        changed=tiny.clone()
        changed[:,6:]=rand(3,4)
        torch.testing.assert_close(before[:,:6],model(changed)[:,:6],rtol=0,atol=0)
        lens=torch.tensor([6,8,10])
        cached=model.generate(tiny,lens,4)
        for i,k in enumerate(lens.tolist()):
            b=tiny[i:i+1,-k:]
            for _ in range(4):
                b=torch.cat([b,model(b,last=True).argmax(-1)],1)
            if not torch.equal(cached[i],b[0,-4:]):
                raise RuntimeError('cache or padding check')
        if name=='PKM-T':
            ff=model.blocks[1].ff
            x=model.token(tiny[:1,:3])
            slots,probs=ff.route(x)
            left,right=ff.query(x).chunk(2,-1)
            scores=(F.linear(left,ff.subkeys[0]).unsqueeze(-1)+
                    F.linear(right,ff.subkeys[1]).unsqueeze(-2)).flatten(-2)
            v,ids=scores.topk(16,dim=-1)
            torch.testing.assert_close(slots,ids)
            torch.testing.assert_close(probs,v.softmax(-1))
    model.train()
    opt=optimizer(model)
    def step():
        inp=rand(64,257)
        opt.zero_grad(set_to_none=True)
        out=model(inp[:,:-1])
        loss=F.cross_entropy(out.reshape(-1,128),inp[:,1:].reshape(-1))
        loss.backward()
        opt.step()
        if not torch.isfinite(loss).item():
            raise RuntimeError('nonfinite objective')
    warm_start=time.monotonic()
    for _ in range(5):
        step()
    warm=time.monotonic()-warm_start
    samples=[]
    for _ in range(30):
        start=time.monotonic()
        step()
        samples.append(time.monotonic()-start)
    for p in model.parameters():
        if p.device.type!='cpu' or p.grad is None or not torch.isfinite(p.grad).all().item():
            raise RuntimeError('device or gradient check')
    del opt,model
    # New independent random initialization for the generation benchmark.
    torch.random.default_generator.manual_seed(2)
    fresh=Decoder(name).cpu().eval()
    prompts=rand(800,30)
    lengths=torch.tensor([16]*200+[30]*400+[29]*200)
    start=time.monotonic()
    result=fresh.generate(prompts,lengths,160)
    dev=time.monotonic()-start
    if (tuple(result.shape)!=(800,160) or result.min()<0 or result.max()>127 or
        result.device.type!='cpu' or trace['rejected']!=0):
        raise RuntimeError('guard or generation failure')
    del fresh,prompts,result
    avg=sum(samples)/len(samples)
    data=dict(status='LOCAL',config=name,torch=str(torch.__version__),numpy=np.__version__,
              cpuOnly=True,threads=torch.get_num_threads(),interopThreads=torch.get_num_interop_threads(),
              deterministic=torch.are_deterministic_algorithms_enabled(),precision='float32',
              input='independent uniform integers 0..127, next byte targets, no document',
              seed=1,generationWeightSeed=2,guards=trace,causalityAndCacheChecks='PASS',
              exhaustiveRoutingCheck='PASS' if name=='PKM-T' else 'N/A',
              batch=64,context=256,warmupSteps=5,warmupSeconds=warm,timedSteps=30,
              sampleSeconds=samples,secondsPerStep=avg,tokensPerSecond=16384/avg,
              devBatch=800,devLengths={'16':200,'30':400,'29':200},devGreedyBytesPerPrompt=160,
              devEvaluationSeconds=dev,devNewBytesPerSecond=128000/dev,
              access=parameter_cost(name,256),firstTokenAccess=parameter_cost(name,1),
              peakRSSKiB=peak(),wallSeconds=time.monotonic()-START)
    print(json.dumps(data,allow_nan=False))

def main():
    if os.geteuid()==0 or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise RuntimeError('use an unprivileged fresh venv with python -I -B')
    if set(os.listdir(HERE))!={'probe.py','model.py'} or HERE!=Path.cwd().resolve():
        raise RuntimeError('stage exactly probe.py and model.py in a new private directory')
    if sys.argv[1:] in (['D-S'],['PKM-T']):
        worker(sys.argv[1])
        return
    if len(sys.argv)!=1:
        raise RuntimeError('no external data or arguments accepted')
    rows=[]
    for name in ('D-S','PKM-T'):
        with tempfile.TemporaryDirectory() as td:
            env=dict(PATH=str(Path(sys.executable).parent)+':/usr/bin:/bin',HOME=td,TMPDIR=td,
                     LANG='C',OMP_NUM_THREADS='4',MKL_NUM_THREADS='4',OPENBLAS_NUM_THREADS='1',
                     VECLIB_MAXIMUM_THREADS='4',MALLOC_ARENA_MAX='2',CUDA_VISIBLE_DEVICES='',
                     SETUPTOOLS_USE_DISTUTILS='stdlib',TORCH_DEVICE_BACKEND_AUTOLOAD='0')
            cmd=[sys.executable,'-I','-B','probe.py',name]
            start=time.monotonic()
            line=subprocess.check_output(cmd,stdin=subprocess.DEVNULL,env=env,
                                        timeout=TIMEOUT-(start-START))
            row=json.loads(line)
            row['supervisedWallSeconds']=time.monotonic()-start
            if row['peakRSSKiB']*1024>LIMIT or row['config']!=name:
                raise RuntimeError('invalid result')
            rows.append(row)
    if set(os.listdir(HERE))!={'probe.py','model.py'}:
        raise RuntimeError('unexpected artifact')
    print(json.dumps(dict(status='LOCAL',python=sys.version.split()[0],platform=sys.platform,
        secondsLimit=TIMEOUT,rlimitASBytes=resource.getrlimit(resource.RLIMIT_AS)[0],
        supervisorPeakRSSKiB=peak(),gpuHours=0,gpuCostUSD=0,checkpointsWritten=0,
        wallSeconds=time.monotonic()-START,configs=rows),indent=2,allow_nan=False))
if __name__=='__main__':
    main()
