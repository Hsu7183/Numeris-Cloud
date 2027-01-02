from pathlib import Path
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4,landscape
from reportlab.pdfbase import pdfmetrics
from scripts.report_font import register_report_font
from reportlab.lib.colors import HexColor
import pypdfium2 as pdfium
from pypdf import PdfReader
import sys,json
from collections import Counter

combined=True
pending=True

import argparse,subprocess,tempfile,shutil
from datetime import datetime,date,timedelta
from zoneinfo import ZoneInfo
from scripts.daily539_report_data import remaining_groups,star_pairs,choose_target_date,figure_nine,whole_report_counts,omission_groups,longest_omission,cooccurrence_extremes,previous_day_draw
from scripts.daily539_blank_report import calculate_blank_summaries
from scripts.daily_report_panels import draw_omission_panel, draw_report_panels, draw_zone_indexes, draw_line_zone_indexes
from scripts.first_panel_308 import summarize as summarize_first_panel_308, replay as replay_first_panel
from scripts.california_daily import refresh as refresh_california
from scripts.a4_numbered_308 import calculate as calculate_a4_308, draw_top, draw_rank_strip
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--date',default=datetime.now(ZoneInfo('Asia/Taipei')).date().isoformat())
parser.add_argument('--target-date')
parser.add_argument('--reuse-current-panels',action='store_true',help='Reuse verified non-A4 panels only when cutoff and report date match')
args=parser.parse_args()
report_date=date.fromisoformat(args.date)
california=refresh_california(ROOT,report_date.isoformat())
data=json.loads(subprocess.check_output(['node',str(ROOT/'scripts/calculate_539_daily_report.cjs'),f'--date={report_date.isoformat()}'],cwd=ROOT,text=True,encoding='utf-8'))
if data['cutoff']['draw_date']>report_date.isoformat():raise ValueError('Future dated source')
previous_539=previous_day_draw(data['draws'],report_date.isoformat())
first_panel_replay=replay_first_panel(data['draws'],data['cutoff'],ball_count=39,main_count=5)
first_panel_308=summarize_first_panel_308(first_panel_replay)
first_panel_replay['statistics']=first_panel_308
a4_308=calculate_a4_308(data['draws'],data['cutoff'],balls=39,picks=5,
                      adjacent_ranking=data['ranking'],lower_statistics=first_panel_308)
previous_file=ROOT/'docs/reports/daily539/latest.json'
previous_target=json.loads(previous_file.read_text(encoding='utf-8')).get('target_date') if previous_file.exists() else None
target_date=date.fromisoformat(args.target_date) if args.target_date else choose_target_date(
    report_date.isoformat(), data['cutoff']['draw_date'], previous_target, game_code='TW_DAILY539')
groups=remaining_groups(data['draws'],target_date.isoformat(),data['cutoff']['draw_date'],offsets=(4,2,9,10),sunday_forward=True)
union=sorted({n for g in groups for n in g['numbers']})
figure=figure_nine(data['ranking'])
if args.reuse_current_panels:
 cached=json.loads((ROOT/'docs/reports/daily539/latest.json').read_bytes())
 if (cached['report_date']!=report_date.isoformat() or any(cached['cutoff'][k]!=data['cutoff'][k] for k in ('draw_no','draw_date','numbers'))):
  raise ValueError('Cached panels must have the same verified cutoff and report date')
 report_tables={'blank_summaries':cached['blank_summaries'],'ai_brief':cached['ai_brief_comparison']}
else:
 report_tables=calculate_blank_summaries(ROOT, include_ai=True)
