"""Reconcile official Lotto results before replacing any published files."""

import json
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx

from scripts.daily539_report_data import DRAW_WEEKDAYS
from scripts.export_lotto649_static import (
    export_history,
    fetch_latest_draw,
    fetch_recent_draws,
    make_payload,
    official_draw,
    write_history,
)

RELAY = "reports/649-official-recent.json"
TAIPEI = ZoneInfo("Asia/Taipei")


def due_date(now):
    # The official latest-number page is updated at 21:30 Taipei time.
    day = now.date()
    if now.time() < time(21, 30):
        day -= timedelta(days=1)
    while day.weekday() not in DRAW_WEEKDAYS["TW_LOTTO649"]:
        day -= timedelta(days=1)
    return day.isoformat()


def validate_sequence(rows, today):
    """Rows are newest first. Accept additional draws and the annual issue reset."""
    previous = None
    for row in reversed(rows):
        issue, day = row["draw_no"], row["draw_date"]
        balls = row["numbers"] + row["special_numbers"]
        if (
            row != official_draw(issue, day, balls)
            or day > today.isoformat()
            or not issue.isascii()
            or not issue.isdecimal()
            or len(issue) not in (8, 9)
            or int(issue[:-6]) != int(day[:4]) - 1911
            or int(issue[-6:]) == 0
        ):
            raise ValueError(f"Invalid official draw {issue}")
        if previous:
            older = previous["draw_date"]
            if older >= day:
                raise ValueError(f"Duplicate or out-of-order date {day}")
            if older[:4] == day[:4]:
                adjacent = int(issue) == int(previous["draw_no"]) + 1
            else:
                adjacent = int(day[:4]) == int(older[:4]) + 1 and issue.endswith("000001")
            if not adjacent:
                raise ValueError(f"Missing Lotto periods before {issue}")
        previous = row


def read_official_feed(path, fetch):
    try:
        result = fetch()
    except httpx.HTTPError as exc:
        status = (
            exc.response.status_code
            if isinstance(exc, httpx.HTTPStatusError)
            else type(exc).__name__
        )
        print(f"::warning::Taiwan Lottery {path} unavailable ({status})")
        return []
    rows = result if isinstance(result, list) else [result] if result else []
    newest = rows[0]["draw_no"] if rows else "none"
    print(f"Taiwan Lottery {path}: {len(rows)} draw(s), newest {newest}")
    return rows


def refresh(root, *, require_current=True, now=None):
    now = now or datetime.now(TAIPEI)
    due = due_date(now)
    path = root / "docs/data/lotto649.json"
    history_path = path.with_name("649-history.json")
    relay = root / RELAY
    old = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    cached = old.get("draws", [])
    delivered = json.loads(relay.read_bytes())["draws"] if relay.exists() else []
    if relay.exists():
        if len(delivered) != 200:
            raise ValueError("Incomplete official Lotto delivery")
        validate_sequence(delivered, now.date())
        print(f"Local official delivery through {delivered[0]['draw_no']}")

    recent = read_official_feed("Lotto649Result", lambda: fetch_recent_draws(now))
    # Even on non-regular draw days, check for an extra draw if the history is behind.
    latest = []
    if (
        not recent
        or recent[0]["draw_date"] < due
        or (now.time() >= time(21, 30) and recent[0]["draw_date"] < now.date().isoformat())
    ):
        latest = read_official_feed("TodayLastNumber", fetch_latest_draw)

    # Never assume that a single latest draw also fills earlier missing periods.
    history = export_history([*cached, *delivered, *recent, *latest], history_path)
    validate_sequence(history, now.date())
    newest = history[0]
    cutoff = newest["draw_date"]
    if cutoff < due:
        message = f"Official Lotto draw pending: expected through {due}, available {cutoff}"
        if require_current:
            raise ValueError(message)
        print(f"::warning::{message}")
    source = next(
        (
            label
            for label, rows in (
                ("Lotto649Result", recent),
                ("TodayLastNumber", latest),
                ("local official delivery", delivered),
            )
            if rows and rows[0] == newest
        ),
        "previous official data",
    )
    print(f"Selected {source}: {newest['draw_no']} on {cutoff}; {len(history)} checked draws")
    payload = make_payload(history[:200], now)
    if old.get("draws") == payload["draws"] and old.get("generated_at"):
        payload["generated_at"] = old["generated_at"]
    write_history(history_path, history)
    if old == payload:
        return payload
    pending = path.with_suffix(".tmp")
    pending.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    pending.replace(path)
    return payload
