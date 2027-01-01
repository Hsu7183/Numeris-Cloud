"""Shared panels of the landscape Daily 539 and Lotto 6/49 sheets."""

from reportlab.pdfbase import pdfmetrics

ZONE_INDEX_SIZE = 6.24  # Original 4.8pt, enlarged by 30%.
ZONE_INDEX_GRAY = .72


def draw_zone_indexes(canvas, page_height, zone, positions):
    """Label the five selections in their actual per-zone order, restarting at 1."""
    canvas.saveState()
    canvas.setFillGray(ZONE_INDEX_GRAY)
    canvas.setFont('CJK', ZONE_INDEX_SIZE)
    for index, (number, left, baseline) in enumerate(positions, 1):
        canvas.addLiteral(f'/Artifact <</Type /Layout /NumerisZone {zone} '
                          f'/NumerisIndex {index} /NumerisBall {number}>> BDC')
        canvas.drawString(left, page_height - baseline, str(index))
        canvas.addLiteral('EMC')
    canvas.restoreState()


def draw_line_zone_indexes(canvas, page_height, numbers, *, x, baseline, size):
    """Match the existing figure line's full-width-space advances exactly."""
    positions = []
    cursor = x
    for number in numbers:
        positions.append((number, cursor + .6, baseline))
        cursor += pdfmetrics.stringWidth(f'{number:02}　', 'CJK', size)
    draw_zone_indexes(canvas, page_height, 5, positions)


def draw_omission_panel(canvas, page_height, items, *, x, y, width, txt, rect, score_style):
    """Two rows of ranked balls, with each omission shown as a light lower-right guide."""
    cols = (len(items) + 1) // 2
    cellw, cellh = width / cols, 14
    rect(x, y, width, 10 + 2 * cellh, '#ffffff', '#000000')
    txt(x + width / 2, y + 5, f'第4區｜最後遺漏 {len(items)} 名｜漏期標右下', 6.4)
    indexes = []
    for i, item in enumerate(items):
        row, col = divmod(i, cols)
        left, top = x + col * cellw, y + 10 + row * cellh
        rect(left, top, cellw, cellh, '#ffffff', '#000000')
        number = item['number']
        indexes.append((number, left + 1, top + 5.2))
        txt(left + cellw / 2, top + 4.8, f'{number:02}', 8, score_style(number)[0])
        canvas.saveState()
        canvas.addLiteral('/Artifact BMC')
        canvas.setFillGray(.78)
        canvas.setFont('CJK', 6.5)
        canvas.drawRightString(left + cellw - 1.6, page_height - (top + cellh - 1.4),
                               f"漏{item['gap']}")
        canvas.addLiteral('EMC')
        canvas.restoreState()
    draw_zone_indexes(canvas, page_height, 4, indexes)


def draw_report_panels(data, co, *, canvas, page_height, x, y, width, height, txt, rect, line, dash,
                       score_style, simulation_label, window_label):
    """Use one frame and aligned headings for the two strategies and pair statistics."""
    third = width / 3
    header, detail, grid = 18, 93, 109
    ink = '#000000'
    rect(x, y, width, height, '#ffffff', ink)
    for k in (1, 2):
        divider = x + third * k
        line(divider, y, divider, y + height)
    for offset in (header, detail, grid):
        line(x, y + offset, x + width, y + offset)

    def draw_merged(left, numbers, cols, rows, scored, zone=None):
        cellw = third / cols
        cellh = (height - grid) / rows
        indexes = []
        for q, n in enumerate(numbers):
            row, col = divmod(q, cols)
            bx, by = left + col * cellw, y + grid + row * cellh
            rect(bx, by, cellw, cellh, '#ffffff', ink)
            txt(bx + cellw / 2, by + cellh / 2, f'{n:02}', 9.5, score_style(n)[0] if scored else ink)
            indexes.append((n, bx + 1, by + 5.2))
        # Paint the labels after all ball text so existing PDF readers still
        # extract the original union as one uninterrupted run of ball numbers.
        if zone is not None:
            draw_zone_indexes(canvas, page_height, zone, indexes)

    names = {'hot': '熱號', 'cold': '冷號', 'overdue': '遺漏回補', 'hybrid': '混合'}
    cutoff = data['cutoff']
    official_label = f"截至 {cutoff['draw_date']}｜{cutoff['draw_no']} 期｜W＝{data['W']}"
    for k, (source, title, color, meta) in enumerate((
        ('sim', '隨機模擬資料', '#80672c', simulation_label),
        ('real', '官網真實資料', '#1c5845', official_label),
    )):
        left = x + k * third
        txt(left + 7, y + 9, f'第{k+1}區｜{title}', 10, color, 'left')
        txt(left + third - 7, y + 9, '四組合併・不重複', 7, ink, 'right')
        txt(left + 7, y + 25.5, meta, 7, ink, 'left')
        for i, group in enumerate(data[source]):
            center = y + 40.5 + i * 15
            txt(left + 7, center, names[group['strategy']], 8, ink, 'left')
            step = (third - 48) / len(group['numbers'])
            for j, n in enumerate(group['numbers']):
                txt(left + 48 + (j + .5) * step, center, f'{n:02}', 10, score_style(n)[0])
            if i < 3:
                dash(left, center + 7.5, third)
        numbers = sorted({n for group in data[source] for n in group['numbers']})
        txt(left + 7, y + 101, f'四組合併去重｜共 {len(numbers)} 碼｜由小到大', 8, ink, 'left')
        draw_merged(left, numbers, 10, 2, scored=True, zone=k+1)

    left = x + 2 * third
    txt(left + 7, y + 9, f"共現極值｜{window_label} {co['draw_count']} 期", 8.5, ink, 'left')
    pairh = (detail - header) / 6
    for offset, key, tag, color in ((0, 'high', '偏高', '#c42938'), (3, 'low', '偏低', '#145ab4')):
        for i, pair in enumerate(co[key], offset):
            center = y + header + (i + .5) * pairh
            a, b = pair['numbers']
            txt(left + 7, center, tag, 8.5, color, 'left')
            txt(left + third * .41, center, f'{a:02d}＋{b:02d}', 9, ink)
            txt(left + third - 7, center, f"{pair['count']}次 z{pair['z']:+.2f}", 8, ink, 'right')
    dash(left, y + header + 3 * pairh, third)
    merged = sorted({n for pair in co['high'] + co['low'] for n in pair['numbers']})
    txt(left + 7, y + 101, f"六組合併・不重複｜共 {len(merged)} 碼", 8, ink, 'left')
    draw_merged(left, merged, 4, 3, scored=False)
