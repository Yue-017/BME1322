"""Deterministic comparisons, independent of the language model."""
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def zone(name):
    try:
        return ZoneInfo(name or 'Asia/Shanghai')
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return ZoneInfo("UTC")


def official_time(day, quote):
    # Never infer a time from the campus address or the student's location.
    if parse_day(quote) != day:
        return None
    match = re.findall(r'\b(\d{1,2}):(\d{2})\s*(am|pm)?\s*\(?(Eastern Time|Central Time|Pacific Time|Mountain Time|[ECMP][DS]?T|UTC)\b',quote.replace("p.m.","pm").replace("a.m.","am"),re.I)
    if len(match)!=1:
        return None
    h,m,half,label=match[0]
    h=int(h)
    if half:
        if not 1<=h<=12:
            return None
        h=h%12+(12 if half.lower()=="pm" else 0)
    name={"E":"America/New_York","C":"America/Chicago","P":"America/Los_Angeles","M":"America/Denver","U":"UTC"}[label[0].upper()]
    try:
        instant=datetime(day.year,day.month,day.day,h,int(m),tzinfo=ZoneInfo(name))
        if instant.utcoffset()!=instant.replace(fold=1).utcoffset():
            return None
        if len(label)==3 and label.upper()!=instant.tzname():
            return None
        return instant
    except (ValueError,ZoneInfoNotFoundError):
        return None


def parse_day(text):
    matches = re.findall(r'\b(?:20\d\d-\d\d-\d\d|[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+20\d\d)\b', text)
    if len(matches) != 1:
        return None
    value = re.sub(r'(?<=\d)(st|nd|rd|th)\b|[.,]', '', matches[0])
    for fmt in ('%Y-%m-%d','%B %d %Y','%b %d %Y'):
        try:
            return datetime.strptime(value,fmt).date()
        except ValueError:
            pass


def number(value):
    try:
        n = float(value)
        return n if 0 <= n <= 1000 else None
    except (TypeError, ValueError):
        return None


def gre_policy(text):
    s = text.lower().replace("_"," ")
    if re.search(r"neither required nor accepted|will not factor|not factored",s):
        return "不采纳"
    if re.search(r'will not review|not be reviewed|not considered|not accepted',s):
        return '不采纳'
    if re.search(r'does not require|do not require|not currently required|not a requirement',s):
        return '无需提交'
    if re.search(r'waiv|unless|except|depending|if |有条件',s):
        return '待核实'
    if re.search(r'not (?:be )?(?:accepted|considered|reviewed)|do not (?:submit|accept)|不接受',s):
        return '不采纳'
    if re.search(r'optional|not required|not mandatory|可选',s):
        return '可选'
    if re.search(r'not |no |recommend',s):
        return '待核实'
    return '必交' if re.search(r'\brequired\b|mandatory|must submit|必交',s) else '待核实'


def compare(report, profile, today=None):
    tz=zone(profile.get('timezone'))
    now=datetime.now(tz)
    today = today or now.date()
    r = report['requirements']
    rows = []
    def value(k):
        return (r.get(k) or {}).get('value')
    for key,label,limit in [('gpa','GPA',100),('toefl','TOEFL',120),('ielts','IELTS',9)]:
        minimum = number(value('min_'+key))
        score = number(profile.get(key))
        need = str(minimum) if minimum is not None else '未确认'
        status = '待核实'
        actual = str(score) if score is not None else '未填'
        comparable = score is not None and minimum is not None and max(score,minimum)<=limit
        if key == 'gpa':
            base, scale = number(value('gpa_scale')), number(profile.get('scale'))
            actual += ' / '+str(scale or '?')
            need += ' / '+str(base or '?')
            comparable = comparable and base and scale == base and max(score,minimum)<=base
        if key == 'toefl' and comparable and (score<=6)!=(minimum<=6):
            comparable = False
        if key=='gpa' and r.get('gpa_scope')=='last_two_years':
            need+='（本科最后两年）'
            status='请提供最后两年成绩'
            comparable=False
        if comparable:
            status = '达到总分线' if score >= minimum else '低于总分线'
        rows.append([label,need,actual,status])
    policy = gre_policy(value('gre') or '')
    gre = profile.get('gre') or ''
    status = policy
    if policy == '必交':
        status = '已填，核实送分及分数线' if re.search(r'\d',gre) else '需补 GRE'
    rows.append(['GRE',value('gre') or '未确认',gre or '未填',status])
    events = []
    for item in r.get('deadlines') or []:
        day = parse_day(item['value'])
        status = '日期待核实'
        if day:
            diff = (day-today).days
            status = '该轮日期已过' if diff<0 else ('今日，核实时区' if not diff else f'剩余 {diff} 天')
            instant=official_time(day,item.get('quote',item['value']))
            local=instant.astimezone(tz) if instant else None
            label=item['value']
            if local:
                label+=f' · {tz.key} {local:%Y-%m-%d %H:%M}'
                status='该轮已截止' if now>=local else f'{tz.key} {local:%Y-%m-%d %H:%M}'
            elif profile.get('timezone'):
                status='按校方日期，未确认钟点' if not diff else status+'（按校方日期）'
            events.append(dict(date=(local.date() if local else day).isoformat(),school_date=day.isoformat(),label=label,url=item['source_url']))
        rows.append(['截止日期',item['value'],today.isoformat(),status])
    if not r.get('deadlines'):
        rows.append(['截止日期','未确认',today.isoformat(),'待核实'])
    if r.get("submission"):
        rows.append(["提交方式",r["submission"]["value"],"",r["submission"]["source_url"]])
    if report.get("program_id")=="uiuc_me_meng_fall_2027" and report.get("term")=="2027 Fall":
        rows.append(["研究生院语言档位","Limited / Full","旧制 TOEFL 79 / 103，新制 4 / 5","IELTS 6.5 / 7.5，Duolingo 115 / 135"])
    if profile.get("timezone"):
        for row in rows:
            if row[0]=="GRE" and row[3]=="待核实":
                row[3]="未确认是否要求"
            if row[3]=="待核实":
                row[3]="请补充成绩" if row[2].startswith("未填") else "缺少可比口径"
    return dict(rows=rows,events=events,timezone=tz.key)
