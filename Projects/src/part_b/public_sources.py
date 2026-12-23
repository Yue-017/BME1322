"""Public search snippets only. No student profile enters a search query."""
import json, os, re
from functools import lru_cache
from urllib.request import Request,urlopen
from urllib.parse import urlsplit
from datetime import date


@lru_cache(maxsize=64)
def examples(name,day):
    key=os.getenv("TAVILY_API_KEY","").strip()
    if not key:
        return []
    sites=["reddit.com","thegradcafe.com","1point3acres.com","yocket.com","zhihu.com","liuxue.xdf.cn"]
    query=name.replace(" · "," ")+" admitted GPA GRE TOEFL 录取案例"
    req=Request("https://api.tavily.com/search",json.dumps(dict(query=query[:300],include_domains=sites,
                max_results=8,search_depth="basic")).encode(),
                {"Content-Type":"application/json","Authorization":"Bearer "+key})
    try:
        with urlopen(req,timeout=15) as response:
            items=json.load(response)["results"]
        out=[]
        for item in items:
            url=item["url"]
            host=urlsplit(url).hostname or ""
            if not url.startswith("https://") or not any(host==s or host.endswith("."+s) for s in sites):
                continue
            snippet=(item.get("content") or "")[:1200]
            if re.search(r"gpa|toefl|ielts|gre|雅思|托福|绩点",snippet,re.I) and re.search(r"\d",snippet):
                out.append(dict(url=url,excerpt=snippet,accessed=day))
        return out[:4]
    except (OSError,KeyError,ValueError,TypeError,AttributeError):
        return []


def enrich(ctx,data):
    from part_a.retrieval import get_program
    from part_b.extract import lookup
    goals=[]
    for g in data.get("targets",[])[:24]:
        p=get_program(g["program_id"])
        if not p or p["verification"]=="ipeds_completions":
            continue
        row=dict(name=p["name"],term=g["term"],url=p["program_url"])
        if g["term"]==p["term"]:
            row.update(admission=p["admission"],materials=p["requirements"],deadlines=p["deadlines"],evidence=p["evidence"])
        if g.get("token"):
            report=lookup(p,g["token"])
            if report["term"]==g["term"]:
                row["facts"]=report["requirements"]
        goals.append(row)
    ctx["all_targets"]=goals
    ctx["recent_dialogue"]=data.get("history",[])[-3:]
    ctx["public_examples"]=examples(ctx["program"]["name"],date.today().isoformat())
