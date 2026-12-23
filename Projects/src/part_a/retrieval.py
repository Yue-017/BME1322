"""Read verified program records and discover university website candidates."""

import argparse
import json
import os
from datetime import date
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

if __package__:
    from .official_pages import official_url, evidence_excerpt
else:
    from official_pages import official_url, evidence_excerpt

CATALOG = Path(__file__).with_name("programs.json")
REGIONAL_CATALOG = CATALOG.with_name('programs_hk_sg.json')
REGIONAL_EVIDENCE = CATALOG.with_name('verified_hk_sg.json')
EDU_SUFFIXES = ('.edu', '.edu.hk', '.edu.sg', '.hku.hk', 'hku.hk')
DEFAULT_DOMAINS = ('mit.edu', 'stanford.edu', 'berkeley.edu', 'gatech.edu', 'purdue.edu', 'utexas.edu', 'illinois.edu', 'ucsd.edu', 'cmu.edu', 'cornell.edu', 'umich.edu', 'jhu.edu', 'tamu.edu', 'ucla.edu', 'northwestern.edu', 'upenn.edu', 'columbia.edu', 'colorado.edu', 'umd.edu', 'usc.edu', 'duke.edu', 'harvard.edu', 'washington.edu', 'princeton.edu', 'rice.edu', 'wisc.edu', 'ncsu.edu', 'osu.edu', 'psu.edu', 'ucsb.edu', 'bu.edu', 'vt.edu', 'northeastern.edu', 'ucdavis.edu', 'uci.edu', 'udel.edu', 'umn.edu', 'vanderbilt.edu', 'yale.edu', 'asu.edu', 'nyu.edu', 'pitt.edu', 'virginia.edu', 'washu.edu', 'iastate.edu', 'ufl.edu', 'nd.edu', 'rochester.edu', 'brown.edu', 'wpi.edu')


REGIONAL_DOMAINS = ("hku.hk", "cuhk.edu.hk", "hkust.edu.hk", "polyu.edu.hk", "cityu.edu.hk", "nus.edu.sg", "ntu.edu.sg", "sutd.edu.sg")
DEFAULT_DOMAINS += REGIONAL_DOMAINS


def list_programs(*, include_regional=True):
    """Return sourced program records with their verification level."""
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    if __package__:
        from .uiuc import update
    else:
        from uiuc import update
    for row in rows:
        update(row)
        if row["program_id"]=="bu_bme_fall_2027":
            for material in row["requirements"]:
                if material["name"]=="推荐信":
                    material.update(required_count=2,required=True,source_url="https://www.bu.edu/eng/admissions/graduate/graduate-admissions/application-deadlines-requirements/")
        if row["program_id"] == "duke_me_ms_fall_2027":
            url = "https://gradschool.duke.edu/academics/programs-degrees/mechanical-engineering-and-materials-science-ms/"
            row.update(program_url=url, verification="admission_details", deadline="2027-01-19",
                       deadlines=[dict(kind=k,date=d,evidence={"url":url,"summary":label})
                                  for k,d,label in [("priority","2027-01-19","保证审理"),
                                                    ("final","2027-03-17","仅有余位时审理")]],
                       requirements=[dict(id=k,name=n,required=True,required_count=c,source_url=url)
                                     for k,n,c in [("recommendations","推荐信",3),("statement","目的陈述",1),
                                                   ("resume","简历",1),("transcript","成绩单",1)]])
            row["admission"].update(gpa_scale=4,gre="optional")
            row["evidence"]["language"] = dict(
                url="https://gradschool.duke.edu/admissions/application-instructions/english-language-proficiency-test-scores/",
                summary="研究生院通常期望 TOEFL iBT 旧制90，新制5（2026-01-21起考试），IELTS Academic 7.0。核实考试日期和有效期，非录取保证。")
    evidence_file = CATALOG.with_name("verified.json")
    audit = json.loads(evidence_file.read_text("utf8")) if evidence_file.is_file() else {}
    for p in rows:
        a=audit.get(p['program_id'])
        if not a:continue
        p['audit']={k:a[k] for k in ('criteria','annual','source','note','checked')}
        p["team_review"] = review_links(a)
        p['deadline']=a['date'] or None
        p['deadlines']=[d for d in p['deadlines'] if a['date'] and d['date']<=a['date']]
        if a['date'] and not any(d['date']==a['date'] for d in p['deadlines']):
            p['deadlines'].append(dict(kind='final',date=a['date'],evidence=dict(url=a['source'],summary='申请截止 '+a['note'])))
        priority={"duke_ece_ms_fall_2027":"2027-01-16","uw_ece_msee_fall_2027":"2027-01-05"}.get(p["program_id"])
        if priority:
            p["deadlines"].insert(0,dict(kind="priority",date=priority,evidence=dict(url=a["source"],summary="优先轮截止")))
        if a["date"]:p["term"]="2027 Fall"
    if include_regional and REGIONAL_CATALOG.is_file():
        regional = json.loads(REGIONAL_CATALOG.read_text("utf-8"))
        evidence = json.loads(REGIONAL_EVIDENCE.read_text("utf-8"))
        for record in regional:
            report = evidence[record["program_id"]]
            record["audit"] = {key: report[key] for key in ("criteria", "annual", "source", "note", "checked")}
            record["team_review"] = review_links(report)
        rows.extend(regional)
    return rows


