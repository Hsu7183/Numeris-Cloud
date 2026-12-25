"""Thirty-draw ranking-position hit trends, traced to the preceding original report."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from pathlib import Path
import json
import os
import re
import shutil
import tempfile

from pypdf import PdfReader, PdfWriter


def original_rankings(path):
    """Read only the two unscaled 39-number strips in the original PDF."""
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
    dates = re.findall(r'資料截至\s*(\d{4}-\d{2}-\d{2})', text)
    if not dates:
        return None
    result = {'cutoff': dates[-1], 'report_date': path.stem, 'source_pdf': path.name}
    for kind, entries in strips.items():
        numbers = [number for _, number in sorted(entries)]
        result[kind] = numbers if len(numbers) == 39 and set(numbers) == set(range(1, 40)) else None
    return result


def frequency_ranking(history):
    """Same preceding-18-draw frequency/gap ordering as the original report."""
    recent = history[-18:]
    if len(recent) < 18:
        raise ValueError('At least 18 preceding draws required')
    counts = Counter(n for draw in recent for n in draw['numbers'])
    gaps = {n: next((i for i, row in enumerate(reversed(recent)) if n in row['numbers']), 19)
            for n in range(1, 40)}
    return sorted(range(1, 40), key=lambda n: (-counts[n], -gaps[n], n))


def hit_rows(draws, sources, kind, limit=30):
    """Count hits per ranking position inside the displayed rolling window."""
    history = sorted(draws, key=lambda row: (row['draw_date'], row['draw_no']))
    totals = [0] * 39
    rows = []
    for index in range(max(1, len(history) - limit), len(history)):
        draw, previous = history[index], history[index - 1]
        source = sources.get(previous['draw_date'])
        ranking = source.get(kind) if source else None
        origin = 'original_pdf' if ranking else 'missing_original'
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
                     'actual_numbers': draw['numbers'], 'source_cutoff': previous['draw_date'],
                     'source_pdf': source.get('source_pdf') if source else None,
                     'origin': origin, 'positions': positions, 'cells': cells})
    return {'rows': rows, 'totals': totals,
            'verified_rows': sum(row['origin'] != 'missing_original' for row in rows),
            'missing_rows': [row['date'] for row in rows if row['origin'] == 'missing_original']}


def collect_sources(root, draws, metadata, directory):
    cache = directory / 'rank-snapshots.json'
    sources = json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
    history = sorted(draws, key=lambda row: row['draw_date'])
    targets = {history[i - 1]['draw_date']: history[i]['draw_date']
               for i in range(max(1, len(history) - 30), len(history))}
    candidates = {}
    for path in sorted((root / 'docs/reports/daily539/archive').glob('*.pdf')):
        if path.stem < min(targets):
            continue
        item = original_rankings(path)
        if not item or item['cutoff'] not in targets or item['report_date'] > targets[item['cutoff']]:
            continue
        # Prefer the report dated on the target draw day, still using preceding results.
        old = candidates.get(item['cutoff'])
        if old is None or item['report_date'] > old['report_date']:
            candidates[item['cutoff']] = item
    for cutoff, candidate in candidates.items():
        if cutoff not in sources:
            sources[cutoff] = candidate
        else:
            for kind in ('frequency', 'counts'):
                if not sources[cutoff].get(kind) and candidate.get(kind):
                    sources[cutoff][kind] = candidate[kind]
    cutoff = metadata['cutoff']['draw_date']
    # Seal the current original ranking for the next draw; never regenerate a past
    # count ranking using later AI briefs or a changed report layout.
    sources.setdefault(cutoff, {
        'cutoff': cutoff, 'report_date': metadata['report_date'],
        'source_pdf': metadata['report_date'] + '.pdf',
        'frequency': [x['number'] for x in metadata['lastWindowSnapshot']],
        'counts': [x['number'] for x in metadata['whole_report_number_counts']],
    })
    return sources


def paint_table(path, title, table, report_date, color):
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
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

    def text(x, y, value, size=8, ink='#111111', center=False):
        c.setFillColor(HexColor(ink)); c.setFont('TrendCJK', size)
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
    for index,row in enumerate(rows):
        y=top+(index+1)*row_height+9
        marker='*' if row['origin']=='missing_original' else ''
        text(left+date_width/2,y,row['date'][5:].replace('-','/')+marker,8,center=True)
        for col,value in enumerate(row['cells']):
            if value:text(left+date_width+(col+.5)*cell_width,y,value,9,color,True)
        if row['origin']=='missing_original':
            text(left+date_width+8,y,'原表未留存該排名，保留空白',6.5,'#777777')
    c.setStrokeColor(HexColor(color));c.setLineWidth(1)
    c.rect(left,height-bottom,width-left*2,row_height,fill=0,stroke=1)
    text(left,bottom+17,'近30期累計',8)
    for col,value in enumerate(table['totals']):
        text(left+date_width+(col+.5)*cell_width,bottom+17,value,7.5,center=True)
    text(left,bottom+33,f"有效 {table['verified_rows']}／{len(rows)} 期；實際命中共 {sum(table['totals'])} 格。",8)
    if table['missing_rows']:
        text(left,bottom+46,'* 缺少原始次數排名的日期不補猜，亦不加入累計。自本次起每日保存原表排名。',7.5)
    else:
        text(left,bottom+46,'空白＝該位置當期未命中；格內1、2、3…為此視窗內該位置累計命中次序。',7.5)
    text(left,bottom+59,'頻漏缺少存檔時依前18期官方資料重算；次數排名僅採當時原表，不使用後來資料回填。',7)
    c.showPage();c.save()


def build_trend_reports(root, metadata):
    import pypdfium2 as pdfium
    directory=root/'docs/reports/daily539/trends';directory.mkdir(parents=True,exist_ok=True)
    draws=json.loads((root/'docs/data/539-workbench.json').read_text(encoding='utf-8'))['draws']
    sources=collect_sources(root,draws,metadata,directory)
    data={'report_date':metadata['report_date'],'cutoff':metadata['cutoff']['draw_date'],
          'generated_at':metadata['generated_at'],
          'window':30,'columns':'ranking_position','count_scope':'displayed_30_draws',
          'frequency':hit_rows(draws,sources,'frequency'),'counts':hit_rows(draws,sources,'counts')}
    (root/'outputs').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root/'outputs') as tmp:
        stage=Path(tmp)
        for kind,title,color in [('frequency','頻漏','#a22c43'),('counts','次數','#126d80')]:
            pdf=stage/(kind+'.pdf');paint_table(pdf,title,data[kind],metadata['report_date'],color)
            assert len(PdfReader(pdf).pages)==1
            doc=pdfium.PdfDocument(str(pdf));doc[0].render(scale=2).to_pil().save(stage/(kind+'.png'));doc.close()
        writer=PdfWriter()
        for pdf in [root/'docs/reports/daily539/latest.pdf',stage/'frequency.pdf',stage/'counts.pdf']:
            writer.append(str(pdf))
        with (stage/'latest-with-trends.pdf').open('wb') as f:writer.write(f)
        assert len(PdfReader(stage/'latest-with-trends.pdf').pages)==3
        (stage/'latest.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (stage/'rank-snapshots.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        for file in stage.iterdir():shutil.copyfile(file,directory/file.name)
        archive=directory/'archive';archive.mkdir(exist_ok=True)
        shutil.copyfile(stage/'latest-with-trends.pdf',archive/(metadata['report_date']+'.pdf'))
    print('30-draw trends:',{k:data[k]['verified_rows'] for k in ('frequency','counts')})
    return data
