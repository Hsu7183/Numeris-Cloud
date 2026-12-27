"""Five panels of pre-draw selections for the two daily print bundles."""
from __future__ import annotations

from datetime import date
from itertools import accumulate
import json
import os
from pathlib import Path
import re

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from scripts.daily539_report_data import longest_omission
from scripts.daily649_trends import simulate_by_cutoff
from scripts.report_trends import (
    DAILY539, LOTTO649, hit_color, score_palette, validate_history, write_in_dates,
)

ROOT = Path(__file__).resolve().parents[1]
WINDOW = 18
DATE_AND_COUNT_GRAY = .32
WIDTHS = (11, 12, 10, 11, 9)
LOTTO_WIDTHS = (13, 14, 10, 14, 9)
NAMES = ('隨機模擬資料', '官網真實資料', '星號對應球號', '最後遺漏 11 名', '每日圖形 9 碼')


def panel_widths(periods, game):
    if game == DAILY539:
        return WIDTHS
    # Never discard an extra unique ball when a new draw changes the union.
    return tuple(max(minimum, max(len(p['groups'][j]) for p in periods))
                 for j, minimum in enumerate(LOTTO_WIDTHS))


def original_groups(text, previous, gaps, game=DAILY539):
    """Extract printed selections, excluding the separate co-occurrence panel."""
    stamp = re.search(r'官網真實資料.*?截至\s*(\d{4}-\d\d-\d\d)｜(\d+)\s*期', text, re.S)
    if not stamp or stamp.groups() != (previous['draw_date'], str(previous['draw_no'])):
        raise ValueError('原表的資料截止期與前一期不符')
    selections = re.findall(r'四組合併去重｜共\s*(\d+)\s*碼｜由小到大((?:\s+\d\d\b)+)', text)
    if len(selections) != 2:
        raise ValueError('原表缺少模擬或官網的合併號碼')
    groups = []
    for size, values in selections:
        numbers = [int(v) for v in values.split()]
        if len(numbers) != int(size):
            raise ValueError('合併號碼筆數不符')
        groups.append(numbers)
    star_text = text.split('星號對應球號')[-1].split('遺漏統計')[0]
    star_pairs = re.findall(r'\b(\d\d)\s+(\d+)\*', star_text)
    if sorted(int(s) for _, s in star_pairs) != list(range(1, 11)):
        raise ValueError('星號對應資料不完整')
    groups.append(sorted(int(n) for n, _ in star_pairs))

    # The earliest originals predate this panel. Always use the previous
    # cutoff, and cross-check every printed gap where the panel is available.
    if '最後遺漏' in text:
        section = text.split('最後遺漏')[-1].split('每日圖形')[0]
        printed = [(int(n), int(g)) for n, g in re.findall(r'\b(\d\d)\s+漏(\d+)', section)]
        if printed != [(item['number'], item['gap']) for item in gaps]:
            raise ValueError('原表漏期與逐期回推不一致')
    groups.append([item['number'] for item in gaps])
    figure = re.search(r'每日圖形\s*9\s*碼[^\n]*\n((?:\s*\d\d\b){9})', text)
    if not figure:
        raise ValueError('原表缺少每日圖形 9 碼')
    groups.append([int(n) for n in figure[1].split()])
    for i, group in enumerate(groups):
        if len(group) != len(set(group)) or not set(group) <= set(range(1, game.balls + 1)):
            raise ValueError(f'{NAMES[i]} 球號重複或超出範圍')
        if i != 3 and group != sorted(group):
            raise ValueError(f'{NAMES[i]} 球號順序不符')
    return groups


