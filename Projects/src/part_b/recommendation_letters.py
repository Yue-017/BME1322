"""Normalize recommendation evidence before it reaches comparisons or task planning."""

import re
import unicodedata
from urllib.parse import urlsplit

from part_a.official_pages import official_url


NAME = "推荐信"
WORDS = dict(zip("zero one two three four five six 七 八 九 十".split(), (0,1,2,3,4,5,6,7,8,9,10)))
WORDS.update(dict(zip("零一二两三四五六七八九十", (0,1,2,2,3,4,5,6,7,8,9,10))))
WORDS.update({"兩":2, "seven":7, "eight":8, "nine":9, "ten":10})
NUMBER = r"(?:\d{1,2}|zero|one|two|three|four|five|six|seven|eight|nine|ten|[零一二两兩三四五六七八九十])"
LABEL = r"(?:letters?\s+of\s+(?:recommendations?|reference)|(?:recommendation|reference)\s+letters?|(?:academic|professional)\s+references?\b|referee\s+(?:reports?|letters?|forms?)\b|学术推荐报告|學術推薦報告|推薦信|推荐信|推荐函|推薦函)"
MATERIAL = re.compile(LABEL+r"|\b(?:academic|professional) references?\b|^(?:recommendations?|references?)$",re.I)
LETTER_TEXT = re.compile(LABEL,re.I)
AMOUNT = rf"(?P<first>{NUMBER})(?:\s*\(\s*\d{{1,2}}\s*\))?(?:\s*(?:to|or|[-–—]|至|到)\s*(?P<last>{NUMBER}))?"
PREFIX = re.compile(rf"(?P<bound>at least|minimum of|no fewer than|up to|at most|maximum of|no more than|至少|不少于|最多)?\s*{AMOUNT}\s*(?:(?:sealed|academic|professional|official|online|electronic|strong|required)\s+)*\s*(?:封\s*|份\s*)?{LABEL}",re.I)
SUFFIX = re.compile(rf"{LABEL}\s*(?:\(?\s*required\s*\)?\s*)?[:：—–-]\s*(?P<bound>at least|minimum of|up to|maximum of|至少|最多)?\s*{AMOUNT}",re.I)
REFEREES = re.compile(rf"(?:names?|email addresses?|contact information)\b.{{0,55}}?\b(?:of|for)\s+{AMOUNT}\s+(?:academic\s+|professional\s+)?(?:references|referees|recommenders)\b",re.I)
TOTAL = re.compile(rf"(?:\bnumber of (?:recommendations?|references?|referee reports?|letters of recommendation)(?: required)?\s*[:：]?\s*|{LABEL}\s*(?:\(\s*|(?:required\s*)?[:：]?\s*(?={NUMBER}\s*(?:required|are required|封|份)))){AMOUNT}(?!\d)",re.I)
BARE = re.compile(rf"(?<!\w){AMOUNT}\s+(?:recommendations|references)\b(?=\s+(?:are required|must be submitted)|$)",re.I)
SCOPE_EXCLUSIONS = re.compile(r"\b(?:joint\s+)?b\.?s\.?\s*[/–-]\s*m\.?s\.?\b|\b(?:accelerated|internal) (?:master|admission|applicant)|current\s+undergraduates|\bph\.?d\.?(?:\s|$)|\bdoctoral\b|本硕连读|本碩連讀|博士",re.I)


def is_recommendation(name):
    return isinstance(name, str) and bool(MATERIAL.search(unicodedata.normalize("NFKC", name).strip()))


