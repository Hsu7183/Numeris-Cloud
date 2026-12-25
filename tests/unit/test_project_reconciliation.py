"""Checks for source features restored during the local/cloud reconciliation."""
from collections import Counter
from itertools import combinations

from scripts.daily539_report_data import cooccurrence_extremes, remaining_groups, draw_frequencies, whole_report_counts


def test_frequency_positions_follow_the_new_snapshot():
    rows = [{'draw_no': 'new', 'numbers': [2, 3]},
            {'draw_no': 'old', 'numbers': [1, 2]}]
    result = draw_frequencies(rows, 3)
    assert [x['number'] for x in result] == [2, 1, 3]
    assert result[0]['count'] == 2
    assert result[0]['appearances'] == [
        {'draw_index': 1, 'draw_no': 'new'}, {'draw_index': 2, 'draw_no': 'old'}]
    assert result[2]['appearances'] == [{'draw_index': 1, 'draw_no': 'new'}]


def test_corrected_539_dates_and_sunday_roll_forward():
    rows = [
        {'draw_date': day, 'numbers': numbers}
        for day, numbers in [
            ('2026-11-16', [11, 21, 22, 35, 37]),
            ('2026-11-17', [5, 17, 26, 32, 38]),
            ('2026-11-23', [4, 7, 22, 30, 34]),
            ('2026-11-25', [6, 12, 29, 32, 34]),
        ]
    ]
    result = remaining_groups(rows, '2026-11-27', '2026-11-25',
                              offsets=(4, 2, 9, 10), sunday_forward=True)
    assert [g['source_date'] for g in result] == [
        '2026-11-23', '2026-11-25', '2026-11-17', '2026-11-17']
    # November 18 has no input here, so it falls back only within published data.
    assert [g['numbers'] for g in result[:2]] == [[4, 7, 22, 30], [6, 12, 29, 32, 34]]
    pending = remaining_groups(rows, '2026-11-24', '2026-11-21',
                               offsets=(4, 2, 9, 10), sunday_forward=True)
    assert pending[1]['source_date'] == '2026-11-23'
    assert pending[1]['available'] is False


def test_cooccurrence_uses_all_draws_and_observed_pair_counts():
    draws = [{'numbers': [1, 2, 3, 4, 5]} for _ in range(6)]
    draws += [{'numbers': [6, 7, 8, 9, 10]}]
    result = cooccurrence_extremes(draws)
    counted = Counter(pair for row in draws for pair in combinations(row['numbers'], 2))
    assert result['draw_count'] == 7
    assert abs(result['probability'] - 20 / (39 * 38)) < 1e-12
    assert [x['numbers'] for x in result['high']] == [[1, 2], [1, 3], [1, 4]]
    for entry in result['high'] + result['low']:
        assert entry['count'] == counted[tuple(entry['numbers'])]


def test_report_counts_include_both_pairs_and_their_merged_grid():
    data = {'lastWindowSnapshot': [], 'sim': [], 'real': [],
            'ranking': [{'number': n} for n in range(1, 40)]}
    baseline = {item['number']: item['count'] for item in whole_report_counts(
        data, [], {'sorted_numbers': [], 'numbers': []}, [], {'groups': []}, {'draw': None})}
    result = whole_report_counts(data, [], {'sorted_numbers': [], 'numbers': []}, [],
                                 {'groups': []}, {'draw': None},
                                 co_pairs=[{'numbers': [1, 2]}, {'numbers': [1, 3]}])
    totals = {item['number']: item['count'] - baseline[item['number']] for item in result}
    assert totals[1] == 3 and totals[2] == 2 and totals[3] == 2
