"""Phase A.2 wording rules. Supply one dev-locked integer checkpoint per config.

For each completed seed provide its total QAT/integer byte mismatch count across
all primary cases. Omit incomplete seeds and use None for unmeasured parity.
The upstream selection stage owns the dev ranking and checkpoint hash.
"""
from hashlib import sha256
import json
from pathlib import Path
import math

HERE = Path(__file__).resolve().parent
GATES_SHA = 'b33e43eb1615d55685eae61ffef6a933f67f89302eca443ed7b0064a0c1219a6'


def _read_pinned(filename, digest):
    raw = (HERE / filename).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f'Pin mismatch for {filename}')
    return json.loads(raw)


GATES = _read_pinned('phaseB-gates.json', GATES_SHA)
AMENDMENT = json.loads((HERE / 'phaseB-claims-amendment.json').read_bytes())
RULES = AMENDMENT['claimRules']
COMPRESSION = AMENDMENT['compression']
SUITES = ('16', '30', 'flip', 'delete', 'double', 'stress')
if not (GATES_SHA == AMENDMENT['gatesSha256']
        and GATES['resultsSha256'] == COMPRESSION['resultsSha256']
        and GATES['claimRules']['suites'] == RULES['suites'] == list(SUITES)
        and GATES['claimRules']['metric'] == RULES['metric'] == 'ge100'
        and RULES['requiresCompleteTriple'] and RULES['requiresIntegerQatParity']
        and RULES['ge100Ceilings'] == [50, 50, 50, 50, 50, 248]):
    raise ValueError('Amendment or gate mismatch')


def _eligible(parity_by_seed):
    return (isinstance(parity_by_seed, dict)
            and all(type(seed) is int for seed in parity_by_seed)
            and set(parity_by_seed) == {1, 2, 3}
            and all(type(m) is int and m == 0 for m in parity_by_seed.values()))


def _flags(lengths, n):
    if len(lengths) != n or any(type(x) is not int or not 0 <= x <= 160 for x in lengths):
        raise ValueError('Expected every matched length, from 0 to 160, in frozen order')
    return [x >= 100 for x in lengths]


def _paired_report(comparator, model, baseline, parity_by_seed):
    """Both mappings contain suite -> sequence of matched lengths in case order."""
    if comparator not in ('k30', 'longest'):
        raise ValueError('Unknown comparator')
    gate = GATES['baselines'][comparator]
    diffs = []
    lines = ['| suite | integer model | baseline | both | model only | baseline only | neither |',
             '|---|---:|---:|---:|---:|---:|---:|---:|']
    for suite, ceiling in zip(SUITES, RULES['ge100Ceilings'], strict=True):
        n = gate[suite]['n']
        a, b = _flags(model[suite], n), _flags(baseline[suite], n)
        x, y = sum(a), sum(b)
        if y != gate[suite]['count'] or max(x, y) > ceiling:
            raise ValueError(f'Impossible score or baseline drift in {suite}')
        both = sum(i and j for i, j in zip(a, b, strict=True))
        diffs.append(x - y)
        lines.append(f'| {suite} | {x} / {n} (ceiling {ceiling}) | {y} / {n} (ceiling {ceiling}) '
                     f'| {both} | {x - both} | {y - both} | {n - x - y + both} |')
    if not _eligible(parity_by_seed):
        label = RULES['missingOrFailedEligibility']
    else:
        outcome = 'below' if min(diffs) < 0 else 'beats' if max(diffs) > 0 else 'matches'
        label = RULES['wording'][comparator][outcome]
    return label + '\n' + '\n'.join(lines)


def report_comparisons(median_integer_matched, *, parity_by_seed):
    """Render two comparisons. Call only after freezing a config's median checkpoint."""
    baselines = _read_pinned('results.json', GATES['resultsSha256'])['predictors']
    return '\n\n'.join(
        _paired_report(name, median_integer_matched,
                       {s: baselines[name]['suites'][s]['matched'] for s in SUITES}, parity_by_seed)
        for name in ('k30', 'longest')
    )


def archive_eligibility(weight_bytes, metadata_bytes, conditional_bits, *, parity_by_seed):
    """Return ideal total and per-archive permission, never a conditional-only claim."""
    if (type(weight_bytes) is not int or weight_bytes <= 0 or
            type(metadata_bytes) is not int or metadata_bytes < 0 or
            type(conditional_bits) not in (int, float) or not conditional_bits >= 0):
        raise ValueError('Missing or invalid cost component')
    if conditional_bits == math.inf:
        total = math.inf
    else:
        # Exact byte ceiling for the supplied numeric value, including sub-byte tails.
        numerator, denominator = conditional_bits.as_integer_ratio()
        total = weight_bytes + metadata_bytes + (numerator + 8*denominator - 1) // (8*denominator)
    permitted = {archive: _eligible(parity_by_seed) and total < size
                 for archive, size in COMPRESSION['framedArchiveBytes'].items()}
    return total, permitted
