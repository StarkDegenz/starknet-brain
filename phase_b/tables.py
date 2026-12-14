"""Render results/TABLES.md from the in-memory Phase B evaluation schema.

Pure formatting except for assertions on denominators. No model or corpus I/O.
"""
STAGES = ('integer', 'qat', 'float')
ORDER = ('1','4','8','16','24','29','30','30_paired','64_fixed','64','flip',
         'flip_letters','flip_literal','flip_one_based','delete','double','stress','english')
DEV = ('16','30','flip','delete')
NAMES = {'30_paired':'30 paired', '64_fixed':'64 fixed', '64':'64 shifted †',
         'flip_letters':'flip editable †', 'flip_literal':'flip literal †',
         'flip_one_based':'flip third-byte †', 'english':'English'}
FOCUS = ('16','30','flip','flip_letters','delete','double','stress')


def number(v):
    if v is None:
        return '—'
    return f'{v:.3f}'.rstrip('0').rstrip('.') if isinstance(v,float) else str(v)


def count(value, n, ceiling):
    if not 0 <= value <= ceiling <= n:
        raise ValueError('impossible displayed score')
    return f'{number(value)} / {n} (ceiling {ceiling})'


def score(m, key='ge100'):
    if 'both' in m and key == 'ge100':
        key = 'both'
    return count(m[key], m['n'], m.get('ceilings',{}).get(key, m['ceiling']))


def name(suite):
    return NAMES.get(suite, suite)


def values(m):
    return (*[score(m,k) for k in ('ge50','ge100','full160')],
            m['mean'], m['median'], m['maximum'], m['loops'])


def joined(items):
    return ', '.join(map(str, items)) or '—'


def grid(lines, columns, rows):
    def line(cells):
        return '| ' + ' | '.join(number(c).replace('|','&#124;').replace('\n',' ') for c in cells) + ' |'
    lines.extend([line(columns), line(['---']*len(columns))])
    for row in rows:
        if len(row) != len(columns):
            raise ValueError('inconsistent table width')
        lines.append(line(row))
    lines.append('')


def cells(record, stage='integer'):
    path = record['test']['paths'][stage]
    return {**path['suites'], 'english':path['english']}


def records(data):
    return [r for r in data['seeds'].values() if r['evaluated']]


def median_rows(data):
    return [data['seeds'][s] for s in data['medians'].values() if data['seeds'][s]['evaluated']]


def local_title(lines, label):
    lines.extend(['## LOCAL · ' + label, ''])


def overview(lines, data):
    lines.extend(['# Phase B · Recitation results', '',
        '**LOCAL.** All scores, timings, claims and checks on this page refer to local CPU work. '
        'The GPU budget used was 0 hours and USD 0. No proof or public transaction is represented.',
        '', 'The [selection lock](selection.json) has SHA-256 `' + data['selectionSha256'] + '`. '
        'The locked headline is **' + (data['headline'] or 'unavailable') + '**. '
        'The [machine report](evaluation.json) contains the seed records, exact-length histograms '
        'and paired outcomes. Use the [frozen protocol](../model/PLAN.md) and '
        '[selection rules](../model/SCHEDULE.md) to interpret them.', '',
        'Prompts are held-out positions in training text. The 200 dev positions include '
        '45 windows sharing a 32-byte string with a test span. Scores measure greedy recitation '
        'of up to 160 new ASCII bytes. They provide no evidence of generalization or understanding. '
        'The English prompts screen for mechanical failure only.', '',
        'A score counts cases with at least 100 exact new bytes unless a column specifies '
        'a different threshold. The ceiling respects conflicting targets for identical prompts. '
        'Every duplicate is retained. The † suites are diagnostics. The editable subset '
        'appears beside the primary flip in the score tables.', ''])
    local_title(lines, 'Integer results for the locked median seeds')
    grid(lines, ('Run', *map(name,FOCUS)),
         ((r['id'], *(score(cells(r)[k]) for k in FOCUS)) for r in median_rows(data)))
    lines.extend(['**PKM-T goals.** The three comparisons below use its own locked median '
                  'regardless of the headline configuration.', ''])
    target = data['configs']['PKM-T']
    rows = []
    for suite, goal in (('30',40),('16',30),('flip',30)):
        observed = target['targets'].get(suite)
        rows.append((suite, count(goal,50,50),
                     count(observed['actual'],observed['n'],observed['ceiling']) if observed else 'Missing',
                     ('PASS' if observed['met'] else 'FAIL') if observed else 'Unavailable'))
    grid(lines, ('Suite', 'Goal', 'Observed', 'Count check'), rows)
    if not target['eligible']:
        lines.extend(['The PKM-T triple or byte-parity requirement failed. '
                      'Any displayed count is descriptive only.', ''])
    local_title(lines, 'Comparison rules applied separately')
    lines.extend(['These are the [frozen comparisons](../bench/claims.py) for 16, 30, flip, '
                  'delete, double and stress. They use the integer median and pair identical '
                  'case indices. A complete triple and zero byte disagreements are required. '
                  'The check here includes dev and diagnostics in addition to the primary tests.', ''])
    for config, r in data['configs'].items():
        lines.extend(['### ' + config + ' · ' + (r['median'] or 'no median'), '',
                      'Eligibility check **' + ('PASS' if r['eligible'] else 'FAIL') +
                      '**. Completed training for ' + str(r['trained']) + ' seeds and final tests for ' +
                      str(r['evaluated']) + ' seeds out of three.', '', r['comparisons'], ''])