def review_links(report):
    urls = [report["program"], report["source"]] + [item["url"] for item in report["criteria"]]
    return {
        "checked": report["checked"], "date": report["date"], "annual": report["annual"],
        "date_source": report["source"], "note": report["note"],
        "source_urls": list(dict.fromkeys(url for url in urls if url)),
    }


def get_program(program_id):
    """Return one catalog record, or None for an unknown ID."""
    return next((item for item in list_programs() if item["program_id"] == program_id), None)


def to_checklist_program(program):
    """Return a Part C input plus unconfirmed quantities for display."""
    return {
        **program,
        "requirements": [item for item in program["requirements"] if item["required_count"] is not None],
        "unconfirmed_requirements": [
            item for item in program["requirements"] if item["required_count"] is None
        ],
    }


def search_candidates(query, domains=DEFAULT_DOMAINS, limit=5, *, raw=False):
    """Search specified university domains. Results are unreviewed leads."""
    domains = tuple(domain.strip().lower() for domain in domains)
    if not query.strip() or not 1 <= limit <= 5:
        raise ValueError("Provide a query and a result limit between 1 and 5.")
    if not domains or any(not domain.endswith(EDU_SUFFIXES) or "/" in domain for domain in domains):
        raise ValueError("Provide university domains such as duke.edu, hku.hk or nus.edu.sg.")
    key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not key:
        raise RuntimeError("尚未配置 Tavily。请通过本机「MS Compass · API 密钥」窗口保存 Tavily 密钥。本地目录搜索仍可使用。")
    payload = {
        "query": query.strip(),
        "include_domains": list(domains),
        "search_depth": "basic",
        "max_results": limit,
        "include_answer": False,
        "include_raw_content": raw,
    }
    request = Request(
        "https://api.tavily.com/search",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=25) as response:
            results = json.load(response)["results"]
    except HTTPError as error:
        raise RuntimeError(f"Tavily returned HTTP {error.code}.") from None
    except (URLError, OSError, HTTPException):
        raise RuntimeError("Could not reach Tavily. Check your network and retry.") from None
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Tavily returned an unreadable search response.") from None
    candidates = []
    seen = set()
    for item in results:
        link = urlsplit(item.get("url", ""))
        host = (link.hostname or "").lower()
        if link.scheme != "https" or not any(host == domain or host.endswith("." + domain) for domain in domains):
            continue
        url = link._replace(fragment="").geturl()
        if url not in seen:
            seen.add(url)
            candidates.append({
                "url": url,
                "title": item.get("title", ""),
                "snippet": (item.get("content") or "")[:500],
                "retrieved_on": date.today().isoformat(),
                "status": "unreviewed",
                **({"body": (item.get("raw_content") or "")[:30000]} if raw else {}),
            })
    return candidates[:limit]


def read_public_pages_with_tavily(urls, domain):
    """Fetch the exact public sources that the application's direct reader could not load."""
    key = os.environ.get("TAVILY_API_KEY", "").strip()
    verified = [url for url in dict.fromkeys(urls) if official_url(url, domain)][:3]
    if not key or not verified:
        return []
    requested = {url.rstrip("/") for url in verified}
    payload = {"urls":verified,"format":"text","extract_depth":"basic","timeout":10}
    req = Request("https://api.tavily.com/extract", data=json.dumps(payload).encode("utf-8"),
                  headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},method="POST")
    try:
        with urlopen(req, timeout=20) as response:
            results = json.load(response).get("results", [])
    except (OSError, HTTPException, ValueError, AttributeError):
        return []
    pages = []
    for result in results if isinstance(results, list) else []:
        if not isinstance(result, dict):
            continue
        url, body = result.get("url"), result.get("raw_content")
        if not official_url(url, domain) or url.rstrip("/") not in requested or not isinstance(body, str):
            continue
        body = body.strip()
        if len(body) >= 250:
            pages.append({"url":url,"text":evidence_excerpt(body),"truncated":len(body)>32000,"links":{},"via":"tavily"})
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    get = commands.add_parser("get")
    get.add_argument("program_id")
    get.add_argument("--checklist", action="store_true")
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--domain", action="append", help="University domain. Repeat to add more.")
    args = parser.parse_args()
    try:
        if args.command == "list":
            result = list_programs()
        elif args.command == "get":
            result = get_program(args.program_id)
            if result is None:
                parser.error("Unknown program ID.")
            if args.checklist:
                result = to_checklist_program(result)
        else:
            result = search_candidates(args.query, args.domain or DEFAULT_DOMAINS)
    except (RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
