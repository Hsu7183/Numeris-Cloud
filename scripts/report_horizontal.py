"""Print five-zone horizontal coverage for both games. Run with python -m scripts.report_horizontal."""
from collections import Counter
from datetime import date
import json
from pathlib import Path
import tempfile

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas

from scripts.build_five_groups_bundle import (
    SHEETS, build_five_groups_bundle, build_four_page_bundle, build_ten_page_bundle,
)
from scripts.report_font import register_report_font
from scripts.report_trends import hit_color, score_palette
from scripts.report_five_groups import (
    DAILY539, LOTTO649, ROOT, WINDOW, draw_panel_rates, load_periods, panel_titles,
    panel_widths,
)

MIN_HITS = 4


def horizontal_rows(periods, trend, game):
    """Count each printed circle, but count a main number only once across zones."""
    draws = trend['counts']['rows'][-WINDOW:]
    if (len(periods) != WINDOW or len(draws) != WINDOW
            or periods[-1]['day'] != trend['cutoff']):
        raise ValueError('橫向核對需要截至最新開獎日的 18 期資料')
    widths = panel_widths(periods, game)
    rows = []
    for i, (period, draw) in enumerate(zip(periods, draws), 1):
        numbers = sorted(period['actual'])
        if (period['day'] != draw['date'] or numbers != sorted(draw['actual_numbers'])
                or len(set(numbers)) != game.picks or len(numbers) != game.picks):
            raise ValueError(f'第 {i} 列開獎日或主號不符')
        groups = [set(group[:width]).intersection(numbers)
                  for group, width in zip(period['groups'], widths, strict=True)]
        rows.append(dict(index=i, date=date.fromisoformat(period['day']), issue=draw['draw_no'],
                         numbers=numbers, groups=groups, circles=sum(map(len, groups)),
                         count=len(set().union(*groups))))
    return rows