def inspect_clause(quote, name=""):
    """Read the total stated beside the application material, not recommender-subtype counts."""
    normalized = " ".join(unicodedata.normalize("NFKC", quote).split())
    # Unrelated optional tests in an adjacent sentence must not change the policy.
    pieces = re.split(r"(?<=[.!?。;；])\s+", normalized)
    related = [s for s in pieces if LETTER_TEXT.search(s) or REFEREES.search(s) or TOTAL.search(s) or BARE.search(s)]
    if len(related) == 1:
        normalized = related[0]
    referred_letters = bool(related)
    split_table = re.fullmatch(rf"{LABEL}\s+{AMOUNT}", normalized, re.I)
    master_table = (re.search(rf"\bmaster(?:'s)?\s*:\s*{AMOUNT}\s+letters\s+(?:are|is) required\b",normalized,re.I)
                    if is_recommendation(name) else None)
    if not (referred_letters or master_table):
        return None
    policy = None
    if re.search(r"\bnot (?:considered|accepted)\b|\b(?:do not|don't) submit\b|不(?:接收|接受)",normalized,re.I):
        policy = "not_accepted"
    elif re.search(r"\bnot required\b|\bno (?:letters? of (?:recommendation|reference)|recommendation letters?)\b|无需|無須|无须|不(?:需要|要求)",normalized,re.I):
        policy = "not_required"
    elif re.search(r"\boptional\b|可选|可選",normalized,re.I):
        policy = "optional"
    elif re.search(r"\b(?:is|are) required\b|\brequires?\b|\brequired\b|必须|必須|须提交|須提交",normalized,re.I):
        policy = "required"
    match = PREFIX.search(normalized) or SUFFIX.search(normalized) or REFEREES.search(normalized) or TOTAL.search(normalized) or BARE.search(normalized) or split_table or master_table
    if match and (re.search(r"\b(?:at least |minimum of )?(?:one|two|three|[123])\s+(?:academic|professional)\s+(?:letters?|references?)\b",match.group(),re.I)
                  and re.search(r"\b(?:of (?:the|these)|including|at least one of|one of which)\b", normalized,re.I)):
        match = None
    if not match:
        return {"policy":policy,"count":None,"maximum":None,"count_kind":None}
    def number(value):
        return int(value) if value.isdecimal() else WORDS.get(value.casefold())
    first = number(match["first"])
    last = number(match["last"]) if match["last"] else None
    bound = (match.groupdict().get("bound") or "").casefold()
    if re.search(r"\b(?:up to|at most|maximum of|no more than)\s*$",normalized[:match.start()].rstrip(),re.I):
        bound = "up to"
    if first is None or first > 10 or (last is not None and not first <= last <= 10):
        return {"policy":policy,"count":None,"maximum":None,"count_kind":None}
    if bound in {"up to","at most","maximum of","no more than","最多"}:
        return {"policy":policy,"count":None,"maximum":first,"count_kind":"maximum"}
    kind = "range" if last is not None else "minimum" if bound else "exact"
    if first == 0:
        return {"policy":policy or "not_required","count":None,"maximum":last,"count_kind":kind}
    return {"policy":policy,"count":first,"maximum":last,"count_kind":kind}


def scope_allows(program, url, quote=""):
    if not official_url(url, program.get("domain", "")):
        return False
    target = (program.get("name", "") + " " + program.get("program_url", "")).casefold()
    source = urlsplit(url)
    slug = source.path.casefold()
    online = re.search(r"\bonline\b|distance.learning|\bpart.time\b|线上|在线", target)
    if not online and (source.hostname.startswith("pe.gatech.") or re.search(r"online|distance.learning|part.time",slug)):
        return False
    if not online and re.search(r"\bonline (?:degree|track|program|applicants|master)",quote,re.I):
        return False
    if SCOPE_EXCLUSIONS.search(quote) or re.search(r"bs[-_/]?ms|bachelors|/sugs|/accelerated|/undergraduate/|/phd(?:/|$)|doctorate",slug):
        return False
    return True


def catalogue_rules(program, term):
    if not program or program.get("verification") == "ipeds_completions":
        return []
    def normalized(value):
        parts = re.findall(r"20\d{2}|[a-z]+|[\u4e00-\u9fff]+", (value or "").casefold())
        return sorted("fall" if part == "autumn" else part for part in parts)
    original = program.get("term")
    if not original or normalized(term) != normalized(original):
        return []
    rules = []
    for item in program.get("requirements", []):
        url = item.get("source_url")
        if not is_recommendation(item.get("name")) or not scope_allows(program,url):
            continue
        if item.get("required"):
            rules.append(dict(name=NAME,policy="required",applicable=True,count=item.get("required_count"),url=url,
                              quote="目录已登记的申请材料要求",recommendation_priority=1))
    for item in program.get("audit",{}).get("criteria",[]):
        excerpt,url = item.get("excerpt", ""),item.get("url")
        if not scope_allows(program,url,excerpt):
            continue
        hint = NAME if any(word in item.get("summary", "") for word in ("推荐信","推薦信")) else ""
        parsed = inspect_clause(excerpt,hint)
        if not parsed or re.search(r"\bmost programs\b|\busually\b|typically two to three|多数项目|通常",excerpt,re.I):
            continue
        if parsed["policy"] or parsed["count"] is not None:
            rules.append({**parsed,"name":NAME,"policy":parsed["policy"] or "required","applicable":True,
                          "url":url,"quote":excerpt,"recommendation_priority":4 if "view-program" in url and
                          url == program.get("team_review",{}).get("date_source") else 2})
    date = program.get("audit",{}).get("checked")
    return [dict(row,reviewed_on=date) for row in rules] if date else rules


