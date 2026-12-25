import json
from datetime import date, timedelta

import httpx
import pytest

from app.core.exceptions import NumerisError
from scripts import export_daily539_static as export


@pytest.fixture
def cached(tmp_path, monkeypatch):
    path = tmp_path / 'daily539.json'
    end = date(2026, 10, 1)
    rows = [dict(draw_no=str(115000201-i), draw_date=(end-timedelta(days=i)).isoformat(),
                 numbers=[1, 2, 3, 4, 5], source_status='official') for i in range(200)]
    payload = dict(draws=rows, draw_count=200, generated_at='2026-10-01T23:00:00+08:00',
                   latest_draw_no=rows[0]['draw_no'], latest_draw_date=rows[0]['draw_date'])
    path.write_text(json.dumps(payload), encoding='utf-8')
    monkeypatch.setattr(export, 'OUTPUT_PATH', path)
    class Clock:
        @staticmethod
        def now(zone):
            from datetime import datetime
            return datetime(2026, 10, 2, 23, tzinfo=zone)
    monkeypatch.setattr(export, 'datetime', Clock)
    def empty(**kwargs):
        raise NumerisError('NO_DATA','No annual file')
    monkeypatch.setattr(export, 'recent_daily539_draws', empty)
    return payload


def test_empty_runner_uses_independent_api_and_updates_frequency(cached,monkeypatch):
    def latest(url):
        assert 'month=2026-09&endMonth=2026-10' in url
        record = {'period':115000202, 'lotteryDate':'2026-10-02T00:00:00',
                  'drawNumberAppear':[35, 10, 18, 8, 6]}
        return httpx.Response(200,json={'rtCode':0,'content':{'daily539Res':[record]}})
    monkeypatch.setattr(export,'_get',latest)
    result=export.export_payload()
    assert result['latest_draw_no']=='115000202'
    assert result['draws'][1:]==cached['draws'][:-1]
    assert sum(item['count'] for item in result['frequencies'])==1000
    assert result['draws'][0]['numbers']==[6,8,10,18,35]


def test_transport_failure_keeps_cutoff_and_original_timestamp(cached,monkeypatch):
    def offline(url):
        raise httpx.ConnectError('unreachable')
    monkeypatch.setattr(export,'_get',offline)
    assert export.export_payload()==cached
    cached['draws'][30]['draw_no']=cached['draws'][31]['draw_no']
    export.OUTPUT_PATH.write_text(json.dumps(cached),encoding='utf-8')
    with pytest.raises(ValueError, match='out-of-order'):
        export.export_payload()


def test_malformed_feed_is_not_treated_as_a_network_failure(cached,monkeypatch):
    monkeypatch.setattr(export,'_get',lambda url:httpx.Response(200,json={'rtCode':42}))
    with pytest.raises(ValueError,match='Unexpected official'):
        export.export_payload()
