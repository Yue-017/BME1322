"""Recover explicit dates from target-program pages only. No inferred years or applicant categories."""
import calendar
from datetime import date
import re
from part_a.official_pages import official_url

MONTHS = {v.casefold(): i for names in (calendar.month_name, calendar.month_abbr)
          for i,v in enumerate(names) if i}
MONTHS['sept'] = 9
MON = r'('+'|'.join(sorted(MONTHS,key=len,reverse=True))+r')\.?'
DAY = r'(\d{1,2})(?:st|nd|rd|th)?'
YEAR = r'(20\d\d)'
FORMATS = [
    (MON + r'\s+' + DAY + r',?\s+' + YEAR,(3,1,2)),
    (DAY + r'\s+' + MON + r',?\s+' + YEAR,(3,2,1)),
    (YEAR + r'[-./年]\s*(\d{1,2})[-./月]\s*(\d{1,2})日?',(1,2,3)),
]
FORMATS = [(re.compile(r'(?<!\w)'+expr+r'(?!\d)' if order[0]==3 else r'(?<!\d)'+expr+r'(?!\d)',re.I),order)
           for expr,order in FORMATS]
CUE = re.compile(r"application deadlines?|applications? (?:close|due)|admission deadlines?|closing date|apply by|final deadline|priority deadline|申[请請]截止|截止日期",re.I)
EXCLUDE = re.compile(r"scholarship|funding|financial aid|deposit|acceptance deadline|enrolment deadline|recommendation|transcript|supporting documents|fee deadline|interview|decision date|博士|奖学金|獎學金|缴费|(?:applications? )?open(?:ing)? date",re.I)
CATEGORY = re.compile(r'\b(?:non[- ]?local|local|domestic|international|overseas|visa[- ]requiring|resident|nonresident|in[- ]state)\s+(?:student|applicant|candidate)s?\b|非本地|本地生|国际生|國際生',re.I)
SEASON = re.compile(r'\b(fall|autumn|spring|winter|summer)\s+(20\d\d)|(20\d\d)(?:/\d\d)?\s*(?:年\s*)?(fall|autumn|spring|winter|summer|秋|春|夏|冬)',re.I)
def season(text):
    found = list(SEASON.finditer(text or ''))
    if not found:
        return None
    a,b,c,d = found[-1].groups()
    word = (a or d).lower()
    return (b or c,{'autumn':'fall','秋':'fall','春':'spring','夏':'summer','冬':'winter'}.get(word,word))

def days(line):
    for pattern,order in FORMATS:
        for match in pattern.finditer(line):
            year,month,day = match.group(*order)
            try:
                yield date(int(year),int(MONTHS.get(month.casefold(),month)),int(day)).isoformat()
            except ValueError:
                continue

def hints(program,term):
    if not program or not season(term) or season(program.get('term')) != season(term):
        return []
    review = program.get('team_review') or {}
    items = []
    for item in program.get('deadlines',[]):
        evidence = item.get('evidence') or {}
        url = evidence.get('url')
        if not official_url(url,program.get('domain','')):
            continue
        try:
            day = date.fromisoformat(item.get('date')).isoformat()
        except (ValueError,TypeError):
            continue
        items.append(dict(date=day,kind=item.get('kind'),round=evidence.get('summary'),url=url,
                          checked=review.get('checked'),note=review.get('note')))
    return items

def recover(program,term,pages,delivery_modes):
    target = season(term)
    if not target:
        return []
    main = (program.get("program_url") or "").rstrip("/")
    rows = []
    for page in pages:
        url = page["url"]
        if not main or url.rstrip("/") != main or not official_url(url,program["domain"]):
            continue
        lines = [x.strip() for x in page["text"].splitlines() if x.strip()]
        last_cue = last_term = -100
        current = None
        category = None
        for i,line in enumerate(lines):
            if line == "[…]":
                last_cue = last_term = -100
                current = category = None
            if CUE.search(line):
                last_cue = i
                if i and CATEGORY.search(lines[i-1]):
                    category = lines[i-1]
            if season(line):
                current = season(line)
                last_term = i
            if CATEGORY.search(line):
                category = line
            ds = list(days(line))
            if len(ds)!=1 or current!=target or i-last_cue>7 or i-last_term>9:
                continue
            if not (int(target[0])-1 <= int(ds[0][:4]) <= int(target[0])):
                continue
            block = lines[min(last_cue,last_term):i+1]
            quote = " ".join(block)
            if len(quote)>850 or EXCLUDE.search(line) or EXCLUDE.search(lines[last_cue]):
                continue
            if any(EXCLUDE.search(s) for s in block[1:-1] if not list(days(s))):
                continue
            if re.search(r'\b(?:ph\.?d|doctoral|accelerated|undergraduate|bs/ms)\b|博士',quote,re.I):
                continue
            if not CUE.search(line) and not re.match(r"^(?:\d|[A-Za-z]{3,9}\.?\s+\d|round\s+\d|early|priority|regular|final|main round)",line,re.I):
                continue
            heading = lines[last_cue] + ' ' + line
            if i>last_cue and not list(days(lines[i-1])):
                heading += ' '+lines[i-1]
            marker = re.search(r"round\s*\d+|第\s*\d+\s*[轮輪]|main round|early round",heading,re.I)
            if re.search(r"priority|early round|优先|優先",heading,re.I):
                kind = "priority"
            elif marker or re.search(r"regular|main round",heading,re.I):
                kind = "regular"
            elif re.search(r"\bfinal\b|最[终終]",heading,re.I):
                kind = "final"
            else:
                kind = "regular"
            modes = delivery_modes(quote)
            restricted = bool(category or modes or re.search(r'\b(?:part.time|full.time|visa|residents?|only|conditional)\b',quote,re.I))
            rows.append(dict(date=ds[0],kind=kind,round=marker.group() if marker else None,policy="required",
                             applicable=not restricted,category=category[:90] if category else None,
                             quote=quote,url=url,recovered=True))
    return rows
