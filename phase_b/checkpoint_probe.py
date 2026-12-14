"""Measure checkpoint/IO costs on disposable random networks. No input files."""
import hashlib, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'model'))
import train
train.restrict()
from model import Decoder
from quant import calibrate
from export import export_integer
from int_ref import Reference
import torch

torch.set_num_threads(4)
torch.set_num_interop_threads(1)
torch.use_deterministic_algorithms(True)
torch.random.default_generator.manual_seed(101)
for config in ('D-S','PKM-T'):
    net=Decoder(config)
    with tempfile.TemporaryDirectory() as td:
        folder=Path(td)
        times=[]
        for i in range(4):
            t=time.monotonic()
            data,sha,state=train.encode_checkpoint(net)
            (folder/'snapshot.pt').write_bytes(data)
            if train.digest(folder/'snapshot.pt')!=sha:
                raise ValueError('written checkpoint differs')
            times.append(time.monotonic()-t)
        t=time.monotonic()
        act=calibrate(net,torch.randint(0,128,(64,256)))
        export_integer(net,act,folder/'integer')
        ref=Reference(folder/'integer')
        elapsed=time.monotonic()-t
        print(json.dumps(dict(**train.resources(),config=config,checkpointSeconds=times,
                bytes=len(data),calibrationExportLoadSeconds=elapsed,
                weightsKept=False)),flush=True)