def training(lines, data):
    local_title(lines, 'Seed accounting and endpoint selection')
    lines.extend(['The order is by configuration and seed number. E is the scheduled epoch budget. '
                  'Steps are actual updates. Times are wall seconds. Peak RSS is in KiB. '
                  'A missing value is never counted as zero. Each run links to its summary.', ''])
    rows, dev, parity = [], [], []
    for row in data['seeds'].values():
        run = row['id']
        tr = row.get('train', {})
        resources = row.get('test',{}).get('resources',{})
        state = row.get('reason') or 'Completed'
        if row.get('summarySha256'):
            link = f'[{run}](runs/{run}/summary.json)'
        else:
            link = run
        rows.append((link,state,tr.get('epochs'),tr.get('steps'),tr.get('sampledTokens'),
                     tr.get('wallSeconds'),tr.get('peakRSSKiB'),
                     resources.get('wallSeconds'),resources.get('peakRssKiB')))
        if row['trained']:
            suites = row['devHistory'][-1]['suites']
            median = data['medians'].get(row['config']) == run
            dev.append((run, *(score(suites[k]) for k in DEV), suites['30']['mean'],
                        'Yes' if median else 'No', 'Yes' if run == data['headline'] else 'No'))
        if row['evaluated']:
            q = row['test']['parity']
            d = tr['parity']
            p = q['suites']['30']
            total = d['mismatchBytes'] + q['allMismatches']
            parity.append((f'[{run}](tests/{run}.json)', d['mismatchBytes'], p['mismatchBytes'],
                           q['primaryMismatches'], q['allMismatches'], 'PASS' if not total else 'FAIL'))
    grid(lines, ('Run','State','E','Steps','Tokens','Train s','Train KiB','Test s','Test KiB'), rows)
    lines.extend(['The middle seed uses the integer dev rank by ≥100 at 16, then 30, then '
                  'mean matched bytes at 30, then fewer MACs per token and lower seed number. '
                  'The headline uses the best median dev rank. Test results do not affect selection.', ''])
    grid(lines, ('Run',*DEV,'Mean at 30','Median','Headline'), dev)
    local_title(lines, 'Greedy QAT versus integer byte differences')
    lines.extend(['Columns count differing byte positions, including positions after the first error. '
                  'They overlap. The original 50 prompts at 30 bytes are part of the 807 primary tests. '
                  'The all-test column includes 1,038 cases. See each linked test JSON for suite, '
                  'case and byte indices and its matching run directory for dev_parity.json.', ''])
    grid(lines, ('Run','Dev errors in 128,000','Original errors in 8,000',
                 'Primary errors in 129,120','All test errors in 166,080','Parity'), parity)
    local_title(lines, 'Integer model storage and computation')
    lines.extend(['The cached next-token MAC count assumes 256 visible tokens including the current '
                  'one, all logits and the [pinned parameter accounting](../model/model.py). '
                  'It covers matrix products, attention and the weighted memory read. '
                  'It excludes norm, activation, top-k and indexing work. Touched means unique '
                  'trained scalars per cached token. The PKM path reads 16 value rows of width 64. '
                  'There is no corpus lookup index.', ''])
    def size(e):
        a = e['access']
        return (e['id'],a['storedParameters'],a['uniqueParametersPerToken'],a['totalMACs'],
                e['weightBytes'],e['metadataBytes'],e['totalBytes'],e['persistentArrayBytes'],
                e['kvCacheBytesPerSequence256'])
    grid(lines, ('Run','Stored','Touched','MACs','Int8 B','Metadata B','Total B',
                 'Resident arrays B','KV B'), (size(e) for e in data['exports']))
    lines.extend(['Metadata includes scales, lookup tables and the export manifest. Resident arrays '
                  'are the persistent NumPy buffers of the integer reference, including its materialized '
                  'matrix transposes and aligned tables. KV is a separate int32 key/value cache for one '
                  'sequence of length 256. Neither figure estimates total process RSS. '
                  'The integer canaries in evaluation.json use a fixed synthetic prompt.', ''])