def draw_horizontal(path, periods, trend, game):
    rows = horizontal_rows(periods, trend, game)
    recorded = [r for r in rows if r['count'] >= MIN_HITS]
    zone_hits = [sum(len(r['groups'][j]) for r in recorded) for j in range(5)]
    lotto = game == LOTTO649
    name, noun = ('大樂透', '主號') if lotto else ('今彩539', '獎號')
    widths = panel_widths(periods, game)
    zones = panel_titles(widths[3], short=True)
    palette = score_palette(trend['score_colors'])
    scores = trend['scores_by_draw_date']
    thin = register_report_font()
    width, height = landscape(A4)
    left, right = 23, width - 23
    pdf = Canvas(str(path), pagesize=(width, height), invariant=1)
    pdf.setTitle(f"{name}｜五區橫向核對紀錄｜{trend['cutoff']}")
    pdf.setAuthor('Numeris')

    def text(x, y, value, size=10, gray=0, align='center', *, color=None):
        if color is None:
            pdf.setFillGray(gray)
        else:
            pdf.setFillColor(color)
        pdf.setFont(thin, size)
        draw = {'left': pdf.drawString, 'center': pdf.drawCentredString, 'right': pdf.drawRightString}
        draw[align](x, height - y, str(value))

    def line(x1, y1, x2, y2, weight=.45, gray=.45):
        pdf.setStrokeGray(gray)
        pdf.setLineWidth(weight)
        pdf.line(x1, height - y1, x2, height - y2)

    def mark(x, y, number, hit, size, radius, color):
        if hit:
            pdf.setStrokeGray(0)
            pdf.setLineWidth(.55)
            pdf.circle(x, height - y, radius, stroke=1, fill=0)
        text(x, y + .35 * size, f'{number:02}', size, .79, color=color if hit else None)

    def grid(edges, top, bottom, labels, head=27):
        for i, x in enumerate(edges):
            line(x, top, x, bottom, .8 if x in (left, right) else .5, .18)
            if i < len(labels):
                text((x + edges[i+1])/2, top + head/2 + 3.6, labels[i], 10)
        for y in (top, top + head, bottom):
            line(left, y, right, y, .85, 0)

    text(left, 35, name, 18, align='left')
    line(left+87, 19, left+87, 37, .8, 0)
    text(left+101, 35, '五區橫向核對紀錄', 17, align='left')
    for i, (_, label, color) in enumerate(palette):
        text(left+310+i*52, 34, label, 10, color=color)
    span = f"{rows[0]['date']:%Y/%m/%d}   –   {rows[-1]['date']:%Y/%m/%d}"
    text(right-65, 34, span, 12, align='right')
    text(right, 34, '近 18 期', 11, align='right')
    line(left, 49, right, 49, 1, 0)
    text(left, 73, f'五區合計命中 {MIN_HITS} 個以上不同{noun}的期別', 14, align='left')
    text(right, 74, f'{len(recorded)} 期  /  {WINDOW} 期     {len(recorded)/WINDOW:.1%}', 16, align='right')
    note = '球號按當期相鄰分數分色，黑圈表示命中，淺灰字表示未命中。'
    text(left, 94, note + ('特別號不計。' if lotto else ''), 10, align='left')
    text(right, 94, '同一號碼跨區出現，命中數只算一次，圈數按各區分別累計。', 9.5, align='right')

    # Keep the same date-first layout even when only one draw qualifies.
    zone_left, zone_right = left+223, right-70
    edges = [left, left+69, left+107] + [
        zone_left+i*(zone_right-zone_left)/5 for i in range(6)] + [right-35, right]
    centers = [(x+y)/2 for x, y in zip(edges, edges[1:])]
    grid(edges, 110, 452, ['開獎日／期別', '原表列', f'{game.picks} 個{noun}', *zones, '命中數', '圈數'])
    row_count = max(6, len(recorded))
    step = 315 / row_count
    compact = step < 24
    size = 9 if step < 20 else 10.5
    # Leave room between adjacent rings without shrinking the six-number type.
    radius = min(size * .79, (edges[4] - edges[3]) / (2 * game.picks) - .85)
    if not recorded:
        text(width/2, 284, f'近 {WINDOW} 期沒有命中 {MIN_HITS} 個以上不同{noun}的紀錄', 15)
    else:
        for i in range(1, row_count):
            line(left, 137+i*step, right, 137+i*step)
    for i, r in enumerate(recorded):
        y = 137 + (i+.5)*step
        d = r['date']
        weekday = '一二三四五六日'[d.weekday()]
        text(centers[0]-6, y-1, d.strftime('%m/%d'), 8.5 if compact else 11.5)
        text(centers[0]+17, y-1, weekday, 7.5 if compact else 9)
        text(centers[0], y+(6.7 if compact else 11), r['issue'], 7 if compact else 9)
        text(centers[1], y+3.5, r['index'], 10.5)
        day_scores = scores[r['date'].isoformat()]
        for k, ball in enumerate(r['numbers']):
            color = hit_color(palette, day_scores[ball - 1])
            part = (k+.5)/game.picks
            text(edges[2]+part*(edges[3]-edges[2]), y+3.7, f'{ball:02}', 11, color=color)
            for j, group in enumerate(r['groups'], 3):
                mark(edges[j]+part*(edges[j+1]-edges[j]), y, ball, ball in group, size, radius, color)
        text(centers[-2], y+3.8, r['count'], 11)
        text(centers[-1], y+3.8, r['circles'], 11)

    # Only total displayed draws. Merge the date, index and winning numbers
    # so each zone's figure sits directly beneath its circles.
    for x in [left, *edges[3:]]:
        line(x, 452, x, 473 if x == edges[-2] else 492, .8 if x in (left, right) else .5, .18)
    line(left, 473, right, 473, .5, .18)
    line(left, 492, right, 492, .85, 0)
    text((left+zone_left)/2, 466.5, f'各區命中合計（列入 {len(recorded)} 期）', 11.5)
    totals = [*zone_hits, sum(r['count'] for r in recorded), sum(zone_hits)]
    for x, total in zip(centers[3:], totals, strict=True):
        text(x, 467, total, 13)
    text((left+zone_left)/2, 486, '各區命中率（命中次數 ÷ 原表該區列出的球數）', 9.5)
    selected = [periods[r['index'] - 1] for r in recorded]
    draw_panel_rates(pdf, centers[3:8], height-486, selected, widths, zone_hits, thin)
    text((zone_right+right)/2, 486, '空格不計', 9, .22)

    # The complete chronological index also shows near misses and empty windows.
    text(left, 509, f'每期命中的不同{noun}數', 11, align='left')
    text(right, 509, f'圈起的期別命中 {MIN_HITS} 個以上，已列入上表', 9.5, align='right')
    slot = (right-left)/WINDOW
    for i, row in enumerate(rows):
        x = left + (i+.5)*slot
        text(x, 524, row['date'].strftime('%m/%d'), 9.5)
        include = row['count'] >= MIN_HITS
        if include:
            pdf.setStrokeGray(0)
            pdf.setLineWidth(.7)
            pdf.circle(x, height-538, 9, stroke=1, fill=0)
        text(x, 542, row['count'], 11)
    line(left, 554, right, 554, .9, 0)
    distribution = Counter(row['count'] for row in rows)
    text(left, 572, '近 18 期分布', 10.5, align='left')
    for i, n in enumerate(range(game.picks, -1, -1)):
        x = left+96+(i+.5)*(right-left-96)/(game.picks+1)
        text(x, 572, f'{n} 個　{distribution[n]} 期', 10)
    pdf.showPage()
    pdf.save()


def rebuild(root: Path = ROOT):
    """Bootstrap from existing validated trends without fetching new draws."""
    (root/'outputs').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root/'outputs') as tmp:
        staged = []
        for (folder, _), game in zip(SHEETS, (DAILY539, LOTTO649)):
            directory = root/'docs/reports'/folder/'trends'
            trend = json.loads((directory/'latest.json').read_bytes())
            periods, _ = load_periods(root, trend, game=game)
            path = Path(tmp)/(folder+'.pdf')
            draw_horizontal(path, periods, trend, game)
            staged.append((path, directory/'five-groups-horizontal.pdf'))
        for path, target in staged:
            path.replace(target)
    pair = build_five_groups_bundle(root, horizontal=True)
    build_four_page_bundle(root)
    build_ten_page_bundle(root)
    return pair


if __name__ == '__main__':
    print(rebuild())
