"""Per-browser snapshots and opt-in background monitoring of official sources."""

import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from datetime import date
from pathlib import Path

from audit_plan import material_key, term_key, saved_plans
from part_a.retrieval import get_program
from part_b import admissions
from part_b.decision import fit, describe, LABELS

DAY = 86400
FIELDS = ("gpa", "toefl", "ielts", "gre", "materials", "deadlines", "scholarships")
PROFILE_KEYS = {
    "gpa", "gpa_scale", "toefl", "ielts", "gre", "major", "bme_degree", "coursework",
    "coursework_complete", "recognized_courses", "recognized_ap", "english_first", "english_degree",
    "english_country", "english_only", "english_fulltime_months", "waiver_excluded_program",
    "submission_date", "research_months", "internships_months",
}


def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS decision_snapshots (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS decision_watches (
        id TEXT PRIMARY KEY, baseline TEXT NOT NULL, due INTEGER NOT NULL, checked INTEGER,
        message TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0,
        running INTEGER NOT NULL DEFAULT 0
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS decision_alerts (
        id INTEGER PRIMARY KEY, target TEXT NOT NULL, created INTEGER NOT NULL,
        body TEXT NOT NULL, seen INTEGER NOT NULL DEFAULT 0
    )""")


def to_record(report):
    target = report["target"]
    key = target["program_id"] + ":" + term_key(target["term"])
    rules = report.get("requirements", {})
    profile = {key: val for key,val in report.get("profile", {}).items() if key in PROFILE_KEYS}
    return {"id":key,"target":target,"rules":rules,"profile":profile,
            "decision":report.get("decision") or describe(report.get("results", []), rules, profile),
            "language":report.get("language"),
            "signatures":report.get("source_signatures", {}),
            "sources":[page["url"] for page in report.get("sources", [])],
            "tavily_sources":[page["url"] for page in report.get("sources", []) if page.get("via")=="tavily"],
            "followup":report.get("followup", {}),
            "unavailable":report.get("unavailable_sources", []),
            "captured":int(time.time())}


def remember(db, report):
    record = to_record(report)
    db.execute("INSERT INTO decision_snapshots VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
              (record["id"], json.dumps(record, ensure_ascii=False)))
    return record["id"]


def signatures(pages):
    return {page["url"]:hashlib.sha256(" ".join(page["text"].split()).encode()).hexdigest()
            for page in pages if not page.get("truncated")}


def get_record(db, id):
    row = db.execute("SELECT body FROM decision_snapshots WHERE id=?", (id,)).fetchone()
    return json.loads(row[0]) if row else None


def watches(db):
    return [dict(id=id, due=due, checked=checked, message=message, checking=bool(running and due>int(time.time())))
            for id,due,checked,message,running in db.execute(
                "SELECT id,due,checked,message,running FROM decision_watches ORDER BY id"
            )]


def toggle(db, id, enabled):
    snapshot = get_record(db, id)
    if not snapshot:
        raise ValueError("请先完成一次有官网证据的核查。")
    if enabled:
        if not snapshot["signatures"]:
            raise ValueError("缺少可监测的官网正文，先重新核查。")
        db.execute("INSERT OR IGNORE INTO decision_watches(id,baseline,due,message,revision) VALUES (?,?,?,?,?)",
                   (id, json.dumps(snapshot,ensure_ascii=False), int(time.time()) + DAY, "已建立基线；约每 24 小时检查。",time.time_ns()))
    else:
        db.execute("DELETE FROM decision_watches WHERE id=?", (id,))
    return {"enabled":enabled}


def facts(record):
    output = {}
    for field in FIELDS:
        for row in record["rules"].get(field) or []:
            if not row.get("applicable"):
                continue
            if field == "materials":
                if row.get("policy") not in {"required","optional","not_required"}:
                    continue
                group = (field, material_key(row["name"]))
                value = [row.get("policy"), row.get("count")]
            elif field in {"deadlines","scholarships"}:
                if row.get("kind") == "unknown":
                    continue
                group = (field, row["kind"], "" if field == "deadlines" and row["kind"] == "final" else (row.get("round") or "").casefold())
                value = row["date"]
            else:
                condition = row.get("conditions", {})
                group = (field,row.get("metric","total"),condition.get("test_before") or condition.get("test_from") or "")
                if row.get("policy")=="unknown" and row.get("minimum") is None:
                    continue
                value = [row.get("policy"),row.get("minimum"),row.get("scale")]
            output.setdefault(group, {})[json.dumps(value,sort_keys=True)] = {"value":value,"url":row["url"],"quote":row["quote"]}
    return output


def compare_snapshots(old, new):
    before, after = facts(old), facts(new)
    changes = []
    decision = {row["field"]:row for row in new["decision"]["rows"]}
    for key, values in after.items():
        field = key[0]
        prior = before.get(key, {})
        if len(values) != 1 or len(prior) > 1:
            continue
        latest = next(iter(values.values()))
        previous = next(iter(prior.values()), None)
        if previous and previous["value"] == latest["value"]:
            continue
        if not previous and field not in {"materials","deadlines","scholarships"}:
            continue
        if field == "materials" and previous and latest["value"][1] is None and previous["value"][1] is not None and latest["value"][0] == previous["value"][0]:
            continue
        if field in {"gpa","toefl","ielts","gre"} and previous and previous["value"][1] is not None and latest["value"][1] is None and latest["value"][0] == previous["value"][0]:
            continue
        impact = decision.get(field, {}).get("reason", "请用最新官网条件复核申请计划。")
        if field in {"deadlines","scholarships"}:
            direction = "提前" if previous and latest["value"] < previous["value"] else "改期或新增"
            impact = "截止节点" + direction + "，请核对时区与日历中的旧日期。"
            actions = ["核对申请人类别及官方时间", "查看申请日历并确认是否更新计划"]
        elif field in {"toefl","ielts"}:
            actions = ["复核考试版本、有效期和豁免条件", "调整语言考试准备或提交路径"]
        elif field == "materials":
            impact = "材料要求有新记录，可能影响待办数量或准备进度。"
            actions = ["核对必交状态及份数", "更新材料清单"]
        else:
            actions = ["核对官网条款", "重新确认申请条件和准备计划"]
        changes.append({"field":field,"label":LABELS[field],"key":" · ".join(str(x) for x in key[1:] if x),
                        "before":previous,"after":latest,"impact":impact,"actions":actions})
    return changes


def check(db, id, *, force=False):
    now = int(time.time())
    with db:
        settings = db.execute("SELECT baseline,revision,due,running FROM decision_watches WHERE id=?", (id,)).fetchone()
        if not settings or (settings[2] > now and (not force or settings[3])):
            return {"checked":False}
        baseline, revision, _, _ = settings
        claimed = db.execute("""UPDATE decision_watches SET revision=revision+1, due=?,running=1
                               WHERE id=? AND revision=?""", (now+600,id,revision)).rowcount
    if not claimed:
        return {"checked":False}
    previous = json.loads(baseline)
    latest = previous
    changes = []
    delay = DAY
    try:
        target = previous["target"]
        program = target.get("public_source") or get_program(target["program_id"])
        if not program:
            raise ValueError("项目已从目录移除。")
        urls = list(previous["signatures"])
        pages, failed = admissions.retrieve_pages(program, urls, retry=True)
        current = signatures(pages)
        # Retain the baseline if an old source is unreadable, gone or cut off.
        if failed or not current or set(current) != set(previous["signatures"]):
            raise RuntimeError("本轮未能读全官网，已保留上次基线，稍后重试。")
        if current == previous["signatures"]:
            message = "官网正文未变化。"
        else:
            most_recent = get_record(db, id) or previous
            applicant = most_recent.get("profile", {})
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_profile'").fetchone():
                from workspace import profile
                applicant = profile(db) or applicant
            report = admissions.audit({"program_id":target["program_id"],"term":target["term"],
                  "asof":date.today().isoformat(),"profile":applicant},
                  preloaded=(pages, []),follow_up=False, **({"program_override":program} if target.get("public_source") else {}))
            candidate = to_record(report)
            if not facts(candidate):
                raise RuntimeError("新页面没有足够可核实的条款，已保留上次基线。")
            changes = compare_snapshots(previous, candidate)
            merged = dict(candidate)
            merged["rules"] = {
                field: (candidate["rules"].get(field) or previous["rules"].get(field))
                for field in set(candidate["rules"]) | set(previous["rules"])
            }
            latest = merged
            message = f"官网正文有更新，发现 {len(changes)} 项有依据的差异。"
    except (RuntimeError, ValueError, OSError) as error:
        message = str(error)
        delay = 3600
    with db:
        updated = db.execute("""UPDATE decision_watches SET baseline=?,due=?,checked=?,message=?,running=0
                                 WHERE id=? AND revision=?""",
                             (json.dumps(latest,ensure_ascii=False),now+delay,now,message,id,revision+1)).rowcount
        if updated and changes:
            db.execute("INSERT INTO decision_alerts(target,created,body) VALUES (?,?,?)",
                       (id,now,json.dumps({"title":latest["target"]["name"],"changes":changes},ensure_ascii=False)))
            db.execute("UPDATE decision_snapshots SET body=? WHERE id=?",
                       (json.dumps(latest,ensure_ascii=False),id))
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_projects'").fetchone():
                from workspace import evaluate, load, reconcile
                project = load(db,"workspace_projects",id)
                if project:
                    evaluate(db,project,latest)
                    reconcile(db,project,latest)
    return {"checked":bool(updated),"message":message,"changes":len(changes)}


def list_state(db):
    alerts = [dict(json.loads(row[2]),id=row[0],created=row[1],seen=bool(row[3]),project_id=row[4]) for row in db.execute(
        "SELECT id,created,body,seen,target FROM decision_alerts ORDER BY id DESC LIMIT 50"
    )]
    snapshots = [json.loads(row[0]) for row in db.execute("SELECT body FROM decision_snapshots")]
    return {"projects":[{"id":p["id"],"target":p["target"],"captured":p["captured"]} for p in snapshots],
            "watches":watches(db),"alerts":alerts}


def mark_seen(db, id):
    db.execute("UPDATE decision_alerts SET seen=1 WHERE id=?", (id,))


def matrix(db, ids, preferences):
    if not isinstance(ids,list) or not 1 <= len(ids) <= 5 or any(not isinstance(id,str) for id in ids):
        raise ValueError("请选择 1 至 5 个已核查项目。")
    if not isinstance(preferences,dict):
        raise ValueError("请检查匹配偏好。")
    for field in ("career","interests","practice","mode","currency"):
        if not isinstance(preferences.get(field,""),str) or len(preferences.get(field,""))>250:
            raise ValueError("文字偏好限 250 字。")
    for field in ("budget","months"):
        value=preferences.get(field)
        if value is not None and (type(value) not in (int,float) or not 0 < value <= 1_000_000):
            raise ValueError("请输入正数预算和时长。")
    if not isinstance(preferences.get("coursework",""),str) or len(preferences.get("coursework",""))>2500:
        raise ValueError("课程偏好列表限 2500 字。")
    if preferences.get("mode","") not in {"","coursework","research"} or preferences.get("currency","") not in {"","USD","HKD","SGD","CNY"}:
        raise ValueError("请为预算选择币种，并选用已列出的培养类型。")
    plans = {plan["id"]:plan for plan in saved_plans(db)["plans"]}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_tasks'").fetchone():
        from workspace import default_preferences, profile as current_profile, rows
        current = current_profile(db)
        grouped = {}
        for task in rows(db,"workspace_tasks"):
            if task["kind"] == "material" and task["project"] and not task.get("archived"):
                grouped.setdefault(task["project"], []).append(task)
        plans.update({id:{"tasks":tasks} for id,tasks in grouped.items()})
    else:
        current = {}
    records = []
    for id in dict.fromkeys(ids):
        record = get_record(db,id)
        project = None
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='workspace_projects'").fetchone():
            from workspace import load
            from ece_evidence import IDS, effective
            project = load(db,"workspace_projects",id)
            if project and project.get("decision"):
                baseline = dict(record or {}, target=project, profile=(record or {}).get("profile", {}),
                                decision=project.get("decision") or {"overall":"待确认","rows":[]})
                record = effective(project,baseline) if project.get("decision") else record
        if not record:
            raise ValueError("项目核查结果已不存在。")
        rules = record["rules"]
        profile = {**record["profile"], **current}
        combined = {**default_preferences(profile),**preferences} if current else preferences
        if combined.get("coursework"):
            profile["coursework"] = combined["coursework"]
        prerequisites = [
            dict(row, major_condition=None) for row in rules.get("prerequisites") or []
            if row.get("policy") not in {"preferred","optional","not_required"} and admissions.prerequisite_scope(row, profile) is True
        ]
        ranking = fit(rules.get("features") or [],profile,combined,prerequisites)
        plan = plans.get(id)
        tasks = plan["tasks"] if plan else []
        known = [row for row in tasks if row["total"] is not None]
        progress = round(100 * sum(min(row["count"],row["total"]) for row in known) / sum(row["total"] for row in known)) if known else None
        from part_b.recommendation_letters import resolve
        recommendation = resolve(rules.get("materials"))
        rec = [recommendation] if recommendation else []
        decision = (project or {}).get("decision") or record["decision"]
        records.append({"id":id,"target":record["target"],"decision":decision,"fit":ranking,
                        "date_conflict":bool(admissions.deadline_conflicts(rules.get("deadlines") or [])),
                        "date_hints":admissions.datescan.hints((project or {}).get("public_source") or get_program(record["target"]["program_id"]), record["target"].get("term")),
                        "deadlines":rules.get("deadlines") or [],"scholarships":rules.get("scholarships") or [],
                        "gre":rules.get("gre") or [],"recommendations":rec,"progress":progress,
                        "unknown_tasks":len(tasks)-len(known)})
    records.sort(key=lambda row:(row["fit"]["score"] is None,-(row["fit"]["score"] or 0),-row["fit"]["coverage"],row["target"]["name"]))
    return records


def monitor_forever(folder, stop):
    while not stop.wait(30):
        for path in Path(folder).glob("*.sqlite3"):
            if stop.is_set():
                return
            if not re.fullmatch(r"[a-f0-9]{64}\.sqlite3", path.name):
                continue
            try:
                with closing(sqlite3.connect(path)) as db:
                    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='decision_watches'").fetchone():
                        continue
                    due = db.execute("SELECT id FROM decision_watches WHERE due<=? ORDER BY due LIMIT 2",
                                     (int(time.time()),)).fetchall()
                    for (id,) in due:
                        check(db,id)
            except (sqlite3.Error, OSError, ValueError, KeyError, TypeError):
                continue
