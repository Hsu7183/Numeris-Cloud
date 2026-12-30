"""Exhaustively select three eight-ball sets from 308 Lotto 6/49 main-number draws."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import subprocess

from scripts.build_539_best_eight import ROOT, engine_digest, find_pwsh, source_digest

OUTPUT = ROOT / 'outputs/649-best-eight'
DESTINATION = ROOT / 'docs/data/649-best-eight.json'
CANDIDATES = math.comb(49, 8)


def read_source():
    history = json.loads((ROOT / 'docs/data/649-history.json').read_text(encoding='utf-8-sig'))
    rows = sorted(history['draws'], key=lambda row: row['draw_date'], reverse=True)
    if len(rows) < 308:
        raise ValueError('Lotto requires at least 308 official draws.')
    today = datetime.now(timezone(timedelta(hours=8))).date()
    source = []
    for row in rows:
        numbers, special = sorted(row['numbers']), row['special_numbers']
        issue, day = row['draw_no'], row['draw_date']
        if (date.fromisoformat(day) > today or row.get('source_status') != 'official'
                or len(numbers) != 6 or len(special) != 1 or len(set(numbers + special)) != 7
                or any(type(n) is not int or not 1 <= n <= 49 for n in numbers + special)
                or not issue.isascii() or not issue.isdigit() or len(issue) not in (8, 9)
                or int(issue[:-6]) != int(day[:4]) - 1911):
            raise ValueError('Invalid official Lotto draw.')
        source.append(dict(draw_no=issue, draw_date=day, numbers=numbers, special_numbers=special))
    if len({r['draw_no'] for r in source}) != len(source) or len({r['draw_date'] for r in source}) != len(source):
        raise ValueError('Duplicate Lotto draw.')
    for newer, older in zip(source, source[1:]):
        valid = (int(newer['draw_no']) == int(older['draw_no']) + 1 if newer['draw_date'][:4] == older['draw_date'][:4]
                 else int(newer['draw_date'][:4]) == int(older['draw_date'][:4]) + 1 and newer['draw_no'].endswith('000001'))
        if not valid:
            raise ValueError('Non-contiguous Lotto history.')
    official = json.loads((ROOT / 'docs/data/lotto649.json').read_text(encoding='utf-8-sig'))
    if official['latest_draw_no'] != source[0]['draw_no'] or official['latest_draw_date'] != source[0]['draw_date']:
        raise ValueError('Lotto official snapshot and history cutoff differ.')
    known = {r['draw_no']: r for r in source}
    for row in official['draws']:
        if known.get(row['draw_no']) != {k: row[k] for k in ('draw_no', 'draw_date', 'numbers', 'special_numbers')}:
            raise ValueError('Lotto official snapshot disagrees with history.')
    return source[:308]


def validate_result(payload, source):
    if (payload['source_draws'] != source or payload['source_sha256'] != source_digest(source)
            or payload['source_draw_count'] != 308 or payload['main_number_count'] != 6
            or payload['special_included'] is not False or not payload['search']['complete']
            or payload['search']['checked_candidates'] != CANDIDATES
            or payload['search']['number_count'] != 49 or payload['search']['selection_size'] != 8
            or sorted(g['target'] for g in payload['sets']) != [4, 5, 6]):
        raise ValueError('Lotto result source or complete-search proof is invalid.')
    for group in payload['sets']:
        numbers = group['numbers']
        if len(numbers) != 8 or len(set(numbers)) != 8 or numbers != sorted(numbers) or any(not 1 <= n <= 49 for n in numbers):
            raise ValueError('Invalid Lotto eight-ball selection.')
        histogram = Counter(len(set(numbers).intersection(row['numbers'])) for row in source)
        records = []
        for row in source:
            hits = [n for n in row['numbers'] if n in numbers]
            if len(hits) == group['target']:
                records.append({**row, 'hit_numbers': hits, 'hit_count': len(hits)})
        if (group['match_count'] != len(records) or group['records'] != records
                or group['exact_counts'] != [histogram[n] for n in range(7)] or group['optimal_tie_count'] < 1):
            raise ValueError('Lotto hit counts or periods disagree with raw main numbers.')


def build(*, force=False, threads=4):
    source = read_source()
    engine = hashlib.sha256((engine_digest() + Path(__file__).read_text(encoding='utf-8')).encode()).hexdigest()
    if not force and DESTINATION.exists():
        cached = json.loads(DESTINATION.read_text(encoding='utf-8-sig'))
        if cached.get('source_sha256') == source_digest(source) and cached.get('engine_sha256') == engine:
            validate_result(cached, source)
            print('[649 best eight] Current 308-draw result verified.')
            return cached
    pwsh = find_pwsh()
    if not pwsh:
        raise RuntimeError('PowerShell 7 is required for the exhaustive search.')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    input_path, result_path = OUTPUT / 'input.json', OUTPUT / 'run-result.json'
    input_path.write_text(json.dumps({'number_count': 49, 'draws': [[n-1 for n in r['numbers']] for r in source]}), encoding='utf-8')
    subprocess.run([pwsh, '-NoProfile', '-File', str(ROOT / 'scripts/search_539_best_eight.ps1'),
                    '-InputPath', str(input_path), '-OutputPath', str(result_path), '-Threads', str(threads)],
                   cwd=ROOT, check=True, timeout=300)
    result = json.loads(result_path.read_text(encoding='utf-8-sig'))
    if not result['Complete'] or result['CheckedCandidates'] != CANDIDATES:
        raise ValueError('Lotto exhaustive search did not finish.')
    groups = []
    for best in sorted(result['Sets'], key=lambda g: -g['Target']):
        numbers, target = best['Numbers'], best['Target']
        counts = Counter(len(set(numbers).intersection(r['numbers'])) for r in source)
        records = []
        for row in source:
            hits = [n for n in row['numbers'] if n in numbers]
            if len(hits) == target:
                records.append({**row, 'hit_numbers': hits, 'hit_count': len(hits)})
        if len(records) != best['MatchCount']:
            raise ValueError('Lotto independent count validation failed.')
        groups.append(dict(target=target, numbers=numbers, match_count=len(records),
                           optimal_tie_count=best['TiedOptima'], exact_counts=[counts[n] for n in range(7)], records=records))
    payload = dict(schema_version=1, game_code='TW_LOTTO649', main_number_count=6, special_included=False,
                   algorithm=result['Algorithm'], engine_sha256=engine, source_sha256=source_digest(source),
                   source_draw_count=308, source_draws=source, start_date=source[-1]['draw_date'],
                   end_date=source[0]['draw_date'], latest_draw_no=source[0]['draw_no'], sets=groups,
                   search=dict(complete=True, checked_candidates=CANDIDATES, number_count=49, selection_size=8,
                               objective='exact-main-hit-count', tie_break='ascending-number-lexicographic',
                               elapsed_ms=result['ElapsedMilliseconds']))
    validate_result(payload, source)
    DESTINATION.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({'game': '649', 'checked': CANDIDATES, 'groups': [{k:g[k] for k in ('target','numbers','exact_counts')} for g in groups]}))
    return payload


def export(payload):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / 'verified-result.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    balls = lambda ns: ' '.join(f'{n:02}' for n in ns)
    with (OUTPUT / 'best-eight-comparison.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['組別','8個號碼','中6碼期數','中5碼期數','中4碼期數','統計期數','起日','迄日'])
        for g in payload['sets']:
            writer.writerow([f"{g['target']}碼最多組",balls(g['numbers']),*[g['exact_counts'][k] for k in (6,5,4)],308,payload['start_date'],payload['end_date']])
    with (OUTPUT / 'best-eight-all-hits.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['組別','本組8碼','剛好命中主號數','命中期別','開獎日期','完整6主號','特別號','命中主號'])
        for g in payload['sets']:
            for count in (6,5,4):
                for row in payload['source_draws']:
                    hits = [n for n in row['numbers'] if n in g['numbers']]
                    if len(hits) == count:
                        writer.writerow([f"{g['target']}碼最多組",balls(g['numbers']),count,row['draw_no'],row['draw_date'],balls(row['numbers']),balls(row['special_numbers']),balls(hits)])
    docs = ROOT / 'docs'
    html = (docs / 'lotto649/649-best-eight.html').read_text(encoding='utf-8')
    html = html.replace('<link rel="stylesheet" href="../539-frequency-top8.css?v=14">', '<style>'+(docs/'539-frequency-top8.css').read_text(encoding='utf-8')+'</style>')
    for name in ('649-best-eight-core.js', '649-best-eight.js'):
        html = html.replace(f'<script src="{name}?v=2" defer></script>', '')
    official = json.loads((docs / 'data/lotto649.json').read_text(encoding='utf-8-sig'))
    snapshot = dict(optimized=payload, history=dict(draws=payload['source_draws']), official=official)
    scripts = (docs/'lotto649/649-best-eight-core.js').read_text(encoding='utf-8')
    scripts += '\nwindow.lotto649EightSnapshot='+json.dumps(snapshot, ensure_ascii=False)+';\n'
    scripts += (docs/'lotto649/649-best-eight.js').read_text(encoding='utf-8')
    html = html.replace('href="../index.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/"').replace('href="../539-frequency-top8.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/539-frequency-top8.html"')
    html = html.replace('</body>', '<script>'+scripts+'</script></body>')
    (OUTPUT/'index.html').write_text(html, encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--threads', type=int, default=4)
    options = parser.parse_args()
    export(build(force=options.force, threads=options.threads))
