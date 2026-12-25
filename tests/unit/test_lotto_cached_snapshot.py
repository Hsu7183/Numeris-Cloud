import json
from pathlib import Path
from datetime import date, timedelta
import pytest
from scripts.update_649_local_report import validated_cached_payload


def test_unavailable_upstream_can_keep_a_complete_official_snapshot(tmp_path):
    root=Path(__file__).resolve().parents[2]
    original=json.loads((root/'docs/data/lotto649.json').read_text(encoding='utf-8-sig'))
    path=tmp_path/'cached.json';path.write_text(json.dumps(original),encoding='utf-8')
    cutoff=date.fromisoformat(original['latest_draw_date'])
    assert validated_cached_payload(path,cutoff)['draws']==original['draws']
    original['draws'][0]['special_numbers']=[original['draws'][0]['numbers'][0]]
    path.write_text(json.dumps(original),encoding='utf-8')
    with pytest.raises(ValueError,match='Invalid cached'):
        validated_cached_payload(path,cutoff)


def test_invalid_or_future_cache_is_never_silently_used(tmp_path):
    root=Path(__file__).resolve().parents[2]
    original=json.loads((root/'docs/data/lotto649.json').read_text(encoding='utf-8-sig'))
    cutoff=date.fromisoformat(original['latest_draw_date'])
    path=tmp_path/'cached.json';path.write_text(json.dumps(original),encoding='utf-8')
    with pytest.raises(ValueError,match='Invalid cached'):
        validated_cached_payload(path,cutoff-timedelta(days=1))
    original['draws']=original['draws'][:-1]
    path.write_text(json.dumps(original),encoding='utf-8')
    with pytest.raises(ValueError,match='incomplete'):
        validated_cached_payload(path,cutoff)
