"""Measure full CPU integer dev and QAT overhead before any seed runs.
No test manifest, no paper optimization and no kept weights.
"""
import argparse, sys, os, time, tempfile, hashlib, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import train
train.restrict()
from bench.eval_harness import evaluate_batched
import torch
from torch.nn import functional as F
import numpy as np
from int_ref import Reference
from model import Decoder,optimizer
from quant import calibrate,QAT,generate_many
from export import export_integer

def benchmark(config,pages,threads):
    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    torch.set_float32_matmul_precision('highest')
    torch.use_deterministic_algorithms(True)
    torch.random.default_generator.manual_seed(101)
    gen=torch.Generator().manual_seed(101)
    def batch(): return torch.randint(0,128,(64,257),generator=gen)
    model=Decoder(config)
    opt=optimizer(model)
    times={}
    def synthetic(net,path,n):
        def step():
            data=batch()
            opt.zero_grad(set_to_none=True)
            out=net(data[:,:-1])
            loss=F.cross_entropy(out.reshape(-1,128),data[:,1:].reshape(-1))
            loss.backward()
            opt.step()
            if not torch.isfinite(loss).item():raise ValueError('loss')
        net.train()
        samples=[]
        for i in range(n+2):
            t=time.monotonic()
            step()
            samples.append(time.monotonic()-t)
        if any(p.grad is None or not p.grad.isfinite().all() for p in net.parameters()):
            raise ValueError('gradient')
        times[path]=dict(warmup=samples[:2],timed=samples[2:],seconds=sum(samples[2:])/n)
        print(path,times[path],flush=True)

    synthetic(model,'float',6)
    act=calibrate(model,batch()[:,:-1])
    qat=QAT(model,act)
    synthetic(qat,'qat',4)
    model.eval()
    qat.eval()
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)/'integer'
        export_integer(model,act,folder)
        ref=Reference(folder)
        x=batch()[:2,:192]
        with torch.no_grad():
            a=(qat(x)*1024).int().numpy()
        b=ref.logits(x.numpy())
        if not np.array_equal(a,b):
            raise RuntimeError(f'logits {np.count_nonzero(a!=b)} max {np.max(np.abs(a-b))}')
        print('PASS 49152 synthetic logits',flush=True)
        for tag,fn in [('integer',ref.generate_many),
                       ('qat',lambda prompts:generate_many(qat,prompts)),
                       ('float',lambda prompts:generate_many(model,prompts))]:
            t=time.monotonic()
            result=evaluate_batched(fn,pages,'dev')
            seconds=time.monotonic()-t
            outputs=[dg for row in result['suites'].values() for dg in row['outputSha256']]
            if len(outputs)!=800: raise ValueError('dev coverage')
            times[tag+'Dev']=dict(seconds=seconds,outputs=len(outputs),
                 digest=hashlib.sha256(''.join(outputs).encode('ascii')).hexdigest())
            print(tag,seconds,len(outputs),flush=True)
            if tag=='integer': expected=outputs
            if tag=='qat' and expected!=outputs:raise ValueError('dev parity')
    print(json.dumps(dict(**train.resources(),config=config,threads=threads,times=times,
        syntheticLogits=49152,devParityBytes=128000,devDifferences=0,weightsKept=False,
        workload='Synthetic updates only, fixed paper dev positions for evaluation timing only.')))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',choices=['D-S','PKM-T'],required=True)
    parser.add_argument('--pages',type=Path,required=True)
    parser.add_argument('--threads',type=int,default=4)
    args=parser.parse_args()
    benchmark(args.config,args.pages,args.threads)
