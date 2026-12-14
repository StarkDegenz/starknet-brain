"""Rebuild A.1 cases from private pages and cross-check predictions without storing text."""
import argparse
from bisect import bisect_left
from hashlib import sha256
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import oracle
from protocol import (ROOT, LENGTH, ENGLISH, cases, loop, read_pages, readjson, require,
                      sha, verify_pins)
from runner import limits
from score import v2_decoder

RESULTS_SHA = '4bcc37ae63fb6424b0e023fb79b81fd1b3ae8d19c40ba74631e6eba9458800e9'
DEV_SEED = b'STARK-2018-046/Tier0v3/dev-200/v1'
DEV = ('30', '16', 'flip', 'delete')
PREDICTORS = ('k8', 'k12', 'k20', 'k30', 'longest', 'v2')


def first_conflict(index, prompt, target, source):
    """Find the first conflicting byte with lexicographic interval queries."""
    for j in range(100):
        prefix = prompt + target[:j]
        # Exclude exact page-end prefixes. Each interval has a real next byte.
        def boundary(token):
            return bisect_left(index, (prefix + bytes([token]),))
        lo, hi = boundary(0), boundary(128)
        same_lo, same_hi = boundary(target[j]), boundary(target[j] + 1)
        for start, end in ((lo, same_lo), (same_hi, hi)):
            # At most one occurrence can be at the excluded source coordinate.
            if end - start >= 2 or (end > start and index[start][1:] != source):
                return j
        if same_lo == same_hi:
            break
    return None


def check_row(row, suite, i, prompt, target, page, start, cut, pages, index):
    label = f'{suite} row {i}'
    require(row['suite'] == suite and row['index'] == i, label + ' case ID')
    require((row['page'], row['offset'], row['targetOffset']) == (page, start, cut),
            label + ' coordinates')
    require(row['promptSha256'] == sha(prompt), label + ' prompt')
    require(row['targetSha256'] == (None if target is None else sha(target)), label + ' target')
    j = None if target is None else first_conflict(index, prompt, target, (page, start))
    require(row['ambiguous'] is (j is not None), label + ' ambiguity')
    witness = row['witness']
    if j is None:
        require(witness is None, label + ' spurious witness')
        return
    p, o = witness['page'], witness['offset']
    require(witness['j'] == j and (p, o) != (page, start) and 1 <= p <= len(pages) and o >= 0,
            label + ' witness coordinate')
    visible = prompt + target[:j]
    fragment = pages[p-1][o:o+len(visible)+1]
    require(len(fragment) == len(visible)+1 and fragment[:-1] == visible and
            fragment[-1] != target[j], label + ' invalid conflicting successor')


def test_rows(pages, index, frozen):
    ref = ROOT / 'bench/results.json'
    require(sha(ref.read_bytes()) == RESULTS_SHA, 'Phase A results changed')
    original = readjson(ref)
    test = cases(pages)
    require(test.keys() == original['cases'].keys() and set(frozen) == set(test) | {'english'},
            'frozen test suite coverage')
    occupied = [bytearray(len(b)) for b in pages]
    count = 0
    for suite, group in test.items():
        archived = original['cases'][suite]['positions']
        for i, (trial, record, row) in enumerate(zip(group, archived, frozen[suite], strict=True)):
            prompt, target, meta = trial
            require(record == meta, f'Phase A {suite} record {i}')
            p, o, cut = meta['page'], meta['sourceStart'], meta['targetOffset']
            check_row(row, suite, i, prompt, target, p, o, cut, pages, index)
            occupied[p-1][o:cut+LENGTH] = bytes([1]) * (cut + LENGTH - o)
            count += 1
    require(count == 1028 and list(ENGLISH) == original['englishPrompts'], 'manifest sizes')
    for i, (prompt, row) in enumerate(zip(ENGLISH, frozen['english'], strict=True)):
        check_row(row, 'english', i, prompt.encode('ascii'), None, None, None, None, pages, index)
    print(f'LOCAL PASS test records and ambiguity witnesses {count}, English hashes {len(ENGLISH)}')
    return occupied