blank_summaries=report_tables['blank_summaries']
ai_brief=report_tables['ai_brief']
omissions=omission_groups(data['draws'],data['cutoff']['draw_date'])
longest=longest_omission(data['draws'],data['cutoff']['draw_date'])
co=cooccurrence_extremes(data['draws'])
report_counts=a4_308['counts']
provisional=data['cutoff']['draw_date']<(target_date-timedelta(days=1)).isoformat()
register_report_font()
out=ROOT/'docs/reports/daily539';out.mkdir(parents=True,exist_ok=True)
(ROOT/'outputs').mkdir(exist_ok=True)
tmp=tempfile.TemporaryDirectory(dir=ROOT/'outputs');stage=Path(tmp.name)
p=stage/'latest.pdf'
c=canvas.Canvas(str(p),pagesize=landscape(A4));PW,PH=landscape(A4)
c.setTitle('今彩539 A4每日總表｜最新開獎日 '+data['cutoff']['draw_date'])
# Reserve a top strip for the 39-ball snapshot while keeping one landscape A4.
c.saveState()
c.translate(0, PH*(1-.79)-122)
c.scale(1,.79)
L=20; TOP=22; TOTAL=PW-40; left=0; right=0; cw=(TOTAL-left-right)/39; rh=15.25; hh=45
X=L+left; R=X+cw*39; BOT=TOP+hh+31*rh
ink='#000000';note='#000000';muted='#000000'
score_bands=[
 (4,'4分以上','#7c2bbd','#ffffff'),
 (3,'3分段','#c42938','#ffffff'),
 (2,'2分段','#a85a00','#ffffff'),
 (1,'1分段','#145ab4','#ffffff'),
 (0,'0分','#000000','#ffffff'),
]
scores_by_number={r['number']:r['score'] for r in data['ranking']}
def score_style(number):
 return next((foreground,background) for minimum,_,foreground,background in score_bands if scores_by_number[number]>=minimum)
def rect(x,y,w,h,fill,stroke=None):
 c.setFillColor(HexColor('#ffffff'));c.setStrokeColor(HexColor('#000000'));c.setLineWidth(.25);c.rect(x,PH-y-h,w,h,fill=1,stroke=bool(stroke))
def line(x1,y1,x2,y2,color='#a3a8a0',width=.3,dash=None):
 c.setStrokeColor(HexColor('#000000'));c.setLineWidth(min(width,.3));c.setDash([]);c.line(x1,PH-y1,x2,PH-y2);c.setDash([])

def middle_divider(x,y1,y2):
 c.setStrokeColor(HexColor('#000000'));c.setLineWidth(.3);c.setDash([2,2]);c.line(x,PH-y1,x,PH-y2);c.setDash([])
def txt(x,y,s,size=8,color=ink,align='center'):
 if color.lower() not in ('#000000', '#ffffff'):size*=.85
 c.setFillColor(HexColor(color));c.setFont('CJK',size)
 getattr(c,{'center':'drawCentredString','left':'drawString','right':'drawRightString'}[align])(x,PH-y-size*.35,str(s))
def cy(row):return TOP+hh+(row-.5)*rh
def cx(col):return X+(col-.5)*cw
rect(L,TOP,TOTAL,BOT-TOP,'#ffffff')
for i in range(40):
 if i!=20:line(X+i*cw,TOP+15,X+i*cw,BOT,'#9da49b',.35)
for x in [X,R]:line(x,TOP,x,BOT,'#525c52',.55)
for y in [TOP,TOP+15,TOP+30,TOP+hh,BOT]:line(L,y,L+TOTAL,y,'#525c52',.55)
for row in range(1,31):line(L,TOP+hh+row*rh,L+TOTAL,TOP+hh+row*rh,'#969e92',.3)
for row in [5,10,14,16,17,20,21,22,24,26,30]:line(L,TOP+hh+row*rh,R,TOP+hh+row*rh,'#4b574b',.75,[3,2])
for col in range(0,40,4):
 if col==20:middle_divider(X+col*cw,TOP,BOT)
 else:line(X+col*cw,TOP,X+col*cw,BOT,'#5b655a',.7,[3,2])
for group in range(10):
 a=group*4;b=min(a+4,39);txt(X+(a+b)*cw/2,TOP+7.5,group+1,9)
