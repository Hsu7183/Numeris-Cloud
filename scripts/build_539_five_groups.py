"""Build the single-page 今彩539 five-panel sheet after the daily trend export.

Run from the repository root: python -m scripts.build_539_five_groups
"""
from __future__ import annotations

from datetime import date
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
from scripts.report_trends import DAILY539, validate_history, write_in_dates

ROOT = Path(__file__).resolve().parents[1]
WINDOW = 18
WIDTHS = (11, 12, 10, 11, 9)
NAMES = ('隨機模擬資料', '官網真實資料', '星號對應球號', '最後遺漏 11 名', '每日圖形 9 碼')


def original_groups(text, previous, gaps):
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
        if len(group) != len(set(group)) or not set(group) <= set(range(1, 40)):
            raise ValueError(f'{NAMES[i]} 球號重複或超出範圍')
        if i != 3 and group != sorted(group):
            raise ValueError(f'{NAMES[i]} 球號順序不符')
    return groups


def load_periods(root, trend=None, draws=None, snapshots=None):
    """Use the current run's inputs, even while the old bundle is still online."""
    folder = root / 'docs/reports/daily539'
    if trend is None:
        trend = json.loads((folder / 'trends/latest.json').read_bytes())
    if draws is None:
        draws = json.loads((root / 'docs/data/539-workbench.json').read_bytes())['draws']
    if snapshots is None:
        snapshots = json.loads((folder / 'trends/rank-snapshots.json').read_bytes())
    history = sorted(draws, key=lambda row: row['draw_date'])
    validate_history(history, trend['cutoff'], required=WINDOW + 1)
    sources = trend['counts']['rows'][-WINDOW:]
    if len(sources) != WINDOW:
        raise ValueError('缺少近 18 期的原表索引')
    periods = []
    for source, prev, draw in zip(sources, history[-WINDOW-1:-1], history[-WINDOW:]):
        day = draw['draw_date']
        if (source['date'] != day or str(source['draw_no']) != str(draw['draw_no'])
                or sorted(source['actual_numbers']) != sorted(draw['numbers'])
                or source['source_cutoff'] != prev['draw_date']):
            raise ValueError(f'{day} 開獎紀錄與原表來源不符')
        gaps = longest_omission(history, prev['draw_date'])
        if source['source_pdf']:
            path = folder / 'archive' / source['source_pdf']
            text = PdfReader(path).pages[0].extract_text()
            try:
                groups = original_groups(text, prev, gaps)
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
        if (len(groups) != 5 or not groups[0] or not groups[1] or len(groups[2]) != 10
                or groups[3] != [g['number'] for g in gaps] or len(groups[4]) != 9
                or any(len(set(group)) != len(group) or not set(group) <= set(range(1, 40))
                       for group in groups)):
            raise ValueError(f'{day} 五區球號不完整')
        periods.append(dict(day=day, groups=groups, gaps=[item['gap'] for item in gaps],
                            actual=draw['numbers'], rebuilt=rebuilt,
                            replayed=not source['source_pdf']))
    writing = trend.get('write_in_dates') or write_in_dates(trend['cutoff'], DAILY539)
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


