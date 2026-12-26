import json
from datetime import date, datetime, timedelta

import httpx
import pytest

from scripts import export_lotto649_static as official
from scripts import lotto649_sync as sync

NOW = datetime(2026, 7, 21, 21, 45, tzinfo=sync.TAIPEI)


def draw(n):
    day = date(2026, 1, 1) + timedelta(days=n - 1)
    return official.official_draw(115000000 + n, day.isoformat(), [32, 13, 20, 9, 43, 7, 37])


def blocked(*_):
    request = httpx.Request("GET", "https://api.taiwanlottery.com/")
    httpx.Response(403, request=request).raise_for_status()


@pytest.fixture()
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(
        official, "load_json_yaml", lambda *_: {"taiwan": {"annual_first_year": 2026}}
    )
    monkeypatch.setattr(sync, "fetch_recent_draws", blocked)
    monkeypatch.setattr(sync, "fetch_latest_draw", blocked)
    data = tmp_path / "docs/data"
    data.mkdir(parents=True)
    (tmp_path / "reports").mkdir()
    rows = [draw(i) for i in range(200, 0, -1)]
    official.write_history(data / "649-history.json", rows)
    (data / "lotto649.json").write_text(json.dumps(official.make_payload(rows, NOW)))
    return tmp_path


def test_due_in_taiwan_before_and_after_result_publication():
    assert sync.due_date(NOW.replace(minute=29)) == "2026-07-17"
    assert sync.due_date(NOW.replace(minute=30)) == "2026-07-21"
    assert sync.due_date(NOW + timedelta(days=1)) == "2026-07-21"


def test_403_recover_missing_draws_and_preserve_special(root):
    rows = [draw(i) for i in range(202, 2, -1)]
    official.write_history(root / sync.RELAY, rows)
    result = sync.refresh(root, now=NOW)
    assert result["draws"] == rows
    assert result["draws"][0]["special_numbers"] == [37]
    history = json.loads((root / "docs/data/649-history.json").read_bytes())["draws"]
    assert history == [draw(i) for i in range(202, 0, -1)]
    assert sync.refresh(root, now=NOW + timedelta(hours=1)) == result


def test_cache_alone_does_not_pass_as_a_new_draw(root):
    before = {p: p.read_bytes() for p in root.rglob("*.json")}
    with pytest.raises(ValueError, match="pending"):
        sync.refresh(root, now=NOW)
    assert all(p.read_bytes() == content for p, content in before.items())
    result = sync.refresh(root, now=NOW, require_current=False)
    assert result["latest_draw_no"] == "115000200"


def test_latest_endpoint_chooses_lotto_and_accepts_extra_draw(root, monkeypatch):
    rows = [
        {
            "gameCode": 1121,
            "period": 115000201,
            "drawDate": "2026-07-20",
            "drawNumber": [32, 13, 20, 9, 43, 7],
        },
        {
            "gameCode": 5118,
            "period": 115000201,
            "drawDate": "2026-07-20T00:00:00",
            "drawNumber": [32, 13, 20, 9, 43, 7, 37],
        },
    ]
    monkeypatch.setattr(
        official,
        "load_json_yaml",
        lambda *_: {
            "taiwan": {"annual_first_year": 2026, "current_results_api": "https://example.org"}
        },
    )
    monkeypatch.setattr(
        official,
        "_get",
        lambda *_: httpx.Response(200, json={"content": {"todayLastNumber": rows}}),
    )
    monkeypatch.setattr(sync, "fetch_latest_draw", official.fetch_latest_draw)
    result = sync.refresh(root, now=NOW - timedelta(days=1))
    assert result["draws"][0] == draw(201)


def test_single_latest_result_never_masks_missing_intermediate_draw(root, monkeypatch):
    monkeypatch.setattr(sync, "fetch_latest_draw", lambda: draw(202))
    monkeypatch.setattr(official, "archive_draws", lambda *_: [])
    with pytest.raises(ValueError, match="Missing official Lotto"):
        sync.refresh(root, now=NOW)
    monkeypatch.setattr(official, "archive_draws", lambda *_: [draw(201)])
    assert sync.refresh(root, now=NOW)["draws"][:2] == [draw(202), draw(201)]


def test_stale_delivery_cannot_roll_back_or_replace_live_draws(root, monkeypatch):
    recent = [draw(i) for i in range(202, 2, -1)]
    monkeypatch.setattr(sync, "fetch_recent_draws", lambda *_: recent)
    old = [draw(i) for i in range(200, 0, -1)]
    official.write_history(root / sync.RELAY, old)
    assert sync.refresh(root, now=NOW)["draws"] == recent
    old[0]["special_numbers"] = [5]
    official.write_history(root / sync.RELAY, old)
    with pytest.raises(ValueError, match="Conflicting"):
        sync.refresh(root, now=NOW)


def test_year_boundary_extra_draws_and_future_dates():
    prev = {**draw(117), "draw_date": "2026-12-31"}
    new = {**draw(1), "draw_date": "2027-01-01", "draw_no": "116000001"}
    sync.validate_sequence([new, prev], date(2027, 1, 1))
    with pytest.raises(ValueError, match="Invalid official"):
        sync.validate_sequence([new, prev], date(2026, 12, 31))
    with pytest.raises(ValueError, match="Missing Lotto"):
        sync.validate_sequence([{**new, "draw_no": "116000002"}, prev], date(2027, 1, 1))
