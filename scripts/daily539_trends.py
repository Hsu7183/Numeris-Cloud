"""Select original and historical sources for the Daily 539 trend reports."""
import json
import re

from scripts.daily539_trend_replay import replay_counts, replay_inputs
from scripts.report_trends import (
    export_trends, frequency_ranking, hit_rows, original_rankings, put_counts, validate_history,
)


def collect_sources(root, draws, metadata, directory):
    cache = directory / 'rank-snapshots.json'
    sources = json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
    history = sorted(draws, key=lambda row: row['draw_date'])
    current = metadata['cutoff']['draw_date']
    validate_history(history, current)
    targets = {history[i-1]['draw_date']: history[i]['draw_date']
               for i in range(len(history)-30, len(history))}
    archive = root/'docs/reports/daily539/archive'
    candidates = {}
    unresolved = {d for d, target in targets.items()
                  if not (sources.get(d, {}).get('counts') and sources[d].get('frequency')
                          and sources[d].get('cutoff') == d and d <= sources[d]['report_date'] <= target)}
    # Explicitly retained printouts take precedence over nightly regenerations.
    # A Sunday printout can be the original used for Monday's draw.
    for priority, folder in enumerate((archive, archive/'preceding', archive/'download-originals')):
        for path in sorted(folder.glob('*.pdf')):
            stamp = re.search(r'\d{4}-\d{2}-\d{2}', path.stem)
            if not stamp or not min(targets) <= stamp[0] <= current:
                continue
            if priority < 2 and not any(day <= stamp[0] <= targets[day] for day in unresolved):
                continue
            item = original_rankings(path)
            if not item or item['cutoff'] not in targets:
                continue
            day = item['cutoff']
            if not day <= item['report_date'] <= targets[day]:
                continue
            if priority and not (item['frequency'] and item['counts']):
                continue
            item['source_pdf'] = path.relative_to(archive).as_posix()
            key = (priority, item['report_date'])
            if day not in candidates or key > candidates[day][0]:
                candidates[day] = (key, item)

    for index in range(len(history)-30, len(history)):
        cutoff = history[index-1]['draw_date']
        target = targets[cutoff]
        item = sources.get(cutoff, {})
        if item and (item.get('cutoff') != cutoff or not cutoff <= item['report_date'] <= target):
            item = {}
        candidate = candidates.get(cutoff)
        if candidate and (candidate[0][0] == 2 or cutoff in unresolved):
            item = candidate[1]
        if not item.get('counts'):
            inputs = replay_inputs(root, target, cutoff)
            records = json.loads((root/'reports/539-adjacent-source.json').read_text(encoding='utf-8'))
            prior = {r['draw_date']: r for r in records if r['draw_date'] <= cutoff}
            prior.update({r['draw_date']: r for r in history[:index]})
            values, groups = replay_counts(root, target, cutoff, prior.values(), inputs,
                                           include_groups=True)
            item = {'cutoff': cutoff, 'report_date': target, 'source_pdf': None,
                    'five_groups': groups}
            put_counts(item, values, 'replayed_report')
            absent = [label for key, label in [('brief', 'AI快報'), ('california', '加州天天樂')]
                      if not inputs.get(key)]
            item['counts_note'] = '依前一期資料重建原表' + ('，未計入缺少的' + '、'.join(absent) if absent else '')
        if item.get('counts_origin') == 'recounted_pdf':
            item['counts_note'] = '舊版沒有次數列，依原表實際列出的球號重新計數'
        if 'counts_by_ball' in item:
            values = item['counts_by_ball']
            if len(values) != 39 or sorted(range(1, 40), key=lambda n: (-values[n-1], n)) != item['counts']:
                raise ValueError(f'Inconsistent reconstructed ranking for {target}')
        gap_first = item.get('frequency_order') == 'gap_first'
        expected = frequency_ranking(history[:index], gap_first=gap_first, window=item.get('frequency_window', 18))
        if not item.get('frequency'):
            item['frequency'] = expected
            item['frequency_origin'] = 'recalculated_from_preceding_draws'
            item['frequency_note'] = '由前18期開獎資料重算'
        elif expected != item['frequency']:
            raise ValueError(f'Frequency ranking disagrees with prior 18 draws for {target}')
        if gap_first:
            item['frequency_note'] = '依當日原表，先比漏期、再比頻率'
        sources[cutoff] = item

    # Only the not-yet-scored snapshot can change. Replace a post-draw evening
    # baseline with the following day's actual sheet as its inputs arrive.
    pending = {
        'cutoff': current, 'report_date': metadata['report_date'],
        'source_pdf': 'preceding/' + current + '.pdf',
        'frequency_window': 308 if metadata.get('a4_308') else 18,
        'frequency': [x['number'] for x in metadata.get('a4_308', {}).get('frequency', metadata['lastWindowSnapshot'])],
        'counts': [x['number'] for x in metadata['whole_report_number_counts']],
    }
    if pending['frequency'] != frequency_ranking(history, window=pending['frequency_window']):
        raise ValueError('Current frequency ranking disagrees with official draws')
    if (len(pending['counts']) != 39 or set(pending['counts']) != set(range(1, 40)) or
            metadata['whole_report_number_counts'] != sorted(metadata['whole_report_number_counts'],
                                                             key=lambda x: (-x['count'], x['number']))):
        raise ValueError('Invalid current count ranking')
    if pending['report_date'] < sources.get(current, {}).get('report_date', ''):
        raise ValueError('Refusing to roll back the pending original report')
    sources[current] = pending
    return sources


def build_trend_reports(root, metadata):
    directory=root/'docs/reports/daily539/trends';directory.mkdir(parents=True,exist_ok=True)
    (root/'outputs').mkdir(exist_ok=True)
    draws=json.loads((root/'docs/data/539-workbench.json').read_text(encoding='utf-8'))['draws']
    sources=collect_sources(root,draws,metadata,directory)
    return export_trends(root, metadata, directory, draws, sources)