for col,label in [(4,'1*'),(5,'2*'),(7,'3*'),(11,'4*'),(17,'5*'),(19,'6*'),(24,'7*'),(26,'8*'),(28,'9*'),(35,'10*')]:txt(cx(col),TOP+23,label,7,muted)
for col in range(1,40):txt(cx(col),TOP+37.5,col,9)
for row in range(1,32):
 if row in [16,22,26,28,31]:continue
 for col in range(1,40):
  if row in [6,11,18,23,24,25,27]:txt(cx(col),cy(row),col,6.1,'#7e877c')
  elif row<=14:txt(cx(col),cy(row),1 if row<=5 else 2 if row<=10 else 3,3.2,'#9ba395')
  elif row in [19,20,21] and 5<=col<=16:txt(cx(col),cy(row),col,6,'#939b8f')
for row in [15,22]:
 for col,label in [(4,'4*1'),(5,'5*2'),(7,'7*3'),(11,'11*4'),(17,'17*5'),(19,'19*6'),(26,'26*8'),(28,'28*9'),(35,'35*10')]:txt(cx(col),cy(row),label,4.6,'#8f968b')
for col,label in [(12,'*4'),(17,'*5'),(19,'*6'),(26,'*8')]:txt(cx(col),cy(17),label,8,'#91988c')
ranking=[r['number'] for r in data['ranking']]
matrix=[ranking[row::4] for row in range(4)]
for row,nums in enumerate(matrix,18):
 for j,n in enumerate(nums):
  foreground,background=score_style(n)
  rect(X+(20+j)*cw+.4,TOP+hh+16*rh+(row-18)*10+.5,cw-.8,9,background)
  txt(X+20*cw+(j+.5)*cw,TOP+hh+16*rh+(row-18)*10+5,f'{n:02}',8.8,foreground)
