"""Refresh official Lotto sources and rebuild the local daily A4 report."""
import json
import logging
from pathlib import Path
import subprocess
import sys
import truststore
import httpx
from datetime import date, datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]


def validated_cached_payload(path, today=None):
    """Retain a complete official snapshot when its upstream API is unavailable."""
    payload = json.loads(path.read_text(encoding='utf-8-sig'))
    rows = payload.get('draws', [])
    today = today or datetime.now(ZoneInfo('Asia/Taipei')).date()
    if len(rows) != 200 or len({r['draw_no'] for r in rows}) != 200:
        raise ValueError('Cached official Lotto snapshot is incomplete')
    if len({r['draw_date'] for r in rows}) != 200:
        raise ValueError('Cached Lotto dates are not unique')
    if rows != sorted(rows, key=lambda r: (r['draw_date'], r['draw_no']), reverse=True):
        raise ValueError('Cached Lotto snapshot is not newest first')
    for row in rows:
        numbers, special = row.get('numbers', []), row.get('special_numbers', [])
        if (row.get('source_status') != 'official' or len(numbers) != 6 or len(special) != 1
                or len(set(numbers + special)) != 7
                or not all(type(n) is int and 1 <= n <= 49 for n in numbers + special)
                or date.fromisoformat(row['draw_date']) > today):
            raise ValueError('Invalid cached official Lotto draw')
    if (payload.get('latest_draw_date') != rows[0]['draw_date']
            or payload.get('latest_draw_no') != rows[0]['draw_no']):
        raise ValueError('Cached Lotto cutoff metadata disagrees')
    return payload


def main():
    truststore.inject_into_ssl()
    from scripts.export_lotto649_static import export_payload, write_history
    try:
        payload = export_payload()
    except httpx.HTTPError:
        payload = validated_cached_payload(ROOT / 'docs/data/lotto649.json',
                                           datetime.now(ZoneInfo('Asia/Taipei')).date())
        logging.warning('Official Lotto API unavailable; retained validated official data through %s',
                        payload['latest_draw_date'])
    history_path = ROOT / 'docs/data/649-history.json'
    history = json.loads(history_path.read_text(encoding='utf-8'))['draws']
    merged = {row['draw_no']: row for row in history}
    merged.update({row['draw_no']: row for row in payload['draws']})
    write_history(history_path, sorted(merged.values(), key=lambda r: (r['draw_date'], r['draw_no']), reverse=True))
    target = ROOT / 'docs/data/lotto649.json'
    pending = target.with_suffix('.tmp')
    pending.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    pending.replace(target)
    brief = subprocess.run([sys.executable, '-m', 'scripts.update_lotto649_aibrief'], cwd=ROOT)
    if brief.returncode:
        logging.warning('Lotto AI brief unavailable; retained the last valid dated source')
    subprocess.run([sys.executable, '-m', 'scripts.build_lotto649_pages'], cwd=ROOT, check=True)
    subprocess.run([sys.executable, '-m', 'scripts.build_649_daily_report'], cwd=ROOT, check=True)
    print('Local Lotto 6/49 daily A4 report refreshed successfully')


if __name__ == '__main__':
    main()
