"""Refresh official local inputs and rebuild the daily report without publishing."""
from datetime import date, datetime
import json
import logging
from pathlib import Path
import subprocess
import sys
import ssl
import os
import truststore
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from scripts.daily539_report_data import draw_frequencies

ROOT = Path(__file__).resolve().parents[1]


def save(path, data):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def refresh_official():
    now = datetime.now(ZoneInfo('Asia/Taipei'))
    month = now.strftime('%Y-%m')
    previous = (now.replace(day=1).date().toordinal() - 1)
    start = date.fromordinal(previous).strftime('%Y-%m')
    url = ('https://api.taiwanlottery.com/TLCAPIWeB/Lottery/Daily539Result'
           f'?month={start}&endMonth={month}&pageNum=1&pageSize=500')
    with urlopen(Request(url, headers={'User-Agent': 'Numeris local report'}),
                 context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT), timeout=45) as response:
        result = json.load(response)
    rows = (result.get('content') or {}).get('daily539Res')
    if result.get('rtCode') != 0 or not rows:
        raise ValueError('Official API did not return valid draws')
    official = []
    for row in rows:
        numbers = sorted(int(n) for n in row['drawNumberSize'])
        day = str(row['lotteryDate']).split('T')[0]
        date.fromisoformat(day)
        issue = str(row['period'])
        if (len(numbers) != 5 or len(set(numbers)) != 5 or
                not all(1 <= n <= 39 for n in numbers) or
                len(issue) != 9 or not issue.isdigit() or day > now.date().isoformat()):
            raise ValueError('Invalid official draw; retained previous report')
        official.append(dict(draw_no=issue, draw_date=day, numbers=numbers, source_status='official'))
    path = ROOT / 'docs/data/daily539.json'
    payload = json.loads(path.read_text(encoding='utf-8-sig'))
    merged = {r['draw_no']: r for r in payload['draws']}
    merged.update({r['draw_no']: r for r in official})
    draws = sorted(merged.values(), key=lambda r: (r['draw_date'], r['draw_no']), reverse=True)[:200]
    if len(draws) != 200:
        raise ValueError('Expected 200 official source draws')
    work_path = ROOT / 'docs/data/539-workbench.json'
    workbench = json.loads(work_path.read_text(encoding='utf-8-sig'))
    history = {r['draw_no']: r for r in workbench['draws']}
    history.update({r['draw_no']: {k: r[k] for k in ('draw_no', 'draw_date', 'numbers')} for r in draws})
    history = sorted(history.values(), key=lambda r: (r['draw_date'], r['draw_no']), reverse=True)[:420]
    if len(history) != 420:
        raise ValueError('Expected 420 workbench draws')
    for a, b in zip(draws, history):
        if any(a[k] != b[k] for k in ('draw_no', 'draw_date', 'numbers')):
            raise ValueError('Official and workbench sources disagree')
    payload.update(draws=draws, draw_count=200, latest_draw_no=draws[0]['draw_no'],
                   latest_draw_date=draws[0]['draw_date'], generated_at=now.isoformat(),
                   source='台灣彩券官方資料')
    payload['frequencies'] = draw_frequencies(draws)
    workbench['draws'] = history
    save(work_path, workbench)
    save(path, payload)
    logging.info('Official source: %s %s', draws[0]['draw_no'], draws[0]['draw_date'])


def main():
    # Use Windows' trusted certificate store for official and California downloads.
    truststore.inject_into_ssl()
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format='%(asctime)s %(levelname)s %(message)s')
    offline = '--offline' in sys.argv or os.environ.get('NUMERIS_OFFLINE') == '1'
    if offline:
        os.environ['NUMERIS_OFFLINE'] = '1'
        from scripts.build_539_best_eight import read_source
        source = read_source()
        logging.info('Offline rebuild from saved official draws through %s %s',
                     source[0]['draw_no'], source[0]['draw_date'])
    else:
        refresh_official()
        brief = subprocess.run([sys.executable, '-m', 'scripts.update_539_aibrief_web'], cwd=ROOT)
        if brief.returncode:
            logging.warning('AI brief unavailable; keeping last valid article with its source date')
    for module in ('scripts.backtest_539_adjacent', 'scripts.backtest_539_adjacent_counts',
                   'scripts.export_539_workbench', 'scripts.build_539_combined'):
        subprocess.run([sys.executable, '-m', module], cwd=ROOT, check=True)
    for verifier in ('verify_539_adjacent.cjs', 'verify_539_adjacent_counts.cjs'):
        subprocess.run(['node', str(ROOT / 'scripts' / verifier)], cwd=ROOT, check=True)
    subprocess.run([sys.executable, '-c',
                    "import truststore,runpy;truststore.inject_into_ssl();"
                    "runpy.run_module('scripts.build_539_daily_report',run_name='__main__')"],
                   cwd=ROOT, check=True)
    logging.info('Local daily PDF and preview refreshed successfully')
    # Rebuild the six-month A4 sheet from the same refreshed history. A gap in the
    # official source raises inside make_sheet, so keep it non-fatal for the daily report.
    monthly = subprocess.run([sys.executable, '-m', 'scripts.build_539_monthly_sheet',
                              '--months', '6', '--publish'], cwd=ROOT)
    if monthly.returncode:
        logging.warning('Six-month sheet unavailable; keeping the last valid sheet')
    else:
        logging.info('Six-month draw sheet refreshed')


if __name__ == '__main__':
    if '--offline' in sys.argv:
        os.environ['NUMERIS_OFFLINE'] = '1'
    try:
        main()
    finally:
        # A 539 download or PDF failure must never skip the Lotto draw.
        options = ['--deliver-649'] if '--deliver-649' in sys.argv else []
        subprocess.run([sys.executable, '-m', 'scripts.update_649_local_report', *options],
                       cwd=ROOT, check=True)
    subprocess.run([sys.executable, '-m', 'scripts.verify_all_reports'], cwd=ROOT, check=True)
