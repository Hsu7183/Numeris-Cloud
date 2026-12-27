"""Validate the 49-ball report against independently counted official main numbers."""
import json
from pathlib import Path
import subprocess
import unittest
from collections import Counter
from datetime import date, timedelta

from scripts.daily649_trends import replay_inputs, simulate_by_cutoff

ROOT = Path(__file__).resolve().parents[2]


class LottoDailyReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(subprocess.check_output(
            ['node', str(ROOT / 'scripts/calculate_649_daily_report.cjs')], cwd=ROOT))

    def test_snapshot_uses_18_six_number_draws_without_specials(self):
        data = self.data
        window = data['draws'][:18]
        frequencies = Counter(n for row in window for n in row['numbers'])
        self.assertEqual(sum(r['frequency'] for r in data['lastWindowSnapshot']), 108)
        self.assertEqual({r['number']: r['frequency'] for r in data['lastWindowSnapshot']},
                         {n: frequencies[n] for n in range(1, 50)})
        self.assertEqual(len(data['cutoff']['special_numbers']), 1)
        self.assertNotIn(data['cutoff']['special_numbers'][0], data['cutoff']['numbers'])

    def test_simulation_uses_last_completed_draw_and_reprints_identically(self):
        history = list(reversed(self.data['draws']))
        cutoff = date.fromisoformat(history[-1]['draw_date'])
        self.assertEqual(self.data['simN'], 18)
        self.assertEqual(self.data['seedDate'], cutoff.isoformat())
        self.assertEqual(self.data['seed'], 1120715 + (cutoff - date(2026, 12, 12)).days)
        pending = sorted({n for g in self.data['sim'] for n in g['numbers']})
        self.assertEqual(simulate_by_cutoff(ROOT, [cutoff.isoformat()]), {cutoff.isoformat(): pending})
        for offset in (1, 4):
            result, _ = replay_inputs(ROOT, history, (cutoff + timedelta(days=offset)).isoformat())
            self.assertEqual(result['sim'], self.data['sim'])
            self.assertEqual(result['seed'], self.data['seed'])

        # An additional draw also advances the simulation, even across New Year.
        examples = []
        for day in ('2026-12-29', '2027-01-01'):
            earlier = [r for r in history if r['draw_date'] < '2026-12-29']
            prior = earlier + [dict(earlier[-1], draw_date=day)]
            result, _ = replay_inputs(ROOT, prior, '2027-01-02')
            self.assertEqual(result['simN'], 18)
            examples.append(result)
        self.assertEqual(examples[1]['seed'] - examples[0]['seed'], 3)
        self.assertNotEqual(examples[0]['sim'], examples[1]['sim'])
        self.assertEqual(examples[0]['real'], examples[1]['real'])

    def test_legacy_counts_keep_old_inputs_but_lotto_panel_recalculates(self):
        prior = [r for r in reversed(self.data['draws']) if r['draw_date'] < '2026-12-25']
        result, _ = replay_inputs(ROOT, prior, '2026-12-25', original_counts=True)
        self.assertEqual((result['simN'], result['seed']), (600, 20261025))
        self.assertEqual(sorted({n for g in result['sim'] for n in g['numbers']}),
                         [4, 7, 9, 13, 16, 21, 24, 28, 36, 39, 40, 44, 48])
        panel, _ = replay_inputs(ROOT, prior, '2026-12-25')
        self.assertEqual((panel['simN'], panel['seedDate']), (18, '2026-12-22'))
        self.assertEqual(sorted({n for g in panel['sim'] for n in g['numbers']}),
                         [2, 6, 10, 15, 23, 25, 29, 31, 32, 41, 44, 46])

    def test_five_panel_simulation_is_independent_of_window_position(self):
        dates = ['2026-10-23', '2026-11-10', '2026-12-22', '2026-12-25']
        entries = simulate_by_cutoff(ROOT, dates)
        self.assertEqual(entries[dates[0]], [1, 3, 6, 7, 8, 16, 25, 28, 31, 35, 46, 47])
        self.assertEqual(entries[dates[2]], [2, 6, 10, 15, 23, 25, 29, 31, 32, 41, 44, 46])
        self.assertEqual(len(set(map(tuple, entries.values()))), len(dates))
        self.assertEqual(simulate_by_cutoff(ROOT, dates[1:]), {d: entries[d] for d in dates[1:]})

    def test_all_49_ranked_and_each_strategy_has_six_unique_balls(self):
        data = self.data
        self.assertEqual({r['number'] for r in data['ranking']}, set(range(1, 50)))
        for source in ('real', 'sim'):
            self.assertEqual(len(data[source]), 4)
            for group in data[source]:
                self.assertEqual(len(set(group['numbers'])), 6)
                self.assertTrue(all(1 <= n <= 49 for n in group['numbers']))


if __name__ == '__main__':
    unittest.main()
