"""Offline fault injection and before/after audit. No live account or personal data."""
from pathlib import Path
import sys,os,csv,json,tempfile
from unittest.mock import patch
R=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(R))
from part_b import extract as ex, matcher as ma
from part_a.retrieval import get_program
from datetime import date
def write(name,rows):
    with (R.parent/'results'/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
checks=[]
def check(name,ok):
    checks.append(dict(test=name,passed=bool(ok)))
    assert ok,name
u='https://duke.edu/test'
t='The minimum GPA of 3.2 (4.0 scale) is required.'
x=dict(value=3.2,url=u,quote=t)
for name,bad in [('引用不存在',dict(x,quote='unsupported quotation')),('分数捏造',dict(x,value=3.9)),('来源不存在',dict(x,url=u+'/wrong'))]:
    check(name,ex.validate({'min_gpa':bad},{u:t})['min_gpa'] is None)
check('从同句恢复满分制',ex.validate({'min_gpa':x},{u:t})['gpa_scale']['value']==4)
check('非法日期',not ma.parse_day('February 30, 2027'))
check('拒绝跨项目引用',not ex.relevant(get_program('columbia_bme_fall_2027'),'https://www.engineering.columbia.edu/biomedical-engineering-ms-online'))
check('GRE不审阅',ma.gre_policy('neither required nor accepted')=='不采纳')
check('夏令时跨日',ma.official_time(date(2027,5,1),'May 1, 2027 11:59 PM Central Time').astimezone(ma.zone('Asia/Shanghai')).day==2)
with tempfile.TemporaryDirectory() as tmp,patch.object(ex,'DB',Path(tmp)/'test.db'),patch.dict(os.environ,{'DEEPSEEK_API_KEY':'dummy','TAVILY_API_KEY':''}),patch.object(ex,'retrieve',return_value=({u:t},[])):
    d=dict(program_id='duke_me_ms_fall_2027',term='2027 Fall')
    with patch.object(ex,'complete',side_effect=[{},dict(min_gpa=x)]) as m:
        result=ex.extract(d)
        check('格式错误重试一次',m.call_count==2 and result['report']['requirements']['min_gpa']['value']==3.2)
    check('重读SQLite',ex.restore(d)==result)
    check('申请季隔离',not ex.restore(dict(d,term='2028 Fall')))
    with patch.object(ex,'complete',return_value={}) as m:
        try:ex.extract(d)
        except RuntimeError:check('连续错误有限停止',m.call_count==2)
        else:raise AssertionError
    with patch.dict(os.environ,{'TAVILY_API_KEY':'dummy'}),patch.object(ex,'complete',return_value=dict(min_gpa=x)),patch.object(ex,'search_candidates',return_value=[]) as m:
        ex.extract(d)
        check('两次专项搜索上限',m.call_count==2)
sample="Writing Sample None required"
check("不创建官网明确排除的材料",not ex.validate({"materials":[dict(value="Writing Sample",url=u,quote=sample)]},{u:sample})["materials"])
check("BU 推荐信最低数量",any(m["name"]=="推荐信" and m["required_count"]==2 for m in get_program("bu_bme_fall_2027")["requirements"]))
write('feedback.csv',checks)
print('checks',len(checks))
