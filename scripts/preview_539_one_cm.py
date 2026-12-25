"""A4 preview of six-month draws at nominal 10 mm type size."""
from pathlib import Path
from datetime import date, timedelta
import calendar,json,math
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader
import pypdfium2 as pdfium
ROOT=Path(__file__).resolve().parents[1]
source=json.loads((ROOT/'docs/data/539-workbench.json').read_text(encoding='utf-8-sig'))
all_draws=sorted(source['draws'],key=lambda r:r['draw_date'])
cutoff=date.fromisoformat(all_draws[-1]['draw_date'])
y,m=divmod(cutoff.year*12+cutoff.month-1-5,12)
start=date(y,m+1,1)
records=[r for r in all_draws if r['draw_date']>=start.isoformat()]
next_date=cutoff
for i in range(20):
 next_date+=timedelta(days=1)
 while next_date.weekday()==6:next_date+=timedelta(days=1)
 records.append({'draw_date':next_date.isoformat(),'numbers':[]})
out=ROOT/'output/pdf/539-monthly';out.mkdir(parents=True,exist_ok=True)
path=out/'539-6months-1cm-preview.pdf'
pdfmetrics.registerFont(TTFont('CJK','C:/Windows/Fonts/msjh.ttc',subfontIndex=0))
W,H=A4;c=canvas.Canvas(str(path),pagesize=A4)
size=72/2.54;rows=22;perpage=44;pages=math.ceil(len(records)/perpage)
month_first={}
for r in records:month_first.setdefault(r['draw_date'][:7],r['draw_date'])
def txt(x,y,value,size=8,center=True):
 c.setFont('CJK',size)
 (c.drawCentredString if center else c.drawString)(x,H-y,str(value))
for page in range(pages):
 txt(20,28,'今彩539｜6個月・1公分字體試排',15,False)
 txt(20,47,f'獎號字級28.35 pt（標稱10 mm）｜資料截至 {cutoff}｜第{page+1}/{pages}頁',8.5,False)
 txt(20,63,'由左欄往右欄接續；日期縮小、月初維持原大小；最後20期獎號留白。',7.5,False)
 for col in range(2):
  block=records[page*perpage+col*rows:page*perpage+(col+1)*rows]
  if not block:continue
  pw=(W-48)/2;x=20+col*(pw+8);top=94;rh=31.5
  widths=[32,18]+[(pw-50)/5]*5;bounds=[x]
  for w in widths:bounds.append(bounds[-1]+w)
  bottom=top+len(block)*rh;c.setLineWidth(.45)
  c.rect(x,H-bottom,pw,bottom-76)
  for yy in [top]+[top+i*rh for i in range(1,len(block))]:c.line(x,H-yy,x+pw,H-yy)
  for bx in bounds[1:3]:c.line(bx,H-76,bx,H-bottom)
  for bx in bounds[3:7]:c.line(bx,H-top,bx,H-bottom)
  txt((bounds[0]+bounds[1])/2,88,'日期',7.5)
  txt((bounds[1]+bounds[2])/2,88,'星期',7)
  txt((bounds[2]+bounds[7])/2,88,'開出獎號（5碼）',8)
  for i,r in enumerate(block):
   d=date.fromisoformat(r['draw_date']);mid=top+(i+.5)*rh
   label=f'{d.month}/{d.day:02}' if month_first[r['draw_date'][:7]]==r['draw_date'] else f'{d.day:02}'
   txt((bounds[0]+bounds[1])/2,mid+2.5,label,8 if '/' in label else 7)
   txt((bounds[1]+bounds[2])/2,mid+2.5,'一二三四五六日'[d.weekday()],8)
   for j,n in enumerate(r['numbers']):txt((bounds[j+2]+bounds[j+3])/2,mid+size*.34,f'{n:02}',size)
 txt(20,H-18,'A4直式｜列印選「實際大小／100%」才會保留標稱1公分字級。',7,False)
 c.showPage()
c.save();assert len(PdfReader(path).pages)==pages
pdf=pdfium.PdfDocument(str(path))
for i in range(pages):pdf[i].render(scale=1.5).to_pil().save(out/f'539-6months-1cm-page-{i+1}.png')
pdf.close();print(f'{pages} A4 pages; {len(records)-20} draws; 20 future rows; font {size:.4f} pt')
