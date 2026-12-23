import re
from datetime import date
from urllib.parse import urlsplit
from part_a.retrieval import DEFAULT_DOMAINS, REGIONAL_DOMAINS, list_programs,search_candidates

def catalog(*, include_regional=True):
    return [p for p in list_programs(include_regional=include_regional) if 'audit' in p]

TOPICS={'Biomedical Engineering':'生物医学|生医|医学影像|医疗器械|biomedical|bme','Robotics':'机器人|自动化|robot|autonom','Mechanical Engineering':'机械|力学|mechanical|mech','Electrical Engineering':'电子|电气|电信|芯片|通信|electrical|ece|eecs|computer engineering'}
def topics(text):
    return {t for t,pat in TOPICS.items() if re.search(pat,text,re.I)}
def recommend(data,today=None, *, include_regional=True):
    profile=data['profile']
    question=str(data.get('question',''))[:1500]
    term=profile.get('term','2027 Fall')
    if term not in ('2027 Fall','Fall 2027','2027秋','2027 秋季'):
        return dict(answer='当前有明确日期的项目仅覆盖 2027 秋季。请切换入学季或直接搜索目标学校。',ids=[])
    today=today or date.today().isoformat()
    major=topics(str(profile.get('major','')))
    exp=topics(str(profile.get('research',''))+' '+str(profile.get('internships','')))
    intent=topics(question) or topics(str(profile.get('goals','')))
    desired=intent or major or exp
    degree=re.search(r'(?<![a-z])(meng|ms)(?![a-z])',question,re.I) or re.search(r'(?<![a-z])(meng|ms)(?![a-z])',str(profile.get('goals','')),re.I)
    geography = question + ' ' + str(profile.get('goals',''))
    domains = []
    if include_regional and re.search(r'香港|港校|hong kong', geography, re.I):
        domains.extend(domain for domain in REGIONAL_DOMAINS if domain.endswith('.hk'))
    if include_regional and re.search(r'新加坡|singapore', geography, re.I):
        domains.extend(domain for domain in REGIONAL_DOMAINS if domain.endswith('.sg'))
    if include_regional and re.search(r'美国|\busa\b|united states', geography, re.I):
        domains.extend(domain for domain in DEFAULT_DOMAINS if domain.endswith('.edu'))
    ranked=[]
    for p in catalog(include_regional=include_regional):
        if domains and p['domain'] not in domains:
            continue
        if not p['deadline'] or p['deadline']<today:continue
        fields=topics(p['field'])
        if desired and not fields & desired:continue
        if degree and not p['degree'].lower().startswith(degree[0].lower()):continue
        reasons=[label for tags,label in [(intent,'符合意向方向'),(major,'本科专业相关'),(exp,'与科研或实习相关')] if fields & tags]
        rank=-len(reasons)
        if p['program_id'] in ('duke_bme_fall_2027','umich_bme_fall_2027') and str(profile.get('scale')) in ('4','4.0'):
            try:
                score=float(profile['gpa'])
                if 0<=score<3.2:
                    reasons.append('自报 GPA 低于 3.2/4.0，建议先核对成绩口径')
                    rank+=2
            except (KeyError,TypeError,ValueError):
                pass
        ranked.append((rank,p['deadline'],p['name'],p,reasons))
    lines=['2027 秋季 · 根据已保存的官网日期筛选，按方向匹配度及日期排序。仅供选校，未判定申请资格。']
    ids=[]
    for _,ddl,name,p,reasons in sorted(ranked)[:5]:
        ids.append(p['program_id'])
        lines.append(name+'\n'+('、'.join(reasons) or '未识别方向，按日期展示')+' · '+ddl+' '+p['audit']['note']+'\n'+('条件摘录（需核对）'+p['audit']['criteria'][0]['summary']+'\n'+p['audit']['criteria'][0]['url']+'\n' if p['audit']['criteria'] else '')+'日期来源 '+p['audit']['source'])
    if not ids:lines.append('没有符合方向且日期尚未过去的已收录项目。')
    query=' '.join(sorted(desired)) or 'Engineering'
    try:
        search_text = query+' '+(degree[0] if degree else 'masters')+' admissions application deadline Fall 2027'
        default = DEFAULT_DOMAINS if include_regional else tuple(domain for domain in DEFAULT_DOMAINS if domain.endswith('.edu'))
        leads=search_candidates(search_text, domains or default, limit=5)
        urls=[x['url'] for x in leads if not re.search(r'/events?/|open.house|webinar|information.session',x['url']+' '+x.get('title',''),re.I) and x['url'].startswith('https://') and (urlsplit(x['url']).hostname or '').endswith(('.edu','.edu.hk','.edu.sg','hku.hk'))]
        lines.append('实时检索的学校页面（尚未核对项目和轮次）\n'+'\n'.join(urls) if urls else '本次未检索到更多学校页面。')
    except (RuntimeError,OSError,ValueError):
        lines.append('在线补查暂不可用，已使用本地目录。')
    return dict(answer='\n\n'.join(lines),ids=ids)