txt(X+4*cw,cy(31),'（2　4　5　7）',8)
footer=[(10,'滿'),(12,'2'),(13,'1~3'),(15,'3'),(17,'4'),(18,'1~2'),(20,'5'),(21,'2'),(23,'6'),(24,'2~3'),(26,'7'),(27,'1'),(29,'8'),(30,'有')]
for col,s in footer:txt(cx(col),cy(31),s,7)
txt(R-12,cy(30),'m　0　0　3~4',6,align='right')
if combined:
 assert ranking==[r['number'] for r in data['ranking']]
 def panel_dash(x,y,width):
  c.setStrokeColor(HexColor(ink));c.setLineWidth(.25);c.setDash([2,2])
  c.line(x,PH-y,x+width,PH-y);c.setDash([])
 draw_report_panels(data,co,canvas=c,page_height=PH,x=X+6,y=TOP+hh+4,width=R-X-12,height=rh*10-8,
                    txt=txt,rect=rect,line=line,dash=panel_dash,score_style=score_style,
                    simulation_label=f"當日基線｜內建模擬 {data['simN']} 期｜種子 {data['seed']}｜W＝{data['W']} 期",
                    window_label='全')
 pairs=star_pairs(data['ranking'])
 sy=TOP+hh+rh*10+5; sx=X+6; sw=R-X-12; sh=rh*4-11
 rect(sx,sy,sw,sh,'#fffefb','#a5b5a6');rect(sx,sy,sw,15,'#edf1eb','#a5b5a6')
 txt(sx+7,sy+7.5,'第3區｜星號對應球號｜依球號由小到大',8,ink,'left')
 for j,(n,star) in enumerate(pairs):
  a=sx+j*sw/10
  if j:line(a,sy+15,a,sy+sh,'#b4bfb0',.4)
  txt(a+sw/20,sy+25,f'{n:02}',11,score_style(n)[0])
  txt(a+sw/20,sy+39,f'{star}*',7.8,muted)
 draw_zone_indexes(c,PH,3,[(n,sx+j*sw/10+1,sy+20.3) for j,(n,star) in enumerate(pairs)])
 draw_rank_strip(c,PH,a4_308,x=X,y=TOP+hh+14*rh,width=R-X,row_height=rh,
                 txt=txt,rect=rect,line=line,score_style=score_style)
 if pending:
  px=X+6; py=TOP+hh+16*rh+2; pw=19*cw-12; ph=5*rh-4
  ox=px; oy=py
  rect(ox,oy,px+pw-ox,ph,'#ffffff','#000000')
  txt(ox+5,oy+9,'遺漏統計｜3、1、8、9期',7.5,ink,'left')
  line(ox,oy+17,px+pw,oy+17)
  for i,group in enumerate(omissions):
   yy=oy+22+i*10
   txt(ox+5,yy,f"{group['gap']}期",8,ink,'left')
   label='、'.join(f'{n:02}' for n in group['numbers']) or '一'
   size=8
   while pdfmetrics.stringWidth(label,'CJK',size)>px+pw-ox-35 and size>5:size-=.25
   txt(ox+31,yy,label,size,ink,'left')
  txt(ox+5,oy+ph-12,'定義參考：樂透研究院',5.8,ink,'left')
  txt(ox+5,oy+ph-4,'截至 '+data['cutoff']['draw_date']+'｜當期開出＝漏0',5.5,ink,'left')
  # Start after the widest row of the ranking matrix, above the window summaries.
  lx=X+(20+max(map(len,matrix)))*cw+2
  draw_omission_panel(c,PH,longest,x=lx,y=oy,width=R-lx-4,txt=txt,rect=rect,score_style=score_style)
 if pending:
  fx=X+6; fy=TOP+hh+21*rh+3; fw=19*cw-12; fh=55
  rect(fx,fy,fw,fh,'#fffefb','#a5b5a6')
  rect(fx,fy,fw,13,'#edf3ef','#a5b5a6')
  shape='、'.join(str(n) for n in figure['shape'])
  txt(fx+6,fy+6.5,'第5區｜每日圖形9碼｜'+report_date.strftime('%m/%d')+'・'+shape,7.6,note,'left')
  txt(fx+6,fy+24,'　'.join(f'{n:02}' for n in figure['sorted_numbers']),11.3,note,'left')
  order='｜'.join('、'.join(f'{n:02}' for n in col['numbers']) for col in figure['columns'])
  txt(fx+6,fy+40,'左起順序：'+order,6.9,note,'left')
  txt(fx+6,fy+50,'依最新排名及整數分組重算；統計參考。',6,muted,'left')
  draw_line_zone_indexes(c,PH,figure['sorted_numbers'],x=fx+6,baseline=fy+18.6,size=11.3)
 # AI brief intersection sits in the remaining lower-left table cells.
 ax=X+6; ay=TOP+hh+25*rh+3; aw=19*cw-12; ah=6*rh-6
 rect(ax,ay,aw,ah,'#ffffff','#000000')
 split=ax+45
 line(split,ay,split,ay+ah)
 txt(ax+26,ay+9,'相鄰次數',8)
 txt(split+6,ay+9,'AI快報也有提及',9,ink,'left')
 line(ax,ay+17,ax+aw,ay+17)
 for i,group in enumerate(ai_brief['groups']):
  yy=ay+26+i*11.5
  txt(ax+26,yy,f"{group['count']}次",9)
  label='、'.join(f'{n:02}' for n in group['numbers']) or '—'
  color=next(fg for minimum,_,fg,_ in score_bands if group['count']>=minimum)
  txt(split+6,yy,label,8,color,'left')
  line(ax,yy+6,ax+aw,yy+6)
 brief_note='來源 '+ai_brief['source_draw_date']+'；共同提及非命中。'
 if ai_brief['source_draw_date']!=data['cutoff']['draw_date']:
  brief_note+='注意：資料日期不同。'
 txt(ax+5,ay+ah-4,brief_note,6,ink,'left')
 # Compact summaries are painted inside the original table, not below the image.
 bx=X+20*cw+3; by=TOP+hh+16*rh+43; bw=R-bx-6; bh=25*rh-16*rh-46
 rect(bx,by,bw,bh,'#fffefb','#a5b5a6')
 summary_columns=[[],[]]
 for summary in blank_summaries:
  label=f"近 {summary['long']} → {summary['short']} 期"
  grouped=summary['long']==18 and summary['short']==6
  if grouped:
   entries=[label]+[f"次數 {g['count']}／"+' '.join(f'{n:02}' for n in g['numbers']) for g in summary['groups']]
  else:
   entries=[label+'：'+' '.join(f'{n:02}' for g in summary['groups'] for n in g['numbers'])]
  summary_columns[1 if grouped else 0].append(entries)
 column_width=bw/2
 for column,summary_entries in enumerate(summary_columns):
  for summary_size in [9.5,9,8.5,8,7.5,7,6.5]:
   summary_lines=[]
   for entries in summary_entries:
    for text in entries:
     current=''
     for token in text.split():
      candidate=(current+' ' if current else '')+token
      if current and pdfmetrics.stringWidth(candidate,'CJK',summary_size)>column_width-12:
       summary_lines.append(current);current=token
      else:current=candidate
     if current:summary_lines.append(current)
    summary_lines.append(None)
   required=sum(summary_size+0.5 if v is not None else 1 for v in summary_lines)
   if required<=bh-8:break
  else:raise ValueError('Blank summaries exceed table column area')
  cursor=by+6
  for textline in summary_lines:
   if textline is None:cursor+=1
   else:
    txt(bx+column*column_width+6,cursor,textline,summary_size,ink,'left');cursor+=summary_size+0.5
 # Morning-only sources share the bottom band, after all evening calculations.
 mx=bx; my=ay; mw=bw; mh=ah
 rect(mx,my,mw,mh,'#ffffff','#000000')
 half=mw/2; split=mx+half
 c.addLiteral('/Artifact <</NumerisBottom /Divider>> BDC')
 middle_divider(split,my,my+mh)
 c.addLiteral('EMC')
 txt(mx+6,my+10,'白天11:00｜加州天天樂',9,ink,'left')
 txt(split+6,my+10,'前一日今彩539',9,ink,'left')
 line(mx,my+19,mx+mw,my+19)
 ca=california['draw']
 txt(mx+6,my+31,report_date.isoformat()+(f"｜第{ca['draw_no']}期" if ca else '｜資料待更新'),8,ink,'left')
 if ca:
  txt(mx+6,my+43,'開出獎號',7.5,ink,'left')
  txt(mx+6,my+58,'　'.join(f'{n:02}' for n in ca['numbers']),13,ink,'left')
 else:
  txt(mx+6,my+52,'尚未取得當日有效獎號，等待更新。',8,ink,'left')
 txt(mx+6,my+mh-8,'來源：速彩｜以實際公布時間為準',6.3,ink,'left')
 previous=previous_539['draw']
 c.addLiteral('/Span <</NumerisBottom /Previous539 /NumerisField /DateIssue>> BDC')
 txt(split+6,my+31,previous_539['source_date']+(f"｜第{previous['draw_no']}期" if previous else ''),8,ink,'left')
 c.addLiteral('EMC')
 if previous:
  txt(split+6,my+43,'開出獎號',7.5,ink,'left')
  c.addLiteral('/Span <</NumerisBottom /Previous539 /NumerisField /Numbers>> BDC')
  txt(split+6,my+58,'　'.join(f'{n:02}' for n in previous['numbers']),13,ink,'left')
  c.addLiteral('EMC')
 else:
  c.addLiteral('/Span <</NumerisBottom /Previous539 /NumerisField /Status>> BDC')
  txt(split+6,my+52,'前一日無開獎' if previous_539['status']=='no_draw' else '尚未取得前一日有效獎號',9,ink,'left')
  c.addLiteral('EMC')
 txt(split+6,my+mh-8,'來源：今彩539官方開獎資料',6.3,ink,'left')
 txt(L,10,'今彩539｜上部：晚上 22:00 資料區　下部：白天 11:00 更新區',7,align='left')
 txt(L+TOTAL,10,f"製表日 {report_date.isoformat()}　最新開獎日 {data['cutoff']['draw_date']}（第{data['cutoff']['draw_no']}期）",8,ink,'right')
