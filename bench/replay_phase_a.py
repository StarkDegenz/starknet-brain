"""Reproduce the two frozen Phase A runs in temporary locations. CPU only."""
from pathlib import Path
import argparse, os, sys, tempfile
from compress import tools, TOOL7_SHA, LIB7_SHA
from protocol import ROOT, sha, require, verify_pins, readjson
from runner import Jobs, limits
from baselines import dump

PIN = '4bcc37ae63fb6424b0e023fb79b81fd1b3ae8d19c40ba74631e6eba9458800e9'
def main():
    parser=argparse.ArgumentParser()
    for name in ('pdf','pages','out'):
        parser.add_argument('--'+name,required=True,type=Path)
    opt=parser.parse_args()
    require(os.geteuid()!=0,'unprivileged user required')
    limits()
    verify_pins()
    out=opt.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    ref=ROOT/'bench/results.json'
    require(sha(ref.read_bytes())==PIN,'frozen results changed')
    exe=tools()['7z']
    messages=[]
    for f,expected in [(exe,TOOL7_SHA),(exe.with_name('7z.so'),LIB7_SHA)]:
        actual=sha(f.read_bytes())
        require(actual==expected,'pin mismatch')
        messages.append(f'LOCAL PASS {f.name} pin={expected} actual={actual}')
    (out/'7z-pin.log').write_text('\n'.join(messages)+'\n')
    print(*messages,sep='\n',flush=True)
    with tempfile.TemporaryDirectory(prefix='replay-a-') as name:
        base=Path(name)
        jobs=Jobs(base)
        jobs.env['SEVENZIP']=str(exe)
        text=jobs.run('python -B bench/check_results.py',[sys.executable,'-B',ROOT/'bench/check_results.py'])
        (out/'check_results.log').write_bytes(b'LOCAL python -B bench/check_results.py\n'+text)
        print(text.decode(),end='',flush=True)
        for mode,origin in [('pdf',opt.pdf),('pages',opt.pages)]:
            dest=base/(mode+'.json')
            cmd=[sys.executable,'-B',ROOT/'bench/baselines.py','--'+mode,origin.resolve(),'--out',dest]
            log=jobs.run('Phase A from '+mode,cmd)
            (out/(mode+'.log')).write_bytes(log)
            metrics=readjson(dest.with_suffix('.resources.json'))
            dump(out/(mode+'.resources.json'),metrics)
            jobs.run('cmp '+mode+' replay vs frozen results',['/usr/bin/cmp',ref,dest])
            actual=sha(dest.read_bytes())
            require(sha(ref.read_bytes())==actual==PIN,'mismatch')
            msg=(f'LOCAL python -B bench/baselines.py --{mode} <local-input> --out <temporary>/{mode}.json\n'
                 f'cmp bench/results.json <temporary>/{mode}.json\n'
                 f'expected SHA-256 {PIN}\nobserved SHA-256 {actual}\n'
                 f'PASS cmp exit 0, {dest.stat().st_size} bytes identical\n')
            (out/(mode+'.cmp.log')).write_text(msg)
            print(msg,flush=True)
        dump(out/'replay.resources.json',jobs.report())
if __name__=='__main__':
    main()
