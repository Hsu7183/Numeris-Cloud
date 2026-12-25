"""Lotto 6/49 trends scored against the last pre-draw report for each draw."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from scripts.daily539_report_data import figure_nine, omission_groups, whole_report_counts
from scripts.report_trends import (
    LOTTO649, export_trends, frequency_ranking, original_rankings, put_counts, validate_history,
)


def replay_counts(root, prior, target, brief):
    """Reproduce the original calculator and browser grids with a sealed 200-draw input."""
    from scripts.daily539_blank_report import calculate_blank_summaries

    draws = list(reversed(prior[-200:]))
    if len(draws) != 200 or any(row['draw_date'] >= target for row in draws):
        raise ValueError(f'Need 200 prior draws for {target}')
    cutoff = draws[0]['draw_date']
    if brief and (brief['source_draw_date'] != cutoff or brief['checked_at'][:10] >= target):
        raise ValueError(f'Brief does not belong to the pre-draw sheet for {target}')
    payload = dict(draws=draws, latest_draw_date=cutoff, latest_draw_no=draws[0]['draw_no'],
                   draw_count=len(draws))
    with tempfile.TemporaryDirectory(dir=root/'outputs') as tmp:
        sandbox = Path(tmp)
        for name in ('scripts/calculate_649_daily_report.cjs', 'docs/workbench/649-sliding-window.html',
                     'docs/lotto649/lotto649_output.js', 'docs/lotto649/index.html',
                     'docs/lotto649/app.js', 'docs/lotto649/styles.css', 'docs/lotto649/649-overdue.js',
                     'docs/lotto649/649-aibrief.js', 'docs/lotto649/649-aibrief.css',
                     'docs/lotto649/handwritten-649-grid.html', 'docs/lotto649/handwritten-649-grid.js',
                     'docs/lotto649/handwritten-649-grid.css', 'docs/lotto649/handwritten-649-overlay.html',
                     'docs/lotto649/handwritten-649-overlay.js'):
            (sandbox/name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(root/name, sandbox/name)
        folder = sandbox/'docs/data'
        folder.mkdir()
        for name, content in {
            'lotto649': payload, '649-history': {'draws': draws},
            '649-aibrief': brief or {'source_draw_date': cutoff, 'mentioned_numbers': []},
            '649-aibrief-status': {'ok': bool(brief)},
        }.items():
            (folder/(name+'.json')).write_text(json.dumps(content), encoding='utf-8')
        data = json.loads(subprocess.check_output(['node', 'scripts/calculate_649_daily_report.cjs'],
                                                  cwd=sandbox))
        tables = calculate_blank_summaries(sandbox, include_ai=True, game='649')
    counts = whole_report_counts(data, [], figure_nine(data['ranking']), tables['blank_summaries'],
                                 tables['ai_brief'], {'draw': None}, omission_groups(draws, cutoff, 49),
                                 ball_count=49)
    return {item['number']: item['count'] for item in counts}


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def archived_sheet(archive, cutoff, target):
    """Prefer the saved pre-draw PDF over a same-day archive replaced after the draw."""
    pending = archive/'preceding'/(cutoff+'.pdf')
    candidates = [pending] if pending.is_file() else []
    candidates.extend(sorted((p for p in archive.glob('*.pdf') if cutoff <= p.stem <= target),
                             reverse=True))
    for path in candidates:
        item = original_rankings(path, LOTTO649)
        if item and item['cutoff'] == cutoff and cutoff <= item['report_date'] <= target:
            if not item['frequency'] or not item['counts']:
                raise ValueError(f'Incomplete ranking strips in {path}')
            item['source_pdf'] = path.relative_to(archive).as_posix()
            return item
    return None


def collect_sources(root, history, metadata, directory):
    current = metadata['cutoff']['draw_date']
    validate_history(history, current, required=230)
    for row in history[-230:]:
        numbers = row['numbers'] + row['special_numbers']
        if (row.get('source_status') != 'official' or len(row['numbers']) != 6 or
                len(numbers) != 7 or len(set(numbers)) != 7 or
                any(type(n) is not int or not 1 <= n <= 49 for n in numbers)):
            raise ValueError(f"Invalid official Lotto draw {row['draw_no']}")
    if metadata['cutoff'] != history[-1] or metadata['special_number_included_in_statistics']:
        raise ValueError('Lotto report disagrees with official main-number data')
    cache = directory/'rank-snapshots.json'
    saved = read_json(cache) if cache.is_file() else {}
    briefs_path = directory/'replay-briefs.json'
    briefs = read_json(briefs_path) if briefs_path.is_file() else {}
    archive = directory.parent/'archive'
    sources = {}
    for i in range(len(history)-30, len(history)):
        cutoff, target = history[i-1]['draw_date'], history[i]['draw_date']
        expected = frequency_ranking(history[:i], game=LOTTO649)
        item = archived_sheet(archive, cutoff, target)
        if item:
            if item['frequency'] != expected:
                raise ValueError(f'Frequency strip disagrees with preceding 18 draws for {target}')
        else:
            brief = briefs.get(cutoff)
            commit = brief['commit'] if brief else None
            inputs = json.dumps([history[i-200:i], brief], sort_keys=True).encode('utf-8')
            fingerprint = hashlib.sha256(inputs).hexdigest()
            prior = saved.get(cutoff, {})
            if prior.get('source_pdf'):
                raise ValueError(f'Missing archived pre-draw sheet for {target}')
            if (prior.get('counts_origin') == 'replayed_report' and prior.get('cutoff') == cutoff
                    and prior['report_date'] == target and prior.get('brief_commit') == commit
                    and prior.get('frequency') == expected and prior.get('inputs_sha256') == fingerprint):
                values = dict(enumerate(prior['counts_by_ball'], 1))
            else:
                values = replay_counts(root, history[:i], target, brief)
            item = dict(cutoff=cutoff, report_date=target, source_pdf=None, brief_commit=commit,
                        inputs_sha256=fingerprint,
                        frequency=expected, frequency_origin='recalculated_from_preceding_draws',
                        frequency_note='依前 18 期主號回推',
                        counts_note='依開獎前資料重建原表，' + (
                            '已計入同期 AI 快報' if brief else '缺少同期 AI 快報，未計入該項'))
            put_counts(item, values, 'replayed_report', LOTTO649)
        sources[cutoff] = item

    # Rebuild only the unscored sheet when a new daily report arrives between draws.
    report_date = metadata['report_date']
    if report_date < max(current, saved.get(current, {}).get('report_date', '')):
        raise ValueError('Refusing to replace a newer pre-draw sheet')
    pending = dict(cutoff=current, report_date=report_date, source_pdf='preceding/'+current+'.pdf',
                   frequency=frequency_ranking(history, game=LOTTO649))
    counts = metadata['whole_report_number_counts']
    put_counts(pending, {b['number']: b['count'] for b in counts}, 'original_pdf', LOTTO649)
    if (pending['frequency'] != [b['number'] for b in metadata['lastWindowSnapshot']] or
            pending['counts'] != [b['number'] for b in counts]):
        raise ValueError('Incorrect frequency or count ordering in current Lotto report')
    sources[current] = pending
    return sources


def build_trend_reports(root, metadata, original_pdf=None):
    directory = root/'docs/reports/lotto649/trends'
    directory.mkdir(parents=True, exist_ok=True)
    (root/'outputs').mkdir(exist_ok=True)
    history = list(reversed(read_json(root/'docs/data/649-history.json')['draws']))
    sources = collect_sources(root, history, metadata, directory)
    return export_trends(root, metadata, directory, history, sources, game=LOTTO649,
                         original_pdf=original_pdf)
