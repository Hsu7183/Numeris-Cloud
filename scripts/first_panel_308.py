"""Actual ball frequencies and current omissions for the A4 first panel."""
from collections import Counter
from datetime import date
import json
from pathlib import Path


def calculate(draws, cutoff, *, ball_count, main_count, periods=308):
    rows = sorted(draws, key=lambda row: (row['draw_date'], row['draw_no']), reverse=True)[:periods]
    if len(rows) != periods or periods < 1:
        raise ValueError(f'First-panel statistics require {periods} completed draws')
    if any(rows[0][key] != cutoff[key] for key in ('draw_no', 'draw_date', 'numbers')):
        raise ValueError('First-panel statistics and report cutoff disagree')
    if len({row['draw_no'] for row in rows}) != periods or len({row['draw_date'] for row in rows}) != periods:
        raise ValueError('Duplicate draw in first-panel statistics')
    counts = Counter()
    for row in rows:
        date.fromisoformat(row['draw_date'])
        numbers = row['numbers']
        if (len(numbers) != main_count or len(set(numbers)) != main_count
                or any(type(n) is not int or not 1 <= n <= ball_count for n in numbers)):
            raise ValueError('Invalid main numbers in first-panel statistics')
        counts.update(numbers)
    items = []
    for number in range(1, ball_count + 1):
        gap = next((i for i, row in enumerate(rows) if number in row['numbers']), periods)
        items.append({'number': number, 'frequency': counts[number], 'gap': gap,
                      'gap_at_least': gap == periods})
    return {'draw_count': periods, 'start_date': rows[-1]['draw_date'],
            'end_date': rows[0]['draw_date'], 'latest_draw_no': rows[0]['draw_no'],
            'main_number_count': main_count, 'special_number_included': False,
            'total_number_occurrences': sum(counts.values()),
            'frequency_definition': f'最近{periods}個實際開獎期的開出次數，只計主號。',
            'gap_definition': f'由最新期向前累計未出現期數，當期開出為0；{periods}期內未出現標示≥{periods}。',
            'items': items}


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
        counts = Counter(n for row in rows for n in row['numbers'])
        order = [item['number'] for item in metadata['lastWindowSnapshot']]
        if (len(order) != ball_count or set(order) != set(range(1, ball_count + 1))
                or [item['number'] for item in stats['items']] != order
                or stats['total_number_occurrences'] != 308 * main_count
                or sum(item['frequency'] for item in stats['items']) != 308 * main_count):
            raise ValueError(f'{title} 第一格308期球號對齊或總次數不符')
        frequency_labels, gap_labels = [], []
        for i, item in enumerate(stats['items']):
            number = item['number']
            gap = next((i for i, row in enumerate(rows) if number in row['numbers']), 308)
            if (item['frequency'] != counts[number] or item['gap'] != gap
                    or item['gap_at_least'] != (gap == 308)):
                raise ValueError(f'{title} {number:02}號308期頻次或漏期不符')
            frequency_labels.append(('頻' if i == 0 else '') + str(counts[number]))
            gap_labels.append(('漏' if i == 0 else '') + ('≥' if gap == 308 else '') + str(gap))
        page = PdfReader(directory / 'latest.pdf').pages[0]
        printed = {78.1: [], 89.1: []}

        def visit(text, cm, tm, font, size):
            if abs(cm[0] - 1) > .00001 or abs(cm[3] - 1) > .00001:
                return
            top = float(page.mediabox.height) - tm[5]
            for baseline in printed:
                if text.strip() and abs(size - 6) < .001 and abs(top - baseline) < .001:
                    printed[baseline].append((text.strip(), tm[4]))

        page.extract_text(visitor_text=visit)
        cell_width = (float(page.mediabox.width) - 40) / ball_count
        for baseline, expected in ((78.1, frequency_labels), (89.1, gap_labels)):
            # Embedded font subsets may split a CJK prefix from its digits.
            cells = [''] * ball_count
            for text, x in printed[baseline]:
                column = int((x - 20) // cell_width)
                if not 0 <= column < ball_count:
                    raise ValueError(f'{title} PDF的308期數字超出第一格')
                cells[column] += text
            if cells != expected:
                raise ValueError(f'{title} PDF的308期數字沒有列在對應球號下方')
        print(f'{title} 第一格308期：{ball_count}碼對齊，合計{308 * main_count}次，頻次與目前漏期核對完成')
