"""Thirty-draw ranking-position hit trends, traced to the preceding original report."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import shutil
import tempfile

from pypdf import PdfReader, PdfWriter
from scripts.daily539_trend_replay import legacy_counts, replay_counts, replay_inputs


def original_rankings(path):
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
    dates = re.findall(r'(\d{4}-\d{2}-\d{2})\s*資料截至\s*(\d{4}-\d{2}-\d{2})', text)
    if not dates:
        return None
    report_date, cutoff = dates[-1]
    result = {'cutoff': cutoff, 'report_date': report_date, 'source_pdf': path.name}
    for kind, entries in strips.items():
        numbers = [number for _, number in sorted(entries)]
        result[kind] = numbers if len(numbers) == 39 and set(numbers) == set(range(1, 40)) else None
    if '依漏多→頻多排序' in text:
        result['frequency_order'] = 'gap_first'
    if not result['counts'] and '全表球號出現次數' not in text and '未再開出號碼' in text:
        put_counts(result, legacy_counts(text), 'recounted_pdf')
    elif result['counts']:
        printed = re.findall(r'(?m)^ *(\d{2})\s*\n *(\d+)次 *$', text.split('全表球號出現次數')[-1])
        values = {int(n): int(value) for n, value in printed}
        if len(printed) != 39 or sorted(values, key=lambda n: (-values[n], n)) != result['counts']:
            raise ValueError(f'Inconsistent printed count ranking in {path}')
    return result


def put_counts(source, values, origin):
    if set(values) != set(range(1, 40)) or any(type(v) is not int or v < 0 for v in values.values()):
        raise ValueError('Expected one count for every ball')
    source['counts'] = sorted(values, key=lambda n: (-values[n], n))
    source['counts_by_ball'] = [values[n] for n in range(1, 40)]
    source['counts_origin'] = origin


def frequency_ranking(history, *, gap_first=False):
    """Same preceding-18-draw frequency/gap ordering as the original report."""
    recent = history[-18:]
    if len(recent) < 18:
        raise ValueError('At least 18 preceding draws required')
    counts = Counter(n for draw in recent for n in draw['numbers'])
    gaps = {n: next((i for i, row in enumerate(reversed(recent)) if n in row['numbers']), 19)
            for n in range(1, 40)}
    if gap_first:
        return sorted(range(1, 40), key=lambda n: (-gaps[n], -counts[n], n))
    return sorted(range(1, 40), key=lambda n: (-counts[n], -gaps[n], n))


def hit_rows(draws, sources, kind, limit=30):
    """Count hits per ranking position inside the displayed rolling window."""
    history = sorted(draws, key=lambda row: (row['draw_date'], row['draw_no']))
    totals = [0] * 39
    rows = []
    for index in range(max(1, len(history) - limit), len(history)):
        draw, previous = history[index], history[index - 1]
        if (len(draw['numbers']) != 5 or len(set(draw['numbers'])) != 5 or
                any(type(n) is not int or not 1 <= n <= 39 for n in draw['numbers'])):
            raise ValueError(f"Invalid 539 draw {draw['draw_no']}")
        source = sources.get(previous['draw_date'])
        ranking = source.get(kind) if source else None
        origin = source.get(kind + '_origin', 'original_pdf') if ranking else 'missing_original'
        if not ranking and kind == 'frequency':
            ranking = frequency_ranking(history[:index])
            origin = 'recalculated_from_preceding_draws'
        if ranking and (len(ranking) != 39 or set(ranking) != set(range(1, 40))):
            raise ValueError('Invalid original 39-position ranking')
        positions = sorted(ranking.index(n) + 1 for n in draw['numbers']) if ranking else []
        cells = [0] * 39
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


def validate_history(history, cutoff):
    if len(history) < 48 or history[-1]['draw_date'] != cutoff:
        raise ValueError('Need 30 draws plus 18 earlier draws through the report cutoff')
    for previous, draw in zip(history[-48:-1], history[-47:]):
        if previous['draw_date'] >= draw['draw_date']:
            raise ValueError('Duplicate or out-of-order draw date')
        if previous['draw_date'][:4] == draw['draw_date'][:4]:
            consecutive = int(draw['draw_no']) == int(previous['draw_no']) + 1
        else:
            consecutive = int(str(draw['draw_no'])[-6:]) == 1
        if not consecutive:
            raise ValueError(f"Draw sequence gap before {draw['draw_no']}")


def collect_sources(root, draws, metadata, directory):
    cache = directory / 'rank-snapshots.json'
    sources = json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
    history = sorted(draws, key=lambda row: row['draw_date'])
    current = metadata['cutoff']['draw_date']
    validate_history(history, current)
    targets = {history[i-1]['draw_date']: history[i]['draw_date']
               for i in range(len(history)-30, len(history))}
    archive = root/'docs/reports/daily539/archive'
    candidates = {}
    unresolved = {d for d, target in targets.items()
                  if not (sources.get(d, {}).get('counts') and sources[d].get('frequency')
                          and sources[d].get('cutoff') == d and d <= sources[d]['report_date'] <= target)}
    # Explicitly retained printouts take precedence over nightly regenerations.
    # A Sunday printout can be the original used for Monday's draw.
    for priority, folder in enumerate((archive, archive/'preceding', archive/'download-originals')):
        for path in sorted(folder.glob('*.pdf')):
            stamp = re.search(r'\d{4}-\d{2}-\d{2}', path.stem)
            if not stamp or not min(targets) <= stamp[0] <= current:
                continue
            if priority < 2 and not any(day <= stamp[0] <= targets[day] for day in unresolved):
                continue
            item = original_rankings(path)
            if not item or item['cutoff'] not in targets:
                continue
            day = item['cutoff']
            if not day <= item['report_date'] <= targets[day]:
                continue
            if priority and not (item['frequency'] and item['counts']):
                continue
            item['source_pdf'] = path.relative_to(archive).as_posix()
            key = (priority, item['report_date'])
            if day not in candidates or key > candidates[day][0]:
                candidates[day] = (key, item)

    for index in range(len(history)-30, len(history)):
        cutoff = history[index-1]['draw_date']
        target = targets[cutoff]
        item = sources.get(cutoff, {})
        if item and (item.get('cutoff') != cutoff or not cutoff <= item['report_date'] <= target):
            item = {}
        candidate = candidates.get(cutoff)
        if candidate and (candidate[0][0] == 2 or cutoff in unresolved):
            item = candidate[1]
        if not item.get('counts'):
            inputs = replay_inputs(root, target, cutoff)
            records = json.loads((root/'reports/539-adjacent-source.json').read_text(encoding='utf-8'))
            prior = {r['draw_date']: r for r in records if r['draw_date'] <= cutoff}
            prior.update({r['draw_date']: r for r in history[:index]})
            values = replay_counts(root, target, cutoff, prior.values(), inputs)
            item = {'cutoff': cutoff, 'report_date': target, 'source_pdf': None}
            put_counts(item, values, 'replayed_report')
            absent = [label for key, label in [('brief', 'AI快報'), ('california', '加州天天樂')]
                      if not inputs.get(key)]
            item['counts_note'] = '依前一期資料重建原表' + ('，未計入缺少的' + '、'.join(absent) if absent else '')
        if item.get('counts_origin') == 'recounted_pdf':
            item['counts_note'] = '舊版沒有次數列，依原表實際列出的球號重新計數'
        if 'counts_by_ball' in item:
            values = item['counts_by_ball']
            if len(values) != 39 or sorted(range(1, 40), key=lambda n: (-values[n-1], n)) != item['counts']:
                raise ValueError(f'Inconsistent reconstructed ranking for {target}')
        gap_first = item.get('frequency_order') == 'gap_first'
        expected = frequency_ranking(history[:index], gap_first=gap_first)
        if not item.get('frequency'):
            item['frequency'] = expected
            item['frequency_origin'] = 'recalculated_from_preceding_draws'
            item['frequency_note'] = '由前18期開獎資料重算'
        elif expected != item['frequency']:
            raise ValueError(f'Frequency ranking disagrees with prior 18 draws for {target}')
        if gap_first:
            item['frequency_note'] = '依當日原表，先比漏期、再比頻率'
        sources[cutoff] = item

    # Only the not-yet-scored snapshot can change. Replace a post-draw evening
    # baseline with the following day's actual sheet as its inputs arrive.
    pending = {
        'cutoff': current, 'report_date': metadata['report_date'],
        'source_pdf': 'preceding/' + current + '.pdf',
        'frequency': [x['number'] for x in metadata['lastWindowSnapshot']],
        'counts': [x['number'] for x in metadata['whole_report_number_counts']],
    }
    if pending['frequency'] != frequency_ranking(history):
        raise ValueError('Current frequency ranking disagrees with official draws')
    if (len(pending['counts']) != 39 or set(pending['counts']) != set(range(1, 40)) or
            metadata['whole_report_number_counts'] != sorted(metadata['whole_report_number_counts'],
                                                             key=lambda x: (-x['count'], x['number']))):
        raise ValueError('Invalid current count ranking')
    if pending['report_date'] < sources.get(current, {}).get('report_date', ''):
        raise ValueError('Refusing to roll back the pending original report')
    sources[current] = pending
    return sources


WATERMARK_ROWS = (10, 15, 20)  # One-based draw rows, excluding the heading.


def paint_table(path, title, table, report_date):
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
    c.setTitle('今彩539 ' + title + ' 近30期 ' + report_date)

    def text(x, y, value, size=8, center=False):
        c.setFillGray(0); c.setFont('TrendCJK', size)
        (c.drawCentredString if center else c.drawString)(x, height - y, str(value))

    rows = table['rows']; left=18; date_width=72; top=83; row_height=13.5
    cell_width=(width - left*2 - date_width)/39; bottom=top+(len(rows)+1)*row_height
    text(left, 28, '539 趨勢圖｜' + title, 17)
    text(left, 45, f"最近 {len(rows)} 期｜{rows[0]['date']} ～ {rows[-1]['date']}｜輸出 {report_date}", 9)
    text(left, 61, '欄位01～39＝前一期原表的排名位置；當期5個獎號對應的位置，每中一次累加1。', 8.5)
    text(left, 75, '日期由舊到新，最新一期在最下方；每次只取近30期，累計也從這30期第一列開始。', 8.5)
    for col in range(40):
        x=left+date_width+col*cell_width
        c.setLineWidth(.7 if col%5==0 else .25);c.line(x,height-top,x,height-bottom)
    c.setLineWidth(.7);c.line(left,height-top,left,height-bottom)
    for row in range(len(rows)+2):
        y=height-top-row*row_height;c.setLineWidth(.3);c.line(left,y,width-left,y)
    text(left+date_width/2,top+9,'開獎日期',8,center=True)
    for col in range(39):
        text(left+date_width+(col+.5)*cell_width,top+9,f'{col+1:02}',8.5,center=True)
    for index,row in enumerate(rows, start=1):
        row_top = top + index * row_height
        y = row_top + 9
        guide = index in WATERMARK_ROWS
        if guide:
            # Decorative column guides are separate from the 5 actual hits.
            c.saveState()
            c.addLiteral('/Artifact BMC')
            c.setFillGray(.74)
            c.setFont('Helvetica', 6.5)
            for col in range(39):
                x = left + date_width + col * cell_width
                c.drawString(x + 1, height - row_top - 6, f'{col+1:02}')
            c.addLiteral('EMC')
            c.restoreState()
        marker='*' if row['date'] in table['reconstructed_rows'] else ''
        text(left+date_width/2,y,row['date'][5:].replace('-','/')+marker,8,center=True)
        for col,value in enumerate(row['cells']):
            if not value:
                continue
            x = left + date_width + col * cell_width
            if guide:
                # Keep even two-digit totals clear of the upper-left guide.
                size = min(9, 9 / pdfmetrics.stringWidth(str(value), 'TrendCJK', 1))
                text(x + cell_width - 5.2, row_top + 11, value, size, center=True)
            else:
                text(x + cell_width / 2, y, value, 9, center=True)
    c.setStrokeGray(0);c.setLineWidth(1)
    c.rect(left,height-bottom,width-left*2,row_height,fill=0,stroke=1)
    text(left,bottom+17,'近30期累計',8)
    for col,value in enumerate(table['totals']):
        text(left+date_width+(col+.5)*cell_width,bottom+17,value,7.5,center=True)
    rebuilt = len(table['reconstructed_rows'])
    text(left,bottom+33,f"共 {len(rows)} 期，每期 5 格，合計 {sum(table['totals'])} 格。原表直接讀取 {len(rows)-rebuilt} 期，回推 {rebuilt} 期。",8)
    text(left,bottom+46,'黑字為近 30 期內該排名位置的累計命中次數。第 10、15、20 列的淺灰色 01～39 為排名位置，不計入命中。',7.5)
    if title == '頻漏':
        exceptions = [row['date'][5:].replace('-', '/') for row in rows if '先比漏期' in row['note']]
        note = '依前 18 期計算，先比頻率、再比漏期。'
        if exceptions:
            note += '、'.join(exceptions) + ' 沿用當時原表，先比漏期、再比頻率。'
    else:
        note = '按原表球號出現次數由多到少，同次數按球號升序。回推使用舊表逐格計數或依當期資料重建，詳見網頁逐期核對。'
    text(left,bottom+59,('* 代表回推。' if rebuilt else '') + note,7.5)
    c.showPage();c.save()


def build_trend_reports(root, metadata):
    import pypdfium2 as pdfium
    directory=root/'docs/reports/daily539/trends';directory.mkdir(parents=True,exist_ok=True)
    (root/'outputs').mkdir(exist_ok=True)
    draws=json.loads((root/'docs/data/539-workbench.json').read_text(encoding='utf-8'))['draws']
    sources=collect_sources(root,draws,metadata,directory)
    data={'report_date':metadata['report_date'],'cutoff':metadata['cutoff']['draw_date'],
          'generated_at':datetime.now(timezone.utc).isoformat(),
          'window':30,'columns':'ranking_position','count_scope':'displayed_30_draws',
          'frequency':hit_rows(draws,sources,'frequency'),'counts':hit_rows(draws,sources,'counts')}
    for kind in ('frequency','counts'):
        table = data[kind]
        if (table['verified_rows'] != 30 or sum(table['totals']) != 150 or
                any(len(set(row['positions'])) != 5 for row in table['rows'])):
            raise ValueError(f'Incomplete 30-draw {kind} trend. Retaining last complete output.')
    with tempfile.TemporaryDirectory(dir=root/'outputs') as tmp:
        stage=Path(tmp)
        for kind,title in [('frequency','頻漏'),('counts','次數')]:
            pdf=stage/(kind+'.pdf');paint_table(pdf,title,data[kind],metadata['report_date'])
            assert len(PdfReader(pdf).pages)==1
            doc=pdfium.PdfDocument(str(pdf));doc[0].render(scale=2).to_pil().save(stage/(kind+'.png'));doc.close()
        writer=PdfWriter()
        for pdf in [root/'docs/reports/daily539/latest.pdf',stage/'frequency.pdf',stage/'counts.pdf']:
            writer.append(str(pdf))
        with (stage/'latest-with-trends.pdf').open('wb') as f:writer.write(f)
        assert len(PdfReader(stage/'latest-with-trends.pdf').pages)==3
        (stage/'latest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (stage/'rank-snapshots.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        # A later build can overwrite a calendar day's archive after the draw.
        # Retain the exact sheet that supplied the as-yet-unscored rankings.
        current = metadata['cutoff']['draw_date']
        original = directory.parent/'archive'/sources[current]['source_pdf']
        original.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(directory.parent/'latest.pdf', stage/'pending.pdf')
        check = original_rankings(stage/'pending.pdf')
        if not check or any(check[k] != sources[current][k] for k in ('cutoff','report_date','frequency','counts')):
            raise ValueError('PDF and data disagree on the next original rankings')
        (stage/'pending.pdf').replace(original)
        for file in stage.iterdir():
            file.replace(directory/file.name)
        archive=directory/'archive';archive.mkdir(exist_ok=True)
        shutil.copyfile(directory/'latest-with-trends.pdf',archive/(metadata['report_date']+'.pdf'))
    print('30-draw trends:',{k:data[k]['verified_rows'] for k in ('frequency','counts')})
    return data
