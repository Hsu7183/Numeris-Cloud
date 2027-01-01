"""Thirty-draw ranking-position hit trends, traced to the preceding original report."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
import json
import subprocess
import re
import shutil
import tempfile

from pypdf import PdfReader, PdfWriter
from typing import NamedTuple

from scripts.build_five_groups_bundle import build_print_bundles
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
    anchors, candidates, fragments = {}, [], {}

    def visitor(text, matrix, position, font, size):
        text = text.strip()
        if abs(matrix[0] - 1) > 1e-5 or abs(matrix[3] - 1) > 1e-5:
            return
        top = height - position[5]
        if text:
            fragments.setdefault(round(top, 3), []).append((position[4], text))
        if text.startswith('最後一窗快照'):
            anchors['frequency'] = top
        elif text.startswith('全表球號出現次數'):
            anchors['counts'] = top
        if re.fullmatch(r'\d{2}', text):
            candidates.append((position[4], top, int(text)))

    text = page.extract_text(visitor_text=visitor)
    # Embedded CJK font subsets can split a heading across several text runs.
    for top, parts in fragments.items():
        heading = ''.join(value for _, value in sorted(parts, key=lambda part: part[0]))
        if '最後一窗快照' in heading:
            anchors['frequency'] = top
        if '全表球號出現次數' in heading:
            anchors['counts'] = top
    for kind, low, high in [('frequency', 41, 44), ('counts', 99, 102)]:
        if kind in anchors:
            # Enlarged first-panel watermarks reserve a taller band above the
            # ball labels. Keep reading both the old and current ball rows.
            low, high = anchors[kind] + 12, anchors[kind] + (24 if kind == 'frequency' else 18)
        strips[kind] = [(x, number) for x, top, number in candidates if low <= top <= high]
    # Older pre-draw sheets used 資料截至 between the issue date and last draw.
    dates = re.findall(r'(\d{4}-\d{2}-\d{2})\s*(?:資料截至|最新開獎日)\s*(\d{4}-\d{2}-\d{2})', text)
    if not dates:
        return None
    report_date, cutoff = dates[-1]
    result = {'cutoff': cutoff, 'report_date': report_date, 'source_pdf': path.name}
    from scripts.a4_numbered_308 import pdf_fields, printed_value
    marked = pdf_fields(page)
    if marked:
        frequency = sorted((r for r in marked if (r['panel'], r['part'], r['field']) ==
                            (6, 'Upper', 'Number')), key=lambda r: r['rank'])
        values = {r['number']: printed_value(r) for r in marked
                  if (r['panel'], r['field']) == (7, 'Frequency')}
        result['frequency'] = [printed_value(r) for r in frequency]
        if (len(result['frequency']) != game.balls
                or set(result['frequency']) != set(range(1, game.balls + 1))):
            raise ValueError(f'Incomplete 308-draw frequency strip in {path}')
        result['frequency_window'] = 308
        put_counts(result, values, 'latest_308_actual_draws', game)
        return result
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


def frequency_ranking(history, *, gap_first=False, game=DAILY539, window=18):
    """Use the original sheet's actual window, including the new 308-draw strips."""
    recent = history[-window:]
    if len(recent) < window:
        raise ValueError(f'At least {window} preceding draws required')
    counts = Counter(n for draw in recent for n in draw['numbers'])
    gaps = {n: next((i for i, row in enumerate(reversed(recent)) if n in row['numbers']), window + 1)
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
                     'ranked_numbers': list(ranking) if ranking else [],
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


WATERMARK_ROWS = (5, 10, 15, 20, 25, 30, 33)  # Row 33 is the last blank writing row.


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


def score_history(draws, metadata, game):
    """Rank before the draw, then color using 200 draws through the scored day."""
    history = sorted(draws, key=lambda row: row['draw_date'])[-229:]
    validate_history(history, metadata['cutoff']['draw_date'], required=229)
    scores = json.loads(subprocess.check_output(
        ['node', str(Path(__file__).with_name('report_score_history.cjs'))],
        input=json.dumps(dict(balls=game.balls, draws=history[::-1])).encode('utf-8'),
    ))
    current = [r['score'] for r in sorted(metadata['ranking'], key=lambda r: r['number'])]
    if scores[history[-1]['draw_date']] != current or len(scores) != 30:
        raise ValueError('Adjacent scores disagree with the daily report')
    return scores


def score_palette(bands):
    from reportlab.lib.colors import HexColor
    return [(band['minimum'], band['label'], HexColor(band['foreground'])) for band in bands]


def hit_color(palette, score):
    return next(rgb for cutoff, _, rgb in palette if score >= cutoff)


def paint_table(path, title, table, report_date, game=DAILY539, *, writing_days, scores, bands):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4, landscape
    from scripts.report_five_groups import DATE_AND_COUNT_GRAY
    from scripts.report_font import register_report_font

    light = register_report_font()
    width, height = landscape(A4)
    c = canvas.Canvas(str(path), pagesize=(width, height))
    label = '今彩539' if game == DAILY539 else game.name
    rows = table['rows']
    c.setTitle(f"{label}｜{title}趨勢表｜近30期｜{rows[-1]['date']}")
    c.setAuthor('Numeris')
    left, right, date_right, x0 = 18, width - 18, 56, 76
    top, body, bottom = 54, 71, height - 18
    totals_top = bottom - 18
    days = [row['date'] for row in rows] + writing_days
    row_h = (totals_top - body) / len(days)
    step = (right - x0) / game.balls
    palette = score_palette(bands)

    def text(x, y, value, size, align='center', color=None, *, gray=0):
        if color is None:
            c.setFillGray(gray)
        else:
            c.setFillColor(color)
        c.setFont(light, size)
        method = {'left': c.drawString, 'center': c.drawCentredString, 'right': c.drawRightString}
        method[align](x, height - y, str(value))

    def line(x1, y1, x2, y2, weight=.35, gray=.52):
        c.setStrokeGray(gray)
        c.setLineWidth(weight)
        c.line(x1, height - y1, x2, height - y2)

    def ring(x, y, r):
        c.setStrokeGray(0)
        c.setLineWidth(.5)
        c.circle(x, height - y, r, stroke=1, fill=0)

    text(left, 28, label, 17, 'left')
    line(left + 78, 14, left + 78, 30, 1, .35)
    text(left + 90, 28, title + '趨勢表', 16, 'left')
    span = f"{days[0]}   –   {rows[-1]['date']}".replace('-', '/')
    text(right - 154, 27, span, 10.5, 'right', gray=DATE_AND_COUNT_GRAY)
    line(right - 141, 17, right - 141, 28, .7, .4)
    text(right, 27, '近 30 期開獎紀錄  ＋  3 期手寫', 10, 'right')
    ring(left + 4.5, 41.5, 4.1)
    hit_key = '當期 5 個獎號' if game == DAILY539 else '當期 6 個主號，特別號不計'
    note = f'{hit_key}　｜　依開獎前原表排名，僅命中球號按開獎後分數上色　｜　淺灰數字為名次'
    if table['reconstructed_rows']:
        note += '　＊為回推'
    text(left + 14, 44.5, note, 8.5, 'left')
    text(right - 212, 44.5, '相鄰／星號分色', 8.5, 'right')
    for idx, (_, name, color) in enumerate(palette):
        text(right - 184 + idx * 43, 44.5, name, 8.5, color=color)

    text((left + date_right)/2, top + 11.6, '日期', 8.5, gray=DATE_AND_COUNT_GRAY)
    text((date_right + x0)/2, top + 11.6, '星期', 8.2, gray=DATE_AND_COUNT_GRAY)
    text((left + x0)/2, totals_top + 12.2, '各欄命中', 9, gray=DATE_AND_COUNT_GRAY)
    line(left, top, left, bottom, 1, .08)
    line(date_right, top, date_right, totals_top, .55, .3)
    for col in range(game.balls + 1):
        x = x0 + col * step
        if col in (0, game.balls):
            line(x, top, x, bottom, 1, .08)
        elif col % 5 == 0:
            line(x, top, x, bottom, .7, .2)
        else:
            line(x, top, x, bottom)
        if col < game.balls:
            text(x + step/2, top + 11.6, f'{col+1:02}', 8.7)
            text(x + step/2, totals_top + 12.4, table['totals'][col], 9.5, gray=DATE_AND_COUNT_GRAY)
    for y in (top, body, totals_top, bottom):
        line(left, y, right, y, 1.05, .08)

    dates = trend_date_labels([r['date'] for r in rows], writing_days)
    for i, day in enumerate(days):
        y = body + i * row_h
        if i == len(rows):
            line(left, y, right, y, 1.4, 0)
        elif i and i % 5 == 0:
            line(left, y, right, y, .75, .22)
        elif i:
            line(left, y, right, y)
        guide = i + 1 in WATERMARK_ROWS
        if guide:
            c.saveState()
            c.addLiteral('/Artifact BMC')
            c.setFillGray(.74)
            c.setFont(light, 4.7 if game == DAILY539 else 4.2)
            for col in range(game.balls):
                c.drawString(x0 + col * step + .8, height - y - 4.4, f'{col+1:02}')
            c.addLiteral('EMC')
            c.restoreState()
        marker = '*' if day in table['reconstructed_rows'] else ''
        text((left + date_right)/2, y + row_h/2 + 3, dates[i].split('（')[0] + marker,
             8.7, gray=DATE_AND_COUNT_GRAY)
        text((date_right + x0)/2, y + row_h/2 + 3, '一二三四五六日'[date.fromisoformat(day).weekday()],
             8.5, gray=DATE_AND_COUNT_GRAY)
        if i >= len(rows):
            continue
        row = rows[i]
        for col, ball in enumerate(row['ranked_numbers']):
            color = None
            hit = ball in row['actual_numbers']
            cx = x0 + (col + .5) * step + (1.45 if guide else 0)
            cy = y + row_h/2 + (.95 if guide else 0)
            if hit:
                color = hit_color(palette, scores[day][ball - 1])
                ring(cx, cy, 5.35 if guide else 5.95)
            size = (7.8 if hit else 8.1) if guide else (8.5 if hit else 9.1)
            text(cx, cy + size * .35, f'{ball:02}', size, color=color)
    c.showPage()
    c.save()


def export_trends(root, metadata, directory, draws, sources, *, game=DAILY539, original_pdf=None):
    import pypdfium2 as pdfium
    original_pdf = original_pdf or directory.parent/'latest.pdf'
    data={'report_date':metadata['report_date'],'cutoff':metadata['cutoff']['draw_date'],
          'generated_at':datetime.now(timezone.utc).isoformat(),
          'window':30,'columns':'ranking_position','count_scope':'displayed_30_draws',
          'frequency':hit_rows(draws,sources,'frequency',game=game),'counts':hit_rows(draws,sources,'counts',game=game)}
    data['scores_by_draw_date'] = score_history(draws, metadata, game)
    data['score_colors'] = metadata['score_colors']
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
                        writing_days=data['write_in_dates'], scores=data['scores_by_draw_date'],
                        bands=data['score_colors'])
            pages.append(pdf)
            titles.append(title)
        from scripts.report_five_groups import (
            load_periods, draw_sheet, five_group_stats, selection_history, previous_selection,
        )
        periods, writing = load_periods(root, data, draws, sources, game=game)
        stats = five_group_stats(periods, metadata, game)
        history = selection_history(directory, game, draws, stats['selection'])
        stats['previous_selection'] = previous_selection(root, game, history, data, draws, sources, periods)
        (stage/'selection-history.json').write_text(
            json.dumps(history, ensure_ascii=False, indent=2, sort_keys=True)+'\n', encoding='utf-8')
        pdf = stage/'five-groups.pdf'
        draw_sheet(pdf, periods, writing, game=game, stats=stats, scores=data['scores_by_draw_date'],
                   bands=data['score_colors'])
        from scripts.report_horizontal import draw_horizontal
        draw_horizontal(stage/'five-groups-horizontal.pdf', periods, data, game)
        pages.append(pdf)
        titles.append('五區球號對照表')
        data['five_groups'] = {
            'window': len(periods), 'start': periods[0]['day'], 'end': periods[-1]['day'],
            **stats,
            'replayed_dates': [p['day'] for p in periods if p['replayed']],
            'rebuilt_omission_dates': [p['day'] for p in periods if p['rebuilt']],
        }
        if game == LOTTO649:
            data['five_groups']['simulation_by_date'] = {
                p['day']: p['groups'][0] for p in periods
            }
            for row, period in zip(data['counts']['rows'][-len(periods):], periods):
                if period['replayed']:
                    sources[row['source_cutoff']]['five_groups'] = period['groups']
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
        if len(PdfReader(stage/'latest-with-trends.pdf').pages) != 4:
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
    build_print_bundles(root)
    print('30-draw trends:',{k:data[k]['verified_rows'] for k in ('frequency','counts')})
    return data
