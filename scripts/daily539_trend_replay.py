"""Recover 539 rankings without giving the calculator the draw being scored."""
from collections import Counter
from pathlib import Path
import json
import re
import shutil
import subprocess
import tempfile

from scripts.daily539_report_data import (
    cooccurrence_extremes, figure_nine, longest_omission, omission_groups, star_pairs,
    whole_report_counts,
)


def legacy_counts(text):
    """Count the ball entries actually printed on pre-ranking November sheets."""
    def numbers(s):
        return [int(n) for n in re.findall(r'(?<!\d)\d{2}(?!\d)', s)]

    # Each number is printed once in the score ranking and once in its matrix.
    matrix = numbers(text.split('*8\n')[-1].split('（2　4　5　7）')[0])
    if len(matrix) != 78 or Counter(matrix) != Counter({n: 2 for n in range(1, 40)}):
        raise ValueError('Unrecognized historical ranking matrix')
    entries = matrix.copy()
    panels, rest = text.split('隨機模擬資料\n')[1].split('星號對應球號｜依球號由小到大\n')
    # The panels changed from four rows, to a union, to rows + union + repeats.
    panel_numbers = [int(n) for n in re.findall(r'(?m)^ *(\d{2}) *$', panels)]
    stars, rest = rest.split(' 未再開出號碼', 1)
    star_numbers = [int(n) for n in re.findall(r'(?m)^ *(\d{2}) *$', stars)]
    if len(star_numbers) != 10 or not panel_numbers:
        raise ValueError('Missing historical strategy or star panel')
    entries += panel_numbers + star_numbers
    group_block, rest = rest.split('截至', 1)
    groups = re.findall(r'(?m)^ *\d{2}/\d{2}\n([^\n]*)', group_block)
    merged = re.search(r'共(\d+)碼：([^\n]+)', group_block)
    if len(groups) != 4 or not merged or len(numbers(merged[2])) != int(merged[1]):
        raise ValueError('Invalid historical date groups')
    for group in groups:
        entries += numbers(group)
    entries += numbers(merged[2])
    if '每日圖形9碼' in rest:
        figure = rest.split('每日圖形9碼', 1)[1].splitlines()[1:3]
        if len(numbers(' '.join(figure))) != 18:
            raise ValueError('Invalid historical figure entries')
        entries += numbers(' '.join(figure))
        entries += numbers(rest.split('AI快報也有提及')[1].split('來源')[0])
        for line in rest.splitlines():
            if line.startswith('近 ') and '期：' in line:
                entries += numbers(line.split('期：')[1])
            elif line.startswith('次數 ') and '／' in line:
                entries += numbers(line.split('／')[1])
            elif line.startswith('開出獎號：'):
                entries += numbers(line)
    if set(entries) != set(range(1, 40)):
        raise ValueError('Unexpected non-ball values')
    return Counter(entries)


def replay_counts(root, target, cutoff, history, inputs, *, include_groups=False):
    """Isolated report replay using only available inputs dated for this issue."""
    from scripts.daily539_blank_report import calculate_blank_summaries

    draws = sorted((r for r in history if r['draw_date'] <= cutoff),
                   key=lambda r: r['draw_date'], reverse=True)[:420]
    if len(draws) != 420 or draws[0]['draw_date'] != cutoff or cutoff >= target:
        raise ValueError(f'Incomplete preceding history for {target}')
    brief = inputs.get('brief')
    ca = inputs.get('california')
    if (brief and brief['source_draw_date'] != cutoff) or (ca and ca['draw_date'] != target):
        raise ValueError('Mismatched historical supplements')
    legacy = inputs.get('layout') == 'omissions-600'
    if not legacy and target < '2026-12-25':
        raise ValueError(f'Historical layout required for {target}')
    with tempfile.TemporaryDirectory(dir=root/'outputs') as tmp:
        sandbox = Path(tmp)
        for file in ['scripts/calculate_539_daily_report.cjs', 'docs/daily539_output.js',
                     'docs/workbench/539-sliding-window.html', 'docs/539-aibrief.js',
                     'docs/539-aibrief.css', 'docs/539-overdue.js', 'docs/app.js',
                     'docs/styles.css', 'docs/daily539.html', 'docs/handwritten-539-grid.css',
                     'docs/handwritten-539-grid.js', 'docs/handwritten-539-grid.html',
                     'docs/handwritten-539-overlay.js', 'docs/handwritten-539-overlay.html']:
            (sandbox/file).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(root/file, sandbox/file)
        folder = sandbox/'docs/data'
        folder.mkdir()
        payload = dict(draws=draws[:200], latest_draw_date=cutoff,
                       latest_draw_no=draws[0]['draw_no'], draw_count=200)
        for filename, value in {
            'daily539': payload, '539-workbench': {'draws': draws},
            '539-aibrief': brief or {'source_draw_date': cutoff, 'mentioned_numbers': []},
            '539-aibrief-status': {'ok': bool(brief)},
        }.items():
            (folder/(filename+'.json')).write_text(json.dumps(value), encoding='utf-8')
        cmd = ['node', 'scripts/calculate_539_daily_report.cjs', '--date='+target]
        if legacy:
            cmd.append('--legacy-600')
        data = json.loads(subprocess.check_output(cmd, cwd=sandbox))
        summaries = calculate_blank_summaries(sandbox, include_ai=True)
    longest, pairs = [], []
    if not legacy:
        longest = longest_omission(draws, cutoff)
        co = cooccurrence_extremes(draws)
        pairs = co['high'] + co['low']
    figure = figure_nine(data['ranking'])
    report = whole_report_counts(data, [], figure,
                                 summaries['blank_summaries'], summaries['ai_brief'],
                                 {'draw': ca}, omission_groups(draws, cutoff), longest, pairs)
    counts = {item['number']: item['count'] for item in report}
    if not include_groups:
        return counts
    groups = [sorted({n for group in data[kind] for n in group['numbers']})
              for kind in ('sim', 'real')]
    groups.extend([[n for n, _ in star_pairs(data['ranking'])],
                   [item['number'] for item in (longest or longest_omission(draws, cutoff))],
                   figure['sorted_numbers']])
    return counts, groups


def replay_inputs(root, target, cutoff):
    """Use a saved brief for this cutoff only. Never substitute a later article."""
    docs = root/'docs'
    archived = docs/'reports/daily539/trends/replays'/(target+'.json')
    if archived.is_file():
        return json.loads(archived.read_text(encoding='utf-8'))
    inputs = {}
    brief_file = docs/'data/539-aibrief.json'
    if brief_file.is_file():
        brief = json.loads(brief_file.read_text(encoding='utf-8'))
        if brief['source_draw_date'] == cutoff:
            inputs['brief'] = brief
    ca_file = docs/'data/california-daily.json'
    if ca_file.is_file():
        record = json.loads(ca_file.read_text(encoding='utf-8'))['draws'].get(target)
        if record:
            inputs['california'] = record
    return inputs
