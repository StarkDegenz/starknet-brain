"""One post-lock CPU evaluation of each final path for a single Phase B seed.

Each generator sees only a tuple of prompt bytes. The frozen harness scores
the complete ordered manifest, including repeats. No generated text, target
text, hidden states or token predictions are written to the report.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE), str(ROOT)]

A2 = '416b0d5dfde7a7b0cd7750e590d3ba9c76a297a7f5080d8344e751a873411882'
STAGES = ('float', 'qat', 'integer')
BASELINES = ('k30', 'longest')
LENGTH = 160


def require(condition, why):
    if not condition:
        raise ValueError(why)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_pinned(path, expected):
    require(path.is_file() and not path.is_symlink(), 'missing or linked ' + path.name)
    raw = path.read_bytes()
    require(sha(raw) == expected, 'SHA-256 mismatch for ' + path.name)
    return raw


def peak_kib():
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return (rss + 1023) // 1024 if sys.platform == 'darwin' else rss


def limits():
    require(os.geteuid() != 0, 'use an unprivileged user')
    os.umask(0o077)
    hard = 14 * 1024**3
    cgroup = Path('/sys/fs/cgroup/memory.max')
    if cgroup.is_file():
        value = cgroup.read_text().strip()
        if value.isdigit():
            hard = min(hard, int(value))
    for value in resource.getrlimit(resource.RLIMIT_AS):
        if value != resource.RLIM_INFINITY:
            hard = min(hard, value)
    resource.setrlimit(resource.RLIMIT_AS, (hard, hard))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    remaining = signal.alarm(0)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(min(remaining or 7190, 7190))
    return hard


def display(count, n, ceiling):
    require(0 <= count <= ceiling <= n, 'impossible count or ceiling')
    return f'{count} / {n} (ceiling {ceiling})'


def paired(success, comparator, ceiling):
    """Both counts refer to *identical indices* including duplicate prompts."""
    n = len(success)
    x, y = sum(success), sum(comparator)
    both = sum(a and b for a, b in zip(success, comparator, strict=True))
    return dict(n=n, ceiling=ceiling, count=x, baselineCount=y,
                model=display(x, n, ceiling), baseline=display(y, n, ceiling),
                both=both, modelOnly=x-both, baselineOnly=y-both, neither=n-x-y+both)


def metric(result, key):
    return result['english'] if key == 'english' else result['suites'][key]


def successes(result, key):
    m = metric(result, key)
    if key == 'english':
        return [r['both'] for r in m['rows']]
    return [length >= 100 for length in m['matched']]


def summarize(result, frozen, diagnostic, baselines):
    """Keep the original schema and attach all-suite diagnostics and pairings."""
    for key, rows in frozen['cases'].items():
        m = metric(result, key)
        meta = diagnostic[key]
        n = len(rows)
        require(n == m['n'] == meta['n'], 'case count drift')
        role, = [role for role in ('primary', 'diagnostics', 'pairedControl')
                 if key in frozen[role]]
        m['role'] = role
        m['distinctPrompts'] = meta['distinctPrompts']
        m['corpusAmbiguousCases'] = meta['corpusAmbiguousCases']
        m['conflictGroups'] = meta['conflictGroups']
        m['conflictCases'] = meta['conflictCases']
        m['conflictGroupSizes'] = {g['id']:len(g['caseIndices']) for g in meta['groups']}
        ok = successes(result, key)
        if key == 'english':
            m['metric'] = 'printableAndNondegenerate'
            m['scoreDisplay'] = display(m['both'], n, n)
            m['ceiling'] = n
        else:
            m['metric'] = 'ge100'
            hist = Counter(m['matched'])
            m['histogram'] = [hist[i] for i in range(LENGTH + 1)]
            m['ge50'] = sum(m['histogram'][50:])
            m['ceilings'] = meta['ceilings']
            m['ceiling'] = meta['ceilings']['ge100']
            m['displays'] = {k:display(m[k], n, v) for k, v in meta['ceilings'].items()}
            m['scoreDisplay'] = m['displays']['ge100']
            m['ge100Ambiguous'] = sum(won and row['ambiguous']
                                      for won, row in zip(ok, rows, strict=True))
            m['ge100Conflicting'] = sum(won and row['conflictGroup'] is not None
                                        for won, row in zip(ok, meta['cases'], strict=True))
        m['paired'] = {name:paired(ok, successes(baselines[name], key), m['ceiling'])
                       for name in BASELINES}
    for left, right in zip(frozen['cases']['30_paired'], frozen['cases']['64_fixed'], strict=True):
        require((left['page'],left['targetOffset'],left['targetSha256']) ==
                (right['page'],right['targetOffset'],right['targetSha256']), 'paired targets')
    result['fixedTargetComparison'] = dict(
        modelSuite='64_fixed', baselineSuite='30_paired',
        **paired(successes(result, '64_fixed'), successes(result, '30_paired'), 48))


def evaluated(generate_many, pages, harness):
    """Keep greedy bytes in memory for exhaustive parity. Never regenerate."""
    output = []

    def capture(prompts):
        require(not output, 'multiple test callbacks')
        output.extend(generate_many(prompts))
        require(all(type(y) is bytes and len(y) == LENGTH and y.isascii() for y in output),
                'expected 160 predicted bytes from the 128-symbol vocabulary')
        return output

    result = harness.evaluate_batched(capture, pages, 'test')
    return result, output


def compare(qat, integer, frozen):
    """Compare every byte, including positions after the first mismatch."""
    rows = {}
    primary_bytes = primary_errors = total_errors = offset = 0
    for key, cases in frozen['cases'].items():
        failures = []
        errors = 0
        for index, row in enumerate(cases):
            require(row['suite'] == key and row['index'] == index, 'unexpected case order')
            left, right = qat[offset], integer[offset]
            diff = [j for j, (a, b) in enumerate(zip(left, right, strict=True)) if a != b]
            if diff:
                failures.append(dict(caseIndex=index, byteIndices=diff))
                errors += len(diff)
            offset += 1
        primary = key in frozen['primary']
        compared = len(cases) * LENGTH
        if primary:
            primary_bytes += compared
            primary_errors += errors
        total_errors += errors
        rows[key] = dict(primary=primary, cases=len(cases), comparedBytes=compared,
                         mismatchBytes=errors, mismatchCases=len(failures), locations=failures)
    require(offset == len(qat) == len(integer) == 1038, 'incomplete test parity')
    require(primary_bytes == 807 * LENGTH, 'incomplete primary parity')
    return dict(primaryCompared=primary_bytes, primaryMismatches=primary_errors,
                allCompared=offset*LENGTH, allMismatches=total_errors,
                indexBase=0, suites=rows)


def print_scores(paths):
    for stage, result in paths.items():
        # Put the editable-only result next to the primary case change.
        order = list(result['suites'])
        order.remove('flip_letters')
        order.insert(order.index('flip') + 1, 'flip_letters')
        for key in order + ['english']:
            m = metric(result, key)
            print('LOCAL', stage, key, m['scoreDisplay'], 'ambiguity', m['corpusAmbiguousCases'],
                  'conflict groups/cases', m['conflictGroups'], m['conflictCases'])
            for ref, row in m['paired'].items():
                print('  vs', ref, row['baseline'], 'both/model only/baseline only/neither',
                      row['both'], row['modelOnly'], row['baselineOnly'], row['neither'])


def selected(lock, run):
    """Use the frozen selection. Never rank by or branch on test scores."""
    require(lock.is_file() and not lock.is_symlink(), 'missing or linked lock')
    raw = lock.read_bytes()
    selection = json.loads(raw)
    require(selection.get('locked') is True, 'test requires a finalized selection')
    require(run.is_dir() and not run.is_symlink(), 'expected an unlinked seed directory')
    rows = selection['runs']
    require(len({r['id'] for r in rows}) == len(rows), 'duplicate locked run')
    for row in rows:
        require(row['config'] in ('D-S', 'PKM-T') and type(row['seed']) is int
                and row['seed'] in (1, 2, 3)
                and row['id'] == f"{row['config']}-{row['seed']}", 'invalid lock identity')
    matches = [r for r in rows if r['id'] == run.name]
    require(len(matches) == 1, 'seed not selected in lock')
    row = matches[0]
    pins = {k:row['checkpoints'][k] for k in ('float.pt', 'qat.pt', 'integer/manifest.json')}
    return dict(id=row['id'], config=row['config'], seed=row['seed'],
                checkpoints=pins, lockSha256=sha(raw))


def prepare(args, identity):
    import io
    import random
    import numpy as np
    import torch

    require(torch.version.cuda is None and torch.version.hip is None, 'CPU wheel required')
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.set_float32_matmul_precision('highest')
    seed = identity['seed']
    random.seed(seed)
    np.random.seed(seed)
    torch.random.default_generator.manual_seed(seed)

    from model import Decoder
    from quant import QAT, generate_many
    from int_ref import Reference

    def load(name):
        raw = read_pinned(args.run / name, identity['checkpoints'][name])
        return torch.load(io.BytesIO(raw), weights_only=True, map_location='cpu')

    def decoder(state):
        net = Decoder(identity['config'])
        net.load_state_dict(state, strict=True)
        return net.eval()

    net = decoder(load('float.pt'))
    qat = load('qat.pt')
    qm = QAT(decoder(qat['model']), qat['act'])
    if hasattr(qm, 'eval'):
        qm.eval()

    integer = args.run / 'integer'
    require(not integer.is_symlink(), 'linked integer directory')
    manifest = json.loads(read_pinned(integer / 'manifest.json',
                                      identity['checkpoints']['integer/manifest.json']))
    require(manifest['config'] == identity['config'] and manifest['act'] == qat['act'],
            'integer configuration or activation scale mismatch')
    for name in ('weights.bin', 'scales.bin', 'tables.bin'):
        read_pinned(integer / name, manifest['files'][name]['sha256'])
    ref = Reference(integer)
    require(ref.config == identity['config'], 'wrong integer model')

    @torch.inference_mode()
    def generate(m, prompts):
        return generate_many(m, prompts, steps=LENGTH)

    functions = dict(float=lambda p:generate(net, p), qat=lambda p:generate(qm, p),
                     integer=lambda p:ref.generate_many(p, steps=LENGTH))
    runtime = dict(torch=str(torch.__version__), numpy=np.__version__, python=sys.version.split()[0],
                   device='cpu', precision=torch.get_float32_matmul_precision(),
                   threads=torch.get_num_threads(), interopThreads=torch.get_num_interop_threads(),
                   deterministic=torch.are_deterministic_algorithms_enabled())
    return functions, runtime


def batched(generate, prompts, batch_sizes):
    """Group by input length. Restore the exact manifest ordering, including repeats."""
    order = sorted(range(len(prompts)), key=lambda i:(len(prompts[i]), prompts[i]))
    answers = [None] * len(order)
    start = 0
    while start < len(order):
        stop = min(start + 400, len(order))
        # Keep equal prompts together to avoid batch-shape effects in float.
        if stop < len(order):
            while stop > start and prompts[order[stop-1]] == prompts[order[stop]]:
                stop -= 1
        require(stop > start, 'more than 400 equal prompts')
        indices = order[start:stop]
        batch_sizes.append(len(indices))
        values = generate(tuple(prompts[i] for i in indices))
        for i, y in zip(indices, values, strict=True):
            answers[i] = y
        start = stop
    return answers


def resources(start):
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return dict(wallSeconds=time.monotonic() - start, userSeconds=usage.ru_utime,
                systemSeconds=usage.ru_stime, peakRssKiB=peak_kib())


def write_new(path, data):
    blob = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(',', ':')) + '\n'
    with path.open('x', encoding='ascii') as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())


def main():
    start = time.monotonic()
    cap = limits()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--pages', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True, help='fresh JSON file')
    parser.add_argument('--threads', type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    os.environ.update(CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS=str(args.threads),
                      MKL_NUM_THREADS=str(args.threads), OPENBLAS_NUM_THREADS='1',
                      TORCH_DEVICE_BACKEND_AUTOLOAD='0')

    def offline(event, _):
        if event in ('socket.connect', 'socket.bind', 'socket.sendto', 'socket.getaddrinfo'):
            raise PermissionError('offline evaluator')

    sys.addaudithook(offline)
    identity = selected(args.lock, args.run)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    require(not args.out.exists() and not args.out.is_symlink(), 'output already exists')
    marker = args.lock.parent / ('test-access-' + identity['id'] + '.json')
    require(args.out.resolve() != marker.resolve(), 'reserved marker path')
    require(not marker.exists() and not marker.is_symlink(), 'test already opened for this seed')

    pins = json.loads(read_pinned(ROOT / 'bench/freeze-addendum.json', A2))['sha256']
    for name in ('bench/protocol.py', 'bench/eval_harness.py', 'model/model.py'):
        read_pinned(ROOT / name, pins[name])
    from bench import eval_harness as harness
    from bench.protocol import CORPUS, PINS

    pages = harness.private_pages(args.pages)
    audit = json.loads(read_pinned(ROOT / 'corpus/audit.json', PINS['corpus/audit.json']))
    for number, (page, meta) in enumerate(zip(pages, audit['per_page'], strict=True), 1):
        require(meta['page'] == number and meta['split'] == 'train'
                and meta['sha256'] == sha(page), 'page boundary mismatch')
    generators, runtime = prepare(args, identity)
    source = {name:sha((HERE / name).read_bytes())
              for name in ('model.py', 'quant.py', 'int_ref.py', 'export.py', 'eval_final.py')}
    header = dict(status='LOCAL', **identity, runtime=runtime, sourceSha256=source,
                  addendumSha256=A2, corpusSha256=CORPUS, split='test',
                  testSha256=pins['bench/freeze.json'], harnessSha256=pins['bench/eval_harness.py'],
                  conflictsSha256=pins['bench/prompt_conflicts.json'],
                  baselinesSha256=pins['bench/results.json'])
    # Commit to this evaluation before opening any test cases. Keep this
    # marker even on exceptions/timeouts. An interrupted final is incomplete.
    require(sha(args.lock.read_bytes()) == identity['lockSha256'], 'lock changed during setup')
    write_new(marker, dict(**header, openedUnixNs=time.time_ns()))
    print('LOCAL locked final', identity['id'], identity['lockSha256'], flush=True)

    def test_artifact(name):
        key = 'bench/' + name
        return json.loads(read_pinned(ROOT / key, pins[key]))

    frozen = test_artifact('freeze.json')
    diagnostic = test_artifact('prompt_conflicts.json')['test']
    baselines = test_artifact('results.json')['predictors']
    paths, per_stage, parity_outputs = {}, {}, {}
    for stage in STAGES:
        before = resources(start)
        sizes = []

        def generate(prompts):
            return batched(generators[stage], prompts, sizes)

        result, outputs = evaluated(generate, pages, harness)
        summarize(result, frozen, diagnostic, baselines)
        if stage != 'float':
            parity_outputs[stage] = outputs
        paths[stage] = result
        after = resources(start)
        elapsed = {key:after[key]-before[key] for key in ('wallSeconds','userSeconds','systemSeconds')}
        per_stage[stage] = dict(**elapsed, processPeakRssKiB=after['peakRssKiB'], batchSizes=sizes)
        print('LOCAL finished', stage, sum(sizes), 'cases', per_stage[stage], flush=True)

    parity = compare(parity_outputs['qat'], parity_outputs['integer'], frozen)
    report = dict(**header, paths=paths, parity=parity, completed=True,
                  resources=dict(**resources(start), addressSpaceLimitBytes=cap,
                                 hardWallSeconds=7190, byStage=per_stage))
    write_new(args.out, report)
    print_scores(paths)
    print('LOCAL parity', 'PASS' if parity['allMismatches'] == 0 else 'FAIL',
          'primary mismatches', parity['primaryMismatches'], 'of', parity['primaryCompared'],
          'all mismatches', parity['allMismatches'], 'of', parity['allCompared'])
    print('LOCAL final JSON SHA-256', sha(args.out.read_bytes()))


if __name__ == '__main__':
    main()
