"""Preserve pre-draw first-panel numbers and rank their 308-draw occurrences."""
from collections import Counter
from datetime import date
import json
from pathlib import Path
from hashlib import sha256


def calculate(draws, cutoff, *, ball_count, main_count, periods=308):
    return summarize(replay(draws, cutoff, ball_count=ball_count, main_count=main_count, periods=periods))


def replay(draws, cutoff, *, ball_count, main_count, periods=308, window=18):
    """Freeze each preceding window's ranks before looking at its target draw."""
    rows = sorted(draws, key=lambda row: (row['draw_date'], row['draw_no']))[-(periods + window):]
    if len(rows) != periods + window:
        raise ValueError(f'Per-draw first panels require {periods + window} draws including warmup')
    if any(rows[-1][k] != cutoff[k] for k in ('draw_no', 'draw_date', 'numbers')):
        raise ValueError('Per-draw first panels and report cutoff disagree')
    if len({row['draw_no'] for row in rows}) != len(rows) or len({row['draw_date'] for row in rows}) != len(rows):
        raise ValueError('Duplicate period in first-panel replay')
    source = []
    for row in rows:
        date.fromisoformat(row['draw_date'])
        numbers = row['numbers']
        if (len(numbers) != main_count or len(set(numbers)) != main_count
                or any(type(n) is not int or not 1 <= n <= ball_count for n in numbers)):
            raise ValueError('Invalid main numbers in first-panel replay')
        source.append({k: row[k] for k in ('draw_no', 'draw_date', 'numbers')})
        if main_count == 6:
            special = row.get('special_numbers', [])
            if len(special) != 1 or special[0] in numbers or not 1 <= special[0] <= ball_count:
                raise ValueError('Invalid separate special number')
            source[-1]['special_numbers'] = special
    records = []
    for end in range(window, len(rows)):
        previous = rows[end - window:end]
        counts = Counter(n for row in previous for n in row['numbers'])
        gaps = {n: next((i for i, row in enumerate(reversed(previous)) if n in row['numbers']), window + 1)
                for n in range(1, ball_count + 1)}
        ordered = sorted(gaps, key=lambda n: (-counts[n], -gaps[n], n))
        cells = [{'rank': i + 1, 'number': n, 'frequency': counts[n], 'gap': gaps[n]}
                 for i, n in enumerate(ordered)]
        target = rows[end]
        records.append({'draw_no': target['draw_no'], 'draw_date': target['draw_date'],
                        'numbers': target['numbers'], 'special_numbers': target.get('special_numbers', []),
                        'cutoff_no': previous[-1]['draw_no'], 'cutoff_date': previous[-1]['draw_date'],
                        'window_start': previous[0]['draw_date'], 'cells': cells})
    records.reverse()
    return {'schema_version': 1, 'mode': 'pre_draw_first_panel', 'draw_count': periods,
            'window': window, 'ball_count': ball_count, 'main_number_count': main_count,
            'start_date': records[-1]['draw_date'], 'end_date': records[0]['draw_date'],
            'latest_draw_no': records[0]['draw_no'], 'future_data_used': False,
            'source_sha256': sha256(json.dumps(source, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
            'records': records}


def summarize(payload):
    rank_sets = [{cell['rank'] for cell in row['cells'] if cell['number'] in row['numbers']}
                 for row in payload['records']]
    counts = Counter(rank for ranks in rank_sets for rank in ranks)
    periods = payload['draw_count']
    items = []
    for rank in range(1, payload['ball_count'] + 1):
        gap = next((i for i, ranks in enumerate(rank_sets) if rank in ranks), periods)
        items.append({'rank': rank, 'frequency': counts[rank], 'gap': gap, 'gap_at_least': gap == periods})
    items.sort(key=lambda item: (-item['frequency'], item['rank']))
    return {'mode': 'pre_draw_watermark_statistics', 'draw_count': periods,
            'start_date': payload['start_date'], 'end_date': payload['end_date'],
            'latest_draw_no': payload['latest_draw_no'], 'window': payload['window'],
            'ball_count': payload['ball_count'], 'main_number_count': payload['main_number_count'],
            'special_number_included': False, 'source_sha256': payload['source_sha256'],
            'total_number_occurrences': sum(counts.values()), 'order': 'frequency_desc_original_rank_asc',
            'frequency_definition': '逐期先固定開獎前的第一格編號，再以當期獎號累計各原編號出現次數。',
            'gap_definition': '原編號目前連續未出現期數，最新期有出現為0；全窗未出現則標≥統計期數。',
            'items': items}


def verify_replay(directory, history, metadata, ball_count, main_count, title):
    payload = json.loads((directory / 'first-panel-replay.json').read_bytes())
    if (metadata.get('first_panel_replay') != {k: v for k, v in payload.items() if k not in ('records', 'statistics')}
            or metadata.get('first_panel_308') != payload.get('statistics')
            or payload['draw_count'] != 308 or payload['window'] != 18
            or payload['ball_count'] != ball_count or payload['main_number_count'] != main_count
            or payload['future_data_used'] is not False or len(payload['records']) != 308):
        raise ValueError(f'{title} 逐期第一格範圍或資料版本不符')
    rows = sorted(history, key=lambda row: (row['draw_date'], row['draw_no']))
    original_rank_sets = []
    for offset, record in enumerate(payload['records']):
        end = len(rows) - 1 - offset
        target, before = rows[end], rows[end - 18:end]
        if (len(before) != 18 or record['draw_no'] != target['draw_no']
                or record['draw_date'] != target['draw_date'] or record['numbers'] != target['numbers']
                or record['special_numbers'] != target.get('special_numbers', [])
                or record['cutoff_no'] != before[-1]['draw_no']
                or record['cutoff_date'] != before[-1]['draw_date']
                or record['window_start'] != before[0]['draw_date']
                or record['cutoff_date'] >= record['draw_date']):
            raise ValueError(f'{title} 逐期第一格混入當期或未來資料')
        frequencies = {n: sum(n in row['numbers'] for row in before) for n in range(1, ball_count + 1)}
        gaps = {n: next((i for i, row in enumerate(before[::-1]) if n in row['numbers']), 19)
                for n in frequencies}
        numbers = sorted(frequencies, key=lambda n: (-frequencies[n], -gaps[n], n))
        expected = [{'rank': i + 1, 'number': n, 'frequency': frequencies[n], 'gap': gaps[n]}
                    for i, n in enumerate(numbers)]
        if record['cells'] != expected:
            raise ValueError(f'{title} 第{record["draw_no"]}期原浮水印、球號或開獎前頻漏不符')
        original_rank_sets.append({cell['rank'] for cell in expected if cell['number'] in target['numbers']})
    expected_items = []
    for rank in range(1, ball_count + 1):
        count = sum(rank in ranks for ranks in original_rank_sets)
        gap = next((i for i, ranks in enumerate(original_rank_sets) if rank in ranks), 308)
        expected_items.append({'rank': rank, 'frequency': count, 'gap': gap, 'gap_at_least': gap == 308})
    expected_items.sort(key=lambda item: (-item['frequency'], item['rank']))
    print(f'{title} 逐期第一格：308期、{308 * ball_count}格，原編號與開獎前18期頻漏核對完成')
    return expected_items


def verify(root):
    """Independently recount history and check the numbers actually printed."""
    from pypdf import PdfReader

    root = Path(root)
    for folder, history_file, ball_count, main_count, title in (
            ('daily539', '539-workbench.json', 39, 5, '今彩539'),
            ('lotto649', '649-history.json', 49, 6, '大樂透')):
        directory = root / 'docs/reports' / folder
        metadata = json.loads((directory / 'latest.json').read_bytes())
        stats = metadata.get('first_panel_308')
        if not stats:
            raise ValueError(f'{title} 缺少第一格308期球號頻漏')
        history = json.loads((root / 'docs/data' / history_file).read_bytes())['draws']
        rows = sorted(history, key=lambda row: (row['draw_date'], row['draw_no']), reverse=True)[:308]
        if (len(rows) != 308 or stats['draw_count'] != 308
                or stats['start_date'] != rows[-1]['draw_date']
                or stats['end_date'] != rows[0]['draw_date']
                or stats['latest_draw_no'] != rows[0]['draw_no']
                or rows[0]['draw_no'] != metadata['cutoff']['draw_no']
                or stats['main_number_count'] != main_count
                or stats['special_number_included'] is not False):
            raise ValueError(f'{title} 第一格308期範圍或主號範圍不符')
        expected_items = verify_replay(directory, history, metadata, ball_count, main_count, title)
        if (stats.get('mode') != 'pre_draw_watermark_statistics' or stats['items'] != expected_items
                or stats['total_number_occurrences'] != 308 * main_count
                or sum(item['frequency'] for item in stats['items']) != 308 * main_count):
            raise ValueError(f'{title} 第一格統計後原編號或多到少排名不符')
        if metadata.get('a4_308'):
            from scripts.a4_numbered_308 import calculate as direct_308, verify_pdf
            direct = direct_308(history, metadata['cutoff'], balls=ball_count, picks=main_count,
                                adjacent_ranking=metadata['ranking'],
                                lower_statistics=stats if ball_count == 39 else None)
            if metadata['a4_308'] != direct or metadata['whole_report_number_counts'] != direct['counts']:
                raise ValueError(f'{title} 第6、7區308期統計或第8區原相鄰排名不符')
            verify_pdf(PdfReader(directory / 'latest.pdf').pages[0], direct)
            print(f'{title} 第6上／6下、7區：308期；第8區：原相鄰排名，全部統計與編號核對完成')
            continue
        frequency_labels = [str(item['frequency']) for item in stats['items']]
        page = PdfReader(directory / 'latest.pdf').pages[0]
        printed = {80.6: [], 89.1: []}
        watermark_rows = {37.88: [], 74.88: []}

        def visit(text, cm, tm, font, size):
            if abs(cm[0] - 1) > .00001 or abs(cm[3] - 1) > .00001:
                return
            top = float(page.mediabox.height) - tm[5]
            for baseline in watermark_rows:
                if text.strip() and abs(size - 6.8) < .001 and abs(top - baseline) < .001:
                    watermark_rows[baseline].append((int(text.strip()), tm[4]))
            for baseline in printed:
                if text.strip() and abs(size - 6) < .001 and abs(top - baseline) < .001:
                    printed[baseline].append((text.strip(), tm[4]))

        page.extract_text(visitor_text=visit)
        cell_width = (float(page.mediabox.width) - 40) / ball_count
        for baseline, labels in watermark_rows.items():
            expected_ranks = list(range(1, ball_count + 1)) if baseline == 37.88 else [item['rank'] for item in stats['items']]
            if ([rank for rank, x in labels] != expected_ranks
                    or any(abs(x - (21 + i * cell_width)) > .001 for i, (rank, x) in enumerate(labels))):
                raise ValueError(f'{title} 第一格上、下兩區的原編號浮水印缺漏或未對齊')
        if printed[89.1]:
            raise ValueError(f'{title} 308期結果應只列一排次數')
        for baseline, expected in ((80.6, frequency_labels),):
            # Embedded font subsets may split a CJK prefix from its digits.
            cells = [''] * ball_count
            for text, x in printed[baseline]:
                column = int((x - 20) // cell_width)
                if not 0 <= column < ball_count:
                    raise ValueError(f'{title} PDF的308期數字超出第一格')
                cells[column] += text
            if cells != expected:
                raise ValueError(f'{title} PDF的308期數字沒有列在對應球號下方')
        print(f'{title} 第一格308期：{ball_count}個原編號，合計{308 * main_count}次，多到少排名與浮水印核對完成')