def diagnostics(lines, data):
    local_title(lines, 'Prompt ambiguity and conflict')
    lines.extend(['Ambiguity means a matching prompt elsewhere in the paper has a different '
                  'continuation. A prompt conflict is within the given suite. Group sizes count '
                  'all members. The 1-byte and stress ceilings and each dev ceiling come from '
                  '[the frozen conflict audit](../bench/prompt_conflicts.json). '
                  'The fixed 30-byte control shares its 48 targets with 64 fixed.', ''])
    rows = []
    seen = next((r for r in data['seeds'].values() if r['devHistory']),None)
    if seen:
        for key in DEV:
            m = seen['devHistory'][0]['suites'][key]
            rows.append(('Dev', key, m['n'], m['corpusAmbiguous'], m['conflictGroups'],
                         m['conflictCases'], joined(m['conflictGroupSizes']), m['ceiling']))
    tested = records(data)
    if tested:
        first = cells(tested[0])
        for key in ORDER:
            m = first[key]
            rows.append((m['role'], name(key), m['n'], m['corpusAmbiguousCases'],
                         m['conflictGroups'], m['conflictCases'],
                         joined(m['conflictGroupSizes'].values()), m['ceiling']))
    grid(lines, ('Scope','Suite','Cases','Ambiguous','Groups','Members','Group sizes','Ceiling'),rows)
    local_title(lines, 'Test baselines and median integer endpoints')
    lines.extend(['The [six frozen predictors](../bench/results.json) and each locked median use '
                  'the same case order. The retrieval control is labelled longest. English counts '
                  'require both strict printable ASCII and a nondegenerate continuation.', ''])
    predictors = dict(data['baselines'])
    predictors.update({r['id']:cells(r) for r in median_rows(data)})
    grid(lines, ('Suite', *predictors),
         ((name(k), *(score(m[k]) for m in predictors.values())) for k in ORDER))


def spread_tables(lines, data):
    local_title(lines, 'Across-seed variation')
    lines.extend(['Each row pools only measured endpoints, with equal weight per completed seed. '
                  'The reported minimum, mean and maximum are descriptive. Averages can be fractional. '
                  'The English score counts passes of the combined screen. Matched-length and loop '
                  'spreads for each path are retained in evaluation.json.', ''])
    for config, group in data['configs'].items():
        lines.extend(['### ' + config, ''])
        rows = []
        for label, stats in [('Dev integer',group['devIntegerSpread']),
                             *((s, group['testSpread'][s]) for s in STAGES)]:
            for k in (DEV if label == 'Dev integer' else ORDER):
                if k not in stats:
                    continue
                m = stats[k]
                value = m['both' if k == 'english' else 'ge100']
                scores = [count(value[f],m['n'],m['ceiling']) for f in ('min','mean','max')]
                means = '—' if k == 'english' else ' / '.join(
                    number(m['mean'][f]) for f in ('min','mean','max'))
                rows.append((label,name(k),m['seedCount'],*scores,means))
        grid(lines, ('Path','Suite','Seeds','Minimum','Mean','Maximum',
                     'Mean length min / mean / max'), rows)


