"""Offline baseline comparison. Prints counts only. Writes no benchmark files."""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_harness import MANIFESTS, evaluate, private_pages
from predictors import Empirical
from protocol import LENGTH, PINS, ROOT, require, sha
from runner import limits

PINS_A2 = {
    'bench/results.json': '4bcc37ae63fb6424b0e023fb79b81fd1b3ae8d19c40ba74631e6eba9458800e9',
    'bench/dev_results.json': MANIFESTS['dev'][1],
    'bench/freeze.json': MANIFESTS['test'][1],
    'bench/protocol.py': '823b045c119ef6b8e411202ddec1b05705af22975777bb0e656cbc0d48e75060',
    **{p: PINS[p] for p in ('reference/v2/model/infer.py', 'reference/v2/model/weights.bin')}
}
BASELINES = ('k8', 'k12', 'k20', 'k30', 'longest', 'v2')


def checked(path):
    data = (ROOT / path).read_bytes()
    require(sha(data) == PINS_A2[path], 'pinned artifact changed: '+path)
    return data


def compare(actual, expected):
    """Compare every prediction and the complete original aggregate schema."""
    require(actual.keys() == expected.keys(), 'top-level schema')
    require(actual['suites'].keys() == expected['suites'].keys(), 'suite list')
    counts = dict(references=0, english=0, matchedDiff=0, loopDiff=0, digestDiff=0,
                  englishScreenDiff=0, aggregateDiff=0)
    for suite, got in actual['suites'].items():
        wanted = expected['suites'][suite]
        counts['references'] += len(got['matched'])
        for key, field in [('matched', 'matchedDiff'), ('loopFlags', 'loopDiff'),
                           ('outputSha256', 'digestDiff')]:
            counts[field] += sum(a != b for a, b in zip(got[key], wanted[key], strict=True))
        counts['aggregateDiff'] += int(got != wanted)
    if 'english' in actual:
        got, wanted = actual['english'], expected['english']
        for row, original in zip(got['rows'], wanted['rows'], strict=True):
            counts['english'] += 1
            counts['loopDiff'] += int(row['loop'] != original['loop'])
            counts['digestDiff'] += int(row['sha256'] != original['sha256'])
            counts['englishScreenDiff'] += int(row != original)
        counts['aggregateDiff'] += int(got != wanted)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pages', type=Path, required=True)
    opt = parser.parse_args()
    require(os.geteuid() != 0, 'use an unprivileged user')
    limits()
    pages = private_pages(opt.pages)
    for path in PINS_A2:
        checked(path)
    sys.path.insert(0, str(ROOT / 'reference/v2/model'))
    from infer import Brain
    v2 = Brain(checked('reference/v2/model/weights.bin'))
    empirical = Empirical(pages)
    totals = {}
    for split, path in [('test', 'bench/results.json'), ('dev', 'bench/dev_results.json')]:
        # Comparison data stays in the driver. Baseline callbacks take only a prompt.
        frozen = json.loads(checked(path))['predictors']
        for name in BASELINES:
            if name == 'v2':
                def predict(prompt):
                    return v2.generate(prompt, LENGTH)
            else:
                cap = None if name == 'longest' else int(name[1:])
                def predict(prompt, k=cap):
                    return empirical.generate(prompt, LENGTH, k)
            actual = evaluate(predict, pages, split)
            report = compare(actual, frozen[name])
            expected = (1028, 10) if split == 'test' else (800, 0)
            require((report['references'], report['english']) == expected, 'missing records')
            for k, count in report.items():
                totals[k] = totals.get(k, 0) + count
            print('LOCAL', split, name, json.dumps(report, sort_keys=True), flush=True)
    n = totals['references'] + totals['english']
    require(n == 11028 and totals['references'] == 10968 and totals['english'] == 60,
            'unexpected comparison count')
    print('LOCAL total', n, json.dumps(totals, sort_keys=True))
    print('LOCAL matched lengths checked', totals['references'],
          'English screens', totals['english'], 'loop flags', n, 'output digests', n)
    require(not any(c for k, c in totals.items() if k.endswith('Diff')), 'parity mismatch')
    print('LOCAL PASS all frozen suites, records and aggregates')

if __name__ == '__main__':
    main()
