"""Numbered A4 panels: 6/7 use 308 draws; 8 preserves the adjacent-score ranking."""
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import re

LOWER_POSITION_COLUMNS = {39: (1, 3, 5, 7, 9, 11), 49: (2, 4, 6, 8, 10, 12, 14)}
LOWER_POSITION_SIZE = 5.5  # Already enlarged from 4.2pt by approximately 30%.
LOWER_POSITION_BASELINE = 88.5
SNAPSHOT_INDEX_SIZE = 8.84  # Add the outstanding 30% to the existing 6.8pt.
RANK_INDEX_SIZE = 6.24  # Already enlarged from 4.8pt by 30%.


def calculate(draws, cutoff, *, balls, picks, adjacent_ranking, lower_statistics=None):
    rows = sorted((r for r in draws if r['draw_date'] <= cutoff['draw_date']),
                  key=lambda r: (r['draw_date'], r['draw_no']), reverse=True)[:308]
    if (len(rows) != 308 or len({r['draw_no'] for r in rows}) != 308
            or len({r['draw_date'] for r in rows}) != 308
            or any(rows[0][k] != cutoff[k] for k in ('draw_no', 'draw_date', 'numbers'))):
        raise ValueError('Numbered A4 panels require 308 actual draws through the cutoff')
    for row in rows:
        if (len(row['numbers']) != picks or len(set(row['numbers'])) != picks
                or any(type(n) is not int or not 1 <= n <= balls for n in row['numbers'])):
            raise ValueError('Invalid main numbers in A4 308-draw source')
    counts = Counter(n for row in rows for n in row['numbers'])
    gaps = {n: next((i for i, row in enumerate(rows) if n in row['numbers']), 308)
            for n in range(1, balls + 1)}
    frequency = [dict(rank=i + 1, number=n, frequency=counts[n], gap=gaps[n])
                 for i, n in enumerate(sorted(gaps, key=lambda n: (-counts[n], -gaps[n], n)))]
    count_order = [dict(rank=i + 1, number=n, count=counts[n], gap=gaps[n])
                   for i, n in enumerate(sorted(gaps, key=lambda n: (-counts[n], n)))]
    if (len(adjacent_ranking) != balls
            or {r['number'] for r in adjacent_ranking} != set(range(1, balls + 1))):
        raise ValueError('Original adjacent ranking must contain every ball exactly once')
    ranking = [dict(rank=i + 1, number=r['number'], score=r['score'])
               for i, r in enumerate(adjacent_ranking)]
    source = [{k: r[k] for k in ('draw_no', 'draw_date', 'numbers')} for r in rows]
    statistics = dict(mode='latest_308_ball_frequency', order='frequency_desc_upper_rank_asc',
                      items=[r.copy() for r in frequency])
    if lower_statistics is not None:
        items = lower_statistics['items']
        if (lower_statistics.get('mode') != 'pre_draw_watermark_statistics'
                or lower_statistics.get('draw_count') != 308
                or lower_statistics.get('latest_draw_no') != rows[0]['draw_no']
                or lower_statistics.get('ball_count') != balls
                or lower_statistics.get('main_number_count') != picks
                or {r['rank'] for r in items} != set(range(1, balls + 1))
                or sum(r['frequency'] for r in items) != 308 * picks
                or items != sorted(items, key=lambda r: (-r['frequency'], r['rank']))):
            raise ValueError('6-lower original watermark statistics do not match the cutoff')
        statistics = {**lower_statistics, 'items': [dict(r, number=frequency[r['rank'] - 1]['number']) for r in items]}
    return dict(mode='latest_308_actual_draws', draw_count=308, window=308,
                ball_count=balls, main_number_count=picks, special_number_included=False,
                start_date=rows[-1]['draw_date'], end_date=rows[0]['draw_date'],
                latest_draw_no=rows[0]['draw_no'], total_number_occurrences=308 * picks,
                source_sha256=sha256(json.dumps(source, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
                frequency_order='frequency_desc_gap_desc_ball_asc',
                count_order='frequency_desc_ball_asc', frequency=frequency, counts=count_order,
                ranking_mode='original_adjacent_score', ranking_windows=[20, 50, 100, 200], ranking=ranking,
                statistics=statistics)


@contextmanager
def field(c, panel, part, kind, rank=0, number=0):
    c.addLiteral(f'/Span <</NumerisPanel {panel} /NumerisPart /{part} '
                 f'/NumerisField /{kind} /NumerisIndex {rank} /NumerisBall {number}>> BDC')
    try:
        yield
    finally:
        c.addLiteral('EMC')


def index(c, height, panel, part, row, x, baseline, *, size=RANK_INDEX_SIZE, gray=.72):
    c.saveState()
    c.setFont('CJK', size)
    c.setFillGray(gray)
    with field(c, panel, part, 'Index', row['rank'], row['number']):
        c.drawString(x, height - baseline, str(row['rank']))
    c.restoreState()


def section_mark(c, height, panel, x, baseline):
    c.saveState()
    c.setFont('CJK', 13)
    c.setFillGray(0)
    with field(c, panel, 'Main', 'Section'):
        c.drawString(x, height - baseline, str(panel))
    c.restoreState()


def draw_top(c, height, width, data, *, txt, rect, line, score_style):
    """Keep both existing top bands, with a narrow 6-up/6-down label column."""
    from reportlab.pdfbase import pdfmetrics

    sx, sy, sw, gutter = 20, 16, width - 40, 24
    start, cellw = sx + gutter, (sw - gutter) / data['ball_count']
    lower_bottom = LOWER_POSITION_BASELINE + 1
    rect(sx, sy, sw, lower_bottom - sy, '#ffffff', '#000000')
    section_mark(c, height, 6, sx + 5, sy + 11)
    txt(sx + 21, sy + 8, '最後一窗快照｜最新308期頻漏｜' + data['start_date'] + '～' + data['end_date'], 8, '#000000', 'left')
    note = ('只計主號｜6下依原浮水印編號累計'
            if data['statistics']['mode'] == 'pre_draw_watermark_statistics'
            else '只計開獎主號｜上頻漏、下開出次數')
    txt(sx + sw - 5, sy + 8, note, 6.5, '#000000', 'right')
    line(sx, sy + 16, sx + sw, sy + 16)
    line(sx, sy + 53, sx + sw, sy + 53)
    line(start, sy + 16, start, lower_bottom)
    with field(c, 6, 'Upper', 'Label'):
        txt(sx + gutter / 2, sy + 34.5, '6上', 9)
    with field(c, 6, 'Lower', 'Label'):
        txt(sx + gutter / 2, (sy + 53 + lower_bottom) / 2, '6下', 7.8)
    for i, row in enumerate(data['frequency']):
        xx = start + i * cellw
        if i:
            line(xx, sy + 16, xx, lower_bottom)
        n = row['number']
        index(c, height, 6, 'Upper', row, xx + 1, sy + 23.5, size=SNAPSHOT_INDEX_SIZE, gray=.6)
        with field(c, 6, 'Upper', 'Number', row['rank'], n):
            txt(xx + cellw / 2, sy + 29, f'{n:02}', 8.5, score_style(n)[0])
        with field(c, 6, 'Upper', 'Frequency', row['rank'], n):
            if i == 0:
                label_size = 6.9 if row['frequency'] >= 3 else 6
                label_width = pdfmetrics.stringWidth('頻', 'CJK', label_size)
                left = xx + (cellw - label_width - pdfmetrics.stringWidth(str(row['frequency']), 'CJK', 6)) / 2
                txt(left, sy + 38, '頻', label_size, '#000000', 'left')
                txt(left + label_width, sy + 38, row['frequency'], 6, '#000000', 'left')
            else:
                txt(xx + cellw / 2, sy + 38, row['frequency'], 6)
        with field(c, 6, 'Upper', 'Gap', row['rank'], n):
            txt(xx + cellw / 2, sy + 47, ('漏' if i == 0 else '') + str(row['gap']), 6)
        lower = data['statistics']['items'][i]
        index(c, height, 6, 'Lower', lower, xx + 1, sy + 60.5, size=SNAPSHOT_INDEX_SIZE, gray=.6)
        with field(c, 6, 'Lower', 'Frequency', lower['rank'], lower['number']):
            txt(xx + cellw / 2, sy + 64.5, lower['frequency'], 6)
        if i + 1 in LOWER_POSITION_COLUMNS.get(data['ball_count'], ()):
            c.saveState()
            c.setFont('CJK', LOWER_POSITION_SIZE)
            c.setFillGray(.6)
            with field(c, 6, 'Lower', 'Position', lower['rank'], lower['number']):
                c.drawRightString(xx + cellw - .8, height - LOWER_POSITION_BASELINE, str(i + 1))
            c.restoreState()

    ry, rh = 92, 34
    cellw = sw / data['ball_count']
    rect(sx, ry, sw, rh, '#ffffff', '#000000')
    section_mark(c, height, 7, sx + 5, ry + 11)
    txt(sx + 21, ry + 7, '全表球號出現次數｜最新308期開出主號｜由多到少', 7.5, '#000000', 'left')
    txt(sx + sw - 5, ry + 7, '同次數按球號升序；不計特別號', 6, '#000000', 'right')
    line(sx, ry + 13, sx + sw, ry + 13)
    for i, row in enumerate(data['counts']):
        xx, n = sx + i * cellw, row['number']
        if i:
            line(xx, ry + 13, xx, ry + rh)
        with field(c, 7, 'Whole', 'Number', row['rank'], n):
            txt(xx + cellw / 2, ry + 24, f'{n:02}', 8.5, score_style(n)[0])
        with field(c, 7, 'Whole', 'Frequency', row['rank'], n):
            txt(xx + cellw / 2, ry + 29.9, str(row['count']) + ('次' if i == 0 else ''), 6)
    for i, row in enumerate(data['counts']):
        index(c, height, 7, 'Whole', row, sx + i * cellw + 1, ry + 18.3)


def draw_rank_strip(c, height, data, *, x, y, width, row_height, txt, rect, line, score_style):
    """Panel 8 replaces only the full-width ball row below the star area."""
    rect(x, y, width, row_height, '#ffffff', '#000000')
    section_mark(c, height, 8, x + 5, y + 11)
    txt(x + 22, y + row_height / 2, '相鄰次數排名｜沿用原20／50／100／200期算法', 7.6, '#000000', 'left')
    cellw, top = width / data['ball_count'], y + row_height
    for i, row in enumerate(data['ranking']):
        xx, n = x + i * cellw, row['number']
        rect(xx, top, cellw, row_height, '#ffffff', '#000000')
        with field(c, 8, 'Rank', 'Number', row['rank'], n):
            txt(xx + cellw / 2, top + 10.5, f'{n:02}', 8.8, score_style(n)[0])
    for i, row in enumerate(data['ranking']):
        index(c, height, 8, 'Rank', row, x + i * cellw + 1, top + 5.2)


def pdf_fields(page):
    """Read marked printed text, including its actual font and position."""
    active, fields, size, position, gray = None, [], None, (0, 0), None
    for args, op in page.get_contents().operations:
        if op == b'BDC' and '/NumerisPanel' in args[1]:
            a = args[1]
            active = dict(panel=int(a['/NumerisPanel']), part=str(a['/NumerisPart'])[1:],
                          field=str(a['/NumerisField'])[1:], rank=int(a['/NumerisIndex']),
                          number=int(a['/NumerisBall']), text='')
        elif op == b'EMC':
            if active is not None:
                fields.append(active)
            active = None
        elif op == b'Tf':
            size = float(args[1])
        elif op == b'Tm':
            position = (float(args[4]), float(args[5]))
        elif op == b'g':
            gray = float(args[0])
        elif op in (b'rg', b'k'):
            gray = None
        elif active is not None and op == b'Tj':
            active['text'] += str(args[0])
            active.update(size=size, x=position[0], y=position[1], gray=gray)
    return fields


def printed_value(row):
    digits = re.findall(r'\d+', row['text'])
    if len(digits) != 1:
        raise ValueError('Cannot read numbered A4 value')
    return int(digits[0])


def verify_pdf(page, data):
    rows = pdf_fields(page)
    sections = [r for r in rows if r['field'] == 'Section']
    if ({r['panel'] for r in sections} != {6, 7, 8} or len(sections) != 3
            or any(printed_value(r) != r['panel'] or r['size'] != 13 for r in sections)):
        raise ValueError('Missing large A4 section numbers 6/7/8')
    labels = [r for r in rows if r['field'] == 'Label']
    if (len(labels) != 2 or {r['part'] for r in labels} != {'Upper', 'Lower'}
            or any(r['panel'] != 6 or printed_value(r) != 6 for r in labels)):
        raise ValueError('Missing A4 6-up/6-down labels')
    expected = {}
    for panel, part, items, kinds in (
            (6, 'Upper', data['frequency'], ('Index', 'Number', 'Frequency', 'Gap')),
            (6, 'Lower', data['statistics']['items'], ('Index', 'Frequency')),
            (7, 'Whole', data['counts'], ('Index', 'Number', 'Frequency')),
            (8, 'Rank', data['ranking'], ('Index', 'Number'))):
        for item in items:
            for kind in kinds:
                value = (item['rank'] if kind == 'Index' else item['number'] if kind == 'Number'
                         else item['gap'] if kind == 'Gap' else item.get('frequency', item.get('count')))
                expected[panel, part, item['rank'], kind] = (item['number'], value)
    position_columns = LOWER_POSITION_COLUMNS.get(data['ball_count'], ())
    for position in position_columns:
        item = data['statistics']['items'][position - 1]
        expected[6, 'Lower', item['rank'], 'Position'] = (item['number'], position)
    actual = {}
    for row in rows:
        if row['field'] in ('Section', 'Label'):
            continue
        key = row['panel'], row['part'], row['rank'], row['field']
        if key in actual:
            raise ValueError('Duplicate numbered A4 cell')
        actual[key] = row['number'], printed_value(row)
        if row['field'] == 'Index' and abs(row['size'] - (SNAPSHOT_INDEX_SIZE if row['panel'] == 6 else RANK_INDEX_SIZE)) > .001:
            raise ValueError('Wrong numbered A4 watermark size')
    if actual != expected:
        raise ValueError('Numbered A4 cells disagree with latest 308 actual draws')
    from reportlab.pdfbase import pdfmetrics
    from scripts.report_font import register_report_font
    font = register_report_font()
    positions = [row for row in rows if row['field'] == 'Position']
    if [printed_value(row) for row in positions] != list(position_columns):
        raise ValueError('Wrong 6-lower positional watermark sequence')
    cell_width = (float(page.mediabox.width) - 64) / data['ball_count']
    for position, row in zip(position_columns, positions, strict=True):
        right = 44 + position * cell_width - .8
        text_width = pdfmetrics.stringWidth(row['text'], font, LOWER_POSITION_SIZE)
        if (row['size'] != LOWER_POSITION_SIZE or row['gray'] != .6
                or abs(row['x'] + text_width - right) > .001
                or abs(row['y'] - (float(page.mediabox.height) - LOWER_POSITION_BASELINE)) > .001):
            raise ValueError('6-lower positional watermark must sit at the lower right')