def draw_sheet(path, periods, writing):
    light_font = register_fonts()
    width, height = landscape(A4)
    days = [p['day'] for p in periods] + writing
    left, right = 18, width - 18
    top, header, body, bottom = 54, 76, 91, height - 18
    totals_top, group_top = bottom - 37, bottom - 19
    row_h = (totals_top - body) / len(days)
    weekday, x0 = left + 34, left + 54
    group_w = (right - x0) / len(WIDTHS)
    title = '五區球號對照表'
    c = canvas.Canvas(str(path), pagesize=(width, height), pageCompression=1)
    c.setTitle('今彩539｜' + title + '｜' + periods[-1]['day'])
    c.setAuthor('Numeris')

    # Coordinates are measured from the upper left in PDF points.
    def label(x, y, value, size, font='Helvetica', gray=0, align='center'):
        c.setFillGray(gray)
        c.setFont(font, size)
        method = {'left': c.drawString, 'center': c.drawCentredString, 'right': c.drawRightString}
        method[align](x, height - y, str(value))

    def rule(x1, y1, x2, y2, weight=.35, gray=.52):
        c.setStrokeGray(gray)
        c.setLineWidth(weight)
        c.line(x1, height - y1, x2, height - y2)

    def ring(x, y, radius):
        c.setLineWidth(.8)
        c.setStrokeGray(0)
        c.circle(x, height - y, radius, fill=0, stroke=1)

    label(left, 28, '今彩539', 17, 'SheetBold', align='left')
    rule(left + 78, 14, left + 78, 30, 1, .35)
    label(left + 90, 28, title, 16, 'SheetBold', align='left')
    span = f"{days[0]}   –   {periods[-1]['day']}".replace('-', '/')
    label(right - 154, 27, span, 10.5, 'Helvetica-Bold', align='right')
    rule(right - 141, 17, right - 141, 28, .7, .4)
    label(right, 27, '近 18 期開獎紀錄  ＋  3 期手寫', 10, 'SheetBold', align='right')

    ring(left + 4.5, 41.5, 4.1)
    label(left + 14, 44.5, '圈內為當期開出的球號。每 5 列左上角的淺灰數字為欄號。',
          8.5, 'Sheet', align='left')
    label((left + x0) / 2, top + 16, '開獎日', 11, 'SheetBold')
    label((left + weekday) / 2, header + 10.5, '日期', 8, 'SheetBold')
    label((weekday + x0) / 2, header + 10.5, '星期', 8, 'SheetBold')
    rule(weekday, header, weekday, totals_top, .45, .38)
    subtitles = ('', '', '依球號由小到大', '漏期標右下', '')
    for j, (name, n) in enumerate(zip(NAMES, WIDTHS)):
        start = x0 + j * group_w
        step = group_w / n
        center = start + group_w / 2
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
    for x in [left] + [x0 + j * group_w for j in range(6)]:
        rule(x, top, x, bottom, 1, .08)

    hits = [[0] * n for n in WIDTHS]
    extra = []
    for i, day in enumerate(days):
        d = date.fromisoformat(day)
        y = body + row_h * i
        guide = (i + 1) % 5 == 0
        month = not i or days[i-1][:7] != day[:7]
        label((left + weekday) / 2, y + row_h / 2 + 3.4, d.strftime('%m/%d' if month else '%d'),
              10, 'Helvetica-Bold')
        label((weekday + x0) / 2, y + row_h / 2 + 3.5, '一二三四五六日'[d.weekday()],
              9.5, 'SheetBold')
        p = periods[i] if i < WINDOW else None
        for j, n in enumerate(WIDTHS):
            start = x0 + group_w * j
            step = group_w / n
            values = p['groups'][j] if p else []
            for k in range(n):
                x = start + k * step
                if guide:
                    label(x + 1, y + 4.6, f'{k+1:02}', 5, 'Helvetica-Bold', .735, 'left')
                if k >= len(values):
                    continue
                number = values[k]
                if j == 3:
                    label(x + step - 1, y + row_h - 1.35, p['gaps'][k], 5.6, 'Helvetica-Bold',
                          .32, 'right')
                hit = number in p['actual']
                cx = x + step / 2
                cy = y + row_h / 2 + (1.8 if guide else 0) - (2.0 if j == 3 else 0)
                if hit:
                    hits[j][k] += 1
                    ring(cx, cy, min((step - 1.2) / 2, 5.55 if j == 3 and guide else 5.85))
                    label(cx, cy + 2.94, f'{number:02}', 8.4, 'Helvetica-Bold')
                else:
                    label(cx, cy + 3, f'{number:02}', 8.6, light_font)
            if len(values) > n:
                other = '、'.join(f'{v:02}' + ('（命中）' if v in p['actual'] else '')
                                 for v in values[n:])
                extra.append(f'{d:%m/%d} {NAMES[j]}第 {n+1} 碼' +
                             ('起' if len(values) > n + 1 else '') + f'為 {other}')

    label((left + x0) / 2, totals_top + 12.3, '各欄命中', 9, 'SheetBold')
    label((left + x0) / 2, group_top + 13, '各區合計', 9, 'SheetBold')
    for j, counts in enumerate(hits):
        start = x0 + group_w * j
        for k, count in enumerate(counts):
            label(start + (k + .5) * group_w / len(counts), totals_top + 12.4,
                  count, 9.5, 'Helvetica-Bold')
        label(start + group_w / 2, group_top + 13.2, f'{sum(counts)} 次', 10.5, 'SheetBold')

    rebuilt = sum(p['rebuilt'] for p in periods)
    note = '依開獎前原表填入，去重後不足欄數時留白。'
    if rebuilt:
        note += f'有 {rebuilt} 期的遺漏排名依當時開獎紀錄回推。'
    replayed = sum(p['replayed'] for p in periods)
    if replayed:
        note += f'其中 {replayed} 期五區皆依開獎前資料重建。'
    if extra:
        note = '　'.join(extra)
    if pdfmetrics.stringWidth(note, 'SheetBold', 8.5) > right - left - 290:
        raise ValueError('超出欄位的附註太長，請檢查原表')
    label(right, 44.5, note, 8.5, 'Sheet', .18, 'right')
    c.showPage()
    c.save()


def main():
    periods, writing = load_periods(ROOT)
    directory = ROOT / 'outputs' / 'daily539'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"今彩539_五區球號對照表_{periods[-1]['day']}.pdf"
    draw_sheet(path, periods, writing)
    print(path)


if __name__ == '__main__':
    main()
