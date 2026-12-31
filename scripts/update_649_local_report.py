"""Refresh official Lotto sources and rebuild the local daily A4 report."""
import json
import logging
from pathlib import Path
import subprocess
import sys
import os
import truststore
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
    from scripts.lotto649_sync import refresh
    offline = '--offline' in sys.argv or os.environ.get('NUMERIS_OFFLINE') == '1'
    if offline:
        os.environ['NUMERIS_OFFLINE'] = '1'
        validated_cached_payload(ROOT / 'docs/data/lotto649.json')
        from scripts.build_649_best_eight import read_source
        source = read_source()
        print('Offline Lotto rebuild through', source[0]['draw_no'], source[0]['draw_date'])
    else:
        refresh(ROOT)
    delivery_error = None
    if '--deliver-649' in sys.argv and not offline:
        from scripts.publish_lotto649_source import publish
        try:
            publish(validated_cached_payload(ROOT / 'docs/data/lotto649.json')['draws'])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            logging.error('Official Lotto delivery failed, continuing local report: %s', exc)
            delivery_error = exc
    if not offline:
        brief = subprocess.run([sys.executable, '-m', 'scripts.update_lotto649_aibrief'], cwd=ROOT)
        if brief.returncode:
            logging.warning('Lotto AI brief unavailable; retained the last valid dated source')
    subprocess.run([sys.executable, '-m', 'scripts.build_lotto649_pages'], cwd=ROOT, check=True)
    subprocess.run([sys.executable, '-m', 'scripts.build_649_best_eight'], cwd=ROOT, check=True)
    subprocess.run([sys.executable, '-m', 'scripts.build_649_daily_report'], cwd=ROOT, check=True)
    print('Local Lotto 6/49 daily A4 report refreshed successfully')
    if delivery_error:
        raise delivery_error


if __name__ == '__main__':
    main()
