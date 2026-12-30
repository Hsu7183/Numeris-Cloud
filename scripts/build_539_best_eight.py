"""Exhaustively select three independent eight-ball sets from the latest 308 draws."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
from collections import Counter
from datetime import date

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'outputs/539-frequency-top8/optimized'
DESTINATION = ROOT / 'docs/data/539-best-eight.json'
ALGORITHM = 'exhaustive-bitslice-v1'


def read_source() -> list[dict]:
    history = json.loads((ROOT / 'docs/data/539-workbench.json').read_text(encoding='utf-8-sig'))
    rows = sorted(history['draws'], key=lambda row: row['draw_date'], reverse=True)
    if len(rows) < 308:
        raise ValueError('At least 308 draws are required.')
    source = []
    for row in rows:
        numbers = sorted(row['numbers'])
        date.fromisoformat(row['draw_date'])
        if (len(numbers) != 5 or len(set(numbers)) != 5 or
                any(type(n) is not int or not 1 <= n <= 39 for n in numbers) or
                len(row['draw_no']) != 9 or not row['draw_no'].isdigit()):
            raise ValueError('Invalid draw.')
        source.append({'draw_no': row['draw_no'], 'draw_date': row['draw_date'], 'numbers': numbers})
    if len({row['draw_no'] for row in source}) != len(source) or len({row['draw_date'] for row in source}) != len(source):
        raise ValueError('Duplicate draw.')
    for newer, older in zip(source, source[1:]):
        if newer['draw_date'][:4] == older['draw_date'][:4]:
            valid = int(newer['draw_no']) == int(older['draw_no']) + 1
        else:
            valid = int(newer['draw_date'][:4]) == int(older['draw_date'][:4]) + 1 and newer['draw_no'].endswith('000001')
        if not valid:
            raise ValueError('Non-contiguous draw history.')
    official = json.loads((ROOT / 'docs/data/daily539.json').read_text(encoding='utf-8-sig'))
    if official['latest_draw_no'] != source[0]['draw_no'] or official['latest_draw_date'] != source[0]['draw_date']:
        raise ValueError('Official and workbench cutoff differ.')
    known = {row['draw_no']: row for row in source}
    for row in official['draws']:
        if known.get(row['draw_no']) != {'draw_no': row['draw_no'], 'draw_date': row['draw_date'], 'numbers': sorted(row['numbers'])}:
            raise ValueError('Official and workbench numbers differ.')
    return source[:308]


def find_pwsh() -> str | None:
    found = shutil.which('pwsh')
    if found:
        return found
    candidate = Path(os.environ.get('ProgramFiles', 'C:/Program Files')) / 'PowerShell/7/pwsh.exe'
    return str(candidate) if candidate.exists() else None


def source_digest(source: list[dict]) -> str:
    return hashlib.sha256(json.dumps(source, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def engine_digest() -> str:
    files = ['539_best_eight_search.cs', 'search_539_best_eight.ps1', 'build_539_best_eight.py']
    return hashlib.sha256(b''.join((ROOT / 'scripts' / name).read_bytes().replace(b'\r\n', b'\n') for name in files)).hexdigest()


def validate_result(payload: dict, source: list[dict]) -> None:
    if payload['source_draws'] != source or payload['source_sha256'] != source_digest(source):
        raise ValueError('Optimized results do not cover the current 308 draws.')
    search = payload['search']
    if not search['complete'] or search['checked_candidates'] != math.comb(39, 8):
        raise ValueError('Exhaustive search is incomplete.')
    if sorted(group['target'] for group in payload['sets']) != [3, 4, 5]:
        raise ValueError('Expected three independent objectives.')
    for group in payload['sets']:
        numbers = group['numbers']
        if len(numbers) != 8 or len(set(numbers)) != 8 or numbers != sorted(numbers) or any(not 1 <= n <= 39 for n in numbers):
            raise ValueError('Invalid eight-ball selection.')
        members = set(numbers)
        histogram = Counter(len(members.intersection(row['numbers'])) for row in source)
        expected = []
        for row in source:
            hits = [n for n in row['numbers'] if n in members]
            if len(hits) == group['target']:
                expected.append({**row, 'hit_numbers': hits, 'hit_count': len(hits)})
        if (group['match_count'] != len(expected) or group['records'] != expected or
                group['exact_counts'] != [histogram[n] for n in range(6)] or group['optimal_tie_count'] < 1):
            raise ValueError('Displayed counts or hit periods do not match the source.')


def build(*, force: bool = False, threads: int = 4) -> dict:
    source = read_source()
    fingerprint, engine = source_digest(source), engine_digest()
    if not force and DESTINATION.exists():
        cached = json.loads(DESTINATION.read_text(encoding='utf-8-sig'))
        if cached.get('source_sha256') == fingerprint and cached.get('engine_sha256') == engine:
            validate_result(cached, source)
            print('[539 best eight] Current 308-draw result already verified.')
            return cached
    pwsh = find_pwsh()
    if not pwsh:
        raise RuntimeError('PowerShell 7 (pwsh) is required for the exhaustive search.')
    OUTPUT.mkdir(parents=True, exist_ok=True)
    input_path, result_path = OUTPUT / 'input.json', OUTPUT / 'run-result.json'
    input_path.write_text(json.dumps({'number_count': 39, 'draws': [[n-1 for n in row['numbers']] for row in source]}), encoding='utf-8')
    subprocess.run([pwsh, '-NoProfile', '-File', str(ROOT / 'scripts/search_539_best_eight.ps1'),
                    '-InputPath', str(input_path), '-OutputPath', str(result_path), '-Threads', str(threads)],
                   check=True, timeout=300, cwd=ROOT)
    result = json.loads(result_path.read_text(encoding='utf-8-sig'))
    if not result['Complete'] or result['CheckedCandidates'] != math.comb(39,8):
        raise ValueError('The solver did not search every eight-ball candidate.')
    sets = []
    for best in sorted(result['Sets'], key=lambda row: -row['Target']):
        target, numbers = best['Target'], best['Numbers']
        members = set(numbers)
        histogram = Counter(len(members.intersection(row['numbers'])) for row in source)
        records = []
        for row in source:
            hits = [n for n in row['numbers'] if n in members]
            if len(hits) == target:
                records.append({**row, 'hit_numbers': hits, 'hit_count': len(hits)})
        if len(records) != best['MatchCount']:
            raise ValueError('Independent verification failed.')
        sets.append({'target': target, 'numbers': numbers, 'match_count': best['MatchCount'],
                     'optimal_tie_count': best['TiedOptima'], 'exact_counts': [histogram[n] for n in range(6)], 'records': records})
    payload = {'schema_version': 1, 'algorithm': ALGORITHM, 'engine_sha256': engine,
               'source_sha256': fingerprint, 'source_draw_count': 308, 'start_date': source[-1]['draw_date'],
               'end_date': source[0]['draw_date'], 'latest_draw_no': source[0]['draw_no'], 'source_draws': source,
               'search': {'complete': True, 'checked_candidates': result['CheckedCandidates'],
                          'number_count': 39, 'selection_size': 8, 'objective': 'exact-hit-count',
                          'tie_break': 'ascending-number-lexicographic', 'elapsed_ms': result['ElapsedMilliseconds']},
               'sets': sets}
    validate_result(payload, source)
    DESTINATION.write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    (OUTPUT / 'verified-result.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    with (OUTPUT / 'best-eight-summary.csv').open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.writer(stream)
        writer.writerow(['同一期剛好開出碼數', '最多同開的8個號碼', '最高期數', '同最高期數組數', '完整候選數'])
        for group in sets:
            writer.writerow([group['target'], ' '.join(f'{n:02}' for n in group['numbers']), group['match_count'], group['optimal_tie_count'], result['CheckedCandidates']])
    print(json.dumps({'checked': result['CheckedCandidates'], 'sets': [{k: group[k] for k in ['target','numbers','match_count','optimal_tie_count']} for group in sets]}))
    return payload


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--threads', type=int, default=4)
    args = parser.parse_args()
    build(force=args.force, threads=args.threads)