else:
 txt(L,10,'今彩539｜依照片重繪・保留可辨識筆記',7,align='left')
txt(L,BOT+9,'相鄰排名／星號分色：',6.5,align='left')
for i,(_,label,foreground,background) in enumerate(score_bands):
 lx=L+83+i*70
 txt(lx,BOT+7,label,6.8,foreground,'left')
txt(L,BOT+20,'號碼每日依相鄰分數自動分色。日期選號：目標日前4、2、9、10日；週日順延至週一，其餘無開獎日取最近已公布期。',6.5,align='left')
txt(L,BOT+30,f"相鄰排名與八組號碼沿用網站算法；模擬{data['simN']}期、種子{data['seed']}、窗口18期。模擬區為當日基線（種子自{data['seedBase']}起隨日期逐日+1），供與真實資料對照。統計供參考，非開獎預測。",6.5,muted,align='left')
c.restoreState()
draw_top(c,PH,PW,a4_308,txt=txt,rect=rect,line=line,score_style=score_style)
c.showPage();c.save()
assert len(PdfReader(p).pages)==1
doc=pdfium.PdfDocument(str(p));doc[0].render(scale=2).to_pil().save(p.with_suffix('.png'))
doc.close()
metadata={k:v for k,v in data.items() if k!='draws'}
metadata.update(report_date=report_date.isoformat(),target_date=target_date.isoformat(),provisional=provisional,remaining_groups=groups,remaining_numbers=union,stars=[{'number':n,'star':s} for n,s in pairs],generated_at=datetime.now(ZoneInfo('Asia/Taipei')).isoformat())
metadata['figure_nine']=figure
metadata['a4_308']=a4_308
metadata['whole_report_number_counts']=report_counts
metadata['first_panel_308']=first_panel_308
metadata['first_panel_replay']={k:v for k,v in first_panel_replay.items() if k not in ('records','statistics')}
metadata['top_summary_numbers']={source:sorted({n for g in data[source] for n in g['numbers']}) for source in ['sim','real']}
metadata['blank_summaries']=blank_summaries
metadata['ai_brief_comparison']=ai_brief
metadata['omission_analysis']={'cutoff_date':data['cutoff']['draw_date'],'reference_url':'https://lotto.arclink.com.tw/Lotto39yltj.do','definition':'連續未開出期數；當期開出為0期，依總表官方開獎資料計算','groups':omissions}
metadata['longest_omission']={'cutoff_date':data['cutoff']['draw_date'],'reference_url':'https://lotto.arclink.com.tw/Lotto39yltj.do','definition':'依最近未出現期數由多至少取最後11名；同漏期依球號升序','items':longest}
metadata['cooccurrence_extremes']={'draw_count':co['draw_count'],'scope':'全部官網真實資料期數','probability':co['probability'],'expected':co['expected'],'high':co['high'],'low':co['low'],'merged_numbers':sorted({n for p in co['high']+co['low'] for n in p['numbers']}),'definition':'兩碼同期共現次數相對理論期望的 z 值排序，取最高三組與最低三組；隨每日資料更新重算'}
metadata['california_daily']={key:value for key,value in california.items() if key!='draws'}
metadata['previous_day_539']=previous_539
metadata['score_colors']=[{'minimum':minimum,'label':label,'foreground':foreground,'background':background} for minimum,label,foreground,background in score_bands]
(stage/'latest.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
(stage/'first-panel-replay.json').write_text(json.dumps(first_panel_replay,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8')
# Promote only after the complete one-page PDF and preview render successfully.
for name in ['latest.pdf','latest.png','latest.json','first-panel-replay.json']:shutil.copyfile(stage/name,out/name)
archive=out/'archive';archive.mkdir(exist_ok=True)
shutil.copyfile(p,archive/(report_date.isoformat()+'.pdf'))
(out/'archive.json').write_text(json.dumps(sorted([f.stem for f in archive.glob('*.pdf')],reverse=True))+'\n',encoding='utf-8')
print(f"Report {report_date} target {target_date}: cutoff {data['cutoff']['draw_date']}, {len(union)} remaining numbers, provisional={provisional}")
tmp.cleanup()
from scripts.daily539_trends import build_trend_reports
build_trend_reports(ROOT, metadata)
