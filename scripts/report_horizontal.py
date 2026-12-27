"""Print five-zone horizontal coverage for both games. Run with python -m scripts.report_horizontal."""
from collections import Counter
from datetime import date
from itertools import accumulate
import json
from pathlib import Path
import tempfile

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas

from scripts.build_five_groups_bundle import build_five_groups_bundle, build_four_page_bundle, SHEETS
from scripts.report_five_groups import (
    DAILY539, LOTTO649, ROOT, WINDOW, load_periods, panel_widths, register_fonts,
)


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
    full = [r for r in rows if r['count'] == game.picks]
    lotto = game == LOTTO649
    name, noun = ('大樂透', '主號') if lotto else ('今彩539', '獎號')
    zones = ['隨機模擬', '官網真實資料', '星號對應', '最後遺漏 14 名' if lotto else '最後遺漏 11 名', '每日圖形']
    thin = register_fonts()
    width, height = landscape(A4)
    left, right = 23, width - 23
    pdf = Canvas(str(path), pagesize=(width, height), invariant=1)
    pdf.setTitle(f"{name}｜五區橫向核對紀錄｜{trend['cutoff']}")
    pdf.setAuthor('Numeris')

    def text(x, y, value, size=10, font='Sheet', gray=0, align='center'):
        pdf.setFillGray(gray)
        pdf.setFont(font, size)
        draw = {'left': pdf.drawString, 'center': pdf.drawCentredString, 'right': pdf.drawRightString}
        draw[align](x, height - y, str(value))

    def line(x1, y1, x2, y2, weight=.45, gray=.45):
        pdf.setStrokeGray(gray)
        pdf.setLineWidth(weight)
        pdf.line(x1, height - y1, x2, height - y2)

    def mark(x, y, number, hit, size=10):
        if hit:
            pdf.setStrokeGray(0)
            pdf.setLineWidth(.55)
            pdf.circle(x, height - y, size * .79, stroke=1, fill=0)
        text(x, y + .35 * size, f'{number:02}', size,
             'Helvetica-Bold' if hit else 'Helvetica', 0 if hit else .79)

    def grid(edges, top, bottom, labels, head=27):
        for i, x in enumerate(edges):
            line(x, top, x, bottom, .8 if x in (left, right) else .5, .18)
            if i < len(labels):
                text((x + edges[i+1])/2, top + head/2 + 3.6, labels[i], 10,
                     'Sheet' if labels[i].startswith('開獎日') else 'SheetBold')
        for y in (top, top + head, bottom):
            line(left, y, right, y, .85, 0)

    text(left, 35, name, 18, 'SheetBold', align='left')
    line(left+87, 19, left+87, 37, .8, 0)
    text(left+101, 35, '五區橫向核對紀錄', 17, 'SheetBold', align='left')
    span = f"{rows[0]['date']:%Y/%m/%d}   –   {rows[-1]['date']:%Y/%m/%d}"
    text(right-65, 34, span, 12, thin, align='right')
    text(right, 34, '近 18 期', 11, 'Sheet', align='right')
    line(left, 49, right, 49, 1, 0)
    text(left, 73, f'五區合併後，當期 {game.picks} 個{noun}全數出現', 14, 'SheetBold', align='left')
    text(right, 74, f'{len(full)} 期  /  18 期     {len(full)/WINDOW:.1%}', 16, 'SheetBold', align='right')
    note = '黑圈表示該區有命中，淡灰浮水印表示該區未命中。同號跨區只算一次。'
    text(left, 94, note + ('特別號不計。' if lotto else ''), 10, align='left')
    text(right, 94, '圈數包含跨區重複的號碼', 9.5, align='right')

    if len(full) == 1:
        # With one qualifying draw, show exactly which zones covered each number.
        r = full[0]
        text(left, 128, f"原表第 {r['index']} 列", 12, 'SheetBold', align='left')
        text(left+108, 128, r['date'].strftime('%Y/%m/%d'), 13, thin, align='left')
        text(left+200, 128, f"第 {r['issue']} 期", 11, 'Sheet', align='left')
        text(right, 128, f"共圈 {r['circles']} 次", 12, 'SheetBold', align='right')
        edges = [left] + [left+77+i*(right-left-146)/5 for i in range(6)] + [right]
        centers = [(x+y)/2 for x, y in zip(edges, edges[1:])]
        grid(edges, 144, 452, [noun, *zones, '圈數'])
        step = (423-171)/game.picks
        for i, ball in enumerate(r['numbers']):
            y = 171 + (i+.5)*step
            if i:
                line(left, y-step/2, right, y-step/2)
            text(centers[0], y+4.5, f'{ball:02}', 13, 'Helvetica-Bold')
            for x, group in zip(centers[1:6], r['groups']):
                mark(x, y, ball, ball in group, 13)
            text(centers[-1], y+4, sum(ball in g for g in r['groups']), 12, 'Helvetica-Bold')
        line(left, 423, right, 423, .8, 0)
        text(centers[0], 441, '合計', 10, 'SheetBold')
        for x, n in zip(centers[1:], [*map(len, r['groups']), r['circles']]):
            text(x, 441, n, 11.5, 'Helvetica-Bold')
    else:
        # All matches fit on one landscape sheet, even if all 18 draws qualify.
        edges = [left, left+38, left+121] + [
            left+250+i*(right-left-288)/5 for i in range(6)] + [right]
        centers = [(x+y)/2 for x, y in zip(edges, edges[1:])]
        grid(edges, 110, 452, ['原表列', '開獎日／期別', f'{game.picks} 個{noun}', *zones, '圈數'])
        if not full:
            text(width/2, 284, f'近 18 期沒有同一期集齊 {game.picks} 個{noun}的紀錄', 15, 'SheetBold')
        step = 315 / max(1, len(full))
        for i, r in enumerate(full):
            y = 137 + (i+.5)*step
            if i:
                line(left, y-step/2, right, y-step/2)
            text(centers[0], y+3.5, r['index'], 10.5, 'Helvetica-Bold')
            compact = step < 27
            d = r['date']
            weekday = '一二三四五六日'[d.weekday()]
            text(centers[1]-6, y-1, d.strftime('%m/%d'), 8.5 if compact else 11.5, thin)
            text(centers[1]+17, y-1, weekday, 7.5 if compact else 9, 'Sheet')
            text(centers[1], y+(6.7 if compact else 11), r['issue'], 7 if compact else 9, thin)
            for k, ball in enumerate(r['numbers']):
                part = (k+.5)/game.picks
                text(edges[2]+part*(edges[3]-edges[2]), y+3.7, f'{ball:02}', 11, 'Helvetica-Bold')
                for j, group in enumerate(r['groups'], 3):
                    mark(edges[j]+part*(edges[j+1]-edges[j]), y, ball, ball in group,
                         9 if compact else (9.8 if lotto else 10.5))
            text(centers[-1], y+3.8, r['circles'], 11, 'Helvetica-Bold')

    # The complete chronological index also shows near misses and empty windows.
    text(left, 477, f'每期不同{noun}數', 11, 'SheetBold', align='left')
    text(right, 477, '下方圈起的期別為全部命中', 9.5, align='right')
    slot = (right-left)/WINDOW
    for i, row in enumerate(rows):
        x = left + (i+.5)*slot
        text(x, 498, row['date'].strftime('%m/%d'), 9.5, thin)
        if row['count'] == game.picks:
            pdf.setStrokeGray(0)
            pdf.setLineWidth(.7)
            pdf.circle(x, height-515, 9, stroke=1, fill=0)
        text(x, 519, row['count'], 11, 'Helvetica-Bold' if row['count'] == game.picks else 'Helvetica')
    line(left, 536, right, 536, .9, 0)
    distribution = Counter(row['count'] for row in rows)
    text(left, 558, '近 18 期分布', 10.5, 'SheetBold', align='left')
    for i, n in enumerate(range(game.picks, -1, -1)):
        x = left+96+(i+.5)*(right-left-96)/(game.picks+1)
        text(x, 558, f'{n} 個　{distribution[n]} 期', 10, 'SheetBold' if i == 0 else 'Sheet')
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
    return pair


if __name__ == '__main__':
    print(rebuild())
