"""Synthetic count vectors only. No model, source pages or prediction runs."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import claims as c

ALL = {1: 0, 2: 0, 3: 0}
CEILINGS = (50, 50, 50, 50, 50, 248)
BASE = {'k30': (32, 36, 35, 30, 36, 184), 'longest': (39, 48, 44, 37, 44, 233)}


def synthetic(counts):
    return {s: [100]*x + [99]*(n-x)
            for s, x, n in zip(c.SUITES, counts, (50, 50, 50, 50, 50, 249), strict=True)}


class Claims(unittest.TestCase):
    def test_strict_outcomes(self):
        for comparator, original in BASE.items():
            name = 'k30' if comparator == 'k30' else 'retrieval'
            cases = [('all equal', original, 'matches'),
                     ('one higher', (original[0]+1, *original[1:]), 'beats'),
                     ('one lower', (original[0]-1, *original[1:]), 'below'),
                     ('ceiling reached', CEILINGS, 'beats'),
                     ('mixed changes', (*CEILINGS[:-1], original[-1]-1), 'below')]
            for case, values, verb in cases:
                with self.subTest(comparator=comparator, case=case):
                    report = c._paired_report(comparator, synthetic(values), synthetic(original), ALL)
                    print('LOCAL synthetic', comparator, case)
                    print(report)
                    lines = report.splitlines()
                    self.assertEqual(lines[0], verb+' '+name)
                    self.assertEqual(len(lines), 9)
                    for i, row in enumerate(lines[3:]):
                        fields = [v.strip() for v in row.strip('|').split('|')]
                        n = 249 if i == 5 else 50
                        x, y = values[i], original[i]
                        self.assertEqual(fields[:3], [c.SUITES[i],
                            f'{x} / {n} (ceiling {CEILINGS[i]})',
                            f'{y} / {n} (ceiling {CEILINGS[i]})'])
                        self.assertEqual(list(map(int, fields[3:])), [
                            min(x, y), max(x-y, 0), max(y-x, 0), n-max(x, y)])

    def test_equal_counts_different_cases(self):
        ref = synthetic(BASE['k30'])
        model = {s: list(reversed(v)) for s, v in ref.items()}
        report = c._paired_report('k30', model, ref, ALL)
        self.assertEqual(report.splitlines()[0], 'matches k30')
        self.assertTrue(report.splitlines()[3].endswith('| 14 | 18 | 18 | 0 |'))

    def test_incomplete_or_failed_parity(self):
        for ev in (None, {}, {1: 0, 2: 0}, {1: 0, 2: 0, 3: 1}, {1: 0, 2: None, 3: 0},
                   {1: 0, 2: False, 3: 0}, {1: 0, 2: 0, 4: 0}):
            for name, vec in BASE.items():
                for model in (vec, CEILINGS):
                    label = c._paired_report(name, synthetic(model), synthetic(vec), ev).splitlines()[0]
                    self.assertEqual(label, 'withheld')
            _, flags = c.archive_eligibility(10, 5, 1, parity_by_seed=ev)
            self.assertFalse(any(flags.values()))

    def test_bad_counts_and_pairings(self):
        ref = synthetic(BASE['longest'])
        for bad in ([100]*249, [100]*248, [161]*249, [-1]*249):
            with self.assertRaises(ValueError):
                c._paired_report('longest', dict(ref, stress=bad), ref, ALL)
        with self.assertRaises(ValueError):
            c._paired_report('k30', ref, ref, ALL)

    def test_two_part_cost_strict_for_every_archive(self):
        results = c._read_pinned('results.json', c.GATES['resultsSha256'])
        sizes = {k:v['bytes'] for k,v in results['compression'].items()}
        self.assertEqual(sizes, c.COMPRESSION['framedArchiveBytes'])
        for archive, size in sizes.items():
            for bits, delta in [(8, -1), (8.125, 0), (16, 0), (17, 1)]:
                total, flags = c.archive_eligibility(size-5, 3, bits, parity_by_seed=ALL)
                self.assertEqual(total, size+delta)
                self.assertEqual(flags[archive], delta < 0)
        for x in [None, -1, float('nan'), False]:
            with self.assertRaises(ValueError):
                c.archive_eligibility(10, 1, x, parity_by_seed=ALL)
        for x in [0, float('inf')]:
            _, flags = c.archive_eligibility(5_000_256, 1, x, parity_by_seed=ALL)
            self.assertFalse(any(flags.values()))


if __name__ == '__main__':
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout, verbosity=2))
