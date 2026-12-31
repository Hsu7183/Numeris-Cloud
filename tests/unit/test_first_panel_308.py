from datetime import date, timedelta
import unittest

from scripts.first_panel_308 import calculate, replay, summarize


class FirstPanel308Tests(unittest.TestCase):
    def rows(self, count, numbers, special=()):
        return [{'draw_no': str(115000500 - i),
                 'draw_date': (date(2026, 12, 31) - timedelta(days=i)).isoformat(),
                 'numbers': list(numbers), 'special_numbers': list(special)}
                for i in range(count)]

    def toy(self):
        return [{'draw_no': f'11500000{i}', 'draw_date': f'2026-01-0{i}', 'numbers': numbers}
                for i, numbers in enumerate(([1, 2], [1, 3], [2, 4], [1, 5], [2, 5]), 1)]

    def test_original_ids_are_frozen_before_target_and_statistics_sort_descending(self):
        rows = self.toy()
        data = replay(rows, rows[-1], ball_count=5, main_count=2, periods=3, window=2)
        self.assertEqual(data['records'][-1]['cells'], [
            {'rank': 1, 'number': 1, 'frequency': 2, 'gap': 0},
            {'rank': 2, 'number': 2, 'frequency': 1, 'gap': 1},
            {'rank': 3, 'number': 3, 'frequency': 1, 'gap': 0},
            {'rank': 4, 'number': 4, 'frequency': 0, 'gap': 3},
            {'rank': 5, 'number': 5, 'frequency': 0, 'gap': 3},
        ])
        stats = summarize(data)
        self.assertEqual([item['rank'] for item in stats['items']], [1, 4, 2, 5, 3])
        self.assertEqual([item['frequency'] for item in stats['items']], [2, 2, 1, 1, 0])
        self.assertEqual([item['gap'] for item in stats['items']], [0, 0, 2, 1, 3])
        self.assertEqual(stats['total_number_occurrences'], 6)

    def test_changing_target_or_future_draw_cannot_change_its_pre_draw_cells(self):
        rows = self.toy()
        original = replay(rows, rows[-1], ball_count=5, main_count=2, periods=3, window=2)
        rows[-1] = dict(rows[-1], numbers=[3, 4])
        changed = replay(rows, rows[-1], ball_count=5, main_count=2, periods=3, window=2)
        self.assertEqual(original['records'][0]['cells'], changed['records'][0]['cells'])
        self.assertEqual(original['records'][1:], changed['records'][1:])
        self.assertFalse(original['future_data_used'])
        self.assertTrue(all(set(cell) == {'rank', 'number', 'frequency', 'gap'}
                            for record in original['records'] for cell in record['cells']))

    def test_308_targets_use_18_warmup_draws_without_counting_warmup_as_targets(self):
        rows = self.rows(327, [1, 2, 3, 4, 5])
        rows[-1]['numbers'] = [6, 7, 8, 9, 10]
        result = calculate(rows, rows[0], ball_count=39, main_count=5)
        smaller = calculate(rows[:-1], rows[0], ball_count=39, main_count=5)
        self.assertEqual(result, smaller)
        self.assertEqual(result['total_number_occurrences'], 1540)
        self.assertEqual(result['start_date'], rows[307]['draw_date'])
        self.assertEqual({item['rank'] for item in result['items']}, set(range(1, 40)))

    def test_lotto_counts_49_and_48_but_excludes_special(self):
        rows = self.rows(326, [1, 2, 3, 4, 48, 49], special=[47])
        result = calculate(rows, rows[0], ball_count=49, main_count=6)
        self.assertEqual(result['total_number_occurrences'], 1848)
        data = replay(rows, rows[0], ball_count=49, main_count=6)
        cells = {item['number']: item for item in data['records'][0]['cells']}
        by_rank = {item['rank']: item for item in result['items']}
        self.assertEqual(by_rank[cells[49]['rank']]['frequency'], 308)
        self.assertEqual(by_rank[cells[48]['rank']]['frequency'], 308)
        self.assertEqual(by_rank[cells[47]['rank']]['frequency'], 0)
        self.assertFalse(result['special_number_included'])

    def test_rejects_missing_duplicate_or_wrong_cutoff_data(self):
        rows = self.rows(326, [1, 2, 3, 4, 5])
        for invalid, cutoff in ((rows[:325], rows[0]),
                                ([*rows[:-1], rows[0]], rows[0]),
                                (rows, dict(rows[0], draw_no='115000999'))):
            with self.subTest(cutoff=cutoff['draw_no'], size=len(invalid)):
                with self.assertRaises(ValueError):
                    calculate(invalid, cutoff, ball_count=39, main_count=5)


if __name__ == '__main__':
    unittest.main()
