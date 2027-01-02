import unittest

from scripts.daily539_report_data import remaining_groups, star_pairs, choose_target_date, figure_nine, omission_groups, previous_day_draw


class DailyReportTests(unittest.TestCase):
    def test_previous_day_uses_calendar_day_and_excludes_today(self):
        previous = {'draw_date': '2027-01-01', 'draw_no': '116000001', 'numbers': [3, 5, 14, 19, 38]}
        today = {'draw_date': '2027-01-02', 'draw_no': '116000002', 'numbers': [1, 2, 3, 4, 5]}
        result = previous_day_draw([today, previous], '2027-01-02')
        self.assertEqual(result['draw'], previous)
        self.assertEqual(result['source_date'], '2027-01-01')
        self.assertEqual(result['status'], 'available')

    def test_previous_day_missing_result_is_not_replaced_with_an_older_draw(self):
        older = {'draw_date': '2027-01-01', 'draw_no': '116000001', 'numbers': [3, 5, 14, 19, 38]}
        result = previous_day_draw([older], '2027-01-03')
        self.assertEqual(result['source_date'], '2027-01-02')
        self.assertEqual(result['status'], 'pending')
        self.assertIsNone(result['draw'])
        result = previous_day_draw([older], '2027-01-04')
        self.assertEqual(result['source_date'], '2027-01-03')
        self.assertEqual(result['status'], 'no_draw')

    def test_previous_day_actual_sunday_result_takes_precedence_over_calendar(self):
        sunday = {'draw_date': '2027-01-03', 'draw_no': '116000003', 'numbers': [1, 2, 3, 4, 5]}
        self.assertEqual(previous_day_draw([sunday], '2027-01-04')['draw'], sunday)

    def test_previous_day_rejects_invalid_or_duplicate_results(self):
        row = {'draw_date': '2027-01-01', 'draw_no': '116000001', 'numbers': [3, 3, 14, 19, 38]}
        with self.assertRaises(ValueError):
            previous_day_draw([row], '2027-01-02')
        row['numbers'] = [3, 5, 14, 19, 38]
        with self.assertRaises(ValueError):
            previous_day_draw([row, row], '2027-01-02')

    def test_omissions_count_draws_skip_sunday_and_exclude_future(self):
        rows = [{'draw_date': f'2026-11-{day:02}', 'numbers': [1, 2, 3, 4, 5]}
                for day in (16, 14, 13, 12, 11, 10, 9, 7, 6, 5)]
        for index, number in ((1, 11), (3, 13), (8, 18), (9, 19)):
            rows[index]['numbers'] = [1, 2, 3, 4, number]
        rows.append({'draw_date': '2026-11-17', 'numbers': [11, 13, 18, 19, 39]})
        self.assertEqual(omission_groups(list(reversed(rows)), '2026-11-16'),
                         [{'gap': 3, 'numbers': [13]}, {'gap': 1, 'numbers': [11]},
                          {'gap': 8, 'numbers': [18]}, {'gap': 9, 'numbers': [19]}])

    def test_figure_nine_confirmed_november_23(self):
        numbers = [14,30,28,17,2,19,23,6,7,12,20,29,32,3,5,8,9]
        scores = [3.2,3.1,3.0] + [2.0]*10 + [1.0]*4
        result = figure_nine([{'number': n, 'score': s} for n,s in zip(numbers,scores)])
        self.assertEqual(result['shape'], [3,2,2,2])
        self.assertEqual(result['numbers'], [14,30,28,17,2,6,7,29,32])
        self.assertEqual(result['sorted_numbers'], [2,6,7,14,17,28,29,30,32])

    def test_figure_nine_photo_shapes_and_score_resets(self):
        for counts, expected in [([1,4,3,1],[1,4,3,1]),
                                 ([2,5,8],[2,3,1,3]),
                                 ([4,2,2,1],[4,2,2,1])]:
            ranking=[]
            for i,count in enumerate(counts):
                for _ in range(count):
                    ranking.append({'number':len(ranking)+1,'score':4-i})
            result=figure_nine(ranking)
            self.assertEqual(result['shape'],expected)
            self.assertEqual(len(set(result['numbers'])),9)

    def test_preview_target_does_not_skip_on_midnight(self):
        self.assertEqual(str(choose_target_date('2026-11-21', '2026-11-20', '2026-11-21')), '2026-11-21')
        self.assertEqual(str(choose_target_date('2026-11-20', '2026-11-19', '2026-11-21')), '2026-11-21')
        self.assertEqual(str(choose_target_date('2026-11-21', '2026-11-21', '2026-11-21')), '2026-11-23')

    def test_regular_targets_follow_separate_draw_calendars(self):
        for report, cutoff, daily, lotto in [
            ('2026-12-23', '2026-12-22', '2026-12-23', '2026-12-25'),
            ('2026-12-25', '2026-12-24', '2026-12-25', '2026-12-25'),
            ('2026-12-25', '2026-12-25', '2026-12-26', '2026-12-29'),
            ('2026-12-27', '2026-12-25', '2026-12-28', '2026-12-29'),
            ('2026-12-29', '2026-12-29', '2026-12-30', '2027-01-01'),
        ]:
            for game, expected in [('TW_DAILY539', daily), ('TW_LOTTO649', lotto)]:
                with self.subTest(report=report, cutoff=cutoff, game=game):
                    self.assertEqual(str(choose_target_date(report, cutoff, game_code=game)), expected)

    def setUp(self):
        self.rows = [
            {'draw_date': day, 'numbers': nums} for day, nums in [
                ('2026-11-09', [7, 9, 28, 30, 33]),
                ('2026-11-10', [1, 19, 24, 29, 34]),
                ('2026-11-11', [14, 21, 29, 30, 32]),
                ('2026-11-12', [2, 9, 30, 37, 38]),
                ('2026-11-13', [8, 11, 17, 38, 39]),
                ('2026-11-14', [3, 6, 20, 30, 32]),
                ('2026-11-16', [11, 21, 22, 35, 37]),
                ('2026-11-17', [5, 17, 26, 32, 38]),
                ('2026-11-18', [20, 22, 27, 35, 39]),
                ('2026-11-19', [2, 10, 23, 24, 37]),
            ]
        ]

    def test_user_example(self):
        groups = remaining_groups(self.rows, '2026-11-21', '2026-11-19')
        self.assertEqual([g['numbers'] for g in groups],
                         [[11, 21], [2, 10, 23, 24, 37], [1, 19, 34], [7, 28, 33]])

    def test_calendar_shift_and_future_draw_excluded(self):
        rows = self.rows + [{'draw_date': '2026-11-20', 'numbers': [1, 2, 5, 14, 19]}]
        provisional = remaining_groups(rows, '2026-11-22', '2026-11-19')
        self.assertEqual([g['numbers'] for g in provisional],
                         [[5, 17, 26, 32, 38], [], [14, 29], [1, 19, 34]])
        final = remaining_groups(rows, '2026-11-22', '2026-11-20')
        self.assertEqual([g['numbers'] for g in final],
                         [[17, 26, 32, 38], [1, 2, 5, 14, 19], [29], [34]])

    def test_missing_source_is_not_substituted(self):
        groups = remaining_groups(self.rows, '2026-11-23', '2026-11-19')
        self.assertFalse(groups[1]['available'])
        self.assertEqual(groups[1]['source_date'], '2026-11-21')
        self.assertEqual(groups[1]['numbers'], [])

    def test_sunday_source_moves_to_saturday(self):
        groups = remaining_groups(self.rows + [{'draw_date': '2026-11-21', 'numbers': [19,20,28,30,32]}], '2026-11-24', '2026-11-23')
        self.assertEqual(groups[1]['source_date'], '2026-11-21')

    def test_november_23_correction(self):
        rows = self.rows + [
            {'draw_date': '2026-11-21', 'numbers': [7,19,20,28,32]},
            {'draw_date': '2026-11-23', 'numbers': [4,7,22,30,34]},
            {'draw_date': '2026-11-24', 'numbers': [15,19,23,24,39]},
        ]
        group = remaining_groups(rows, '2026-11-25', '2026-11-24')[1]
        self.assertEqual(group['source_date'], '2026-11-23')
        self.assertEqual(group['numbers'], [4,7,22,30,34])

    def test_requested_four_dates(self):
        groups = remaining_groups(self.rows + [{'draw_date': '2026-11-21', 'numbers': [19,20,28,30,32]}], '2026-11-24', '2026-11-23')
        self.assertEqual([g['source_date'] for g in groups],
                         ['2026-11-19', '2026-11-21', '2026-11-13', '2026-11-12'])

    def test_missing_historical_date_uses_previous_draw(self):
        rows = [r for r in self.rows if r['draw_date'] != '2026-11-19']
        groups = remaining_groups(rows, '2026-11-24', '2026-11-23')
        self.assertEqual(groups[0]['source_date'], '2026-11-18')
        self.assertTrue(groups[0]['available'])

    def test_target_result_must_not_be_used(self):
        with self.assertRaises(ValueError):
            remaining_groups(self.rows, '2026-11-19', '2026-11-19')

    def test_star_columns_are_mapped_before_sorting(self):
        ranking = [{'number': n} for n in range(39, 0, -1)]
        expected = sorted((40 - col, i) for i, col in
                          enumerate((4, 5, 7, 11, 17, 19, 24, 26, 28, 35), 1))
        self.assertEqual(star_pairs(ranking), expected)


if __name__ == '__main__':
    unittest.main()
