"""Reviewed program-specific sources. Respect the catalog intake."""
MENG = 'uiuc_me_meng_fall_2027'
MS = 'uiuc_me_ms_fall_2027'
APPLY = 'https://grad.illinois.edu/admissions/apply'
LANG = 'https://grad.illinois.edu/admissions/international-applicants'
DEPT = 'https://mechse.illinois.edu/graduate/'


def update(row):
    pid = row['program_id']
    if pid not in (MENG, MS):
        return
    eng = pid == MENG
    url = DEPT + ('MEngME/apply' if eng else 'MS-PhD-requirements')
    row.update(program_url=url,verification='admission_details')
    row['evidence']['application'] = dict(url=APPLY,summary='通过 Graduate College 在线申请')
    row['admission']['gre'] = 'not required' if eng else 'not required; will not review GRE scores'
    row['evidence']['gre'] = dict(url=url,summary='院系不要求 GRE；未承诺审阅' if eng else
        '招生要求页写明不要求且不审阅 GRE，FAQ 表述为不保证审阅，不要依赖 GRE 加分。')
    if not eng:
        row['evidence']['min_gpa']=dict(url="https://catalog.illinois.edu/graduate/engineering/mechanical-engineering-ms/mechanical-engineering-ms.pdf",summary="项目目录要求本科最后两年 3.25/4.0，已有研究生课程 3.50。研究生院 Full Status 的 3.0 不能代替项目要求。")
    if eng:
        row['admission'].update(min_gpa=3.0,gpa_scale=4.0)
        row['evidence']['language']=dict(url=LANG,summary='2027 Fall 需2025年8月起的有效成绩。研究生院 Limited / Full 两档分别是旧制 TOEFL 79 / 103，2026-01-21起新制 4 / 5，IELTS Academic 6.5 / 7.5，Duolingo 115 / 135；院系可能另设更高标准。')
        row.update(deadline='2027-05-01',deadlines=[dict(date='2027-05-01',kind='final',
            evidence=dict(url=url,summary='秋季申请截止（官网仅列日期）'))],
            requirements=[dict(id=k,name=n,required=True,required_count=count,source_url=url)
                for k,n,count in [('recommendations','推荐信',3),('transcript','电子成绩单',1),('fee','申请费 $90',1)]])


def reviewed(report):
    pid=report['program_id']
    if pid not in (MENG, MS) or report['term'].lower() not in ('2027 fall','fall 2027'):
        return report
    eng=pid==MENG
    url=DEPT+('MEngME/apply' if eng else 'MS-PhD-requirements')
    facts=report['requirements']
    def set_fact(k,v,q):
        facts[k]=dict(value=v,quote=q,source_url=url)
    set_fact('gre','does not require GRE scores' if eng else 'will not review any GRE test scores',
             'does not require GRE scores' if eng else 'will not review any GRE test scores')
    facts['submission']=dict(value='在线申请',source_url=APPLY,quote='Apply Now')
    if not eng:
        src="https://catalog.illinois.edu/graduate/engineering/mechanical-engineering-ms/mechanical-engineering-ms.pdf"
        cite="A minimum grade point average of 3.25 (A = 4.00) for the last two years of undergraduate study"
        for field,number in (("min_gpa",3.25),("gpa_scale",4)):
            facts[field]=dict(value=number,source_url=src,quote=cite)
        facts["gpa_scope"]="last_two_years"
        if src not in report["sources"]: report["sources"].append(src)
    if eng:
        set_fact('min_gpa',3.0,'Minimum undergraduate GPA of 3.0/4.0')
        set_fact('gpa_scale',4.0,'Minimum undergraduate GPA of 3.0/4.0')
        facts['deadlines']=[dict(value='May 1, 2027',quote='May 1, 2027',source_url=url)]
        facts['min_toefl']=facts['min_ielts']=None
    report['sources']=list(dict.fromkeys(report.get('sources',[])+[url,APPLY]+([LANG] if eng else [])))
    return report
