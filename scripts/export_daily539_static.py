from __future__ import annotations

import json
import httpx
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.api.draws import recent_daily539_draws
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import NumerisError
from app.core.paths import PROJECT_ROOT, ensure_directories
from app.services.bootstrap import initialize_catalog
from app.services.data_sources.official import _get, _update_taiwan
from app.services.bootstrap import load_json_yaml
from app.core.paths import CONFIG_DIR
from scripts.daily539_report_data import draw_frequencies


OUTPUT_PATH = PROJECT_ROOT / "docs" / "data" / "daily539.json"
TAIPEI = ZoneInfo("Asia/Taipei")


def prepare_database() -> None:
    ensure_directories()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        initialize_catalog(db)


def update_taiwan_draws() -> None:
    """Only the current year is needed for 200 daily draws in the Pages export."""
    with SessionLocal() as db:
        _update_taiwan(db, first_year_override=datetime.now().year)


def validate_draws(draws, today):
    if len(draws) != 200:
        raise ValueError("Expected 200 official 539 draws")
    previous = None
    for row in draws:
        day = date.fromisoformat(row["draw_date"])
        issue = str(row["draw_no"])
        values = row["numbers"]
        if (row.get("source_status") != "official" or day > today
                or len(issue) != 9 or not issue.isdecimal() or int(issue[:-6]) != day.year - 1911
                or len(values) != 5 or len(set(values)) != 5
                or any(type(n) is not int or not 1 <= n <= 39 for n in values)):
            raise ValueError(f"Invalid official 539 draw {issue}")
        if previous:
            newer_day, newer_issue = previous
            expected = int(issue[-6:]) + 1 if day.year == newer_day.year else 1
            if day >= newer_day or int(newer_issue[-6:]) != expected:
                raise ValueError(f"Missing or out-of-order 539 draw after {issue}")
        previous = day, issue


def export_payload() -> dict[str, object]:
    cached = json.loads(OUTPUT_PATH.read_text(encoding="utf-8-sig")) if OUTPUT_PATH.exists() else {}
    today = datetime.now(TAIPEI).date()
    try:
        with SessionLocal() as db:
            payload = recent_daily539_draws(limit=200, db=db)
    except NumerisError as exc:
        if exc.error_code != "NO_DATA" or not cached:
            raise
        # A fresh Actions runner can have no database rows after an annual CDN outage.
        validate_draws(cached["draws"], today)
        payload = cached.copy()
    sources = load_json_yaml(CONFIG_DIR / "sources.yaml")["taiwan"]
    start = today.replace(day=1) - timedelta(days=1)
    try:
        response = _get(
            f"{str(sources['current_results_api']).rstrip('/')}/Daily539Result"
            f"?month={start:%Y-%m}&endMonth={today:%Y-%m}&pageNum=1&pageSize=500"
        )
    except httpx.HTTPError as exc:
        print(f"::warning::539 API unavailable ({type(exc).__name__}). Checking saved official draws.")
        official_rows = []
    else:
        body = response.json()
        official_rows = (body.get("content") or {}).get("daily539Res")
        if body.get("rtCode") != 0 or not isinstance(official_rows, list):
            raise ValueError("Unexpected official 539 response")
    merged = {str(item["draw_no"]): item for item in cached.get("draws", [])}
    merged.update({str(item["draw_no"]): item for item in payload["draws"]})
    for row in official_rows:
        draw_no = str(row["period"])
        merged[draw_no] = {
            "draw_no": draw_no,
            "draw_date": str(row["lotteryDate"]).split("T", 1)[0],
            "numbers": sorted(int(value) for value in row["drawNumberAppear"][:5]),
            "source_status": "official",
        }
    draws = sorted(
        merged.values(),
        key=lambda item: (str(item["draw_date"]), str(item["draw_no"])),
        reverse=True,
    )[:200]
    validate_draws(draws, today)
    if not official_rows and draws == cached.get("draws"):
        if (cached.get("latest_draw_date") != draws[0]["draw_date"]
                or cached.get("latest_draw_no") != draws[0]["draw_no"]):
            raise ValueError("Cached 539 cutoff disagrees with its most recent draw")
        print(f"::warning::Keeping validated 539 data through {draws[0]['draw_date']}, no new results.")
        return cached
    payload["draws"] = draws
    payload["frequencies"] = draw_frequencies(draws)
    payload["draw_count"] = len(draws)
    payload["latest_draw_no"] = draws[0]["draw_no"]
    payload["latest_draw_date"] = draws[0]["draw_date"]
    payload["generated_at"] = datetime.now(TAIPEI).isoformat()
    payload["source"] = "台灣彩券官方資料"
    return payload


def main() -> int:
    print("[Numeris] Preparing the GitHub Pages dataset...")
    prepare_database()
    print("[Numeris] Downloading the latest Taiwan Lottery data...")
    try:
        update_taiwan_draws()
    except httpx.HTTPError:
        print("[Numeris] Annual source unavailable; checking local data plus monthly API.")
    payload = export_payload()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"[Numeris] Wrote {OUTPUT_PATH} with {payload['draw_count']} Daily 539 draws.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