def applicable_rows(program,term,rows):
    official = []
    for row in rows or []:
        if not is_recommendation(row.get("name")):
            continue
        if program and not scope_allows(program,row.get("url"),row.get("quote","")):
            continue
        if not row.get("recommendation_priority") and not row.get("reviewed_on"):
            parsed = inspect_clause(row.get("quote", ""),row["name"])
            if parsed is None:
                continue
            row = {**row, **parsed, "policy":parsed["policy"] or row["policy"]}
        item = dict(row,name=NAME)
        # A precise online application portal can resolve adjacent accelerated-track excerpts.
        if program and row.get("applicable") and "view-program" in row.get("url", ""):
            declared = [program.get("program_url"),program.get("team_review",{}).get("date_source")]
            if row["url"] in declared:
                item["recommendation_priority"] = 4
            else:
                continue
        official.append(item)
    return official + catalogue_rules(program,term)


def live_clauses(program, pages, term=None):
    """Recover recommendation statements from admissions URLs associated with the exact degree."""
    known = {(program.get("program_url") or "").rstrip("/")}
    term = term or program.get("term") or ""
    known.update(row["url"].rstrip("/") for row in catalogue_rules(program,program.get("term")))
    portal = (program.get("team_review",{}).get("date_source") or "").rstrip("/")
    if "view-program" in portal:
        known.add(portal)
    raw = []
    from .deadline_recovery import season
    for page in pages:
        url = page["url"]
        if url.rstrip("/") not in known:
            continue
        lines = [s.strip() for s in page["text"].splitlines() if s.strip()]
        for i,line in enumerate(lines):
            if not 5 <= len(line) <= 600:
                continue
            if i+1 < len(lines) and re.fullmatch(rf"(?:{LABEL}|number of recommendations required)\s*[:：]?",line,re.I) and re.fullmatch(rf"{NUMBER}(?:\s+(?:are )?required)?",lines[i+1],re.I):
                line += " " + lines[i+1]
            context = " ".join(lines[max(0,i-2):i+1])
            if not scope_allows(program,url,context) or re.search(r"\bmost programs\b|\busually\b|\btypically\b|if applicable|一般而言",line,re.I):
                continue
            if season(context) and season(context) != season(term):
                continue
            if season(term) != season(program.get("term")) and season(context) != season(term):
                continue
            parsed = inspect_clause(line)
            if not parsed and i and re.fullmatch(r"(?:recommendations|letters of recommendation)",lines[i-1],re.I):
                parsed = inspect_clause(line,NAME)
                if parsed:
                    line = lines[i-1]+" "+line
            if not parsed or (not parsed["policy"] and parsed["count"] is None):
                continue
            if (parsed["count_kind"] == "maximum" or re.search(r"\b(?:may submit|may provide|can submit|may be submitted)\b",line,re.I)) and not parsed["policy"]:
                continue
            raw.append({**parsed,"url":url,"quote":line.strip(),"name":NAME,"applicable":True,
                        "policy":parsed["policy"] or "required","recommendation_priority":4 if url.rstrip("/")==portal else 3})
    return raw


def resolve(rows):
    evidence = [row for row in rows or [] if is_recommendation(row.get("name")) and row.get("applicable")]
    if not evidence:
        return None
    def rank(row):
        return (row.get("recommendation_priority", 3), bool(row.get("count") is not None or row.get("maximum") or row["policy"] != "required"))
    decisive = [row for row in evidence if row.get("conflict") or (row["policy"] != "unknown" and
                (row["policy"] != "required" or row.get("count") is not None))]
    best = max(map(rank,decisive or evidence))
    selected = [row for row in decisive or evidence if rank(row) == best]
    required = [row for row in selected if row["policy"] == "required"]
    counts = {count for row in required for count in [row.get("count"),*row.get("alternatives",[])]
              if type(count) is int and count > 0}
    conflicting = any(row.get("conflict") for row in selected) or len(counts)>1 or (bool(required) and any(row["policy"] != "required" for row in selected))
    item = dict((required or selected)[0],name=NAME,conflict=conflicting)
    if conflicting:
        item.update(count=None,maximum=None, alternatives=sorted(counts))
    return item
