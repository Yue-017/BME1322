"""Shared applicant, project and task service for the original workspace views."""

import json
import re
from time import time
from datetime import date, timedelta
from uuid import uuid4
from urllib.parse import urlsplit, urlunsplit
from hashlib import sha256

from audit_plan import make_plan, material_key, term_key
from document_text import remove_transcript_metadata
from part_a.retrieval import DEFAULT_DOMAINS, get_program
from part_a.official_pages import official_url
from part_b import admissions
from part_b import recommendation_letters as letters
from part_b.decision import describe, fit
from part_b.recommend import recommend
from ece_evidence import IDS as REVIEWED_ECE, MICHIGAN_BME, effective

STAGES = {"candidate": "候选", "planned": "正式申请", "submitted": "已提交", "decided": "已出结果"}
NEXT = {"candidate":"planned", "planned":"submitted", "submitted":"decided"}
PROFILE_TEXT = ("name","timezone","language","cv","ps","recommendations","goals","career","interests","practice","currency","mode")


def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS workspace_profile (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS workspace_projects (id TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS workspace_tasks (id TEXT PRIMARY KEY, project TEXT, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS workspace_events (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject TEXT, at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS workspace_meta (key TEXT PRIMARY KEY);
    """)


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def event(db, kind, subject=""):
    db.execute("INSERT INTO workspace_events(kind,subject) VALUES (?,?)",(kind,subject))


def load(db, table, key):
    row = db.execute(f"SELECT body FROM {table} WHERE id=?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def rows(db, table):
    return [json.loads(row[0]) for row in db.execute(f"SELECT body FROM {table} ORDER BY rowid")]


def profile(db):
    return load(db, "workspace_profile", 1) or {}


def clean_profile(data):
    cleaned = admissions.parse_profile(data)
    for key in ("coursework", "course_descriptions"):
        cleaned[key] = remove_transcript_metadata(cleaned.get(key) or "")
    for key in PROFILE_TEXT:
        cleaned[key] = admissions.text_field(data,key,1600)
    for key in ("budget","months"):
        value = data.get(key)
        if value is not None and (type(value) not in (int,float) or not 0 < value <= 1_000_000):
            raise ValueError("预算和就读月数须为正数。")
        cleaned[key] = value
    if cleaned["mode"] not in {"","coursework","research"} or cleaned["currency"] not in {"","USD","HKD","SGD","CNY"}:
        raise ValueError("请检查培养类型与预算币种。")
    return cleaned


def default_preferences(data):
    return {key:data.get(key) for key in ("career","interests","coursework","practice","mode","currency","budget","months")
            if data.get(key) is not None}


def put_project(db, project):
    db.execute("INSERT INTO workspace_projects VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
               (project["id"],dump(project)))


def put_task(db, task):
    db.execute("INSERT INTO workspace_tasks VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET project=excluded.project,body=excluded.body",
               (task["id"],task.get("project"),dump(task)))


def latest(db, project):
    from decision_store import get_record
    return effective(project,get_record(db,project["id"]))


def evaluate(db, project, report=None):
    record = effective(project,report) if report else latest(db,project)
    if not record:
        return
    applicant = admissions.parse_profile(profile(db))
    rules = {key:record["rules"].get(key) for key in admissions.FIELDS}
    language = record.get("language")
    read_sources = record.get("sources") or list(record.get("signatures", {}))
    asof = date.today().isoformat()
    if language:
        language = {**language, "toefl":rules["toefl"] or [], "ielts":rules["ielts"] or []}
    findings = admissions.compare(rules,applicant,asof,language)
    reviewed = {row["field"]:row for row in record.get("decision",{}).get("rows",[])}
    for item in findings:
        old = reviewed.get(item["field"],{})
        if old.get("evidence_status") in {"官方条款冲突","官网来源未读全","已查页面未找到明确条款"}:
            item["evidence_status"] = old["evidence_status"]
    project["decision"] = describe(findings,rules,applicant,alternatives=bool(language))
    for row in project["decision"]["rows"]:
        source_fields = ("toefl", "ielts", "waiver") if row["field"] == "language" else (row["field"],)
        items = [item for field in source_fields for item in (rules.get(field) or [])]
        cached = sorted({item["reviewed_on"] for item in items if item.get("reviewed_on")})
        if cached:
            row["evidence_status"] = "沿用官网复核记录（"+cached[-1]+"）。本轮未从实时正文核实完整条款。"
        row["sources"] = list(dict.fromkeys(
            source["url"] for item in items for source in (item,*item.get("supporting_evidence",[]))
            if source.get("url")
        ))[:4]
        if row["field"] == "prerequisites":
            row["course_evidence"] = [
                {"name":item["name"],"policy":item["policy"],"url":item["url"],"quote":item["quote"]}
                for item in items if item.get("url")
            ][:8]
            if not items:
                row["reason"] = "本轮没有核实到入学先修课条款。项目课程表只能用于了解培养内容，先修条件仍以招生说明为准。"
            elif project["program_id"] == MICHIGAN_BME and row["status"] == "非强制要求":
                row["reason"] += "学院手册说明，获准录取但缺少这些基础课的学生通常需在第一年补修。"
                row["sources"].append("https://bulletin.engin.umich.edu/bme/")
        if row["field"] in ("toefl", "ielts", "language") and row["status"] == "待确认":
            if not items:
                row["display_status"] = "官网来源未读全" if record.get("unavailable") or not read_sources else "已查页面未见明确条款"
                row["reason"] = "官网核查未找到可用于此项目及申请季的语言条款。打开核查记录查看来源，或重新核查。"
            elif row["field"] != "language":
                exam = applicant[row["field"]]
                if (row["reason"].startswith("请填写") or row["reason"].startswith("请选择") or
                        row["reason"].startswith("请确认分数") or "请补充" in row["reason"] or
                        (not language and any(item.get("applicable") and item.get("minimum") is not None for item in items)
                         and (exam.get("total") is None or (row["field"] == "toefl" and not exam.get("scale"))))):
                    row["display_status"] = "待补个人成绩资料"
                    row["input_required"] = True
                    if exam.get("total") is None:
                        row["reason"] = "档案中还没有这项考试的总分。学校接受其他已验证路径时，可使用其一。"
                elif "冲突" in row["reason"]:
                    row["display_status"] = "适用条款冲突"
                else:
                    row["display_status"] = "需核对适用条件"
        elif row["status"] == "待确认":
            if not items:
                row["display_status"] = "官网证据未找到" if read_sources else "缺少官网核查记录"
            elif "冲突" in row["reason"]:
                row["display_status"] = "适用条款冲突"
            else:
                row["display_status"] = "需核对适用条件"
    decision_rows = {row["field"]:row for row in project["decision"]["rows"]}
    total = decision_rows.get("language", {})
    if total.get("status") == "待确认" and not total.get("display_status"):
        paths = [decision_rows[exam] for exam in ("toefl", "ielts") if exam in decision_rows]
        if any(path.get("input_required") for path in paths):
            total.update(display_status="待补个人成绩资料", reason="已找到至少一条考试路径。请选择一项考试并补齐下方提示的资料。")
        elif any(path.get("display_status") == "适用条款冲突" for path in paths):
            total["display_status"] = "适用条款冲突"
        else:
            total["display_status"] = "需核对语言路径"
    gaps = admissions.missing_evidence(rules,language)
    actionable = {field:gaps[field] for field in ("deadlines","toefl","ielts","prerequisites","features","materials","recommendations") if field in gaps}
    if any(row.get("field") == "language" and row["status"] in {"满足","条件性满足"} for row in project["decision"]["rows"]):
        for field in ("toefl","ielts"):
            actionable.pop(field,None)
    project["audit"] = {"checked":record.get("captured"), "unavailable":record.get("unavailable", []),
                        "tavily_sources":record.get("tavily_sources", []),
                        "search_topics":record.get("followup", {}).get("selected_by_topic", {}),
                        "evidence_gaps":actionable,
                        "resolved":record.get("followup",{}).get("resolved",[]),
                        "search_failed":bool(record.get("followup",{}).get("search_failed")),
                        "extraction_failed":bool(record.get("followup",{}).get("extraction_failed")),"rounds":len(record.get("followup", {}).get("rounds", [])),
                        "reviewed":any(item.get("reviewed_on") for items in rules.values() for item in (items or []))}
    deadline_rows = rules.get("deadlines") or []
    project["date_conflict"] = bool(admissions.deadline_conflicts(deadline_rows))
    project["official_dates"] = [
        {k:item.get(k) for k in ("date","kind","round","url","applicable","category","reviewed_on","quote","recovered")}
        for item in deadline_rows
    ]
    project["official_materials"] = [
        {"name":item["name"],"policy":item["policy"],"count":item.get("count"),"url":item.get("url"),
         "key":material_key(item["name"]),"reviewed_on":item.get("reviewed_on"),"quote":item.get("quote"),"maximum":item.get("maximum"),"count_kind":item.get("count_kind"),
         "conflict":item.get("conflict",False),"alternatives":item.get("alternatives",[])}
        for item in (rules.get("materials") or [])
        if item.get("applicable") and (item.get("policy") in {"required","optional","preferred"} or letters.is_recommendation(item["name"]))
    ]
    project["feature_highlights"] = [
        {"value":str(item["value"]), "url":item["url"]} for item in (rules.get("features") or [])
        if item.get("applicable") and item.get("feature") in {"course","tech"} and item.get("url")
    ][:4]
    relevant = [dict(row,major_condition=None) for row in rules["prerequisites"] or []
                if row.get("policy") not in {"preferred","optional","not_required"}
                and admissions.prerequisite_scope(row,applicant) is True]
    project["course_fit"] = fit(rules["features"] or [],applicant,default_preferences(profile(db)),relevant)
    project["sources"] = list(dict.fromkeys(
        [*read_sources,*(url for item in project["decision"]["rows"] for url in item["sources"])]
    ))
    put_project(db,project)
    event(db,"project.evaluated",project["id"])


def save_profile(db, data):
    updated = clean_profile(data)
    db.execute("INSERT INTO workspace_profile VALUES (1,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",(dump(updated),))
    event(db,"profile.updated")
    for project in rows(db,"workspace_projects"):
        evaluate(db,project)
    return updated


def project_for(db, id):
    project = load(db,"workspace_projects",id)
    if not project:
        raise ValueError("请先收藏一个目录项目。")
    return project


def shortlist(db, pid, term, *, catalog_get=get_program):
    record = catalog_get(pid)
    if not record or record["verification"]=="ipeds_completions":
        raise ValueError("请选择有官方项目入口的项目。")
    term = admissions.text_field({"term":term},"term",60)
    if not any(str(year) in term for year in range(2024,2100)):
        raise ValueError("请填写带四位年份的入学季。")
    key = pid+":"+term_key(term)
    project = load(db,"workspace_projects",key)
    if project:
        return project
    project = {"id":key,"program_id":pid,"name":record["name"],"url":record["program_url"],"term":term,"stage":"candidate",
               "decision":None,"result":None}
    put_project(db,project)
    evaluate(db,project)
    event(db,"project.shortlisted",key)
    return project


def shortlist_url(db, data):
    url = admissions.text_field(data,"url",500)
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        raise ValueError("官网链接格式无效。") from None
    domain = next((name for name in DEFAULT_DOMAINS if host==name or host.endswith("."+name)),None)
    if not domain or not official_url(url,domain):
        raise ValueError("只收藏目录院校域名内的 HTTPS 官网项目线索。")
    program_url = urlunsplit(parts._replace(fragment="",query=""))
    name=admissions.text_field(data,"name",200)
    if not name:
        raise ValueError("请确认具体学位项目名称。")
    term=admissions.text_field(data,"term",60)
    if not re.search(r"\b20\d{2}\b",term):
        raise ValueError("请填写包含年份的申请季。")
    pid="discovered-"+sha256(program_url.encode()).hexdigest()[:24]
    source={"program_id":pid,"name":name,"degree":"","field":"","university":domain,"domain":domain,
            "term":term,"program_url":program_url,"verification":"program_listing","requirements":[],"deadlines":[],"evidence":{}}
    project=shortlist(db,pid,term,catalog_get=lambda _:source)
    project["public_source"]=source
    put_project(db,project)
    return project


def empty_task(id, project, kind, title, due=None, *, priority="normal", total=None, url=None, dependencies=()):
    return {"id":id,"project":project,"kind":kind,"title":title,"due":due,"priority":priority,"status":"open",
            "manual_date":False,"manual_priority":False,"count":0,"total":total,"url":url,"dependencies":list(dependencies),"risk":""}


def recommendation_slots(task):
    total = task["total"]
    if not task["id"].endswith(":material:recommendations") or type(total) is not int or total < 1:
        return [task]
    count = total if task["status"] == "done" else min(task["count"], total)
    return [
        {**task,"id":task["id"]+":"+str(i),"title":"推荐信 "+str(i),"total":1,
         "count":int(i<=count),"status":"done" if i<=count else "open","group_total":total}
        for i in range(1,total+1)
    ]


def migrate_recommendations(db):
    selected=[task for task in rows(db,"workspace_tasks") if not task.get("archived")
              and task["kind"]=="material" and task["id"].endswith(":material:recommendations")]
    for parent in selected:
        children=recommendation_slots(parent)
        if children==[parent]:
            continue
        for child in children:
            if not load(db,"workspace_tasks",child["id"]):
                put_task(db,child)
        parent["archived"]=True
        put_task(db,parent)
        for task in rows(db,"workspace_tasks"):
            if parent["id"] in task["dependencies"]:
                task["dependencies"] = [key for key in task["dependencies"] if key!=parent["id"]] + [child["id"] for child in children]
                put_task(db,task)
        event(db,"task.recommendations_split",parent["id"])


def plan_rows(project, audit_record, program):
    audit_record = effective(project,audit_record)
    verified = make_plan({"target":project,"requirements":{key:audit_record["rules"].get(key) for key in admissions.FIELDS}}) if audit_record else {"tasks":[],"dates":[]}
    same_term = bool(program.get("term")) and term_key(project["term"]) == term_key(program["term"])
    material_rules = {item["id"]:item for item in verified["tasks"]}
    recommendation = letters.resolve(audit_record["rules"].get("materials")) if audit_record else None
    if same_term:
        for item in program.get("requirements",[]):
            if item.get("required") and not (recommendation and letters.is_recommendation(item["name"])):
                material_rules.setdefault(material_key(item["name"]),{
                    "name":item["name"],"total":item.get("required_count"),"url":item.get("source_url"),"conflict":False})
    dates = verified["dates"] or ([
        {"date":item["date"],"kind":item["kind"],"label":item["evidence"].get("summary","官网节点"),
         "url":item["evidence"]["url"]}
        for item in program.get("deadlines",[]) if not item.get("evidence",{}).get("applicant")
    ] if same_term and not verified.get("review_dates") else [])
    context = date.today().isoformat()
    upcoming = next((item["date"] for item in sorted(dates,key=lambda x:x["date"]) if item["date"]>=context),None)
    due = max(context,(date.fromisoformat(upcoming)-timedelta(days=7)).isoformat()) if upcoming else None
    materials = []
    for key,item in material_rules.items():
        task = empty_task(project["id"]+":material:"+key,project["id"],"material",item["name"],due,total=item["total"],url=item.get("url"))
        if item["conflict"] or item["total"] is None:
            task["risk"] = "材料数量或适用要求待核对。"
        materials.extend(recommendation_slots(task))
    schedule = [
        empty_task(project["id"]+":deadline:"+item["kind"]+":"+material_key(item["label"]),project["id"],"deadline",item["label"],item["date"],
                   priority="high",url=item["url"],dependencies=[task["id"] for task in materials])
        for item in sorted(dates,key=lambda x:x["date"])
    ]
    if not schedule:
        label = "核实相冲突的官网截止日期" if verified.get("review_dates") else "核实申请轮次和截止时间"
        schedule.append(empty_task(project["id"]+":verify-date",project["id"],"risk",label,priority="high"))
    if not materials:
        schedule.append(empty_task(project["id"]+":verify-materials",project["id"],"risk","核实官方材料清单",priority="high"))
    return materials + schedule


def reconcile(db, project, record=None):
    if project["stage"] != "planned":
        return
    program = project.get("public_source") or get_program(project["program_id"])
    if not program:
        return
    migrate_recommendations(db)
    incoming = plan_rows(project, record or latest(db,project), program)
    active_ids = {item["id"] for item in incoming}
    verified_letters = next((item for item in project.get("official_materials",[]) if item["key"] == "recommendations"), None)
    non_mandatory_letters = verified_letters and not verified_letters["conflict"] and verified_letters["policy"] in {"optional","preferred","not_required","not_accepted"}
    for task in incoming:
        old = load(db,"workspace_tasks",task["id"])
        if old:
            if old["status"] == "done":
                if (task["total"],task["due"],task.get("group_total")) != (old["total"],old.get("official_due",old["due"]),old.get("group_total")):
                    old["risk"] = "官网条款有更新，请复核已完成的事项。完成状态已保留。"
                    put_task(db,old)
                continue
            for key in ("status","count","manual_date","manual_priority"):
                task[key] = old[key]
            if old["manual_date"]:
                if task["due"] != old.get("official_due",old["due"]):
                    task["risk"] = "官网日期变化，已保留你的手动日期。"
                task["official_due"] = task["due"]
                task["due"] = old["due"]
            if old["manual_priority"]:
                task["priority"] = old["priority"]
        put_task(db,task)
    for id,body in db.execute("SELECT id,body FROM workspace_tasks WHERE project=?",(project["id"],)).fetchall():
        task=json.loads(body)
        if task.get("archived"):
            continue
        # Auto-created placeholders can retire when evidence arrives; keep user edits and any completed check.
        if id == project["id"]+":verify-materials" and task["status"]=="open" and not task["manual_date"] and not task["manual_priority"] and any(row["kind"]=="material" for row in incoming):
            db.execute("DELETE FROM workspace_tasks WHERE id=?",(id,))
            continue
        if (id == project["id"]+":verify-date" and task["status"] == "open" and not task["manual_date"]
                and not task["manual_priority"] and any(row["kind"] == "deadline" for row in incoming)):
            db.execute("DELETE FROM workspace_tasks WHERE id=?",(id,))
            continue
        if id not in active_ids and task["kind"] in {"material","deadline"}:
            active_letters = any(":material:recommendations:" in current for current in active_ids)
            if ((active_letters or non_mandatory_letters) and task["kind"] == "material" and letters.is_recommendation(task["title"]) and
                    task["status"] == "open" and not task["manual_date"] and not task["manual_priority"] and not task["count"]):
                task["archived"] = True
                put_task(db,task)
                continue
            task["risk"] = "本轮官网核查未确认此项，原计划已保留。"
            put_task(db,task)
    event(db,"plan.reconciled",project["id"])


def transition(db, id, target, *, confirmed=False, outcome=""):
    project = project_for(db,id)
    if not confirmed:
        raise ValueError("请确认状态变更。")
    if project["stage"]==target:
        return project
    if NEXT.get(project["stage"]) != target:
        raise ValueError("只能按候选、正式申请、已提交、已出结果顺序更新。")
    if target=="decided":
        outcome = admissions.text_field({"outcome":outcome},"outcome",100)
        if not outcome:
            raise ValueError("请填写校方公布的结果。")
        project["result"]=outcome
    project["stage"]=target
    put_project(db,project)
    reconcile(db,project)
    event(db,"project."+target,id)
    return project


def upload_courses(db,data):
    current=profile(db)
    def merge(key,value,limit):
        value = remove_transcript_metadata((current.get(key) or "")+"\n"+value)
        result="\n".join(dict.fromkeys(line.strip() for line in value.splitlines() if line.strip()))
        if len(result)>limit:
            raise ValueError("档案已有课程较多，请减少所选项目。")
        return result
    fields = {key:merge(key, admissions.text_field(data,key,limit), limit)
              for key,limit in (("coursework",1200),("course_descriptions",6000))}
    return save_profile(db,{**current,**fields})


def register_task(db,data):
    title=admissions.text_field(data,"title",250)
    if not title:
        raise ValueError("请填写任务名称。")
    due=admissions.date_field(data,"due")
    project=data.get("project")
    if project and project_for(db,project)["stage"] not in {"planned","submitted","decided"}:
        raise ValueError("请先将候选项目加入正式申请。")
    task=empty_task("manual:"+uuid4().hex,project,"manual",title,due)
    task["manual_date"]=bool(due)
    put_task(db,task)
    event(db,"task.created",task["id"])
    return task


def change_task(db,data):
    id=data["id"]
    task=load(db,"workspace_tasks",id)
    if not task or task.get("archived"):
        raise ValueError("任务不存在或已拆分，请刷新待办。")
    if data.get("remove") is True:
        if task["kind"]!="manual":
            raise ValueError("官网任务可修改日期或标记完成。")
        db.execute("DELETE FROM workspace_tasks WHERE id=?",(id,))
        event(db,"task.deleted",id)
        return None
    if "due" in data:
        task["due"]=admissions.date_field(data,"due")
        task["manual_date"]=True
    if "priority" in data:
        if data["priority"] not in {"low","normal","high"}:
            raise ValueError("请选择有效的优先级。")
        task["priority"]=data["priority"]
        task["manual_priority"]=True
    next_status=data.get("status",task["status"])
    if "count" in data:
        count=data["count"]
        if type(count) is not int or not 0<=count<=100:
            raise ValueError("份数需为 0 到 100 的整数。")
        task["count"]=count
        if task["total"] is not None:
            next_status="done" if count>=task["total"] else "open"
    if next_status not in {"done","open"}:
        raise ValueError("请选择有效的任务状态。")
    if next_status=="done" and task["status"]!="done":
        if any((load(db,"workspace_tasks",dep) or {}).get("status")!="done" for dep in task["dependencies"]):
            raise ValueError("还有关联材料未完成，请先核对依赖任务。")
        if task["total"] is not None:
            task["count"]=max(task["count"],task["total"])
    if next_status=="open" and task["status"]=="done" and "count" not in data:
        task["count"]=0
    task["status"]=next_status
    put_task(db,task)
    event(db,"task.updated",id)
    return task


def repair_reviewed_ece(db):
    marker = "shared-recommendation-evidence-v14"
    if not db.execute("SELECT 1 FROM workspace_projects LIMIT 1").fetchone():
        return
    with db:
        if not db.execute("INSERT OR IGNORE INTO workspace_meta VALUES (?)",(marker,)).rowcount:
            return
        for project in rows(db,"workspace_projects"):
            evaluate(db,project)
            if project.get("decision"):
                reconcile(db,project)


def state(db):
    from decision_store import list_state
    current = profile(db)
    cleaned = {key:remove_transcript_metadata(current.get(key) or "") for key in ("coursework","course_descriptions")}
    if any(value != (current.get(key) or "") for key,value in cleaned.items()):
        with db:
            save_profile(db,{**current,**cleaned})
    repair_reviewed_ece(db)
    migrate_recommendations(db)
    tasks=[task for task in rows(db,"workspace_tasks") if not task.get("archived")]
    status={task["id"]:task["status"] for task in tasks}
    for task in tasks:
        task["blocked"]=any(status.get(dep)!="done" for dep in task["dependencies"])
    projects=rows(db,"workspace_projects")
    for project in projects:
        program = project.get("public_source") or get_program(project["program_id"])
        project["date_hints"] = admissions.datescan.hints(program,project.get("term"))
        materials=[task for task in tasks if task["project"]==project["id"] and task["kind"]=="material"]
        project["progress"]={"done":sum(task["status"]=="done" for task in materials),"total":len(materials)}
    version=db.execute("SELECT coalesce(max(id),0) FROM workspace_events").fetchone()[0]
    monitoring=list_state(db)
    return {"profile":profile(db),"projects":projects,"tasks":tasks,"version":version,
            "watches":monitoring["watches"],"alerts":monitoring["alerts"],
            "migrated":bool(db.execute("SELECT 1 FROM workspace_meta WHERE key='legacy-import-v1'").fetchone())}


def recheck(db,id):
    from decision_store import remember
    project=project_for(db,id)
    report=admissions.audit({"program_id":project["program_id"],"term":project["term"],"profile":profile(db)}, program_override=project.get("public_source")) if project.get("public_source") else admissions.audit({"program_id":project["program_id"],"term":project["term"],"profile":profile(db)})
    report["snapshot_id"]=project["id"]
    return report


def commit_recheck(db,report):
    from decision_store import get_record, remember
    project=project_for(db,report["snapshot_id"])
    if report.get("unavailable_sources") and not report.get("sources") and not any(report.get("requirements", {}).values()):
        project["audit_failure"] = {"at":int(time()),"unavailable":report["unavailable_sources"]}
        put_project(db,project)
        event(db,"project.check_unavailable",project["id"])
        return project
    project.pop("audit_failure",None)
    previous = get_record(db,project["id"])
    if previous and report.get("unavailable_sources"):
        report = preserve_unreachable_evidence(report,previous)
    remember(db,report)
    evaluate(db,project)
    reconcile(db,project)
    event(db,"project.checked",project["id"])
    return project


def preserve_unreachable_evidence(report, previous):
    """Retain previously verified evidence only when its specific source is unavailable this time."""
    read = {page["url"].rstrip("/") for page in report.get("sources", [])}
    unavailable = {url.rstrip("/") for url in report.get("unavailable_sources", [])} - read
    rules = dict(report.get("requirements", {}))
    prior_rules = previous.get("rules", {})
    retained = []
    checked = date.fromtimestamp(previous["captured"]).isoformat() if previous.get("captured") else None
    def can_retain(clauses):
        return bool(clauses) and all(row.get("url", "").rstrip("/") in unavailable for row in clauses)

    def retain(field, clauses):
        rules[field] = [dict(row,reviewed_on=row.get("reviewed_on") or checked) for row in clauses]
        retained.append(field)

    fields = ("features","prerequisites","materials","gpa","gre","deadlines","background")
    for field in fields:
        if rules.get(field):
            continue
        clauses = [row for row in prior_rules.get(field) or [] if row.get("applicable")]
        if can_retain(clauses):
            retain(field,clauses)
    # A successful CV extraction should not erase the letter count from a different, unreachable page.
    current = rules.get("materials") or []
    old = [r for r in prior_rules.get("materials") or [] if r.get("applicable") and letters.is_recommendation(r.get("name"))]
    if current and can_retain(old) and not letters.resolve(current):
        rules["materials"] = current + [dict(r,reviewed_on=r.get("reviewed_on") or checked) for r in old]
        retained.append("recommendations")
    language = report.get("language")
    exams = ("toefl","ielts")
    if (not language and previous.get("language") and not any(rules.get(field) for field in (*exams,"waiver"))
            and all(can_retain(prior_rules.get(field) or []) for field in exams)):
        language = previous["language"]
        for field in exams:
            retain(field,prior_rules[field])
        if can_retain(prior_rules.get("waiver") or []):
            retain("waiver",prior_rules["waiver"])
    return {**report,"requirements":rules,"language":language,"followup":{**report.get("followup",{}),"retained_fields":retained}}


def agent(db, data):
    text=admissions.text_field(data,"question",1500)
    project=load(db,"workspace_projects",data.get("project","")) if data.get("project") else None
    if not text:
        raise ValueError("请输入你的问题。")
    if data.get("confirmed") is True:
        raise ValueError("请从页面确认具体计划变更。")
    manual = re.fullmatch(r"(?:新增|添加|创建)(?:待办|日历)\s*[：:]\s*(.+)",text)
    if manual:
        content=manual.group(1)
        when=re.search(r"\b20\d{2}-\d{2}-\d{2}\b",content)
        proposed = {"action":"manual","title":content.replace(when.group(),"").strip(" ·，,") if when else content,
                    "due":when.group() if when else None,"project":project["id"] if project and project["stage"]!="candidate" else None}
        return {"answer":"这是待确认的事项，确认后会同步到待办和日历。","proposal":proposed}
    date_match=re.search(r"\b20\d{2}-\d{2}-\d{2}\b",text)
    if date_match and any(word in text for word in ("改期","调整","延期")):
        matches=[item for item in rows(db,"workspace_tasks") if item["title"] in text
                 and (not project or item["project"]==project["id"])]
        if len(matches)==1:
            task=matches[0]
            return {"answer":"已找到任务。确认后会同步修改两处视图中的计划日期。",
                    "proposal":{"action":"reschedule","id":task["id"],"title":task["title"],"due":date_match.group()}}
    if project and any(word in text for word in ("加入正式","创建计划","新增待办","延期","改期","调整日期")):
        return {"answer":"请先核对将要变更的项目、任务和日期，再明确确认。","proposal":{"project":project["id"],"action":"plan" if project["stage"]=="candidate" else "tasks"}}
    if any(word in text for word in ("材料","待办","截止","日历","进度")):
        relevant=[task for task in rows(db,"workspace_tasks") if not task.get("archived") and (not project or task["project"]==project["id"])]
        listing="\n".join("• "+item["title"]+" · "+("已完成" if item["status"]=="done" else "待完成")+" · "+(item["due"] or "无计划日期") for item in relevant)
        return {"answer":listing or "这是候选项目。确认加入正式申请后才会生成材料和日程。"}
    if any(word in text for word in ("我的档案","我的成绩","我的课程","本科背景")) and not any(word in text for word in ("推荐","匹配","资格","符合")):
        applicant=profile(db)
        return {"answer":"档案："+str(applicant.get("institution") or "本科院校待填")+" · "+str(applicant.get("major") or "专业待填")
                +"\nGPA："+str(applicant.get("gpa") if applicant.get("gpa") is not None else "待填")+" / "+str(applicant.get("gpa_scale") or "待填")
                +"\n已修课程："+str(applicant.get("coursework") or "待补充")[:1100]}
    if project and any(word in text for word in ("核查","资格","先修","符合","评估")):
        if project.get("decision") and "重新" not in text and "更新" not in text:
            return {"answer":"\n".join(item["label"]+" · "+item["status"]+" · "+item["reason"] for item in project["decision"]["rows"] if item["field"]!="features")}
        return {"answer":"可用已保存档案核查这个项目。","check":project["id"]}
    if project and not any(word in text for word in ("推荐","选校","搜索","查找")):
        from part_b.advisor import advise
        applicant=profile(db)
        safe={key:applicant.get(key) for key in ("major","gpa","english_first","goals")}
        safe.update(scale=applicant.get("gpa_scale"),term=project["term"])
        if data.get("experience"):
            safe.update(research=applicant.get("research",""),internships=applicant.get("internships",""))
        if project.get("public_source"):
            judgment=project.get("decision") or {}
            return {"answer":"\n".join(row["label"]+" · "+row["reason"] for row in judgment.get("rows",[])) or "请先核查这个官网候选。"}
        return advise({"program_id":project["program_id"],"question":text,"profile":safe,
                      "progress":{},"targets":[{"program_id":project["program_id"],"term":project["term"]}],"history":[]})
    data_profile=profile(db)
    return recommend({"profile":{"major":data_profile.get("major",""),"goals":data_profile.get("goals",""),
                                "term":data.get("term") or "2027 Fall"},"question":text})

def migrate(db, legacy):
    if state(db)["migrated"]:
        return
    basic = legacy.get("profile") or {}
    old = dict(legacy.get("advancedProfile") or {})
    def number(value):
        return float(value) if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",str(value or "").strip()) else None
    grade,_,scale = str(basic.get("gpa","")).partition("/")
    old.update({key:basic[key] for key in PROFILE_TEXT if isinstance(basic.get(key),str)})
    old["institution"] = basic.get("college") or old.get("institution","")
    for key,value in (("major",basic.get("major")),("research",basic.get("research")),("internships",basic.get("internships"))):
        if isinstance(value,str): old[key]=value
    if number(grade) is not None:
        old["gpa"]=number(grade)
    if number(basic.get("scale") or scale) is not None:
        old["gpa_scale"]=number(basic.get("scale") or scale)
    for key,maximum in (("toefl",120),("ielts",9),("gre",340)):
        val=number(basic.get(key))
        if val is not None and val <= maximum and not (old.get(key) or {}).get("total") and (key!="gre" or val>=260):
            old[key]={"total":val}
    if not profile(db):
        try:
            save_profile(db,old)
        except ValueError:
            event(db,"profile.manual_review")
    previous=list(legacy.get("goals") or [])
    if isinstance(legacy.get("target"),dict) and legacy["target"].get("term"):
        previous.append(legacy["target"])
    for item in previous:
        try:
            project=shortlist(db,item["program_id"],item["term"])
            if project["stage"]=="candidate":
                project["stage"]="planned"
            put_project(db,project)
        except (ValueError,KeyError,TypeError):
            continue
    from decision_store import list_state
    for row in list_state(db)["projects"]:
        try:
            entry = row["target"]
            project = shortlist(db,entry["program_id"],entry["term"])
            evaluate(db,project)
        except (KeyError,ValueError,TypeError):
            continue
    from audit_plan import saved_plans
    for plan in saved_plans(db)["plans"]:
        try:
            project=shortlist(db,plan["id"].rsplit(":",2)[0],plan["term"])
        except ValueError:
            continue
        if project["stage"]=="candidate":
            project["stage"]="planned"
        put_project(db,project)
        for row in plan["tasks"]:
            key=project["id"]+":material:"+material_key(row["name"])
            task=empty_task(key,project["id"],"material",row["name"],plan.get("due"),total=row["total"],url=row["url"])
            task.update(count=row["count"],status="done" if row["done"] else "open")
            if not load(db,"workspace_tasks",key):
                put_task(db,task)
        rounds=sorted(plan["dates"],key=lambda item:item["date"])
        for row in rounds:
            key=project["id"]+":deadline:"+row["kind"]+":"+material_key(row["label"])
            if not load(db,"workspace_tasks",key):
                put_task(db,empty_task(key,project["id"],"deadline",row["label"],row["date"],priority="high",url=row["url"]))
    projects=rows(db,"workspace_projects")
    for section in ("tasks","events"):
        for index,item in enumerate(legacy.get(section) or []):
            title=item.get("text") if section=="tasks" else item.get("title")
            if not isinstance(title,str) or not title.strip():
                continue
            old_key=item.get("key","")
            project=next((p for p in projects if (isinstance(old_key,str) and
                (old_key.startswith("official:"+p["program_id"]+":"+p["term"]+":")
                or old_key.startswith(p["program_id"]+":")))), None)
            due=item.get("date") or item.get("due")
            if due and (not isinstance(due,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",due)):
                due=None
            key=f"legacy:{section}:{index}"
            if project and section=="tasks":
                suffix=old_key.rsplit(":",1)[-1]
                aliases={"statement":"sop","recommendation":"recommendations"}
                stable=aliases.get(suffix,material_key(suffix))
                key=project["id"]+":material:"+stable
            prior=load(db,"workspace_tasks",key)
            count=item.get("count")
            if type(count) is not int or count<=0 or count>100:
                count=None
            task=prior or empty_task(key,project["id"] if project else None,"material" if project and section=="tasks" else "manual",
                                     title[:250],due,total=count,url=item.get("url"))
            if item.get("done") is True:
                task["status"]="done"
                task["count"]=max(task["count"],task["total"] or 1)
            if due:
                task.update(due=due,manual_date=True)
            put_task(db,task)
    for project in projects:
        if project["stage"]=="planned" and project["program_id"] in REVIEWED_ECE:
            reconcile(db,project)
    db.execute("INSERT OR IGNORE INTO workspace_meta VALUES ('legacy-import-v1')")
    event(db,"workspace.migrated")
