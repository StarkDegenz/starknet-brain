"""Frozen, manifest-only greedy evaluation for dev OR test.

evaluate(generate, private_page_dir, "dev") calls generate(prompt_bytes) once
per case. The generator always returns 160 greedy bytes, with no case index,
source coordinates, target, or other privileged information. Calls are
independent even for repeated prompts. No text is persisted by this module.
A dev evaluation never reads the frozen test manifest or benchmark results.
"""
from pathlib import Path
import json

if __package__:
    from .protocol import CORPUS, ENGLISH, LENGTH, ROOT, english_flags, loop, match, require, sha, stats
else:
    from protocol import CORPUS, ENGLISH, LENGTH, ROOT, english_flags, loop, match, require, sha, stats

MANIFESTS = {
    'test': ('freeze.json', '7cfb9f0aed41b1c4be240594afebc2a0c61a0b06a5d90f17e6bf4b997e193ed1'),
    'dev': ('dev_results.json', '0cc09a617d17c0c227f1e260a3e26e57df54dfcec54036a45e1920e8c6bc1e0d'),
}


def private_pages(pages):
    """Read only the 83 named private byte files or accept bytes in memory."""
    if isinstance(pages, (str, Path)):
        folder = Path(pages)
        paths = [folder / f'{p:03}.txt' for p in range(1, 84)]
        require(all(p.is_file() and not p.is_symlink() for p in paths), 'missing private page')
        pages = [p.read_bytes() for p in paths]
    require(len(pages) == 83 and all(isinstance(p, bytes) for p in pages), 'page format')
    require(sha(b''.join(pages)) == CORPUS, 'corpus digest')
    return pages


def _case(pages, suite, i, row):
    require(row['suite'] == suite and row['index'] == i, 'case ordering')
    if suite == 'english':
        # Only the SHA is stored in freeze.json. Resolve the matching preimage
        # from the pinned protocol constant and check the hash below.
        prompt = ENGLISH[i].encode('ascii')
        ref = None
        require(row['page'] is row['offset'] is row['targetOffset'] is None, 'English coordinates')
    else:
        page, start, stop = row['page'], row['offset'], row['targetOffset']
        require(1 <= page <= len(pages), 'page')
        source = pages[page-1]
        require(0 <= start < stop and stop+LENGTH <= len(source), 'source bounds')
        prompt = source[start:stop]
        ref = source[stop:stop+LENGTH]
        j = row['editIndex']
        if j is not None:
            require(0 <= j < len(prompt), 'edit index')
            if suite.startswith('flip'):
                replacement = prompt[j:j+1].swapcase()
            elif suite == 'delete':
                replacement = b''
            elif suite == 'double' and prompt[j:j+1] == b' ':
                replacement = b'  '
            else:
                raise ValueError('unsupported manifest edit')
            prompt = prompt[:j]+replacement+prompt[j+1:]
        # For a nonletter at index 3, flip_literal stores a null edit index.
    require(len(prompt) == row['promptLength'] and sha(prompt) == row['promptSha256'],
            f'{suite} {i} prompt hash')
    require((None if ref is None else sha(ref)) == row['targetSha256'],
            f'{suite} {i} reference hash')
    return prompt, ref, row


def load_groups(pages, split):
    """Return {suite: [(prompt, target or None, unchanged manifest metadata)]}."""
    require(split in MANIFESTS, 'split must be dev or test')
    filename, digest = MANIFESTS[split]
    raw = (ROOT / 'bench' / filename).read_bytes()
    require(sha(raw) == digest, 'frozen manifest changed')
    records = json.loads(raw)['cases']
    pages = private_pages(pages)
    return {suite: [_case(pages, suite, i, row) for i, row in enumerate(rows)]
            for suite, rows in records.items()}


def _output(value):
    require(type(value) is bytes and len(value) == LENGTH, 'generator must return 160 bytes')
    return value


def _summarize(groups, outputs, split):
    """Apply the original metrics to outputs in manifest order."""
    result = {'suites': {}}
    offset = 0
    repeated = {}
    for suite, cases in groups.items():
        rows = outputs[offset:offset+len(cases)]
        offset += len(cases)
        for (q, _, _), y in zip(cases, rows, strict=True):
            _output(y)
            require(repeated.setdefault(q, y) == y, 'different greedy outputs for identical inputs')
        if suite == 'english':
            flags = [english_flags(y) for y in rows]
            keys = ('printable', 'printableOrLF', 'nondegenerate', 'both', 'bothOrLF', 'loop')
            counts = {key: sum(r[key] for r in flags) for key in keys}
            result['english'] = dict(n=len(flags), **counts, rows=flags)
            continue
        scores = [match(y, target) for y, (_, target, _) in zip(rows, cases, strict=True)]
        loops = [loop(y) for y in rows]
        metrics = stats(scores)
        if split == 'dev':  # Preserve the frozen result schema of each split.
            metrics['ge50'] = sum(n >= 50 for n in scores)
        metrics.update(loops=sum(loops), loopPct=round(100*sum(loops)/len(scores), 6),
                       matched=scores, loopFlags=loops, outputSha256=[sha(y) for y in rows])
        result['suites'][suite] = metrics
    require(offset == len(outputs), 'unexpected generation count')
    return result


def evaluate(generate, pages, split):
    """Score one greedy predictor. No case is padded, skipped or deduplicated."""
    return evaluate_batched(lambda prompts: [generate(q) for q in prompts], pages, split)


def evaluate_batched(generate_many, pages, split):
    """Same metrics for a batched path. Return sequences in the input order.

    generate_many receives *only* a tuple of prompt byte strings. It may
    group by input length internally, restoring order before returning.
    The model must reset its context for every input.
    """
    groups = load_groups(pages, split)
    prompts = tuple(q for rows in groups.values() for q, _, _ in rows)
    outputs = list(generate_many(prompts))
    require(len(outputs) == len(prompts), 'wrong batch size')
    return _summarize(groups, outputs, split)
