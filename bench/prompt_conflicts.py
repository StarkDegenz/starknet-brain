"""Offline diagnostic only. Group the exact visible prompt bytes, never by position.
No generation, scoring, case deletion, raw text export or frozen manifest writes.
"""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import re

from eval_harness import load_groups
from protocol import CORPUS, LENGTH, ROOT, read_pages, require, sha
from runner import limits

PINS = {
    'bench/freeze.json': '7cfb9f0aed41b1c4be240594afebc2a0c61a0b06a5d90f17e6bf4b997e193ed1',
    'bench/dev_results.json': '0cc09a617d17c0c227f1e260a3e26e57df54dfcec54036a45e1920e8c6bc1e0d',
}
THRESHOLDS = {'ge50': 50, 'ge100': 100, 'full160': LENGTH}


def summarize(split, suite, rows):
    """For each distinct input, a deterministic decoder must give one fixed output."""
    groups = defaultdict(list)
    cases = []
    english = suite == 'english'
    for i, (prompt, target, meta) in enumerate(rows):
        require((meta['suite'], meta['index']) == (suite, i), 'manifest order')
        require(sha(prompt) == meta['promptSha256'], 'prompt hash')
        require((target is None) == english, 'target applicability')
        if not english:
            require(len(target) == LENGTH and sha(target) == meta['targetSha256'], 'target hash')
        cases.append(dict(index=i, conflictGroup=None))
        groups[prompt].append(i)

    ceilings = dict.fromkeys(THRESHOLDS, 0)
    conflicts = []
    for indices in groups.values():
        targets = [rows[i][1] for i in indices]
        if english:
            # There is no prescribed target. All English screens can pass in principle.
            for field in ceilings:
                ceilings[field] += len(indices)
            continue
        for field, cut in THRESHOLDS.items():
            ceilings[field] += max(Counter(t[:cut] for t in targets).values())
        if len(set(targets)) == 1:
            continue
        first = next(j for j in range(LENGTH) if len({t[j] for t in targets}) > 1)
        group_id = f'{split}/{suite}/{len(conflicts)}'
        members = []
        for i in indices:
            cases[i]['conflictGroup'] = group_id
            meta = rows[i][2]
            pos = dict(index=i, page=meta['page'], offset=meta['offset'],
                       targetOffset=meta['targetOffset'])
            if split == 'dev':
                pos['baseOffset'] = meta['targetOffset'] - 30
            members.append(pos)
        conflicts.append(dict(id=group_id, caseIndices=indices, members=members,
                              firstDifferingTargetByte=first))
    return dict(n=len(rows), distinctPrompts=len(groups), conflictGroups=len(conflicts),
                conflictCases=sum(c['conflictGroup'] is not None for c in cases),
                corpusAmbiguousCases=None if english else sum(m['ambiguous'] for _, _, m in rows),
                targetApplicable=not english, ceilings=ceilings, groups=conflicts, cases=cases)


def cross_suite(all_groups):
    by_prompt = defaultdict(list)
    prompts, refs = {}, {}
    for split, suites in all_groups.items():
        prompts[split], refs[split] = set(), set()
        for suite, rows in suites.items():
            for prompt, target, _ in rows:
                prompts[split].add(prompt)
                if target is not None:
                    refs[split].add(target)
                    by_prompt[prompt].append(((split, suite), target))
    conflicting = sum(len({s for s, _ in records}) > 1 and len({t for _, t in records}) > 1
                      for records in by_prompt.values())
    return dict(conflictGroups=conflicting,
                devTestSharedPrompts=len(prompts['dev'] & prompts['test']),
                devTestSharedFullTargets=len(refs['dev'] & refs['test']))


def merge_spans(spans):
    """Merge touching and overlapping source spans only on the same physical page."""
    union = []
    for page, start, end in sorted(spans):
        if union and page == union[-1][0] and start <= union[-1][2]:
            union[-1] = (page, union[-1][1], max(end, union[-1][2]))
        else:
            union.append((page, start, end))
    return union


def shared_text(pages, test, dev):
    # Source coordinates refer to unedited page bytes. The two 64-byte variants
    # extend the original windows. Never join separate spans or cross a page.
    def spans(suites):
        return {(m['page'], m['offset'], m['targetOffset'] + LENGTH)
                for s in suites if s != 'english' for _, _, m in test[s]}

    windows = [(m['page'], m['offset'], m['targetOffset'] + LENGTH) for _, _, m in dev['30']]
    require(len(windows) == 200 and all(b-a == 190 for _, a, b in windows), 'dev spans')
    all_spans = spans(test)
    merged = merge_spans(all_spans)
    overlap_count = sum(any(p == q and x < b and y > a for q, x, y in merged)
                        for p, a, b in windows)
    require(overlap_count == 0, 'dev/test positions overlap')

    def hit_indices(source):
        # Ephemeral set only. No paper bytes or index are written.
        chunks = {pages[p-1][i:i+32] for p, a, b in source for i in range(a, b-31)}
        return [k for k, (p, a, b) in enumerate(windows)
                if any(pages[p-1][i:i+32] in chunks for i in range(a, b-31))]

    direct = hit_indices(all_spans)
    combined = hit_indices(merged)
    primary = spans(('1', '4', '8', '16', '24', '29', '30', '64_fixed',
                     'flip', 'delete', 'double', 'stress'))
    primary_hits = hit_indices(primary)
    require(len(direct) == 45 and direct == combined, 'repeated-string count')
    require(set(primary_hits) <= set(direct), 'span inclusion')
    return dict(label='held-out positions, in-sample text', n=len(windows), substringBytes=32,
                rule='Unedited [offset, targetOffset + 160) within individual test pages, '
                     'including both 64-byte variants. Dev uses the original 190-byte spans.',
                distinctTestSpans=len(all_spans), mergedTestSpans=len(merged),
                overlappingDevWindows=overlap_count, sharedDevWindows=len(direct),
                sharedDevIndices=direct, mergedUnionSharedDevWindows=len(combined),
                primaryOnlySharedDevWindows=len(primary_hits),
                additionalDiagnosticIndices=sorted(set(direct)-set(primary_hits)))


