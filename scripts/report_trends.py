"""Thirty-draw ranking-position hit trends, traced to the preceding original report."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
import json
import os
import re
import shutil
import tempfile

from pypdf import PdfReader, PdfWriter
from typing import NamedTuple

from scripts.daily539_report_data import choose_target_date


class TrendGame(NamedTuple):
    name: str
    balls: int
    picks: int
    code: str


DAILY539 = TrendGame('539', 39, 5, 'TW_DAILY539')
LOTTO649 = TrendGame('大樂透', 49, 6, 'TW_LOTTO649')


def original_rankings(path, game=DAILY539):
    """Read the two printed strips or recount sheets predating the strips."""
    page = PdfReader(path).pages[0]
    height = float(page.mediabox.height)
    strips = {'frequency': [], 'counts': []}

    def visitor(text, matrix, position, font, size):
        text = text.strip()
        if not re.fullmatch(r'\d{2}', text):
            return
        if abs(matrix[0] - 1) > 1e-5 or abs(matrix[3] - 1) > 1e-5:
            return
        top = height - position[5]
        for kind, low, high in [('frequency', 41, 44), ('counts', 99, 102)]:
            if low <= top <= high:
                strips[kind].append((position[4], int(text)))

    text = page.extract_text(visitor_text=visitor)
    # Older pre-draw sheets used 資料截至 between the issue date and last draw.
    dates = re.findall(r'(\d{4}-\d{2}-\d{2})\s*(?:資料截至|最新開獎日)\s*(\d{4}-\d{2}-\d{2})', text)
    if not dates:
        return None
    report_date, cutoff = dates[-1]
    result = {'cutoff': cutoff, 'report_date': report_date, 'source_pdf': path.name}
    for kind, entries in strips.items():
        numbers = [number for _, number in sorted(entries)]
        result[kind] = numbers if len(numbers) == game.balls and set(numbers) == set(range(1, game.balls + 1)) else None
    if '依漏多→頻多排序' in text:
        result['frequency_order'] = 'gap_first'
    if game == DAILY539 and not result['counts'] and '全表球號出現次數' not in text and '未再開出號碼' in text:
        from scripts.daily539_trend_replay import legacy_counts
        put_counts(result, legacy_counts(text), 'recounted_pdf')
    elif result['counts']:
        printed = re.findall(r'(?m)^ *(\d{2})\s*\n *(\d+)(次?) *$', text.split('全表球號出現次數')[-1])
        values = {int(n): int(value) for n, value, _ in printed}
        # Both games used to print the unit in every cell.
        units = [i for i, (_, _, unit) in enumerate(printed) if unit]
        valid_units = units == [0] or units == list(range(game.balls))
        if (len(printed) != game.balls or not valid_units or
                sorted(values, key=lambda n: (-values[n], n)) != result['counts']):
            raise ValueError(f'Inconsistent printed count ranking in {path}')
        if game == LOTTO649:
            put_counts(result, values, 'original_pdf', game)
    return result


def put_counts(source, values, origin, game=DAILY539):
    if set(values) != set(range(1, game.balls + 1)) or any(type(v) is not int or v < 0 for v in values.values()):
        raise ValueError('Expected one count for every ball')
    source['counts'] = sorted(values, key=lambda n: (-values[n], n))
    source['counts_by_ball'] = [values[n] for n in range(1, game.balls + 1)]
    source['counts_origin'] = origin


def frequency_ranking(history, *, gap_first=False, game=DAILY539):
    """Same preceding-18-draw frequency/gap ordering as the original report."""
    recent = history[-18:]
    if len(recent) < 18:
        raise ValueError('At least 18 preceding draws required')
    counts = Counter(n for draw in recent for n in draw['numbers'])
    gaps = {n: next((i for i, row in enumerate(reversed(recent)) if n in row['numbers']), 19)
            for n in range(1, game.balls + 1)}
    if gap_first:
        return sorted(range(1, game.balls + 1), key=lambda n: (-gaps[n], -counts[n], n))
    return sorted(range(1, game.balls + 1), key=lambda n: (-counts[n], -gaps[n], n))


def hit_rows(draws, sources, kind, limit=30, *, game=DAILY539):
    """Count hits per ranking position inside the displayed rolling window."""
    history = sorted(draws, key=lambda row: (row['draw_date'], row['draw_no']))
    totals = [0] * game.balls
    rows = []
    for index in range(max(1, len(history) - limit), len(history)):
        draw, previous = history[index], history[index - 1]
        if (len(draw['numbers']) != game.picks or len(set(draw['numbers'])) != game.picks or
                any(type(n) is not int or not 1 <= n <= game.balls for n in draw['numbers'])):
            raise ValueError(f"Invalid {game.name} draw {draw['draw_no']}")
        source = sources.get(previous['draw_date'])
        ranking = source.get(kind) if source else None
        origin = source.get(kind + '_origin', 'original_pdf') if ranking else 'missing_original'
        if not ranking and kind == 'frequency':
            ranking = frequency_ranking(history[:index], game=game)
            origin = 'recalculated_from_preceding_draws'
        if ranking and (len(ranking) != game.balls or set(ranking) != set(range(1, game.balls + 1))):
            raise ValueError(f'Invalid original {game.balls}-position ranking')
        positions = sorted(ranking.index(n) + 1 for n in draw['numbers']) if ranking else []
        cells = [0] * game.balls
        for position in positions:
            totals[position - 1] += 1
            cells[position - 1] = totals[position - 1]
        rows.append({'date': draw['draw_date'], 'draw_no': draw['draw_no'],
                     'positions_by_ball': [ranking.index(n)+1 for n in draw['numbers']] if ranking else [],
                     'actual_numbers': draw['numbers'], 'source_cutoff': previous['draw_date'],
                     'source_pdf': source.get('source_pdf') if source else None,
                     'report_date': source.get('report_date') if source else None,
                     'note': source.get(kind + '_note', '') if source else '',
                     'origin': origin, 'positions': positions, 'cells': cells})
    return {'rows': rows, 'totals': totals,
            'verified_rows': sum(row['origin'] != 'missing_original' for row in rows),
            'reconstructed_rows': [row['date'] for row in rows
                                   if row['origin'] in ('recounted_pdf', 'replayed_report',
                                                        'recalculated_from_preceding_draws')],
            'missing_rows': [row['date'] for row in rows if row['origin'] == 'missing_original']}


def validate_history(history, cutoff, required=48):
    if len(history) < required or history[-1]['draw_date'] != cutoff:
        raise ValueError(f'Need {required} draws through the report cutoff')
    for previous, draw in zip(history[-required:-1], history[1-required:]):
        if previous['draw_date'] >= draw['draw_date']:
            raise ValueError('Duplicate or out-of-order draw date')
        if previous['draw_date'][:4] == draw['draw_date'][:4]:
            consecutive = int(draw['draw_no']) == int(previous['draw_no']) + 1
        else:
            consecutive = int(str(draw['draw_no'])[-6:]) == 1
        if not consecutive:
            raise ValueError(f"Draw sequence gap before {draw['draw_no']}")


WATERMARK_ROWS = (10, 15, 20, 33)  # Row 33 is the last blank writing row.


def write_in_dates(cutoff, game, target_date=None):
    """Start immediately after the last actual draw, even on a later printing day."""
    days = []
    previous = cutoff
    for _ in range(3):
        upcoming = choose_target_date(previous, previous, game_code=game.code).isoformat()
        # Include an explicitly scheduled extra draw without skipping regular draws.
        if target_date and previous < target_date < upcoming:
            upcoming = target_date
        days.append(upcoming)
        previous = upcoming
    return days


def trend_date_labels(draw_days, writing_days):
    """Continue the visible month across the divider into the writing rows."""
    labels = []
    previous_month = None
    for index, value in enumerate([*draw_days, *writing_days]):
        day = date.fromisoformat(value)
        month = (day.year, day.month)
        label = day.strftime('%m/%d' if month != previous_month else '%d')
        if index >= len(draw_days):
            label += '（' + '一二三四五六日'[day.weekday()] + '）'
        labels.append(label)
        previous_month = month
    return labels


def paint_table(path, title, table, report_date, game=DAILY539, *, writing_days):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    font = next((p for p in [os.environ.get('NUMERIS_REPORT_FONT', ''),
                            'C:/Windows/Fonts/msjh.ttc',
                            '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'] if p and Path(p).is_file()), None)
    if not font:
        raise RuntimeError('A CJK font is required')
    if 'TrendCJK' not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont('TrendCJK', font, subfontIndex=0))
    width, height = landscape(A4)
    c = canvas.Canvas(str(path), pagesize=(width, height))
    label = '今彩539' if game == DAILY539 else game.name
    c.setTitle(label + ' ' + title + ' 近30期｜最新開獎日 ' + table['rows'][-1]['date'])

    def text(x, y, value, size=8, center=False):
        c.setFillGray(0); c.setFont('TrendCJK', size)
        (c.drawCentredString if center else c.drawString)(x, height - y, str(value))

    rows = table['rows']; left=18; date_width=72; top=83; row_height=13.5
    cell_width=(width - left*2 - date_width)/game.balls
    # Leave the real draw rows and their running counts untouched.
    writing_rows = len(writing_days)
    dates = trend_date_labels([row['date'] for row in rows], writing_days)
    last_draw_bottom = top + (len(rows) + 1) * row_height
    bottom = last_draw_bottom + writing_rows * row_height
    text(left, 28, game.name + ' 趨勢圖｜' + title, 17)
    text(left, 45, f"近 {len(rows)} 期開獎日 {rows[0]['date']} ～ {rows[-1]['date']}｜製表日 {report_date}", 9)
    rule = '當期5個獎號' if game == DAILY539 else '當期6個主號（不含特別號）'
    text(left, 61, f'欄位01～{game.balls}＝前一期原表的排名位置；{rule}對應的位置，每中一次累加1。', 8.5)
    text(left, 75, f'日期由舊到新，近 30 期從第一列開始累計。粗框下方為預計開獎日，供手寫記錄下 {writing_rows} 期，不計入統計。', 8.5)
    for col in range(game.balls + 1):
        x=left+date_width+col*cell_width
        c.setLineWidth(.7 if col%5==0 else .25);c.line(x,height-top,x,height-bottom)
    c.setLineWidth(.7);c.line(left,height-top,left,height-bottom)
    for row in range(len(rows)+writing_rows+2):
        y=height-top-row*row_height;c.setLineWidth(.3);c.line(left,y,width-left,y)
    text(left+date_width/2,top+9,'開獎日期',8,center=True)
    for col in range(game.balls):
        text(left+date_width+(col+.5)*cell_width,top+9,f'{col+1:02}',8.5,center=True)
    def draw_guides(row_top):
        # Keep decorative column labels separate from scored cells.
        c.saveState()
        c.addLiteral('/Artifact BMC')
        c.setFillGray(.74)
        c.setFont('Helvetica', 6.5 if game == DAILY539 else 5.5)
        for col in range(game.balls):
            x = left + date_width + col * cell_width
            c.drawString(x + 1, height - row_top - 6, f'{col+1:02}')
        c.addLiteral('EMC')
        c.restoreState()

    for index,row in enumerate(rows, start=1):
        row_top = top + index * row_height
        y = row_top + 9
        guide = index in WATERMARK_ROWS
        if guide:
            draw_guides(row_top)
        marker='*' if row['date'] in table['reconstructed_rows'] else ''
        text(left+date_width/2,y,dates[index-1]+marker,8,center=True)
        for col,value in enumerate(row['cells']):
            if not value:
                continue
            x = left + date_width + col * cell_width
            if guide:
                # Keep even two-digit totals clear of the upper-left guide.
                space = 9 if game == DAILY539 else 6.5
                size = min(9, space / pdfmetrics.stringWidth(str(value), 'TrendCJK', 1))
                text(x + cell_width - (space/2 + .7), row_top + 11, value, size, center=True)
            else:
                text(x + cell_width / 2, y, value, 9, center=True)
    c.setStrokeGray(0);c.setLineWidth(1)
    c.rect(left,height-last_draw_bottom,width-left*2,row_height,fill=0,stroke=1)
    for index, label in enumerate(dates[len(rows):]):
        row_top = last_draw_bottom + index * row_height
        if len(rows) + index + 1 in WATERMARK_ROWS:
            draw_guides(row_top)
        text(left+date_width/2, row_top+9, label, 8, center=True)
    # Fit the notes on two lines below the writing space on landscape A4.
    totals_y, summary_y, note_y = 12, 24, 36
    text(left,bottom+totals_y,'近30期累計',8)
    for col,value in enumerate(table['totals']):
        text(left+date_width+(col+.5)*cell_width,bottom+totals_y,value,7.5,center=True)
    rebuilt = len(table['reconstructed_rows'])
    text(left,bottom+summary_y,f"共 {len(rows)} 期，每期 {game.picks} 格，合計 {sum(table['totals'])} 格。原表直接讀取 {len(rows)-rebuilt} 期，回推 {rebuilt} 期。",8)
    guide_label = '、'.join(map(str, WATERMARK_ROWS))
    text(left+280,bottom+summary_y,f'黑字為近 30 期內該排名位置的累計命中次數。第 {guide_label} 列的淺灰色 01～{game.balls} 為排名位置，不計入命中。',7.5)
    if title == '頻漏':
        exceptions = [row['date'][5:].replace('-', '/') for row in rows if '先比漏期' in row['note']]
        note = '依前 18 期計算，先比頻率、再比漏期。'
        if exceptions:
            note += '、'.join(exceptions) + ' 沿用當時原表，先比漏期、再比頻率。'
    elif game == LOTTO649:
        note = '按全表球號出現次數由多到少，同次數按球號升序。回推只用開獎前資料，缺少同期 AI 快報時略過該項，詳見逐期核對。'
    else:
        note = '按原表球號出現次數由多到少，同次數按球號升序。回推使用舊表逐格計數或依當期資料重建，詳見網頁逐期核對。'
    text(left,bottom+note_y,('* 代表回推。' if rebuilt else '') + note,7.5)
    c.showPage();c.save()


def export_trends(root, metadata, directory, draws, sources, *, game=DAILY539, original_pdf=None):
    import pypdfium2 as pdfium
    original_pdf = original_pdf or directory.parent/'latest.pdf'
    data={'report_date':metadata['report_date'],'cutoff':metadata['cutoff']['draw_date'],
          'generated_at':datetime.now(timezone.utc).isoformat(),
          'window':30,'columns':'ranking_position','count_scope':'displayed_30_draws',
          'frequency':hit_rows(draws,sources,'frequency',game=game),'counts':hit_rows(draws,sources,'counts',game=game)}
    data['write_in_dates'] = write_in_dates(data['cutoff'], game, metadata.get('target_date'))
    if game == LOTTO649:
        data.update(game_code=game.code, ball_count=49, main_number_count=6,
                    special_number_included_in_statistics=False)
        data['counts']['replayed_without_brief'] = [
            row['date'] for row in data['counts']['rows']
            if row['origin'] == 'replayed_report' and not sources[row['source_cutoff']]['brief_commit']
        ]
    for kind in ('frequency','counts'):
        table = data[kind]
        if (table['verified_rows'] != 30 or sum(table['totals']) != 30 * game.picks or
                any(len(set(row['positions'])) != game.picks for row in table['rows'])):
            raise ValueError(f'Incomplete 30-draw {kind} trend. Retaining last complete output.')
    with tempfile.TemporaryDirectory(dir=root/'outputs') as tmp:
        stage=Path(tmp)
        pages = [original_pdf]
        titles = ['總表']
        for kind,title in [('frequency','頻漏'),('counts','次數')]:
            pdf=stage/(kind+'.pdf')
            paint_table(pdf, title, data[kind], metadata['report_date'], game,
                        writing_days=data['write_in_dates'])
            pages.append(pdf)
            titles.append(title)
        if game == DAILY539:
            from scripts.build_539_five_groups import load_periods, draw_sheet
            periods, writing = load_periods(root, data, draws, sources)
            pdf = stage/'five-groups.pdf'
            draw_sheet(pdf, periods, writing)
            pages.append(pdf)
            titles.append('五區球號對照表')
            data['five_groups'] = {
                'window': len(periods), 'start': periods[0]['day'], 'end': periods[-1]['day'],
                'replayed_dates': [p['day'] for p in periods if p['replayed']],
                'rebuilt_omission_dates': [p['day'] for p in periods if p['rebuilt']],
            }
        writer=PdfWriter()
        for pdf in pages:
            if len(PdfReader(pdf).pages) != 1:
                raise ValueError(f'Expected single-page report: {pdf.name}')
            if pdf != original_pdf:
                with pdfium.PdfDocument(str(pdf)) as doc:
                    doc[0].render(scale=2).to_pil().save(pdf.with_suffix('.png'))
            writer.append(str(pdf))
        label = '今彩539' if game == DAILY539 else game.name
        writer.add_metadata({'/Title': f"{label} {'、'.join(titles)}｜最新開獎日 {data['cutoff']}"})
        with (stage/'latest-with-trends.pdf').open('wb') as f:writer.write(f)
        if len(PdfReader(stage/'latest-with-trends.pdf').pages) != (4 if game == DAILY539 else 3):
            raise ValueError('Incomplete daily PDF bundle')
        (stage/'latest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (stage/'rank-snapshots.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        # A later build can overwrite a calendar day's archive after the draw.
        # Retain the exact sheet that supplied the as-yet-unscored rankings.
        current = metadata['cutoff']['draw_date']
        original = directory.parent/'archive'/sources[current]['source_pdf']
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original_pdf, stage/'pending.pdf')
        check = original_rankings(stage/'pending.pdf', game)
        keys = ['cutoff', 'report_date', 'frequency', 'counts']
        if game == LOTTO649:
            keys.append('counts_by_ball')
        if not check or any(check[k] != sources[current][k] for k in keys):
            raise ValueError('PDF and data disagree on the next original rankings')
        (stage/'pending.pdf').replace(original)
        for file in stage.iterdir():
            file.replace(directory/file.name)
        archive=directory/'archive';archive.mkdir(exist_ok=True)
        shutil.copyfile(directory/'latest-with-trends.pdf',archive/(metadata['report_date']+'.pdf'))
    print('30-draw trends:',{k:data[k]['verified_rows'] for k in ('frequency','counts')})
    return data
