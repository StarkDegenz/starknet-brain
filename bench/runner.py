"""Small, unprivileged POSIX harness. No shell, no network code."""
import os
import resource
import signal
import sys
import tempfile
import time
import subprocess
from pathlib import Path
from protocol import require

def kib(n):
    return int(n // 1024 if sys.platform=='darwin' else n)

def limits():
    # Keep a generous margin below the brief's limits, even on a larger host.
    if sys.platform.startswith('linux'):
        ceiling = 8*1024**3
        _,hard=resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY:
            ceiling=min(hard,ceiling)
        resource.setrlimit(resource.RLIMIT_AS,(ceiling,ceiling))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    signal.alarm(6900)
    os.umask(0o077)

class Jobs:
    def __init__(self, base):
        self.base=base
        self.rows=[]
        self.start=time.monotonic()
        self.env={'LC_ALL':'C','TZ':'UTC','PATH':os.pathsep.join([str(Path(sys.executable).parent),'/usr/bin','/bin']),
                  'HOME':str(base),'TMPDIR':str(base),'PYTHONNOUSERSITE':'1','PYTHONDONTWRITEBYTECODE':'1'}
    def run(self, label, cmd, *, cwd=None, stream=None):
        with tempfile.TemporaryFile(dir=self.base) as out, tempfile.TemporaryFile(dir=self.base) as err:
            t=time.monotonic()
            with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=stream if stream is not None else out,
                                  stderr=err, cwd=cwd or self.base, env=self.env, preexec_fn=limits) as p:
                _,status,u=os.wait4(p.pid,0)
                p.returncode=os.waitstatus_to_exitcode(status)
            wall=time.monotonic()-t
            row=dict(job=label,wallSeconds=round(wall,6),peakRSSKiB=kib(u.ru_maxrss),exit=p.returncode)
            self.rows.append(row)
            if p.returncode:
                raise RuntimeError(f'{label} failed, exit {p.returncode}. No raw subprocess output is exported.')
            require(row['peakRSSKiB']<30*1024*1024 and wall<7200,'resource limit')
            out.seek(0)
            return out.read()
    def report(self):
        me=kib(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return dict(status='LOCAL',host=sys.platform,python=sys.version.split()[0],cpuOnly=True,
                    gpuSeconds=0,gpuCostUSD=0,wallSeconds=round(time.monotonic()-self.start,6),
                    driverPeakRSSKiB=me,largestProcessPeakRSSKiB=max([me]+[x['peakRSSKiB'] for x in self.rows]),
                    peakDefinition='POSIX wait4 ru_maxrss for each completed child. Largest process RSS is not a sum.',
                    jobs=self.rows)
