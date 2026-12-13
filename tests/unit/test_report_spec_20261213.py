"""Regression cases for omission ranking and explicit AI brief ball mentions."""
import json
from pathlib import Path
import pytest
from scripts.daily539_report_data import number_gaps, longest_omission, whole_report_counts
from scripts.update_539_aibrief_web import parse as parse539
from scripts.update_lotto649_aibrief import parse as parse649


def article(text):
    return '<p>開獎更新日期：2026/12/11</p><div class="ai-brief">' + text + '本文僅為統計參考，不代表未來開獎結果。' * 10 + '</div>'


@pytest.mark.parametrize('parse', [parse539, parse649])
def test_explicit_and_bare_ball_lists(parse):
    text = '02、03號。號碼04與06。21,33,35三合組合。下降趨勢的如2、11、37。包括5, 6, 9, 17等。'
    assert parse(article(text))['mentioned_numbers'] == [2,3,4,5,6,9,11,17,21,33,35,37]


@pytest.mark.parametrize('parse', [parse539, parse649])
def test_quantities_dates_decimals_and_serial_numbers_are_not_balls(parse):
    text = '39號。建議18期。建議17 期。比如14.24%。例如2026-12-11。參考12/11。建議1. 請留意1113。'
    assert parse(article(text))['mentioned_numbers'] == [39]


def test_lotto_markdown_and_connecting_words():
    text = '可以考慮將**38, 48**這些數字納入參考。包括5, 6, 9, 17等。25或41號。'
    assert parse649(article(text))['mentioned_numbers'] == [5,6,9,17,25,38,41,48]


def test_omission_zero_never_seen_and_future_exclusion():
    rows = [{'draw_date': f'2026-12-{day:02}', 'numbers':[1,2,3,4,5]} for day in range(1,12)]
    rows.append({'draw_date':'2026-12-12','numbers':[6,7,8,9,10]})
    gaps = number_gaps(rows, '2026-12-11')
    assert gaps[1] == 0 and gaps[6] == 11 and gaps[39] == 11
    assert [x['number'] for x in longest_omission(rows,'2026-12-11',3)] == [6,7,8]
    assert len(number_gaps(rows,'2026-12-11',49)) == 49
    with pytest.raises(ValueError): number_gaps(rows,'2026-12-13')
    with pytest.raises(ValueError): number_gaps(rows,'2026-12-03')


def test_historical_omission_acceptance_table():
    root=Path(__file__).resolve().parents[2]
    rows=json.loads((root/'tests/fixtures/report539_20261211.json').read_text(encoding='utf-8'))
    actual=longest_omission(rows,'2026-12-11')
    assert [(x['number'],x['gap']) for x in actual] == [(3,18),(7,16),(24,15),(6,14),(4,11),(34,11),(15,10),(13,9),(16,9),(35,9),(20,7)]


def test_omission_panel_counts_each_displayed_entry_once():
    data={'lastWindowSnapshot': [], 'sim': [], 'real': [], 'ranking':[{'number':n} for n in range(1,40)]}
    args=(data, [], {'sorted_numbers':[], 'numbers':[]}, [], {'groups':[]}, {'draw':None})
    before={x['number']:x['count'] for x in whole_report_counts(*args)}
    after={x['number']:x['count'] for x in whole_report_counts(*args,longest_omission=[{'number':3,'gap':18},{'number':7,'gap':16}])}
    assert {n:after[n]-before[n] for n in before} == {n:int(n in (3,7)) for n in before}
