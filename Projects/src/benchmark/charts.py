"""Rebuild the offline report from experiment CSVs and the published catalog."""
import csv,json,re,os
from pathlib import Path
from html import escape
from collections import Counter
os.chdir(Path(__file__).resolve().parents[2])
def rows(name):
 with open('results/'+name+'.csv',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def test(name):return [r for r in rows(name) if r['split']=='test']
stats=test('results');methods=[r['method'] for r in stats]
facts=test('field_audit');school=list(dict.fromkeys(r['program'] for r in facts))
ink='#132f49';muted='#48647a';colors=['#107d74','#4168b2','#cf503f','#aa731b'];figs=[]
def rect(x,y,w,h,c):
 s.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{c}"/>')
def txt(x,y,v,size=17,c=ink,align='start',weight=500):
 s.append(f'<text x="{x}" y="{y}" text-anchor="{align}" fill="{c}" font-size="{size}" font-weight="{weight}">{escape(str(v))}</text>')
def start(title,sub,h):
 global s
 s=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 {h}" font-family="Segoe UI,Microsoft YaHei,sans-serif"><title>{escape(title)}</title>']
 rect(0,0,920,h,'#f4f8fb');rect(27,25,6,26,colors[0]);txt(48,47,title,25,ink,'start',700);txt(885,45,f'MSC  /  {len(figs)+1:02}',16,colors[0],'end',700);txt(30,82,sub,16,muted)
def finish(title):
 file=f'figures/study-{len(figs)+1:02}.svg'
 svg=''.join(s)+'</svg>';Path(file).write_text(svg,'utf8');figs.append((title,file,svg))
def matrix(title,sub,cols,labels,data,cap,digits=0,suffix='',bad=False):
 start(title,sub,152+46*len(labels));w=688/len(cols)
 for j,k in enumerate(cols):txt(202+w*(j+.5),120,k,16,muted,'middle')
 for i,(label,vals) in enumerate(zip(labels,data)):
  y=134+46*i;txt(30,y+26,label)
  for j,v in enumerate(vals):
   ratio=min(1,float(v)/cap)
   shade=('#c74e38' if bad else '#08746d') if ratio>.79 else ('#f6cbbb' if bad else '#aadcd7') if ratio>.39 else '#e2ebf2'
   rect(202+j*w,y,w-6,40,shade);txt(199+w*(j+.5),y+26,f'{float(v):.{digits}f}'+suffix,18,'white' if ratio>.79 else ink,'middle',650)
 finish(title)
def bars(title,sub,labels,data,cap,unit='',digits=0,color=0):
 start(title,sub,122+46*len(labels))
 for i,(k,v) in enumerate(zip(labels,data)):
  y=107+i*46;txt(30,y+23,k);rect(220,y,555,29,'#dfe9ef');rect(220,y,555*float(v)/cap,29,colors[color]);txt(887,y+23,f'{float(v):.{digits}f}'+unit,18,ink,'end',650)
 finish(title)
def score(**kw):return sum(int(r['correct']) for r in facts if all(r[k]==v for k,v in kw.items()))
matrix('验证与测试的差距','要求准确率。验证集 2 项目 × 4 字段，测试集 6 项目 × 4 字段。',['验证集','测试集'],methods,[[r['accuracy'] for r in rows('results') if r['method']==m] for m in methods],100,1,'%')
matrix('哪些要求最容易提取错？','测试集每格满分 6，正确留空也计分。日期仅比较月日。',['最低 GPA','GRE 必交','推荐信数量','截止月日'],methods,[[score(method=m,field=f) for f in ['gpa','gre','letters','date']] for m in methods],6)
matrix('项目之间的差异','每格为 4 个要求中答对的数量。Columbia 的四项参考值均为空。',methods,school,[[score(method=m,program=p) for m in methods] for p in school],4)
title='把答对与留空分开看'
start(title,'每行 24 个字段。参考值为空且模型留空算正确留空，参考值存在却未答算漏答。',345)
for j,k in enumerate(['正确作答','正确留空','错误作答','漏答']):
 rect(180+j*172,107,16,16,colors[j]);txt(205+j*172,121,k)
for i,m in enumerate(methods):
 y=146+i*46;txt(30,y+24,m);x=180
 for j,(c,a) in enumerate(['11','10','01','00']):
  n=sum(r['method']==m and r['correct']==c and r['answered']==a for r in facts)
  if n:rect(x,y,n*29-2,35,colors[j]);txt(x+n*14.5,y+24,n,17,'white','middle',650);x+=n*29
finish(title)
matrix('依据覆盖与事实召回','引文通过率以已回答项为分母。召回率以 18 条有参考值的事实为分母。',['正确引文','已知事实召回','GPA 判断正确'],methods,[[r[k] for k in ('citation_rate','known_recall','gpa_accuracy')] for r in stats],100,1,'%')
bars('非空回答中有多少与参考值不符？','越低越好。四组非空回答依次为 24、16、20、17 条。此指标无法直接证明模型编造。',methods,[r['unsupported_rate'] for r in stats],100,'%',1,2)
matrix('单个项目的等待时间','单位为秒，颜色越深耗时越长。每个组合仅调用一轮，包含共用检索耗时。',methods,school,[[next(r['seconds'] for r in test('eligibility') if r['program']==p and r['method']==m) for m in methods] for p in school],12,1,bad=True)
bars('每千次招生分析的模型成本','测试集单次峰时估算 × 1000，单位为美元。未含搜索费用，不代表实际账单。',methods,[1000*float(r['USD']) for r in stats],2,'',3,1)
writing=test('writing_scores');cases=sorted(set((r['case'],r['kind']) for r in writing))
matrix('文书建议逐题评分','每题 0–4 分，同模型自动评审。仅有两份 CV 和三份 PS，尚无人工复核。',methods,[' · '.join(c) for c in cases],[[next(r['score'] for r in writing if (r['case'],r['kind'])==c and r['method']==m) for m in methods] for c in cases],4)
flow=rows('before_after')
matrix('从官网提取到日历和待办','流程实验的 8 个项目。每格统计至少生成一条记录的项目数量，未评定内容完整性。',['初跑','第一次修复','最终复测'],['日历有日期','待办有材料'],[[sum(int(r[k])>0 for r in flow if r['stage']==stage) for stage in ['live','fixed','final']] for k in ['events','materials']],8)
audit=rows('catalog');dates=[r['date'] for r in audit if r['date']];annual=sum(bool(r['annual']) for r in audit)
bars('55 条候选记录的日期证据','原目录另有 195 条历史授位方向，已从选校界面移除。常年日期不写入本季日历。',['本季有明确日期','仅有常年或月日','缺失或范围不符'],[len(dates),annual,len(audit)-len(dates)-annual],len(audit),' 项')
months=Counter(v[:7] for v in dates)
bars('2027 秋季的申请节点','每项目取一个主要节点，包含已过日期和优先轮。仅展示已收录样本，不代表全美院校。',[f'{m} 月' for m in sorted(months)],[months[m] for m in sorted(months)],max(months.values()),' 项',0,1)
matrix('去掉 Columbia 后，排序会变吗？','左列包含全部 24 项，右列剔除 4 个无法确定参考值的字段。其余项目仍有空值。',['原测试集','去掉 Columbia'],methods,[[100*score(method=m)/24,100*(score(method=m)-score(method=m,program='columbia_bme'))/20] for m in methods],100,1,'%')
replay=rows('date_replay')
matrix('首轮检索能否找到所选日期？','25 条有日期的记录。按学校事后分组，结果只作错误分析。不同轮次不一定错误。',['吻合','其他轮次','漏答'],['验证组 · 6 条','测试组 · 19 条'],[[sum(r['split']==split and r['status']==k for r in replay) for k in ['hit','different_round','miss']] for split in ['validation','test']],10)
groups=['Biomedical','Mechanical','Robotics','Electrical','其他']
def field(r):
 return next((k for k in groups[:-1] if k.lower() in r['name'].lower()),'其他')
matrix('哪些方向有可用于选校的日期？','仅统计候选目录。未到日期包含优先轮和限定院系，不能保证申请系统仍开放。',['候选条数','本季日期','截至 12/22 未过'],['生物医学','机械','机器人','电气与计算机','其他'],[[len(rs),sum(bool(r['date']) for r in rs),sum(r['date']>='2026-12-22' for r in rs)] for g in groups for rs in [[r for r in audit if field(r)==g]]],16)
title='从 12 月到次年 5 月的申请节点'
import datetime
start(title,'日期按学校页面原口径展示。橙色表示截至 2026-12-22 已过，右侧为月日。',890)
first=datetime.date(2026,12,1)
def px(dt):return 246+(dt-first).days*3.38
for month in [12,1,2,3,4,5]:
 x=px(datetime.date(2026 if month==12 else 2027,month,1));txt(x,116,str(month)+' 月',15,muted);rect(x,125,1,737,'#c7d5df')
for i,r in enumerate(sorted([r for r in audit if r['date']],key=lambda a:a['date'])):
 y=145+i*29;v=r['date'];x=px(datetime.date.fromisoformat(v));c=colors[3] if v<'2026-12-22' else colors[0]
 txt(30,y,r['id'].replace('_fall_2027','').replace('_',' ').upper(),14)
 rect(246,y-8,x-246+3,4,'#cadbe3');rect(x-6,y-14,14,14,c);txt(881,y,v[5:],15,c,'end',650)
finish(title)
p=Path('report.md');base=p.read_text('utf8').split('## 图表附录')[0].rstrip()
intro='以下 16 图保留历史美国目录与旧版实验的统计口径。港新目录和本轮回归结果单列在正文。55 条候选记录中，25 条有本季明确节点，16 条仅供月日参考，14 条缺少足够证据。日期以 2026-12-22 的检索快照为准。条件摘录由模型整理并比对原文，仍需确认适用范围。首轮抽取与选定节点一致 16 条，另有 1 条命中其他轮次、8 条缺失。未标注的 30 条里还有 7 条返回了完整日期，因年份、项目或适用范围等问题未采纳。详见 [核查表](results/catalog.csv)。'
p.write_text(base+'\n\n## 图表附录\n\n'+intro+'\n\n'+'\n\n'.join(f'![{t}]({f})' for t,f,_ in figs)+'\n','utf8')
# Use the Markdown manuscript as the single source of the abstract and full paper.
title = base.splitlines()[0].removeprefix('# ')
try:
    from markdown import markdown
except ImportError:
    # Charts and the manuscript remain readable on standard-library-only installations.
    paper = '<pre>' + escape(base) + '</pre>'
else:
    paper = markdown(base, extensions=['tables'], output_format='html5')
    paper = re.sub(r'<table>(.*?)</table>', r'<div class="table-wrap"><table>\1</table></div>',paper,flags=re.S)
    paper = paper.replace('<h1>'+escape(title)+'</h1>', '')
html="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>MSCompass · 研究报告与实验数据</title>
<style>
*{box-sizing:border-box}body{background:#102943;color:#e9f5ff;font:17px/1.8 "Microsoft YaHei",sans-serif;margin:4% auto;width:92%;max-width:1060px}
h1{font-size:clamp(25px,3.4vw,40px);line-height:1.45;margin:14px 0}a{color:#8ce4ce;text-underline-offset:4px}
nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));gap:8px 20px}
svg{width:100%;display:block;border-radius:12px}section{margin:38px 0;overflow:auto}section a{float:right}
details{padding:16px;background:#1a3955;border-radius:12px}summary{cursor:pointer}pre{white-space:pre-wrap;font:inherit}
.panel{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin:24px 0}.panel div{background:#183955;border-radius:14px;padding:16px 22px}
.panel strong{font-size:34px;color:#86ebd7;display:block}.panel small{display:block}article{margin-bottom:7px}h2{margin-top:36px}
#paper{background:#fff;color:#152f40;padding:clamp(18px,5vw,62px);border-radius:14px;line-height:1.95}
#paper a{color:#136581;overflow-wrap:anywhere}#paper img{max-width:100%;height:auto}#paper h2{font-size:1.38em;border-bottom:1px solid #ccdbdf;padding-bottom:5px}
#paper h3{font-size:1.1em;color:#12665f;margin:26px 0 6px}#paper h2:first-of-type{margin-top:18px}
#paper p{margin:12px 0}#paper p:first-child{color:#496673;font-size:15px}#paper em{color:#4c6373;font-size:15px}
.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%;font-size:15px;line-height:1.6;border-block:2px solid #215466}
th,td{padding:9px 11px;text-align:left;vertical-align:top;border-bottom:1px solid #d1e1e8}th{color:#fff;background:#215466;white-space:nowrap}td:first-child{min-width:6em;font-weight:600}tr:nth-child(even){background:#f3f8fa}
#jump{display:flex;gap:8px 24px;flex-wrap:wrap;margin:16px 0 26px}#jump button{font:inherit;background:none;color:#8ce4ce;border:0;padding:0;cursor:pointer}
@media print{@page{size:A4;margin:18mm}body{width:100%;background:white;color:#122f41;font:10.5pt/1.6 serif;margin:0}body>*:not(h1):not(#paper){display:none}#paper{padding:0;line-height:1.65}h1{font-size:18pt}#paper img{max-height:12cm}.table-wrap{overflow:visible}table{font-size:9pt}th,td{padding:4px;color:#123348;background:white}tr,h2,h3,table{break-inside:avoid}h2,h3{break-after:avoid}}
</style><body id="top"><b>MSCOMPASS　 /　 BME1322　　 研究报告与实验数据</b>
<h1>"""+escape(title)+"""</h1>
<div id="jump"><a href="#paper">论文正文</a><a href="#figures">实验图表</a><a href="#catalog">项目来源</a><a href="report.md">Markdown 原文</a><button onclick="window.print()">打印正文</button></div>
<main id="paper">"""+paper+"""</main>
<h2 id="figures">附录 · 实验图表</h2>
<div class="panel"><div>历史对照 · 字段正确数<strong>9 → 20 → 22</strong><small>直接回答、RAG、Full，分母均为 24</small></div><div>已知事实 · 召回数<strong>17 → 16</strong><small>RAG 与 Full，分母均为 18</small></div><div>整合版 · 规则回归<strong>9 → 22</strong><small>修复前后，分母均为 22 个合成片段</small></div></div>
<p>"""+intro.split('详见')[0]+'</p><nav>'
html+=''.join(f'<a href="#f{i}">{i:02}　{t}</a>' for i,(t,_,_) in enumerate(figs,1))+'</nav>'
html+=''.join(f'<section id="f{i}">{svg}<a href="#top">返回目录 ↑</a></section>' for i,(_,_,svg) in enumerate(figs,1))
html+='<h2 id="catalog">项目核查明细 · 美国、香港及新加坡（77 条）</h2><p>点击项目查看日期和条件证据。摘要为自动整理，可能有适用范围偏差。</p><input style="font:inherit;padding:10px;width:85%;margin-bottom:20px" placeholder="筛选学校、项目或日期" oninput="document.querySelectorAll(&quot;article&quot;).forEach(x=>x.hidden=!x.textContent.toLowerCase().includes(this.value.toLowerCase()))">'
for a in [row for name in ('verified','verified_hk_sg') for row in json.loads(Path('src/part_a/'+name+'.json').read_text('utf8')).values()]:
 label=a['date'] or ('常年 '+a['annual'] if a['annual'] else '缺少日期证据')
 html+=f"""<article><details><summary>{escape(label)}　{escape(a['name'])}</summary>{escape(a['note'])}　<a href="{escape(a['program'])}">项目官网</a> """
 if a['source']:html+=f"""<a href="{escape(a['source'])}">日期来源</a>"""
 for c in a['criteria']:html+=f"""<p>{escape(c['summary'])} <a href="{escape(c['url'])}">核对原文</a></p>"""
 html+='</details></article>'
html+='<p><a href="#top">返回正文 ↑</a></p></body></html>'
Path('report.html').write_text(html,'utf8')