def verify_sampling(pages, occupied, positions):
    ranked = []
    for p, page in enumerate(pages, 1):
        for match in re.finditer(rb'(?m)(?:^|(?<=[.!?] ))[A-Za-z0-9]', page):
            o = match.start()
            if o + 190 > len(page) or any(occupied[p-1][o:o+190]):
                continue
            if not re.search(rb'[A-Za-z]', page[o+3:o+30]):
                continue
            rank = sha256(DEV_SEED + struct.pack('>HI', p, o)).digest()
            ranked.append((rank, p, o))
    require(len(positions) == 200, 'dev position count')
    chosen = []
    for rank, p, o in sorted(ranked):
        if any(other_p == p and abs(other_o - o) < 190 for other_p, other_o in chosen):
            continue
        i = len(chosen)
        item = positions[i]
        require((item['page'], item['offset'], item['rankSha256']) == (p, o, rank.hex()),
                f'dev seed rank {i}')
        chosen.append((p, o))
        if len(chosen) == 200:
            break
    require(len(chosen) == 200, 'too few eligible dev positions')
    print(f'LOCAL PASS seeded dev order {len(chosen)}, eligible candidates {len(ranked)}')
    return chosen


def dev_rows(pages, index, data, occupied, positions):
    require(set(data) == set(DEV) and all(len(data[s]) == 200 for s in DEV), 'dev suite sizes')
    samples = {s: [] for s in DEV}
    chosen = verify_sampling(pages, occupied, positions)
    taken = [bytearray(len(b)) for b in pages]
    test_overlap = dev_overlap = 0
    for i, row in enumerate(data['30']):
        p, o = row['page'], row['offset']
        require((p, o) == chosen[i], f'dev sentence start {i}')
        test_overlap += any(occupied[p-1][o:o+190])
        dev_overlap += any(taken[p-1][o:o+190])
        taken[p-1][o:o+190] = bytes([1]) * 190
        prompt = pages[p-1][o:o+30]
        target = pages[p-1][o+30:o+190]
        m = re.search(rb'[a-zA-Z]', prompt[3:])
        require(m is not None, f'dev flip index {i}')
        flip = bytearray(prompt)
        flip[m.start()+3] ^= 32
        variants = {'30': prompt, '16': prompt[14:], 'flip': bytes(flip),
                    'delete': prompt[:15]+prompt[16:]}
        for suite, variant in variants.items():
            source = o+14 if suite == '16' else o
            check_row(data[suite][i], suite, i, variant, target, p, source, o+30, pages, index)
            samples[suite].append((variant, target))
    require(test_overlap == dev_overlap == 0, 'dev overlap')
    print(f'LOCAL PASS dev positions 200, dev records and ambiguity witnesses 800, '
          f'test overlap {test_overlap}, mutual overlap {dev_overlap}')
    return samples


def replay(pages, samples, saved):
    require(set(saved) == set(PREDICTORS), 'predictor coverage')
    for name in PREDICTORS:
        if name == 'v2':
            generate = v2_decoder()
        else:
            generate = oracle(pages, 223 if name == 'longest' else int(name[1:]))
        suites = saved[name]['suites']
        require(set(suites) == set(DEV), 'dev predictor suites')
        n = 0
        for suite in DEV:
            records = suites[suite]
            replay_rows = zip(samples[suite], records['matched'], records['loopFlags'],
                              records['outputSha256'], strict=True)
            for i, ((prompt, target), length, repeated, digest) in enumerate(replay_rows):
                y = generate(prompt, LENGTH)
                matched = next((j for j in range(LENGTH) if y[j] != target[j]), LENGTH)
                require(len(y) == LENGTH and matched == length and sha(y) == digest
                        and loop(y) == repeated, f'dev output {name} {suite} {i}')
                n += 1
        del generate
        print(f'LOCAL PASS {name} dev outputs, prefix lengths and loop flags {n}', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pages', required=True, type=Path)
    parser.add_argument('--dir', required=True, type=Path)
    args = parser.parse_args()
    limits()
    verify_pins()
    pages = read_pages(args.pages)
    frozen = readjson(args.dir/'freeze.json')
    dev = readjson(args.dir/'dev_results.json')
    # The longest prefix plus its successor is at most 64 + 100 bytes.
    index = sorted((b[o:o+164], p, o) for p, b in enumerate(pages, 1) for o in range(len(b)))
    occupied = test_rows(pages, index, frozen['cases'])
    samples = dev_rows(pages, index, dev['cases'], occupied, dev['positions'])
    del index
    replay(pages, samples, dev['predictors'])


if __name__ == '__main__':
    main()