def load_periods(root, trend=None, draws=None, snapshots=None, *, game=DAILY539):
    """Use the current run's inputs, even while the old bundle is still online."""
    lotto = game == LOTTO649
    folder = root / 'docs/reports' / ('lotto649' if lotto else 'daily539')
    omission_count = LOTTO_WIDTHS[3] if lotto else WIDTHS[3]
    if trend is None:
        trend = json.loads((folder / 'trends/latest.json').read_bytes())
    if draws is None:
        file = '649-history.json' if lotto else '539-workbench.json'
        draws = json.loads((root / 'docs/data' / file).read_bytes())['draws']
    if snapshots is None:
        snapshots = json.loads((folder / 'trends/rank-snapshots.json').read_bytes())
    history = sorted(draws, key=lambda row: row['draw_date'])
    validate_history(history, trend['cutoff'], required=WINDOW + 1)
    sources = trend['counts']['rows'][-WINDOW:]
    if len(sources) != WINDOW:
        raise ValueError('缺少近 18 期的原表索引')
    previous = history[-WINDOW-1:-1]
    if lotto:
        simulations = simulate_by_cutoff(root, [r['draw_date'] for r in previous])
    periods = []
    for source, prev, draw in zip(sources, previous, history[-WINDOW:]):
        day = draw['draw_date']
        if (source['date'] != day or str(source['draw_no']) != str(draw['draw_no'])
                or sorted(source['actual_numbers']) != sorted(draw['numbers'])
                or source['source_cutoff'] != prev['draw_date']):
            raise ValueError(f'{day} 開獎紀錄與原表來源不符')
        gaps = longest_omission(history, prev['draw_date'], omission_count, game.balls)
        if source['source_pdf']:
            path = folder / 'archive' / source['source_pdf']
            text = PdfReader(path).pages[0].extract_text()
            try:
                groups = original_groups(text, prev, gaps, game)
            except ValueError as exc:
                raise ValueError(f'{path}: {exc}') from exc
            rebuilt = '最後遺漏' not in text
        else:
            # A missed issue was already replayed for the counts trend. Its
            # selections come from that same isolated pre-draw calculation.
            saved = snapshots.get(prev['draw_date'], {})
            if (saved.get('cutoff') != prev['draw_date'] or saved.get('report_date') != day
                    or not saved.get('five_groups')):
                raise ValueError(f'{day} 缺少五區開獎前資料')
            groups = saved['five_groups']
            rebuilt = True
        if lotto:
            # Replace even archived or cached fixed numbers, without changing
            # the historical originals used for the counts trend.
            groups = [simulations[prev['draw_date']], *groups[1:]]
        if (len(groups) != 5 or not groups[0] or not groups[1] or len(groups[2]) != 10
                or groups[3] != [g['number'] for g in gaps] or len(groups[4]) != 9
                or any(len(set(group)) != len(group) or not set(group) <= set(range(1, game.balls + 1))
                       for group in groups)):
            raise ValueError(f'{day} 五區球號不完整')
        periods.append(dict(day=day, groups=groups, gaps=[item['gap'] for item in gaps],
                            actual=draw['numbers'], rebuilt=rebuilt,
                            replayed=not source['source_pdf']))
    writing = trend.get('write_in_dates') or write_in_dates(trend['cutoff'], game)
    dates = [trend['cutoff'], *writing]
    if len(writing) != 3 or any(a >= b for a, b in zip(dates, dates[1:])):
        raise ValueError('未來三期日期不正確')
    return periods, writing


def register_fonts():
    candidates = (os.environ.get('NUMERIS_REPORT_FONT'), 'C:/Windows/Fonts/msjh.ttc',
                  '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc')
    regular = next((p for p in candidates if p and Path(p).is_file()), None)
    if not regular:
        raise RuntimeError('Set NUMERIS_REPORT_FONT to a Traditional Chinese TrueType font')
    bold = Path(regular).with_name('msjhbd.ttc')
    pdfmetrics.registerFont(TTFont('Sheet', regular, subfontIndex=0))
    pdfmetrics.registerFont(TTFont('SheetBold', str(bold) if bold.exists() else regular,
                                   subfontIndex=0))
    for light in ('C:/Windows/Fonts/segoeuil.ttf', 'C:/Windows/Fonts/msjhl.ttc',
                  '/usr/share/fonts/truetype/lato/Lato-Light.ttf',
                  '/usr/share/fonts/truetype/dejavu/DejaVuSans-ExtraLight.ttf'):
        if Path(light).is_file():
            pdfmetrics.registerFont(TTFont('BallLight', light, subfontIndex=0))
            return 'BallLight'
    return 'Helvetica'


