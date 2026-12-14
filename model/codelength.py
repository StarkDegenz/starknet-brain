"""Measure ideal conditional and two-part coding costs of one locked export.

CPU only. No stream is produced. Usage from the package root:
  python -I -B model/codelength.py --integer DIR --pages DIR --threads 4 --out FILE
Replace --pages DIR with --native-only for a synthetic throughput probe. Both
modes check integer parity with the independent NumPy decoder before scoring.
"""
import argparse
import ctypes as C
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
AUDIT = '08182277c6f6aef498945df8a5115b71f357f9cfe7dc5c62d1e5dcfc2c2bfb4d'
CORPUS = 'e1b28270e2ab7a8f1ebf50b2413f6d269bdc9db6f60191a2aead67f92c8f0ccd'
N, CONTEXT, VOCAB = 242751, 256, 128
FILES = ('weights.bin', 'manifest.json', 'scales.bin', 'tables.bin')
SOURCES = ('export.py', 'int_ref.py', 'codec.cpp', 'codelength.py')
SEED = 2018046


def check(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(data):
    return {'bytes': len(data), 'sha256': sha256(data).hexdigest()}


def load_pages(path):
    audit = (HERE.parent / 'corpus' / 'audit.json').read_bytes()
    check(sha256(audit).hexdigest() == AUDIT, 'wrong page audit')
    records = json.loads(audit)['per_page']
    pages = []
    for i, record in enumerate(records, 1):
        f = path / f'{i:03}.txt'
        check(not f.is_symlink() and f.is_file() and f.stat().st_size == record['bytes'],
              'missing page or byte length mismatch')
        page = f.read_bytes()
        check(i == record['page'] and page.isascii() and page and
              sha256(page).hexdigest() == record['sha256'], 'page fingerprint mismatch')
        pages.append(page)
    check(len(pages) == 83 and fingerprint(b''.join(pages)) == dict(bytes=N, sha256=CORPUS),
          'full source mismatch')
    return pages


def limits(threads):
    check(os.geteuid() != 0, 'use an unprivileged user')
    os.umask(0o077)
    for k in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
        os.environ[k] = '1'
    os.environ.update(OMP_NUM_THREADS=str(threads), OMP_DYNAMIC='FALSE',
                      OMP_THREAD_LIMIT=str(threads), OMP_STACKSIZE='4M')
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    as_limit = 12 * 1024**3
    for limit in resource.getrlimit(resource.RLIMIT_AS):
        if limit != resource.RLIM_INFINITY:
            as_limit = min(as_limit, limit)
    resource.setrlimit(resource.RLIMIT_AS, (as_limit, as_limit))
    previous = signal.alarm(0)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    deadline = min(previous or 7190, 7190)
    signal.alarm(deadline)
    return dict(addressSpaceBytes=as_limit, alarmSeconds=deadline, threads=threads)


def peak(who):
    kib = resource.getrusage(who).ru_maxrss
    return (kib + 1023) // 1024 if sys.platform == 'darwin' else kib


def build(work):
    # The only source compiled here is bundled codec.cpp. Never execute
    # compiler flags, shared objects or code supplied by a checkpoint.
    cc = '/usr/bin/g++'
    env = dict(PATH='/usr/bin:/bin', HOME=work, TMPDIR=work, LANG='C')
    (Path(work) / 'codec.cpp').write_bytes((HERE / 'codec.cpp').read_bytes())
    version = subprocess.check_output([cc, '-dumpfullversion'], text=True, cwd=work,
                                      env=env, timeout=10).strip()
    flags = ['-std=c++20', '-O3', '-march=native', '-fPIC', '-shared', '-fopenmp',
             'codec.cpp', '-o', 'codec.so']
    start = time.monotonic()
    p = subprocess.run([cc, *flags], cwd=work, env=env, timeout=90, capture_output=True)
    check(p.returncode == 0, 'native build failed, use the reference Linux g++ toolchain')
    lib = C.CDLL(str(Path(work) / 'codec.so'))
    lib.kernel.argtypes = []
    lib.kernel.restype = C.c_char_p
    return lib, dict(compiler='g++', version=version, flags=flags,
                     kernel=lib.kernel().decode('ascii'), seconds=time.monotonic() - start)


class Item(C.Structure):
    _fields_ = [('name', C.c_char_p), ('data', C.c_void_p), ('count', C.c_int)]


class Native:
    """Only weights, scales and fixed tables enter the model constructor."""
    def __init__(self, lib, ref, threads):
        d = {'exp2': ref.exp2, 'rsqrt': ref.rsqrt}
        check(ref.logit_exp == -10 and 1 <= ref.exp2[0] <= 32767 and
              ref.exp2.min() >= 0 and ref.exp2.max() <= 32767 and
              ref.rsqrt.min() >= 8192 and ref.rsqrt.max() <= 16384, 'bad lookup table')
        for k, v in ref.act.items():
            low, high = (0, 1 << 29) if k.startswith('eps:') else (-16, 2)
            check(type(v) is int and low <= v <= high, 'activation exponent out of range')
            d['a:' + k] = [v]
        for k, a in ref.w.items():
            d['w:' + k] = a
            d['e:' + k] = ref.e[k]
        # Hold strong references for the lifetime of the C++ views.
        self.arrays = {k: np.ascontiguousarray(v, dtype=np.int32) for k, v in d.items()}
        items = (Item * len(d))(*(Item(k.encode('ascii'), a.ctypes.data, a.size)
                                 for k, a in self.arrays.items()))
        lib.create.argtypes = [C.c_int, C.c_int, C.POINTER(Item)]
        lib.create.restype = C.c_void_p
        lib.run.argtypes = [C.c_void_p, C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_void_p]
        lib.run.restype = C.c_int
        lib.destroy.argtypes = [C.c_void_p]
        lib.destroy.restype = None
        self.lib = lib
        self.threads = threads
        self.model = lib.create(ref.layers, len(items), items)
        check(self.model, 'invalid model for the native evaluator')

    def close(self):
        self.lib.destroy(self.model)
        self.model = None

    def logits(self, ids, last):
        b, t = ids.shape
        check(ids.dtype == np.uint8 and 0 < b <= 4096 and 0 < t <= CONTEXT, 'invalid input')
        x = np.ascontiguousarray(ids)
        y = np.empty((b, 1 if last else t, VOCAB), dtype=np.int32)
        status = self.lib.run(self.model, x.ctypes.data, b, t, int(last),
                              self.threads, y.ctypes.data)
        check(status == 0, 'native evaluation failed')
        return y


def parity(native, ref, pages):
    """Gate both code paths on exact integer logits. No byte-only tolerance."""
    rng = np.random.default_rng(SEED)
    cases = [np.zeros((1, 1), dtype=np.uint8),
             np.arange(256, dtype=np.uint8)[None, :] % VOCAB,
             np.full((1, 16), 127, dtype=np.uint8)]
    cases += [rng.integers(0, VOCAB, (2, n), dtype=np.uint8) for n in (7, 17, 127, 255, 256)]
    if pages:
        valid = [p for p in pages if len(p) > CONTEXT]
        check(valid, 'missing full windows')
        cases += [np.frombuffer(valid[0][:30], np.uint8)[None, :]]
        for _ in range(3):
            p = valid[int(rng.integers(len(valid)))]
            i = int(rng.integers(len(p) - CONTEXT))
            cases.append(np.frombuffer(p[i:i+CONTEXT], np.uint8)[None, :])
    compared = 0
    for x in cases:
        full = ref.logits(x)
        for last in (False, True):
            expected = full[:, -1:] if last else full
            got = native.logits(x, last)
            check(np.array_equal(got, expected), 'integer parity mismatch, aborted')
            compared += got.size
    return dict(randomSeed=SEED, inputs=sum(len(x) for x in cases), realInputs=4 if pages else 0,
                comparedIntegerLogits=compared, mismatches=0, status='PASS')


def lengths(logits, labels):
    """Binary64 negative log probabilities, temperature one, all 128 symbols.

    Remove one maximum before log1p to preserve a tiny nonzero tail. The
    *target* is never exponentiated to compute its log-probability. A very
    negative shifted logit still incurs its full cost, even if exp underflows.
    """
    check(logits.shape == (len(labels), VOCAB), 'label alignment error')
    j = np.arange(len(labels))
    imax = logits.argmax(axis=1)
    z = logits.astype(np.float64)
    z -= z[j, imax, None]
    z *= 2.0**-10
    true = z[j, labels]
    ex = np.exp(z)
    underflow = int(np.count_nonzero(ex[j, labels] == 0))
    ex[j, imax] = 0.0
    bits = (np.log1p(ex.sum(axis=1, dtype=np.float64)) - true) / math.log(2.0)
    check(np.isfinite(bits).all() and (bits >= 0).all(), 'nonfinite or negative bit cost')
    return bits, underflow


def account(native, pages, files):
    # Page starts are fixed by the coder, with no neural prediction. Prefixes
    # through length 256 share a causal forward. Every later prediction gets
    # its own reset, position-zero-based window of exactly 256 true bytes.
    start = time.monotonic()
    bits = []
    n_roll = n_prefix = underflow = completed = 0
    per_page = []
    for i, raw in enumerate(pages, 1):
        p = np.frombuffer(raw, np.uint8)
        m = min(len(p) - 1, CONTEXT)
        costs = np.empty(len(p), dtype=np.float64)
        costs[0] = 7.0
        if m:
            logits = native.logits(p[None, :m], False)[0]
            costs[1:m+1], u = lengths(logits, p[1:m+1])
            underflow += u
            n_prefix += m
        if len(p) > CONTEXT + 1:
            windows = np.lib.stride_tricks.sliding_window_view(p[:-1], CONTEXT)[1:]
            check(len(windows) == len(p)-1-CONTEXT, 'sliding window count mismatch')
            for offset in range(0, len(windows), 1024):
                ids = windows[offset:offset+1024]
                lo = CONTEXT + 1 + offset
                hi = lo + len(ids)
                logits = native.logits(ids, True)[:, 0]
                costs[lo:hi], u = lengths(logits, p[lo:hi])
                underflow += u
                n_roll += len(ids)
        bits.extend(costs.tolist())
        per_page.append(dict(page=i, bytes=len(costs), conditionalBits=math.fsum(costs)))
        completed += len(p)
        if i == 1 or i % 5 == 0 or i == len(pages):
            elapsed = time.monotonic() - start
            print(f'LOCAL progress pages={i} bytes={completed} seconds={elapsed:.2f} '
                  f'UNVERIFIED remainingSeconds={elapsed*(N-completed)/completed:.1f}', flush=True)
    check(len(bits) == n_roll+n_prefix+len(pages) == N, 'incomplete corpus')
    c = math.fsum(bits)
    check(math.isfinite(c), 'nonfinite total')
    spec = dict(format='brain.b1.conditional.v1', alphabet='ASCII 0..127', context=CONTEXT,
                pageBytes=list(map(len, pages)), pageStart='uniform 1/128', temperature=1,
                history='reset at page, last <=256 actual bytes, positions restart at 0',
                distribution='softmax over 128 signed int32 logits times 2^-10',
                precision='binary64 max shift, log1p(sum(exp) except one maximum), fsum bits',
                support='all symbols, no smoothing, zero probability would cost infinity')
    side = json.dumps(spec, sort_keys=True, separators=(',', ':')).encode('utf-8')
    metadata = len(side) + sum(files[f]['bytes'] for f in FILES if f != 'weights.bin')
    weights = files['weights.bin']['bytes']
    whole = math.ceil(c / 8)
    return dict(source=dict(bytes=N, sha256=CORPUS), pageStarts=len(pages),
                prefixPredictions=n_prefix, slidingPredictions=n_roll,
                protocol=spec, protocolEncoding='sorted compact UTF-8 JSON, no LF',
                protocolFile=fingerprint(side), perPage=per_page, conditionalBits=c,
                bitsPerByte=c/N, idealConditionalBytes=c/8, wholeConditionalBytes=whole,
                weightBytes=weights, metadataBytes=metadata, twoPartBytes=weights+metadata+whole,
                zeroSupportTargets=0, targetExponentUnderflows=underflow,
                codingSeconds=time.monotonic()-start, bitstreamProduced=False)


def probe(native):
    rng = np.random.default_rng(SEED + 1)
    x = rng.integers(0, VOCAB, (512, CONTEXT), dtype=np.uint8)
    start = time.monotonic()
    native.logits(x, True)
    seconds = time.monotonic() - start
    return dict(kind='synthetic only, no source read', windows=len(x), randomSeed=SEED + 1,
                seconds=seconds, windowsPerSecond=len(x)/seconds,
                forecast=dict(status='UNVERIFIED', secondsAt242751FullWindows=N*seconds/len(x),
                              note='excludes reading, parity, normalization, prefix savings and IO'))


def artifact_files(folder):
    check({f.name for f in folder.iterdir()} == set(FILES), 'expected exactly four export files')
    files = {}
    for name in FILES:
        f = folder / name
        check(f.is_file() and not f.is_symlink(), 'linked or missing export file')
        files[name] = fingerprint(f.read_bytes())
    return files


def main():
    global np
    start = time.monotonic()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--integer', type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--pages', type=Path)
    group.add_argument('--native-only', action='store_true')
    parser.add_argument('--threads', type=int, choices=range(1, 5), default=4)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    caps = limits(args.threads)
    check(not args.out.exists() and not args.out.is_symlink() and args.out.parent.is_dir(),
          'use a new report filename in an existing directory')
    import numpy as np
    sys.path.insert(0, str(HERE))
    from int_ref import Reference
    files = artifact_files(args.integer)
    ref = Reference(args.integer)
    pages = None if args.native_only else load_pages(args.pages)
    sources = {f: fingerprint((HERE / f).read_bytes()) for f in SOURCES}
    summary = dict(status='LOCAL', config=ref.config, files=files, sharedCode=sources,
                   compilerInputs='bundled codec.cpp only', numpy=np.__version__,
                   python=sys.version.split()[0], limits=caps, gpuCostUSD=0,
                   runtimeInitialStateTableBytes=256*128*4*128,
                   persistentIndexBytes=0, tokenizer='identity on ASCII, no external assets')
    with tempfile.TemporaryDirectory() as work:
        lib, summary['build'] = build(work)
        native = Native(lib, ref, args.threads)
        try:
            summary['parity'] = parity(native, ref, pages)
            print('LOCAL native parity PASS', summary['parity']['comparedIntegerLogits'],
                  'integer logits', summary['build']['kernel'], flush=True)
            if args.native_only:
                summary['synthetic'] = probe(native)
            else:
                summary.update(account(native, pages, files))
        finally:
            native.close()
    check(artifact_files(args.integer) == files, 'export changed during measurement')
    check({f: fingerprint((HERE / f).read_bytes()) for f in SOURCES} == sources,
          'decoder changed during measurement')
    summary.update(wallSeconds=time.monotonic()-start,
                   peakSelfKiB=peak(resource.RUSAGE_SELF),
                   peakBuildChildKiB=peak(resource.RUSAGE_CHILDREN))
    # Atomic no-overwrite publication, only after every requested row passed.
    payload = (json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + '\n').encode()
    with tempfile.NamedTemporaryFile(dir=args.out.parent) as tmp:
        tmp.write(payload)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, args.out)
    print('LOCAL complete', fingerprint(payload)['sha256'], flush=True)


if __name__ == '__main__':
    main()
