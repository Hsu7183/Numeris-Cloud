"""Cross-checks against the original 539 report sheets and the photographed grids."""
import json
from pathlib import Path

import pytest

from scripts.daily539_trends import collect_sources, frequency_ranking, hit_rows, original_rankings, validate_history
from scripts.daily539_trend_replay import replay_counts

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / 'docs/reports/daily539'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_historical_counts_and_printed_positions():
    draws = [r for r in read(ROOT/'reports/539-adjacent-source.json') if r['draw_date'] <= '2026-12-24']
    draws.sort(key=lambda r: r['draw_date'])
    sources = read(REPORT/'trends/rank-snapshots.json')
    table = hit_rows(draws, sources, 'counts')
    rows = {row['date']: row for row in table['rows']}
    assert not table['missing_rows']
    assert sum(table['totals']) == 150
    for day, total in zip(['11-20', '11-21', '11-23', '11-24', '11-25'], [158, 156, 152, 207, 249]):
        item = original_rankings(REPORT/'archive'/('2026-'+day+'.pdf'))
        assert sum(item['counts_by_ball']) == total
        assert item['counts'] == sources[item['cutoff']]['counts']
        assert rows['2026-'+day]['origin'] == 'recounted_pdf'
    assert rows['2026-12-01']['origin'] == 'replayed_report'
    assert rows['2026-12-01']['positions'] == [1, 17, 18, 20, 32]
    assert rows['2026-12-22']['source_cutoff'] == '2026-12-21'
    # The 17-row handwritten example starts on December 5.
    assert [r['positions'] for r in table['rows'][-17:]] == [
        [4,6,9,12,19], [6,15,23,30,37], [4,14,26,30,32], [1,3,9,17,25],
        [1,13,19,26,33], [10,16,24,34,36], [6,7,9,12,39], [5,6,7,12,29],
        [6,9,16,17,21], [13,15,16,18,26], [3,10,15,25,29], [7,15,18,29,37],
        [7,15,21,29,39], [3,7,11,16,31], [3,5,8,12,27], [12,21,29,32,39],
        [2,18,23,25,27],
    ]
    freq = hit_rows(draws, sources, 'frequency')
    assert freq['rows'][-4]['positions_by_ball'] == [16,27,33,39,17]
    for kind, data in [('frequency', freq), ('counts', table)]:
        for col, total in enumerate(data['totals']):
            hits = [row['cells'][col] for row in data['rows'] if row['cells'][col]]
            assert hits == list(range(1,total+1))
        for row in data['rows']:
            ranking = sources[row['source_cutoff']][kind]
            assert [ranking[pos-1] for pos in row['positions_by_ball']] == row['actual_numbers']


def test_december_25_counts_use_the_retained_morning_printout():
    # A later issue of the same day's report moved the first three winning balls.
    filename = 'download-originals/今彩539_A4總表_2026-12-25.pdf'
    printed = original_rankings(REPORT/'archive'/filename)
    sources = read(REPORT/'trends/rank-snapshots.json')
    source = sources['2026-12-24']
    assert printed['cutoff'] == '2026-12-24'
    assert source['source_pdf'] == filename
    assert source['counts'] == printed['counts']
    draws = [r for r in read(ROOT/'reports/539-adjacent-source.json') if r['draw_date'] <= '2026-12-25']
    table = hit_rows(draws, sources, 'counts')
    last = table['rows'][-1]
    assert last['date'] == '2026-12-25'
    assert last['positions'] == [10, 12, 15, 36, 39]
    assert dict(zip(last['actual_numbers'], last['positions_by_ball'])) == {
        4: 10, 6: 12, 19: 15, 34: 39, 36: 36,
    }
    assert sum(table['totals']) == 150


def test_draw_sequence_and_valid_balls():
    draws = list(reversed(read(ROOT/'docs/data/539-workbench.json')['draws'][:55]))
    validate_history(draws, draws[-1]['draw_date'])
    with pytest.raises(ValueError, match='sequence gap'):
        validate_history(draws[:-2]+draws[-1:], draws[-1]['draw_date'])
    with pytest.raises(ValueError, match='Invalid 539 draw'):
        hit_rows(draws[:-1]+[dict(draws[-1], numbers=[1,1,2,3,4])], {}, 'frequency')


def test_only_pending_rankings_refresh(tmp_path):
    draws = list(reversed(read(ROOT/'docs/data/539-workbench.json')['draws'][:55]))
    counts = list(range(1,40))
    sources = {draws[i]['draw_date']: {
        'cutoff':draws[i]['draw_date'], 'report_date':draws[i+1]['draw_date'],
        'frequency':frequency_ranking(draws[:i+1]), 'counts':counts}
        for i in range(len(draws)-31,len(draws)-1)}
    current = draws[-1]['draw_date']
    sources[current] = {'report_date':current, 'counts':counts}
    (tmp_path/'rank-snapshots.json').write_text(json.dumps(sources),encoding='utf-8')
    metadata = {'cutoff':draws[-1], 'report_date':current,
                'lastWindowSnapshot':[{'number':n} for n in frequency_ranking(draws)],
                'whole_report_number_counts':[{'number':n,'count':n} for n in reversed(counts)]}
    actual = collect_sources(tmp_path,draws,metadata,tmp_path)
    assert actual[current]['counts'] == counts[::-1]
    assert actual[draws[-2]['draw_date']]['counts'] == counts


def test_replay_rejects_mismatched_inputs():
    history = read(ROOT/'reports/539-adjacent-source.json')
    with pytest.raises(ValueError, match='Mismatched historical'):
        replay_counts(ROOT, '2026-12-01', '2026-11-30', history,
                      {'brief': {'source_draw_date': '2026-12-01'}})
