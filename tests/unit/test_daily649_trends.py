"""Verify each displayed Lotto rank against its pre-draw history and source."""
from collections import Counter
from itertools import combinations
from pathlib import Path

import pytest

from scripts.daily649_trends import archived_sheet, lotto_cooccurrence, read_json, replay_counts
from scripts.report_trends import LOTTO649, hit_rows, validate_history


ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT/'docs/reports/lotto649'
TRENDS = REPORT/'trends'


def test_pair_panel_uses_latest_528_official_main_draws_only():
    history = read_json(ROOT/'docs/data/649-history.json')['draws']
    for start in (0, 1):
        rows = history[start:]
        window = rows[:528]
        result = lotto_cooccurrence(rows, rows[0]['draw_date'])
        assert result['draw_count'] == 528
        assert (result['start_date'], result['end_date']) == (
            window[-1]['draw_date'], window[0]['draw_date'])
        assert result['probability'] == pytest.approx(6 * 5 / (49 * 48))
        counts = Counter(pair for row in window for pair in combinations(sorted(row['numbers']), 2))
        pairs = sorted(combinations(range(1, 50), 2), key=lambda p: (-counts[p], p))
        for name, expected in [('high', pairs[:3]), ('low', pairs[:-4:-1])]:
            assert [(tuple(p['numbers']), p['count']) for p in result[name]] == [
                (p, counts[p]) for p in expected]
        assert result['merged_numbers'] == sorted({n for p in pairs[:3] + pairs[-3:] for n in p})

    cutoff = history[0]['draw_date']
    with pytest.raises(ValueError, match='528 draws'):
        lotto_cooccurrence(history[:527], cutoff)
    with pytest.raises(ValueError, match='sequence gap'):
        lotto_cooccurrence(history[:350] + history[351:], cutoff)
    with pytest.raises(ValueError, match='Invalid official'):
        lotto_cooccurrence(history[:527] + [dict(history[527], source_status='unknown')], cutoff)


def test_all_displayed_draws_have_six_prior_ranks_and_independent_running_counts():
    history = read_json(ROOT/'docs/data/649-history.json')['draws'][::-1]
    data = read_json(TRENDS/'latest.json')
    sources = read_json(TRENDS/'rank-snapshots.json')
    validate_history(history, data['cutoff'], required=230)
    assert not data['special_number_included_in_statistics']
    assert all(len(data[k]['rows']) == 30 and not data[k]['missing_rows']
               for k in ('frequency', 'counts'))
    totals = {'frequency': [0]*49, 'counts': [0]*49}
    skipped = []
    for index, draw in enumerate(history[-30:]):
        end = len(history) - 30 + index
        cutoff = history[end-1]['draw_date']
        snapshot = sources[cutoff]
        assert cutoff <= snapshot['report_date'] <= draw['draw_date']
        window = history[end-18:end]
        frequency = Counter(n for row in window for n in row['numbers'])
        last = {n: i for i, row in enumerate(window) for n in row['numbers']}
        balls = range(1, 50)
        assert snapshot['frequency'] == sorted(balls, key=lambda n: (-frequency[n], last.get(n, -2), n))
        values = snapshot['counts_by_ball']
        assert snapshot['counts'] == sorted(balls, key=lambda n: (-values[n-1], n))
        if snapshot['source_pdf']:
            assert snapshot == archived_sheet(REPORT/'archive', cutoff, draw['draw_date'])
        else:
            assert snapshot['counts_origin'] == 'replayed_report'
            if snapshot['brief_commit']:
                brief = read_json(TRENDS/'replay-briefs.json')[cutoff]
                assert brief['commit'] == snapshot['brief_commit']
                assert cutoff <= brief['checked_at'][:10] < draw['draw_date']
            else:
                skipped.append(draw['draw_date'])
        for kind, running in totals.items():
            row = data[kind]['rows'][index]
            assert row['date'] == draw['draw_date'] and row['draw_no'] == draw['draw_no']
            assert row['source_cutoff'] == cutoff and row['actual_numbers'] == draw['numbers']
            ranking = snapshot[kind]
            assert [ranking[p-1] for p in row['positions_by_ball']] == draw['numbers']
            assert row['positions'] == sorted(row['positions_by_ball'])
            expected = [0]*49
            for j, number in enumerate(ranking):
                if number in draw['numbers']:
                    running[j] += 1
                    expected[j] = running[j]
            assert row['cells'] == expected and sum(bool(x) for x in expected) == 6
    assert skipped == data['counts']['replayed_without_brief']
    for kind, running in totals.items():
        assert running == data[kind]['totals'] and sum(running) == 180


def test_window_rolls_with_next_draw_and_special_is_excluded():
    history = read_json(ROOT/'docs/data/649-history.json')['draws'][::-1]
    sources = read_json(TRENDS/'rank-snapshots.json')
    current = history[-1]['draw_date']
    # A synthetic next draw tests use of the frozen pending rank, including position 49.
    for kind in ('frequency', 'counts'):
        ranking = sources[current][kind]
        future = dict(draw_date='9999-01-01', draw_no='999000001', numbers=ranking[-6:],
                      special_numbers=[ranking[0]])
        table = hit_rows(history+[future], sources, kind, game=LOTTO649)
        assert table['rows'][0]['date'] == history[-29]['draw_date']
        assert set(table['rows'][0]['cells']) == {0, 1}
        assert table['rows'][-1]['source_cutoff'] == current
        assert table['rows'][-1]['positions'] == list(range(44, 50))
        assert sum(table['totals']) == 180


def test_replay_rejects_target_draw_and_wrong_brief_before_running_calculator():
    history = read_json(ROOT/'docs/data/649-history.json')['draws'][::-1]
    target = history[-1]['draw_date']
    with pytest.raises(ValueError, match='200 prior'):
        replay_counts(ROOT, history, target, None)
    with pytest.raises(ValueError, match='Brief'):
        replay_counts(ROOT, history[:-1], target, {'source_draw_date': target})
    with pytest.raises(ValueError, match='sequence gap'):
        validate_history(history[:-2]+history[-1:], target, required=230)
