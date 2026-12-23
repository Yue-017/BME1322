"""Publish a reviewed set of date labels separately from model candidates."""
import csv,json,re,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from part_a.retrieval import list_programs
def read(i):
 return json.loads((root.parent/f'results/cache/schools/{i}.json').read_text('utf8'))
labels={5:'2026-12-01',6:'2026-12-01',10:'2027-01-06',11:'2027-01-06',15:'2027-02-01',16:'2026-12-16',31:'2027-05-01',34:'2027-05-01',35:'2027-01-06',36:'2027-01-13',40:'2026-12-09',50:'2027-01-15',55:'2027-01-15',57:'2027-01-15',100:'2027-02-01',101:'2027-02-25',102:'2027-01-19',150:'2027-03-15',151:'2027-03-15',152:'2027-03-15'}
annual={17:'03-02',20:'04-01',21:'12-01 科研 / 03-30 授课',30:'01-15',32:'05-01',33:'12-01',41:'01-05',45:'01-17',46:'02-01',51:'01-15',52:'01-15',66:'12-01',70:'04-30',81:'02-15',82:'02-15',95:'01-15'}
notes={15:'仅 ECE 主院系',71:'返回的是 2028 秋季',75:'排除传播学院日期',76:'排除在线项目',101:'优先 01-16，之后视余位',102:'保证审理日。余位轮学院与研究生院日期冲突',100:'余位轮',246:'校级日期，未确认国际生适用性',160:'校区需确认',110:'职业型与研究型需区分',80:'仅学院通用日期'}
out={}
def norm(s):return re.sub(r'[\s*|_#]+','',s).lower()
for i,p in enumerate(list_programs(include_regional=False)):
 if p['verification']=='ipeds_completions':continue
 d=read(i);a=d['answer'];v=a.get('deadline') or {};pages=list(d['pages'].items())
 criteria=[]
 for c in a.get('criteria') or []:
  if not isinstance(c.get('id'),int) or not 0<=c['id']<len(pages):continue
  url,t=pages[c['id']];q=c.get('quote','')
  if len(q)>=12 and norm(q) in norm(t) and not re.search('phd|ph.d|doctoral|undergraduate admissions',q,re.I) and i not in (75,76,105,106,107,110,160):
   criteria.append(dict(url=url,excerpt=q[:240],summary=c['summary']))
 date=labels.get(i,'');url=''
 if date or i in annual:
  src=read(100 if i in (101,102) else 152 if i in (150,151) else i)
  j=1 if i in (150,151,152) else src['answer']['deadline']['id']
  url,t=list(src['pages'].items())[j]
  if date:
   import datetime
   dt=datetime.date.fromisoformat(date)
   assert (i==31 and "May 1 for Fall 2027" in t) or re.search(dt.strftime('%B')+r'\s+0?'+str(dt.day)+r'(?:th|st|rd|nd)?,?\s+'+str(dt.year),t,re.I),(i,date)
 if i in (105,106,107):
  url='https://seas.harvard.edu/masters-data-science/how-apply'
  date='2026-12-01'
  criteria=[dict(url=url,excerpt='BA, BS, or equivalent undergraduate degree',summary='入学前取得学士或同等学位，需具备英语听说读写能力。')]
 if i==56:
  url='https://engineering.jhu.edu/ece/ece-admissions/graduate-admission-info/'
  date='2027-02-15'
  notes[i]='常规轮'
 if i==150:
  criteria=[dict(url=url,excerpt='All Master’s Programs Deadline',summary='工程学院硕士统一截止，届时完成申请将自动纳入择优奖学金评审。')]
 if i==110:
  url='https://ee.washington.edu/academics/pmp/admissions/'
  date='2027-03-05'
  notes[i]='PMP 全日制优先 01-05，03-05 余位轮；05-14 仅非全日制或在职人士'
  criteria=[dict(url=url,excerpt='last 90 graded quarter credits or 60 graded semester credits',summary='STEM 学士；末 90 个季度制或 60 个学期制计分学分 GPA 最低 3.0/4.0，低于该线可联系项目。')]
 if i==160:
  criteria=[dict(url='https://coe.northeastern.edu/academics-experiential-learning/graduate-school-of-engineering/graduate-admissions',excerpt='undergraduate bachelor’s degree in engineering',summary='工程学院通则：已取得或在读工程或相关技术学士，境外同等学位可申请。跨专业需另查。')]
 key=p['program_id']
 out[key]=dict(date=date,annual=annual.get(i,''),source=url,note=notes.get(i,''),criteria=criteria,checked='2026-12-22',program=p['program_url'],name=p['name']+(' · '+p['degree'] if i in (105,106) else ''),pages=len(pages),candidate=v.get('date') or '')
 print(i,len(criteria), (criteria or [{}])[0].get('summary','')[:38])
(root/'part_a/verified.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),'utf8')
with (root.parent/'results/catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['id',*next(iter(out.values()))])
 for k,r in out.items():w.writerow([k,*[' | '.join(x['summary']+' '+x['url'] for x in v) if isinstance(v,list) else v for v in r.values()]])

