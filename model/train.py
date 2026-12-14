"""One CPU-only Phase B seed. No resume, test access, or network.

Start under the external 7,200 s job limit with the pinned CPU environment.
Use a new empty --out per run. Dev continuations never leave memory.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import random
import resource
import signal
import sys
import time

START = time.monotonic()
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT)]
THREADS_MAX = 4
DEV_ID = '0cc09a617d17c0c227f1e260a3e26e57df54dfcec54036a45e1920e8c6bc1e0d'
DEV_N = 200
DEV_CEILING = 199


def restrict():
    if os.geteuid() == 0:
        raise RuntimeError('Unprivileged CPU environment required')
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    limits = [12 * 1024**3]  # headroom below the 16 GiB reference cgroup
    limits += [n for n in resource.getrlimit(resource.RLIMIT_AS) if n != resource.RLIM_INFINITY]
    cgroup = Path('/sys/fs/cgroup/memory.max')
    if cgroup.is_file():
        value = cgroup.read_text().strip()
        if value.isdigit():
            limits.append(int(value))
    resource.setrlimit(resource.RLIMIT_AS, (min(limits), min(limits)))
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(7190)
    # This guard supplements an unprivileged, offline launch. The worker has no
    # reason to open the test split, baseline scores or the mixed diagnostic.
    forbidden = {'freeze.json', 'results.json', 'openings.json', 'stress.json',
                 'prompt_conflicts.json', 'matched_lengths.json', 'evaluation.json'}

    def hook(event, args):
        if event == 'open' and isinstance(args[0], (str, bytes)):
            if os.path.basename(os.path.realpath(os.fsdecode(args[0]))) in forbidden:
                raise PermissionError('Test manifest access during a seed run')
        if event in ('socket.connect', 'socket.bind', 'socket.sendto', 'socket.getaddrinfo'):
            raise PermissionError('Offline worker')

    sys.addaudithook(hook)


if __name__ == '__main__':
    restrict()

import numpy as np
import torch
import torch.nn.functional as F

import model
import schedule_calc as sc
from quant import calibrate, QAT, generate_many, table_arrays
from export import export_integer
from int_ref import Reference
from bench import eval_harness as harness
from bench.protocol import CORPUS, LENGTH, PINS, require


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def canonical(parameters):
    """SHA-256 over sorted state names, dtype, shape, contiguous tensor bytes."""
    h = hashlib.sha256()
    for name in sorted(parameters):
        t = parameters[name].detach().cpu().contiguous().numpy()
        h.update(json.dumps([name, t.dtype.str, list(t.shape)], separators=(',', ':')).encode('ascii'))
        h.update(b'\n')
        h.update(t.tobytes(order='C'))
    return h.hexdigest()


def encode_checkpoint(net, act=None):
    # A buffer makes torch.save independent of the output filename.
    state = net.state_dict()
    stream = io.BytesIO()
    require(all(t.isfinite().all().item() for t in state.values()), 'nonfinite parameters')
    torch.save(state if act is None else {'model': state, 'act': act}, stream)
    data = stream.getvalue()
    return data, hashlib.sha256(data).hexdigest(), canonical(state)


def write_json(path, obj):
    tmp = path.with_suffix(path.suffix + '.new')
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n')
    os.replace(tmp, path)


def emit(path, row):
    with path.open('a') as f:
        f.write(json.dumps(row, separators=(',', ':'), allow_nan=False) + '\n')


def resources():
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(status='LOCAL', wallSeconds=round(time.monotonic() - START, 6),
                peakRSSKiB=(rss + 1023) // 1024 if sys.platform == 'darwin' else int(rss),
                cpuOnly=True, gpuSeconds=0, gpuCostUSD=0)


class Offsets:
    """Uniform with replacement across valid starts, not across pages."""
    def __init__(self, pages, seed):
        self.rng = torch.Generator(device='cpu').manual_seed(seed)
        n = sc.BATCH_TOKENS // 64
        # A page of size m yields m-n windows of n+1 bytes. Enumerate in
        # page-major order without constructing or storing a window archive.
        self.bytes = torch.tensor(bytearray(b''.join(pages)), dtype=torch.uint8)
        valid = []
        cursor = 0
        for b in pages:
            if len(b) > n:
                valid.append(torch.arange(cursor, cursor + len(b) - n))
            cursor += len(b)
        self.starts = torch.cat(valid)
        self.offset = torch.arange(n + 1)
        self.trace = hashlib.sha256()

    def batch(self):
        indices = torch.randint(len(self.starts), (64,), generator=self.rng)
        self.trace.update(indices.numpy().astype('<i8', copy=False).tobytes())
        x = self.bytes[self.starts[indices, None] + self.offset].long()
        return x[:, :-1], x[:, 1:]


def initialize(args):
    require(torch.version.cuda is None and torch.version.hip is None, 'CPU wheel required')
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.set_float32_matmul_precision('highest')
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.random.default_generator.manual_seed(args.seed)
    pages = harness.private_pages(args.pages)
    # Check individual page boundaries without touching test manifests.
    require(digest(ROOT / 'corpus/audit.json') == PINS['corpus/audit.json'], 'page audit drift')
    audit = json.loads((ROOT / 'corpus/audit.json').read_bytes())
    for i, (b, r) in enumerate(zip(pages, audit['per_page'], strict=True), 1):
        require(r['page'] == i and hashlib.sha256(b).hexdigest() == r['sha256']
                and r['split'] == 'train', 'v2 page boundary drift')
    require(digest(ROOT / 'bench/dev_results.json') == DEV_ID, 'dev drift')
    return pages


def run_manifest(args, source, T):
    pins = sorted(set([*HERE.glob('*.py'), *HERE.glob('*.lock'), HERE / 'wheels.json',
                       *HERE.glob('*.md'), ROOT / 'bench/freeze-addendum.json',
                       ROOT / 'bench/protocol.py', ROOT / 'bench/eval_harness.py',
                       ROOT / 'corpus/audit.json']))
    versions = {str(f.relative_to(ROOT)): digest(f) for f in pins}
    prior = json.loads((ROOT / 'bench/freeze-addendum.json').read_bytes())['sha256']
    for path in ('bench/eval_harness.py', 'bench/protocol.py', 'model/schedule_calc.py',
                 'model/model.py', 'model/SCHEDULE.md'):
        require(versions[path] == prior[path], 'A.2 computational source drift: ' + path)
    cpu = platform.machine()
    if sys.platform == 'linux':
        cpu = next((line.split(':', 1)[1].strip()
                    for line in Path('/proc/cpuinfo').read_text().splitlines()
                    if line.startswith('model name')), cpu)
    tables = table_arrays()
    table_data = tables['exp2'].astype('<i2').tobytes() + tables['rsqrt'].astype('<i4').tobytes()
    return dict(status='LOCAL', config=args.config, seed=args.seed, epochs=args.epochs,
                corpusSha256=CORPUS, devSha256=DEV_ID, sourceSha256=versions,
                tablesSha256=hashlib.sha256(table_data).hexdigest(),
                ties='first greedy byte, stable earlier routing candidate',
                sample='torch.randint with replacement, valid page-major 257-byte windows',
                samplerSeed=args.seed, calibrationSeed=args.seed + 1000,
                calibration='one independent batch sampled at F, same layout as training',
                samplerDigest='SHA-256 of sampled window indices as little-endian uint64',
                windows=int(len(source.starts)), batch=64, context=256,
                evaluationBatch=args.eval_batch, fullSchedule=sc.schedule(T),
                access=model.parameter_cost(args.config, 256),
                hardware=dict(system=platform.system(), kernel=platform.release(),
                              machine=platform.machine(), processor=cpu),
                software=dict(python=platform.python_version(), torch=str(torch.__version__),
                              numpy=np.__version__, deterministic=True, cpuOnly=True,
                              precision='float32', intraop=torch.get_num_threads(),
                              interop=torch.get_num_interop_threads(),
                              matmulPrecision=torch.get_float32_matmul_precision()),
                memoryCapBytes=resource.getrlimit(resource.RLIMIT_AS)[0],
                wallCapSeconds=7190, gpuCostUSD=0)


def rank(result):
    s = result['suites']
    # The 30-byte denominator is fixed. Exact numerator comparisons avoid ties
    # introduced by formatting the mean.
    return (s['16']['ge100'], s['30']['ge100'], sum(s['30']['matched']))


def dev_scope(pages):
    scope = {}
    for key, cases in harness.load_groups(pages, 'dev').items():
        grouped = defaultdict(list)
        for prompt, target, _ in cases:
            grouped[prompt].append(target)
        ceilings = {metric: sum(max(Counter(t[:k] for t in g).values()) for g in grouped.values())
                    for metric, k in [('ge50', 50), ('ge100', 100), ('full160', LENGTH)]}
        sizes = [len(g) for g in grouped.values() if len(set(g)) > 1]
        require(ceilings['ge100'] == DEV_CEILING and len(cases) == DEV_N, 'dev conflict drift')
        scope[key] = dict(corpusAmbiguous=sum(m['ambiguous'] for _, _, m in cases),
                          conflictGroups=len(sizes), conflictCases=sum(sizes),
                          conflictGroupSizes=sizes, ceiling=DEV_CEILING, ceilings=ceilings)
    return scope


def dev_summary(result, scope):
    fields = ('n', 'ge50', 'ge100', 'full160', 'mean', 'median', 'maximum', 'loops')
    ret = {}
    for key, values in result['suites'].items():
        require(values['n'] == DEV_N and values['ge100'] <= DEV_CEILING, 'dev count')
        ret[key] = {field: values[field] for field in fields}
        ret[key].update(scope[key])
        ret[key]['matchedHistogram'] = dict(sorted(Counter(values['matched']).items()))
        ret[key]['display'] = f"{values['ge100']} / {DEV_N} (ceiling {DEV_CEILING})"
    require(set(ret) == {'16', '30', 'flip', 'delete'}, 'unexpected suite')
    return ret


@torch.inference_mode()
def dev(generate_many, pages, batch_size):
    outputs = []

    def batched(prompts):
        for start in range(0, len(prompts), batch_size):
            outputs.extend(generate_many(prompts[start:start + batch_size]))
        return outputs

    result = harness.evaluate_batched(batched, pages, 'dev')
    return result, outputs


def parity(out, result, qouts, iouts):
    """Compare every byte, including positions after the first difference."""
    require(len(qouts) == len(iouts) == 800, 'wrong parity denominator')
    rows, cursor, total = [], 0, 0
    by_suite = {}
    for suite, metrics in result['suites'].items():
        errors = 0
        for index in range(metrics['n']):
            q, i = qouts[cursor], iouts[cursor]
            cursor += 1
            if q != i:
                mismatches = [j for j, (a, b) in enumerate(zip(q, i, strict=True)) if a != b]
                rows.append(dict(suite=suite, case=index, positions=mismatches))
                errors += len(mismatches)
        by_suite[suite] = errors
        total += errors
    entry = dict(cases=cursor, bytesCompared=cursor * LENGTH, mismatchBytes=total,
                 mismatchedCases=len(rows), bySuite=by_suite)
    write_json(out / 'dev_parity.json', dict(**entry, differences=rows))
    return entry


def file_hashes(folder):
    return {f.relative_to(folder).as_posix(): digest(f)
            for f in sorted(folder.rglob('*')) if f.is_file() and f != folder / 'summary.json'}


def export_digest(folder):
    # Bind every exported file, including the scale vectors and tables.
    hashes = file_hashes(folder)
    require(bool(hashes), 'missing integer export')
    return hashlib.sha256(json.dumps(hashes, separators=(',', ':'), sort_keys=True).encode()).hexdigest()


def robustness(history):
    def point(row, suite):
        stats = row['suites'][suite]
        return dict(step=row['step'], stage=row['stage'], ge100=stats['ge100'], display=stats['display'])

    ret = {}
    for suite in ('flip', 'delete'):
        best = point(max(history, key=lambda row: row['suites'][suite]['ge100']), suite)
        final = point(history[-1], suite)
        ret[suite] = dict(best=best, finalInteger=final, belowBest=final['ge100'] < best['ge100'])
    return ret


class Run:
    def __init__(self, args):
        self.args = args
        self.out = args.out
        self.pages = initialize(args)
        self.T = sc.budget(args.epochs)
        self.source = Offsets(self.pages, args.seed)
        self.scope = dev_scope(self.pages)
        self.network = model.Decoder(args.config)
        self.opt = model.optimizer(self.network)
        self.peaks = [group['lr'] for group in self.opt.param_groups]
        manifest = run_manifest(args, self.source, self.T)
        self.tables_sha = manifest['tablesSha256']
        manifest.update(devScope=self.scope, initialStateSha256=canonical(self.network.state_dict()),
                        label='held-out positions, in-sample text',
                        optimizer=dict(name='AdamW', betas=[0.9, 0.95], groupPeaks=self.peaks,
                                       weightDecay=[g['weight_decay'] for g in self.opt.param_groups]))
        write_json(self.out / 'manifest.json', manifest)
        self.identifier = dict(config=args.config, seed=args.seed,
                               manifestSha256=digest(self.out / 'manifest.json'))
        self.history = []
        self.times = Counter()
        self.last = 0

    def update(self, module, step, last_float, stage):
        require(step == self.last + 1, 'nonconsecutive update')
        start = time.monotonic()
        x, y = self.source.batch()
        lr = [sc.lr(step, self.T, last_float, peak) for peak in self.peaks]
        for group, value in zip(self.opt.param_groups, lr, strict=True):
            group['lr'] = value
        self.opt.zero_grad(set_to_none=True)
        logits = module(x)
        loss = F.cross_entropy(logits.reshape(-1, model.V), y.reshape(-1))
        value = float(loss.detach())
        require(math.isfinite(value), 'nonfinite loss')
        loss.backward()
        self.opt.step()
        seconds = time.monotonic() - start
        self.times[stage + 'Training'] += seconds
        self.last = step
        row = dict(step=step, stage=stage, lossNats=value, groupLR=lr,
                   seconds=seconds, tokensPerSecond=sc.BATCH_TOKENS / seconds,
                   sampleSha256=self.source.trace.hexdigest(), **resources())
        emit(self.out / 'steps.jsonl', row)
        if step == 1 or step % 10 == 0:
            print(json.dumps({**self.identifier, **row}), flush=True)

    def evaluate(self, stage, predictor, file_sha, state_sha):
        start = time.monotonic()
        result, outputs = dev(predictor, self.pages, self.args.eval_batch)
        elapsed = time.monotonic() - start
        self.times[stage + 'Dev'] += elapsed
        row = dict(**self.identifier, stage=stage, step=self.last, rank=list(rank(result)),
                   checkpointSha256=file_sha, stateSha256=state_sha,
                   sampleSha256=self.source.trace.hexdigest(), evalSeconds=elapsed,
                   suites=dev_summary(result, self.scope), **resources())
        self.history.append(row)
        emit(self.out / 'evaluations.jsonl', row)
        print(json.dumps({**self.identifier, 'stage': stage, 'step': self.last,
                          'devGe100': {k: v['display'] for k, v in row['suites'].items()},
                          'checkpointSha256': file_sha, **resources()}), flush=True)
        return result, outputs

    def save(self, filename, data):
        start = time.monotonic()
        (self.out / filename).write_bytes(data)
        self.times['checkpointIO'] += time.monotonic() - start

    def snapshot(self, act=None):
        start = time.monotonic()
        record = encode_checkpoint(self.network, act)
        self.times['checkpointEncode'] += time.monotonic() - start
        return record

    def floating(self):
        plan = sc.schedule(self.T)
        net = self.network
        ranks = []
        best = None
        misses = 0
        for stop in plan['devEvaluationSteps']:
            net.train()
            for s in range(self.last + 1, stop + 1):
                self.update(net, s, plan['F_max'], 'float')
            net.eval()
            data, sha, state = self.snapshot()
            result, _ = self.evaluate('float', lambda ps: generate_many(net, ps, steps=LENGTH),
                                      sha, state)
            score = rank(result)
            ranks.append(score)
            if best is None or score > best:
                self.save('float_best.pt', data)
                best, best_at, misses = score, stop, 0
            else:
                misses += 1
            if misses == sc.PATIENCE or stop == plan['F_max']:
                self.save('float.pt', data)
                write_json(self.out / 'dev_float.json', result)
                break
        require(sc.plateau(self.T, ranks) == self.last, 'plateau drift')
        actual = sc.schedule(self.T, self.last)
        actual.update(bestDiagnosticStep=best_at, bestDiagnosticRank=list(best),
                      consecutiveMisses=misses, patienceReached=misses == sc.PATIENCE,
                      reachedFloatLimit=self.last == plan['F_max'])
        return actual

    def finish(self, schedule):
        # The optimizer, network, sampler and counters continue in place.
        start = time.monotonic()
        calibration = Offsets(self.pages, self.args.seed + 1000)
        x, _ = calibration.batch()
        act = calibrate(self.network, x)
        trained = QAT(self.network, act)
        self.times['calibration'] = time.monotonic() - start
        trained.train()
        for step in range(schedule['F'] + 1, schedule['integerRankAfterStep'] + 1):
            self.update(trained, step, schedule['F'], 'qat')
        trained.eval()
        data, sha, state = self.snapshot(act)
        self.save('qat.pt', data)
        qresult, qoutputs = self.evaluate('qat', lambda ps: generate_many(trained, ps, steps=LENGTH),
                                          sha, state)
        write_json(self.out / 'dev_qat.json', qresult)
        folder = self.out / 'integer'
        start = time.monotonic()
        export_integer(self.network, act, folder)
        require(canonical(self.network.state_dict()) == state, 'QAT state mutated')
        require(digest(folder / 'tables.bin') == self.tables_sha, 'lookup table drift')
        integer_sha = export_digest(folder)
        reference = Reference(folder)
        self.times['integerExportAndLoad'] = time.monotonic() - start
        iresult, ioutputs = self.evaluate('integer',
                                          lambda ps: reference.generate_many(ps, steps=LENGTH),
                                          integer_sha, state)
        write_json(self.out / 'dev_integer.json', iresult)
        check = parity(self.out, qresult, qoutputs, ioutputs)
        metadata = dict(**self.identifier, epochs=self.args.epochs, schedule=schedule,
                        steps=self.last, sampledTokens=self.last * sc.BATCH_TOKENS,
                        sampleSha256=self.source.trace.hexdigest(),
                        calibrationSampleSha256=calibration.trace.hexdigest(),
                        integerRank=list(rank(iresult)), parity=check,
                        parityPassed=check['mismatchBytes'] == 0,
                        integerExportSha256=integer_sha, devRobustness=robustness(self.history),
                        checkpoints=[{key: row[key] for key in
                                      ('step', 'stage', 'checkpointSha256', 'stateSha256', 'rank')}
                                     for row in self.history],
                        timingSeconds=dict(self.times), filesSha256=file_hashes(self.out),
                        completed=True, **resources())
        write_json(self.out / 'summary.json', metadata)
        print(json.dumps({**self.identifier, 'completed': True, 'parity': check,
                          'integerRank': metadata['integerRank'], **resources()}), flush=True)
        return 0 if metadata['parityPassed'] else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, choices=('D-S', 'PKM-T'))
    parser.add_argument('--epochs', required=True, type=int, choices=range(40, 301, 10))
    parser.add_argument('--seed', required=True, type=int, choices=(1, 2, 3))
    parser.add_argument('--threads', required=True, type=int, choices=range(1, THREADS_MAX + 1))
    parser.add_argument('--eval-batch', type=int, default=800)
    parser.add_argument('--pages', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if not 1 <= args.eval_batch <= 800:
        parser.error('evaluation batch must be in [1,800]')
    out = args.out
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    if out.is_symlink() or any(out.iterdir()):
        parser.error('fresh empty --out required, no resume')
    run = None
    status = dict(config=args.config, seed=args.seed, epochs=args.epochs, completed=False)
    write_json(out / 'summary.json', dict(**status, reason='interrupted unless superseded',
                                          lastStepLog='steps.jsonl', **resources()))
    try:
        run = Run(args)
        schedule = run.floating()
        return run.finish(schedule)
    except BaseException as exc:
        # Keep structured failure records path-free. Shell stderr is separate.
        write_json(out / 'summary.json', dict(**status, reason=type(exc).__name__,
                                              steps=run.last if run else 0, **resources()))
        raise


if __name__ == '__main__':
    sys.exit(main())
