"""Check direct draw totals, section labels and printed numbered cells."""
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path

import pytest
from pypdf import PdfReader

from scripts.a4_numbered_308 import calculate, pdf_fields, printed_value, verify_pdf

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('folder,source,balls,picks,page', [
    ('daily539', '539-workbench.json', 39, 5, 0),
    ('lotto649', '649-history.json', 49, 6, 5),
])
def test_latest_308_actual_draws_and_all_printed_copies(folder, source, balls, picks, page):
    directory = ROOT / 'docs/reports' / folder
    meta = json.loads((directory / 'latest.json').read_bytes())
    data = meta['a4_308']
    history = sorted(json.loads((ROOT / 'docs/data' / source).read_bytes())['draws'],
                     key=lambda r: (r['draw_date'], r['draw_no']), reverse=True)[:308]
    totals = Counter(n for r in history for n in r['numbers'])
    gaps = {n: next((i for i, r in enumerate(history) if n in r['numbers']), 308)
            for n in range(1, balls + 1)}
    frequency = sorted(gaps, key=lambda n: (-totals[n], -gaps[n], n))
    counts = sorted(gaps, key=lambda n: (-totals[n], n))
    assert data['window'] == data['draw_count'] == 308
    assert data['start_date'] == history[-1]['draw_date']
    assert data['end_date'] == history[0]['draw_date']
    assert data['latest_draw_no'] == history[0]['draw_no']
    assert data['special_number_included'] is False
    assert data['total_number_occurrences'] == sum(totals.values()) == 308 * picks
    assert data['frequency'] == [dict(rank=i + 1, number=n, frequency=totals[n], gap=gaps[n])
                                 for i, n in enumerate(frequency)]
    if folder == 'daily539':
        assert data['statistics']['mode'] == 'pre_draw_watermark_statistics'
        assert data['statistics']['items'] == [dict(r, number=frequency[r['rank'] - 1]) for r in meta['first_panel_308']['items']]
    else:
        assert data['frequency'] == data['statistics']['items']
    assert data['ranking_mode'] == 'original_adjacent_score'
    assert data['ranking_windows'] == [20, 50, 100, 200]
    assert data['ranking'] == [dict(rank=i + 1, number=r['number'], score=r['score'])
                               for i, r in enumerate(meta['ranking'])]
    assert data['counts'] == [dict(rank=i + 1, number=n, count=totals[n], gap=gaps[n])
                              for i, n in enumerate(counts)]
    assert meta['whole_report_number_counts'] == data['counts']
    for path, page_index in ((directory / 'latest.pdf', 0),
                             (directory / 'trends/latest-with-trends.pdf', 0),
                             (ROOT / 'docs/reports/all-reports.pdf', page)):
        printed = PdfReader(path).pages[page_index]
        verify_pdf(printed, data)
        marks = pdf_fields(printed)
        for panel, part in ((6, 'Upper'), (6, 'Lower'), (7, 'Whole'), (8, 'Rank')):
            labels = [r for r in marks if (r['panel'], r['part'], r['field']) ==
                      (panel, part, 'Index')]
            expected_ids = [r['rank'] for r in data['statistics']['items']] if (panel, part) == (6, 'Lower') else list(range(1, balls + 1))
            assert [printed_value(r) for r in labels] == expected_ids
            assert [r['rank'] for r in labels] == expected_ids
            assert all(r['size'] == (6.8 if panel == 6 else 6.24) for r in labels)
        upper = [r for r in marks if (r['panel'], r['part'], r['field']) == (6, 'Upper', 'Number')]
        rank8 = [r for r in marks if (r['panel'], r['field']) == (8, 'Number')]
        assert [printed_value(r) for r in upper] == frequency
        assert [printed_value(r) for r in rank8] == [r['number'] for r in meta['ranking']]


def test_window_is_308_instead_of_18_and_future_draws_do_not_enter():
    first = date(2026, 1, 1)
    draws = [dict(draw_no=str(115000001 + i), draw_date=(first + timedelta(days=i)).isoformat(),
                  numbers=[6, 7, 8, 9, 10] if i < 290 else [1, 2, 3, 4, 5]) for i in range(308)]
    adjacent = [dict(number=n, score=0) for n in range(1, 40)]
    result = calculate(draws, draws[-1], balls=39, picks=5, adjacent_ranking=adjacent)
    assert [r['number'] for r in result['frequency'][:5]] == [6, 7, 8, 9, 10]
    assert result['frequency'][0]['frequency'] == 290
    assert result['frequency'][0]['gap'] == 18
    assert [r['number'] for r in result['ranking'][:5]] == [1, 2, 3, 4, 5]
    assert result['ranking'][0]['score'] == 0
    assert next(r for r in result['frequency'] if r['number'] == 1)['frequency'] == 18
    assert next(r for r in result['frequency'] if r['number'] == 39)['gap'] == 308
    future = dict(draw_no='115999999', draw_date='2028-01-01', numbers=[1, 2, 3, 4, 5])
    assert calculate(draws + [future], draws[-1], balls=39, picks=5, adjacent_ranking=adjacent) == result
    with pytest.raises(ValueError):
        calculate(draws[1:], draws[-1], balls=39, picks=5, adjacent_ranking=adjacent)