def draw_sheet(path, periods, writing, *, scores, bands, game=DAILY539):
    palette = score_palette(bands)
    widths = panel_widths(periods, game)
    names = list(NAMES)
    names[3] = f'最後遺漏 {widths[3]} 名'
    lottery = '大樂透' if game == LOTTO649 else '今彩539'
    light_font = register_fonts()
    width, height = landscape(A4)
    days = [p['day'] for p in periods] + writing
    left, right = 18, width - 18
    top, header, body, bottom = 54, 76, 91, height - 18
    totals_top, group_top = bottom - 37, bottom - 19
    row_h = (totals_top - body) / len(days)
    weekday, x0 = left + 34, left + 54
    # Lotto allocates equal space to each numbered cell. Daily 539 keeps
    # equal panel widths. Use the same grid for labels, rules, hits and totals.
    weights = widths if game == LOTTO649 else (1,) * len(widths)
    unit = (right - x0) / sum(weights)
    edges = [x0 + unit * k for k in accumulate(weights, initial=0)]
    steps = [unit * weight / n for weight, n in zip(weights, widths)]
    title = '五區球號對照表'
    c = canvas.Canvas(str(path), pagesize=(width, height), pageCompression=1)
    c.setTitle(lottery + '｜' + title + '｜' + periods[-1]['day'])
    c.setAuthor('Numeris')

    # Coordinates are measured from the upper left in PDF points.
    def label(x, y, value, size, font='Helvetica', gray=0, align='center', *, color=None):
        if color is None:
            c.setFillGray(gray)
        else:
            c.setFillColor(color)
        c.setFont(font, size)
        method = {'left': c.drawString, 'center': c.drawCentredString, 'right': c.drawRightString}
        method[align](x, height - y, str(value))

    def rule(x1, y1, x2, y2, weight=.35, gray=.52):
        c.setStrokeGray(gray)
        c.setLineWidth(weight)
        c.line(x1, height - y1, x2, height - y2)

    def ring(x, y, radius):
        c.setLineWidth(.5)
        c.setStrokeGray(0)
        c.circle(x, height - y, radius, fill=0, stroke=1)

    label(left, 28, lottery, 17, 'SheetBold', align='left')
    rule(left + 78, 14, left + 78, 30, 1, .35)
    label(left + 90, 28, title, 16, 'SheetBold', align='left')
    span = f"{days[0]}   –   {periods[-1]['day']}".replace('-', '/')
    label(right - 154, 27, span, 10.5, 'Helvetica-Bold', DATE_AND_COUNT_GRAY, 'right')
    rule(right - 141, 17, right - 141, 28, .7, .4)
    label(right, 27, '近 18 期開獎紀錄  ＋  3 期手寫', 10, 'SheetBold', align='right')

    ring(left + 4.5, 41.5, 4.1)
    key = '當期主號，特別號不計' if game == LOTTO649 else '當期獎號'
    key += '　｜　每 5 列的淺灰數字為欄號'
    label(left + 14, 44.5, key, 8.5, 'Sheet', align='left')
    label(right - 212, 44.5, '命中球號開獎後分色', 8.5, 'SheetBold', align='right')
    for idx, (_, name, color) in enumerate(palette):
        label(right - 184 + idx * 43, 44.5, name, 8.5, 'SheetBold', color=color)
    label((left + x0) / 2, top + 16, '開獎日', 11, 'SheetBold', DATE_AND_COUNT_GRAY)
    label((left + weekday) / 2, header + 10.5, '日期', 8, 'SheetBold', DATE_AND_COUNT_GRAY)
    label((weekday + x0) / 2, header + 10.5, '星期', 8, 'SheetBold', DATE_AND_COUNT_GRAY)
    rule(weekday, header, weekday, totals_top, .45, .38)
    sim_note = '逐期重算 18 期' if game == LOTTO649 else ''
    order_note = '由小到大' if game == LOTTO649 else '依球號由小到大'
    subtitles = (sim_note, '', order_note, '漏期標右下', '')
    for j, (name, n) in enumerate(zip(names, widths)):
        start, step = edges[j], steps[j]
        center = (start + edges[j+1]) / 2
        if subtitles[j]:
            # Keep the instructions on the same line as their panel title.
            sub = subtitles[j]
            a = pdfmetrics.stringWidth(name, 'SheetBold', 10.5)
            b = pdfmetrics.stringWidth(sub, 'Sheet', 8)
            mid = center + (a - b) / 2
            label(mid - 5, top + 15.8, name, 10.5, 'SheetBold', align='right')
            rule(mid, top + 7, mid, top + 17, .6, .35)
            label(mid + 5, top + 15, sub, 8, 'Sheet', align='left')
        else:
            label(center, top + 16, name, 11, 'SheetBold')
        for k in range(n):
            if k:
                x = start + step * k
                rule(x, header, x, group_top)
            label(start + (k + .5) * step, header + 10.7, f'{k+1:02}', 8, 'Helvetica-Bold')
    for i in range(1, len(days)):
        y = body + i * row_h
        if i == WINDOW:
            rule(left, y, right, y, 1.35, 0)
        elif i % 5 == 0:
            rule(left, y, right, y, .7, .22)
        else:
            rule(left, y, right, y)
    rule(left, totals_top, right, totals_top, 1.35, 0)
    for y in (top, header, body, group_top, bottom):
        rule(left, y, right, y, .5 if y == header else 1, .12)
    for x in [left, *edges]:
        rule(x, top, x, bottom, 1, .08)

    hits = [[0] * n for n in widths]
    extra = []
    for i, day in enumerate(days):
        d = date.fromisoformat(day)
        y = body + row_h * i
        guide = (i + 1) % 5 == 0
        month = not i or days[i-1][:7] != day[:7]
        label((left + weekday) / 2, y + row_h / 2 + 3.4, d.strftime('%m/%d' if month else '%d'),
              10, 'Helvetica-Bold', DATE_AND_COUNT_GRAY)
        label((weekday + x0) / 2, y + row_h / 2 + 3.5, '一二三四五六日'[d.weekday()],
              9.5, 'SheetBold', DATE_AND_COUNT_GRAY)
        p = periods[i] if i < WINDOW else None
        for j, n in enumerate(widths):
            start, step = edges[j], steps[j]
            values = p['groups'][j] if p else []
            for k in range(n):
                x = start + k * step
                if guide:
                    label(x + 1, y + 4.6, f'{k+1:02}', 5, 'Helvetica-Bold', .735, 'left')
                if k >= len(values):
                    continue
                number = values[k]
                if j == 3:
                    label(x + step - 1, y + row_h - 1.35, p['gaps'][k], 5.6, 'Helvetica',
                          .62, 'right')
                hit = number in p['actual']
                cx = x + step / 2
                cy = y + row_h / 2 + (1.8 if guide else 0) - (2.0 if j == 3 else 0)
                if hit:
                    hits[j][k] += 1
                    ring(cx, cy, min((step - 1.2) / 2, 5.55 if j == 3 and guide else 5.85))
                    font_size = min(8.4, (step - 1.2) * .74)
                    # Only the ink of the winning digits uses the closing score.
                    label(cx, cy + font_size * .35, f'{number:02}', font_size, 'Helvetica-Bold',
                          color=hit_color(palette, scores[day][number - 1]))
                else:
                    font_size = min(8.6, step * .75)
                    label(cx, cy + min(3, font_size * .35), f'{number:02}', font_size, light_font)
            if len(values) > n:
                other = '、'.join(f'{v:02}' + ('（命中）' if v in p['actual'] else '')
                                 for v in values[n:])
                extra.append(f'{d:%m/%d} {names[j]}第 {n+1} 碼' +
                             ('起' if len(values) > n + 1 else '') + f'為 {other}')

    label((left + x0) / 2, totals_top + 12.3, '各欄命中', 9, 'SheetBold', DATE_AND_COUNT_GRAY)
    label((left + x0) / 2, group_top + 13, '各區合計', 9, 'SheetBold')
    for j, counts in enumerate(hits):
        start, step = edges[j], steps[j]
        for k, count in enumerate(counts):
            label(start + (k + .5) * step, totals_top + 12.4,
                  count, 9.5, 'Helvetica-Bold', DATE_AND_COUNT_GRAY)
        label((start + edges[j+1]) / 2, group_top + 13.2, f'{sum(counts)} 次', 10.5, 'SheetBold')

    rebuilt = sum(p['rebuilt'] for p in periods)
    replayed = sum(p['replayed'] for p in periods)
    if game == LOTTO649:
        note = '模擬依前期開獎日逐列重算'
        if replayed:
            note += f'，其餘四區回推 {replayed} 期'
        if rebuilt > replayed:
            note += f'，另補 {rebuilt - replayed} 期遺漏'
    elif replayed:
        note = f'依開獎前資料回推 {replayed} 期五區球號'
        if rebuilt > replayed:
            note += f'，另 {rebuilt - replayed} 期補算遺漏排名'
    else:
        note = '依開獎前原表填入，去重後不足欄數時留白'
        if rebuilt:
            note += f'，{rebuilt} 期補算遺漏排名'
    if extra:
        note = '　'.join(extra)
    note_right = right - 312
    if pdfmetrics.stringWidth(key + note, 'Sheet', 8.5) > note_right - left - 28:
        raise ValueError('超出欄位的附註太長，請檢查原表')
    label(note_right, 44.5, note, 8.5, 'Sheet', .18, 'right')
    c.showPage()
    c.save()