def robustness(lines, data):
    local_title(lines, 'Dev flip and delete endpoints')
    lines.extend(['Each best point is the first evaluation attaining that seed’s maximum '
                  'for the given perturbation. A **YES** flags a lower final integer score. '
                  'Selections remain unchanged.', ''])
    rows = []
    for r in data['seeds'].values():
        if not r['trained']:
            continue
        for key in ('flip','delete'):
            curve = r['train']['devRobustness'][key]
            best, final = curve['best'], curve['finalInteger']
            rows.append((r['id'],key,best['stage'],best['step'],best['display'],
                         final['step'],final['display'],'**YES**' if curve['belowBest'] else 'No'))
    grid(lines, ('Run','Suite','Best path','Best step','Best','Integer step','Integer','Below best'),rows)
    local_title(lines, 'Complete dev curves')
    lines.extend(['The [machine report](evaluation.json) stores all 161 exact-length bins '
                  'for every logged evaluation and dev suite. Each link points to the original '
                  'checkpoint log with full SHA-256 values. A truncated final line of an '
                  'interrupted job is excluded.', ''])
    for r in data['seeds'].values():
        if not r['devHistory']:
            continue
        run = r['id']
        lines.extend([f'### [{run}](runs/{run}/evaluations.jsonl)', ''])
        rows = []
        for point in r['devHistory']:
            m = point['suites']
            rows.append((point['step'], point['stage'], *(score(m[k]) for k in DEV),
                         m['30']['mean'], point['evalSeconds'], point['checkpointSha256'][:16]))
        grid(lines, ('Step','Path',*DEV,'Mean at 30','Eval s','Hash prefix'),rows)


def detail(lines, data):
    local_title(lines, 'Fixed-target context comparison')
    lines.extend(['The 64-byte prompt and its last 30 bytes predict the same reference span. '
                  'The shifted 64-byte diagnostic is a separate task.', ''])
    rows = []
    for r in records(data):
        for stage in STAGES:
            m = r['test']['paths'][stage]['fixedTargetComparison']
            rows.append((r['id'],stage,m['model'],m['baseline'],m['both'],
                         m['modelOnly'],m['baselineOnly'],m['neither']))
    grid(lines, ('Run','Path','64 fixed','30 paired','Both','64 only','30 only','Neither'), rows)
    local_title(lines, 'English screen')
    rows = []
    for r in records(data):
        for stage in STAGES:
            m = cells(r,stage)['english']
            rows.append((r['id'],stage,score(m,'printable'),score(m,'nondegenerate'),
                         score(m),score(m,'bothOrLF'),m['loop']))
    grid(lines, ('Run','Path','Printable','Nondegenerate','Both','Both allowing LF','Loops'),rows)
    local_title(lines, 'Every final suite and path')
    lines.extend(['Scores are counts of exact prefixes at each threshold. Lengths are bytes. '
                  'Loops are raw counts. The 161-bin histograms, per-case exact lengths, '
                  'loop flags and output digests are in the linked test JSON. '
                  'English has no reference length and appears in its own table.', ''])
    for r in records(data):
        run = r['id']
        lines.extend([f'### [{run}](tests/{run}.json)', ''])
        rows = []
        for stage in STAGES:
            m = cells(r,stage)
            for k in ORDER[:-1]:
                rows.append((stage,name(k),*values(m[k])))
        grid(lines, ('Path','Suite','≥50','≥100','Full 160','Mean','Median','Max','Loops'),rows)
    local_title(lines, 'Paired outcomes by suite')
    lines.extend(['These are descriptive comparisons for every path. The earlier claims section '
                  'uses only the locked median integer model and six designated suites. '
                  'English comparisons require both screen conditions. All other comparisons '
                  'use the 100-byte threshold. B denotes the comparator.', ''])
    for r in records(data):
        lines.extend(['### ' + r['id'], ''])
        rows = []
        for stage in STAGES:
            m = cells(r,stage)
            for k in ORDER:
                for comp in ('k30','longest'):
                    p = m[k]['paired'][comp]
                    rows.append((stage,name(k),comp,p['model'],p['baseline'],p['both'],
                                 p['modelOnly'],p['baselineOnly'],p['neither']))
        grid(lines, ('Path','Suite','B','Model','B score','Both','Model only','B only','Neither'),rows)


def render(data):
    lines = []
    for section in (overview, training, diagnostics, spread_tables, robustness, detail):
        section(lines,data)
    return '\n'.join(lines).rstrip() + '\n'
