"""Build the Phase B report without training, paper access or repeat test inference.

From the project root, run `python -I -B phase_b/aggregate.py` after the final
tests. Add --check to reproduce and verify both reports without writing. Inputs:
results/selection.json with locked runs, medians and headline, runs/<id> under
results with the trainer's summary, manifest, evaluations.jsonl and integer
export, and results/tests/<id>.json from eval_final.py. Failed or missing jobs
remain visible. Inference is limited to one synthetic canary per integer export.

results/evaluation.json schema:
* selectionSha256, medians and headline identify the pre-test lock.
* seeds[id] keeps train status, devHistory, endpoint and report digests,
  final test metrics under test.paths[float|qat|integer], parity and resources.
* configs[name] gives seed spreads, eligibility, frozen comparison wording and
  PKM-T targets. baselines stores the locked test score counts for all predictors.
* exports is the list accepted by model/int_ref.py --check, with paths relative
  to the project root and a SHA-256 for each 160-byte synthetic continuation.
results/TABLES.md renders this evidence. Codec accounting is separate.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
from statistics import mean, median
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / 'results'
sys.path[:0] = [str(ROOT / 'model'), str(ROOT), str(HERE)]
CONFIGS = ('D-S', 'PKM-T')
STAGES = ('float', 'qat', 'integer')
SEEDS = (1, 2, 3)
TARGETS = {'30':40, '16':30, 'flip':30}
A2_SHA = '416b0d5dfde7a7b0cd7750e590d3ba9c76a297a7f5080d8344e751a873411882'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path, digest=None):
    require(path.is_file() and not path.is_symlink(), 'missing or linked ' + path.name)
    raw = path.read_bytes()
    if digest is not None:
        require(sha(raw) == digest, 'SHA-256 mismatch for ' + path.name)
    return raw


def exports_for(folder, record, summary, access):
    from int_ref import Reference

    directory = folder / 'integer'
    require(not directory.is_symlink(), 'linked integer export')
    hashes, sizes = {}, {}
    for filename in ('weights.bin', 'scales.bin', 'tables.bin', 'manifest.json'):
        raw = read(directory / filename, summary['filesSha256']['integer/' + filename])
        hashes[filename] = sha(raw)
        sizes[filename] = len(raw)
    export_hash = sha(json.dumps(hashes, separators=(',', ':'), sort_keys=True).encode())
    require(export_hash == summary['integerExportSha256'], 'integer export hash mismatch')
    require(sizes['weights.bin'] == access['storedParameters'], 'parameter/byte count drift')
    ref = Reference(directory)
    require(ref.config == record['config'], 'configuration mismatch')
    canary = ref.generate(b'0123456789', steps=160)
    require(type(canary) is bytes and len(canary) == 160, 'bad synthetic replay')
    # Distinct persistent array buffers, excluding Python objects and temporaries.
    arrays = [*ref.w.values(), *ref.e.values(), *ref.mat.values(), ref.exp2, ref.rsqrt]
    if ref.config == 'PKM-T':
        arrays.extend([ref.bank, ref.aligned_values])
    resident = sum({a.ctypes.data:a.nbytes for a in arrays}.values())
    total = sum(sizes.values())
    return dict(id=record['id'], config=ref.config, seed=record['seed'],
                path=directory.relative_to(ROOT).as_posix(), canary=sha(canary),
                sha256=hashes, exportSha256=export_hash, fileBytes=sizes, access=access,
                weightBytes=sizes['weights.bin'], metadataBytes=total-sizes['weights.bin'],
                totalBytes=total, runtimeCorpusIndexBytes=0, persistentArrayBytes=resident,
                kvCacheBytesPerSequence256=ref.layers * 2 * 256 * 4 * 32 * 4)


def history_for(folder, summary):
    path = folder / 'evaluations.jsonl'
    complete = summary.get('completed') is True
    if not complete and not path.exists():
        return []
    expected = summary['filesSha256'][path.name] if complete else None
    lines = read(path, expected).splitlines(keepends=True)
    records = []
    for i, line in enumerate(lines):
        if not complete and i == len(lines)-1 and not line.endswith(b'\n'):
            break  # interrupted write
        row = json.loads(line)
        require((row['seed'], row['config']) == (summary['seed'], summary['config']),
                'dev evaluation identity')
        require(set(row['suites']) == {'16','30','flip','delete'}, 'dev suite set')
        for s in row['suites'].values():
            hist = s['matchedHistogram']
            require(s['n'] == sum(hist.values()) == 200 and s['ceiling'] == 199,
                    'dev histogram denominator')
            s['histogram'] = [hist.get(str(j), 0) for j in range(161)]
            require(sum(s['histogram'][100:]) == s['ge100'], 'dev histogram count')
        counts = row['suites']['30']['histogram']
        rank = [row['suites'][k]['ge100'] for k in ('16', '30')] + [
            sum(i*n for i, n in enumerate(counts))]
        require(rank == row['rank'], 'dev rank drift')
        records.append(row)
    if complete:
        require([r['stage'] for r in records[-3:]] == list(STAGES), 'missing dev endpoint')
        require(summary['integerRank'] == records[-1]['rank'], 'integer rank drift')
        for row, name in zip(records[-3:-1], ('float.pt', 'qat.pt'), strict=True):
            require(row['checkpointSha256'] == summary['filesSha256'][name], 'checkpoint drift')
        require(records[-1]['checkpointSha256'] == summary['integerExportSha256'],
                'integer dev checkpoint drift')
        require(len(summary['checkpoints']) == len(records), 'dev checkpoints missing')
        for point, row in zip(summary['checkpoints'], records, strict=True):
            require(all(row[k] == value for k, value in point.items()), 'dev record drift')
    return records


def metrics(path):
    return {**path['suites'], 'english':path['english']}


def paired_check(model, comparator, saved):
    """Rebuild the contingency table by case index from the saved primitive results."""
    def flags(m):
        if 'rows' in m:
            return [r['both'] for r in m['rows']]
        return [v >= 100 for v in m['matched']]
    left, right = flags(model), flags(comparator)
    n, a, b = len(left), sum(left), sum(right)
    both = sum(x and y for x,y in zip(left, right, strict=True))
    expected = dict(n=n, count=a, baselineCount=b, both=both, modelOnly=a-both,
                    baselineOnly=b-both, neither=n-a-b+both, ceiling=model['ceiling'])
    require(all(saved[k] == v for k,v in expected.items()), 'paired count drift')
    for k,x in (('model',a), ('baseline',b)):
        require(saved[k] == f"{x} / {n} (ceiling {model['ceiling']})", 'paired display drift')


def verify_test(test, lock_hash, locked, anchors):
    require(test['lockSha256'] == lock_hash and test['completed'] is True, 'test not locked')
    require(test['split'] == 'test' and test['status'] == 'LOCAL', 'wrong test provenance')
    for key in ('id', 'seed', 'config'):
        require(test[key] == locked[key], 'wrong test identity')
    for key in ('float.pt', 'qat.pt', 'integer/manifest.json'):
        require(test['checkpoints'][key] == locked['checkpoints'][key], 'test checkpoint drift')
    for key, name in (('testSha256','bench/freeze.json'), ('harnessSha256','bench/eval_harness.py'),
                      ('conflictsSha256','bench/prompt_conflicts.json'),
                      ('baselinesSha256','bench/results.json')):
        require(test[key] == anchors[name], 'test provenance drift')
    require(test['addendumSha256'] == A2_SHA, 'A.2 anchor drift')
    paths = test['paths']
    require(set(paths) == set(STAGES), 'missing path')
    parity = test['parity']
    require((parity['primaryCompared'],parity['allCompared']) == (807*160,1038*160),
            'incomplete byte comparison')
    require(sum(s['mismatchBytes'] for s in parity['suites'].values()) ==
            parity['allMismatches'], 'suite parity total drift')
    for stage, path in paths.items():
        suites = metrics(path)
        require(len(suites) == 18 and set(suites) == set(parity['suites']), 'test suite drift')
        require(sum(m['n'] for m in suites.values()) == 1038, 'test count')
        require(sum(m['n'] for m in suites.values() if m['role']=='primary') == 807,
                'primary count')
        for key, m in suites.items():
            n = m['n']
            if key == 'english':
                require(n == len(m['rows']) == 10 and
                        m['both'] == sum(r['both'] for r in m['rows']), 'screen drift')
                continue
            lengths = m['matched']
            hist = Counter(lengths)
            require(n == len(lengths) and all(0 <= v <= 160 for v in lengths)
                    and m['histogram'] == [hist[i] for i in range(161)], 'test histogram drift')
            require(m['mean'] == round(sum(lengths) / n, 6) and m['median'] == median(lengths)
                    and m['loops'] == sum(m['loopFlags']) and len(m['loopFlags']) == n,
                    'test metric drift')
            for k, bound in (('ge50', 50), ('ge100', 100), ('full160', 160)):
                require(m[k] == sum(v >= bound for v in lengths) <= m['ceilings'][k] <= n,
                        'inconsistent test score')
    for key, row in parity['suites'].items():
        def digests(stage):
            m = metrics(paths[stage])[key]
            return [r['sha256'] for r in m['rows']] if key == 'english' else m['outputSha256']
        mismatch = [i for i, (x, y) in enumerate(zip(digests('qat'), digests('integer'),
                                                       strict=True)) if x != y]
        require(mismatch == [v['caseIndex'] for v in row['locations']], 'digest disagreement')
        require(len(mismatch) == row['mismatchCases'] and
                row['mismatchBytes'] == sum(len(v['byteIndices']) for v in row['locations']),
                'parity location drift')
        require(row['primary'] == (metrics(paths['integer'])[key]['role'] == 'primary'),
                'parity scope drift')
    require(sum(row['mismatchBytes'] for row in parity['suites'].values() if row['primary']) ==
            parity['primaryMismatches'], 'primary parity total drift')


def load_seed(config, seed, locked, lock_hash, anchors):
    name = f'{config}-{seed}'
    folder = RESULTS / 'runs' / name
    row = dict(id=name, config=config, seed=seed, locked=locked is not None,
               trained=False, evaluated=False, devHistory=[])
    summary_file = folder / 'summary.json'
    test_file = RESULTS / 'tests' / (name + '.json')
    require(not folder.is_symlink(), 'linked run directory')
    if not summary_file.exists():
        require(not test_file.exists(), 'orphan test')
        row['reason'] = 'No training summary'
        return row, None
    raw = read(summary_file)
    if locked and 'summarySha256' in locked:
        require(sha(raw) == locked['summarySha256'], 'locked summary drift')
    summary = json.loads(raw)
    require((summary['seed'],summary['config']) == (seed,config), 'training identity drift')
    row.update(summarySha256=sha(raw), devHistory=history_for(folder, summary),
               train={k:summary[k] for k in ('epochs','steps','sampledTokens','wallSeconds',
                      'peakRSSKiB','schedule','integerRank','parity','devRobustness',
                      'timingSeconds','manifestSha256','gpuSeconds','gpuCostUSD') if k in summary})
    if not summary['completed']:
        require(not test_file.exists(), 'test for failed training')
        row['reason'] = summary.get('reason', 'Interrupted')
        return row, None
    manifest = json.loads(read(folder / 'manifest.json', summary['manifestSha256']))
    require(manifest['config'] == config and manifest['seed'] == seed, 'manifest identity')
    require(summary['gpuSeconds'] == summary['gpuCostUSD'] == 0 and summary['cpuOnly'],
            'unexpected GPU')
    require(summary['parity']['bytesCompared'] == 800*160 and
            summary['parityPassed'] == (summary['parity']['mismatchBytes'] == 0),
            'dev parity summary')
    row.update(trained=True, checkpointSha256={k:summary['filesSha256'][k]
               for k in ('float.pt','qat.pt','integer/manifest.json')})
    export = exports_for(folder, row, summary, manifest['access'])
    if locked is None:
        require(not test_file.exists(), 'test outside the selection lock')
        row['reason'] = 'Completed training outside the final lock'
        return row, export
    for key, digest in row['checkpointSha256'].items():
        require(locked['checkpoints'][key] == digest, 'locked training checkpoint drift')
    for key, digest in locked['checkpoints'].items():
        require(summary['filesSha256'][key] == digest, 'locked file drift')
    if 'integerRank' in locked:
        require(locked['integerRank'] == summary['integerRank'], 'locked rank drift')
    if 'MACs' in locked:
        require(locked['MACs'] == manifest['access']['totalMACs'], 'locked MAC count drift')
    if not test_file.exists():
        row['reason'] = 'Missing final test'
        return row, export
    raw = read(test_file)
    test = json.loads(raw)
    verify_test(test, lock_hash, locked, anchors)
    row.update(evaluated=True, test=test, testSha256=sha(raw))
    return row, export


def spread(groups):
    """Minimum, unweighted arithmetic mean and maximum over completed seeds."""
    if not groups:
        return {}
    result = {}
    for key in groups[0]:
        rows = [g[key] for g in groups]
        n, ceiling = rows[0]['n'], rows[0]['ceiling']
        require(all((r['n'],r['ceiling']) == (n,ceiling) for r in rows), 'denominator drift')
        fields = (('both','printable','nondegenerate','loop') if key == 'english' else
                  ('ge50','ge100','full160','mean','median','maximum','loops'))
        result[key] = dict(seedCount=len(rows), n=n, ceiling=ceiling)
        for field in fields:
            vals = [row[field] for row in rows]
            result[key][field] = dict(min=min(vals), mean=round(mean(vals), 6), max=max(vals))
    return result


def compare_config(config, report, claims):
    rows = [report['seeds'][f'{config}-{k}'] for k in SEEDS]
    trained = [r for r in rows if r['trained']]
    tested = [r for r in rows if r['evaluated']]
    selected = report['medians'].get(config)
    dev = spread([r['devHistory'][-1]['suites'] for r in trained])
    test = {stage:spread([metrics(r['test']['paths'][stage]) for r in tested]) for stage in STAGES}
    eligible = {r['seed']:r['train']['parity']['mismatchBytes'] +
                r['test']['parity']['allMismatches'] for r in tested}
    ok = len(eligible) == 3 and all(x == 0 for x in eligible.values())
    result = dict(median=selected, trained=len(trained), evaluated=len(tested),
                  parityErrorsIncludingDev=eligible, eligible=ok, devIntegerSpread=dev,
                  testSpread=test, comparisons='', targets={})
    if not selected:
        result.update(eligible=False, comparisons='No locked median. Both comparisons withheld.')
        return result
    require(len(trained) == 3, 'a median needs three completed training seeds')
    by_rank = sorted(trained, key=lambda r:(r['train']['integerRank'], -r['seed']), reverse=True)
    require(selected == by_rank[1]['id'], 'dev median disagrees with selection')
    row = report['seeds'][selected]
    if not row['evaluated']:
        result.update(eligible=False, comparisons='Missing median test. Both comparisons withheld.')
        return result
    integer = row['test']['paths']['integer']['suites']
    result['comparisons'] = claims.report_comparisons(
        {k:integer[k]['matched'] for k in claims.SUITES}, parity_by_seed=eligible)
    if config == 'PKM-T':
        for suite, target in TARGETS.items():
            m = integer[suite]
            result['targets'][suite] = dict(required=target, actual=m['ge100'], n=m['n'],
                                             ceiling=m['ceiling'], met=m['ge100'] >= target)
        result['allThreeObserved'] = all(t['met'] for t in result['targets'].values())
    return result


def baseline_summary(baselines):
    out = {}
    for name, predictor in baselines.items():
        one = {}
        for key, m in metrics(predictor).items():
            if key == 'english':
                one[key] = {k:m[k] for k in ('n','printable','nondegenerate','both','loop')}
                one[key]['ceiling'] = m['n']
            else:
                one[key] = {k:m[k] for k in ('n','ge100','full160','mean','median','loops')}
                one[key]['ceiling'] = {'1':24, 'stress':248}.get(key, m['n'])
        out[name] = one
    return out


def aggregate():
    raw = read(RESULTS / 'selection.json')
    locked = json.loads(raw)
    require(locked['locked'] is True, 'selection must be locked before reporting')
    digest = sha(raw)
    if (RESULTS / 'selection.sha256').exists():
        require(read(RESULTS / 'selection.sha256').decode().split()[0] == digest, 'lock drift')
    anchors = json.loads(read(ROOT / 'bench/freeze-addendum.json', A2_SHA))['sha256']
    for name in ('bench/claims.py', 'bench/phaseB-claims-amendment.json', 'bench/phaseB-gates.json'):
        read(ROOT / name, anchors[name])
    from bench import claims
    require(claims.GATES['resultsSha256'] == anchors['bench/results.json'], 'baseline drift')
    baseline = json.loads(read(ROOT / 'bench/results.json', anchors['bench/results.json']))
    slots = {f'{c}-{k}':(c,k) for c in CONFIGS for k in SEEDS}
    locked_runs = {r['id']:r for r in locked['runs']}
    require(len(locked_runs) == len(locked['runs']) and set(locked_runs) <= slots.keys(),
            'invalid locked IDs')
    for name, row in locked_runs.items():
        require((row['config'],row['seed']) == slots[name], 'locked run identity drift')
    medians = {c:name for c, name in locked['medians'].items() if name is not None}
    for c, name in medians.items():
        require(c in CONFIGS and name in locked_runs and slots[name][0] == c, 'median identity')
    headline = locked.get('headline')
    require((headline in medians.values()) if medians else headline is None, 'headline identity')
    report = dict(status='LOCAL', format='starknet-brain.phaseB.evaluation.v1',
                  selectionSha256=digest, medians=medians, headline=headline, exports=[],
                  seeds={}, configs={}, baselines=baseline_summary(baseline['predictors']),
                  histogram='Exact prefix lengths in bytes, indices 0 through 160 inclusive.',
                  claimsScope='All three seeds. Zero QAT/integer byte differences on dev and all tests.',
                  addendumSha256=A2_SHA, baselinesSha256=anchors['bench/results.json'])
    for name, (config,seed) in slots.items():
        row, exp = load_seed(config, seed, locked_runs.get(name), digest, anchors)
        report['seeds'][name] = row
        if exp is not None:
            report['exports'].append(exp)
        if row['evaluated']:
            for path in row['test']['paths'].values():
                suites = metrics(path)
                paired_check(suites['64_fixed'], suites['30_paired'], path['fixedTargetComparison'])
                for suite, model in suites.items():
                    for comparator in ('k30','longest'):
                        actual = metrics(baseline['predictors'][comparator])[suite]
                        paired_check(model, actual, model['paired'][comparator])
    for config in CONFIGS:
        report['configs'][config] = compare_config(config, report, claims)
    if headline:
        macs = {e['id']:e['access']['totalMACs'] for e in report['exports']}
        def rank(name):
            row = report['seeds'][name]
            return row['train']['integerRank'], -macs[name], -row['seed']
        require(rank(headline) == max(map(rank, medians.values())), 'headline disagrees with dev')
    require(read(RESULTS / 'selection.json') == raw, 'lock changed during aggregation')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='compare existing outputs, never rewrite')
    args = parser.parse_args()
    os.environ.update(CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
                      MKL_NUM_THREADS='1')
    os.umask(0o077)
    signal.alarm(7190)
    resource.setrlimit(resource.RLIMIT_CORE, (0,0))
    limits = [8 * 1024**3]
    limits.extend(v for v in resource.getrlimit(resource.RLIMIT_AS) if v != resource.RLIM_INFINITY)
    cap = Path('/sys/fs/cgroup/memory.max')
    if cap.is_file() and cap.read_text().strip().isdigit():
        limits.append(int(cap.read_text()))
    resource.setrlimit(resource.RLIMIT_AS, (min(limits),min(limits)))

    from phase_b.tables import render
    output = RESULTS / 'evaluation.json'
    markdown = RESULTS / 'TABLES.md'
    if not args.check:
        require(all(not p.exists() and not p.is_symlink() for p in (output, markdown)),
                'outputs exist, use --check to verify')
    report = aggregate()
    body = json.dumps(report, separators=(',', ':'), allow_nan=False, ensure_ascii=True) + '\n'
    for path, data in ((output, body.encode()),(markdown, render(report).encode())):
        if args.check:
            require(read(path) == data, 'reproduction differs for ' + path.name)
        else:
            with path.open('xb') as f:
                f.write(data)
        print('LOCAL', 'matched' if args.check else 'wrote', path.name, sha(data))
    for config, result in report['configs'].items():
        print('LOCAL', config, 'trained', result['trained'], 'tested', result['evaluated'],
              'claims gate', 'PASS' if result['eligible'] else 'FAIL')


if __name__ == '__main__':
    main()