def validate(result, pages):
    for split in ('test', 'dev'):
        for suite, summary in result[split].items():
            default = (summary['n'], 0)
            expected = (199, 1) if split == 'dev' else {
                '1': (24, 12), 'stress': (248, 1)
            }.get(suite, default)
            require((summary['distinctPrompts'], summary['conflictGroups']) == expected,
                    f'unexpected groups for {split}/{suite}')
            require(set(summary['ceilings'].values()) == {expected[0]}, 'unexpected ceiling')
            require(len(summary['cases']) == summary['n'], 'case count')
            if split == 'dev':
                group, = summary['groups']
                require(group['caseIndices'] == [7, 36] and group['firstDifferingTargetByte'] == 12,
                        'dev conflicting labels')
                require([(m['page'], m['baseOffset']) for m in group['members']]
                        == [(2, 1032), (18, 1354)], 'dev source coordinates')
    group, = result['test']['stress']['groups']
    require(group['caseIndices'] == [4, 8] and group['firstDifferingTargetByte'] == 18,
            'stress conflicting labels')
    require([(m['page'], m['offset']) for m in group['members']]
            == [(2, 1356), (3, 1856)], 'stress source coordinates')
    require(set(result['crossSuite'].values()) == {0}, 'unexpected cross-suite conflict')
    # Confirm the source of the two longer collisions without disclosing passages.
    require(pages[1].startswith(b'Contents\n'), 'contents heading')
    for p, start in ((2, 1356), (3, 1856)):
        require(re.match(rb'(?:\. ){20,}[0-9]+\n', pages[p-1][start:]) is not None,
                'dot leader with page number')
    header = pages[17][1354:].split(b'\n', 1)[0]
    require(len(header) == 42 and pages[1][1032:].startswith(header+b' . . .'),
            'contents heading and body section')


def diagnostic(pages):
    for rel, digest in PINS.items():
        require(sha((ROOT/rel).read_bytes()) == digest, 'input pin mismatch')
    groups = {split: load_groups(pages, split) for split in ('test', 'dev')}
    require(set(groups['dev']) == {'16', '30', 'flip', 'delete'}, 'dev suites')
    require(len(groups['test']) == 18 and sum(map(len, groups['test'].values())) == 1038,
            'test suites')
    require(all(len(s) == 200 for s in groups['dev'].values()), 'dev sizes')
    result = dict(status='LOCAL', label='prompt conflict', version=1,
                  sha256={'corpus': CORPUS, **PINS},
                  coordinates='Case indices and first differing target byte are zero based. '
                              'Pages start at 1. Byte offset is the actual source start before '
                              'an edit. Dev baseOffset identifies its original 30-byte opening.',
                  definitions=dict(
                      promptConflict='Equal visible prompt bytes, different 160-byte targets '
                                     'within one suite. No cases removed.',
                      corpusAmbiguity='Separate frozen flag for a different successor in the paper. '
                                      'It can miss incompatible labels on edited prompts.',
                      ceilings='Sum the modal target prefix frequency per exact prompt for '
                               '50, 100 and 160 bytes independently. For English, n is only '
                               'the screen ceiling. No reference or matched lengths apply.',
                      crossSuite='Any equal prompt present in multiple suites with conflicting '
                                 'full paper targets. Shared-prompt and full-target counts '
                                 'across dev and test use distinct byte strings.',
                      origin='Table-of-contents artifacts. Stress starts in dot leaders on '
                             'pages 2 and 3. Dev repeats a contents entry on page 2 and the '
                             'corresponding section heading on page 18.'))
    for split, suites in groups.items():
        result[split] = {s: summarize(split, s, rows) for s, rows in suites.items()}
    result['crossSuite'] = cross_suite(groups)
    result['textSharing'] = shared_text(pages, groups['test'], groups['dev'])
    validate(result, pages)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pages', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path, help='new JSON path, never overwritten')
    args = parser.parse_args()
    require(os.geteuid() != 0, 'unprivileged user required')
    limits()
    result = diagnostic(read_pages(args.pages))
    require(args.out.suffix == '.json', 'use JSON extension')
    encoded = (json.dumps(result, indent=2, ensure_ascii=True) + '\n').encode()
    with args.out.open('xb') as f:
        f.write(encoded)
    print('LOCAL PASS prompt conflict counts and ceilings')
    for split in ('test', 'dev'):
        for s, row in result[split].items():
            print(split, s, 'n', row['n'], 'distinct', row['distinctPrompts'],
                  'groups', row['conflictGroups'], 'conflicting cases', row['conflictCases'],
                  'corpus ambiguity', row['corpusAmbiguousCases'], 'ceilings', row['ceilings'])
    print('LOCAL PASS', result['crossSuite'])
    print('LOCAL PASS', result['textSharing'])
    print('LOCAL PASS contents origins verified')
    print('LOCAL output SHA-256', sha(encoded))


if __name__ == '__main__':
    main()
