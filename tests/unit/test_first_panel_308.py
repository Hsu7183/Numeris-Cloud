from datetime import date, timedelta
import unittest

from scripts.first_panel_308 import calculate


class FirstPanel308Tests(unittest.TestCase):
    def rows(self, count, numbers, special=()):
        return [{'draw_no': str(115000500 - i),
                 'draw_date': (date(2026, 12, 31) - timedelta(days=i)).isoformat(),
                 'numbers': list(numbers), 'special_numbers': list(special)}
                for i in range(count)]

    def test_uses_latest_308_and_keeps_zero_frequency_balls(self):
        rows = self.rows(309, [1, 2, 3, 4, 5])
        rows[0]['numbers'] = [6, 7, 8, 9, 10]
        rows[-1]['numbers'] = [6, 7, 8, 9, 10]
        result = calculate(list(reversed(rows)), rows[0], ball_count=39, main_count=5)
        by_number = {item['number']: item for item in result['items']}
        self.assertEqual(result['draw_count'], 308)
        self.assertEqual(result['total_number_occurrences'], 1540)
        self.assertEqual(result['start_date'], rows[307]['draw_date'])
        self.assertEqual(by_number[1]['frequency'], 307)
        self.assertEqual(by_number[1]['gap'], 1)
        self.assertEqual(by_number[6]['frequency'], 1)
        self.assertEqual(by_number[6]['gap'], 0)
        self.assertEqual(by_number[39], {'number': 39, 'frequency': 0, 'gap': 308, 'gap_at_least': True})

    def test_lotto_counts_49_and_48_but_excludes_special(self):
        rows = self.rows(308, [1, 2, 3, 4, 48, 49], special=[47])
        result = calculate(rows, rows[0], ball_count=49, main_count=6)
        by_number = {item['number']: item for item in result['items']}
        self.assertEqual(result['total_number_occurrences'], 1848)
        self.assertEqual(by_number[49]['frequency'], 308)
        self.assertEqual(by_number[48]['frequency'], 308)
        self.assertEqual(by_number[47]['frequency'], 0)
        self.assertFalse(result['special_number_included'])

    def test_rejects_missing_duplicate_or_wrong_cutoff_data(self):
        rows = self.rows(308, [1, 2, 3, 4, 5])
        for invalid, cutoff in ((rows[:307], rows[0]),
                                ([*rows[:-1], rows[0]], rows[0]),
                                (rows, dict(rows[0], draw_no='115000999'))):
            with self.subTest(cutoff=cutoff['draw_no'], size=len(invalid)):
                with self.assertRaises(ValueError):
                    calculate(invalid, cutoff, ball_count=39, main_count=5)


if __name__ == '__main__':
    unittest.main()
