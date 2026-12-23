"""Persist reviewed public audit output as project tasks and calendar events."""

import json
import re
import unicodedata
from datetime import date
from uuid import uuid4

from part_b.admissions import deadline_conflicts, normalize_name
from part_b import recommendation_letters as letters

ROUND_LABELS = {"priority": "优先轮", "regular": "常规轮", "final": "最终轮"}
MATERIAL_NAMES = {
    "推荐信": "recommendations", "个人陈述": "sop", "目的陈述": "sop",
    "成绩单": "transcript", "简历": "resume", "申请费": "application fee",
    "letter of recommendation": "recommendations", "letters of recommendation": "recommendations",
    "recommendation letter": "recommendations", "recommendation letters": "recommendations",
    "transcript": "transcript", "transcripts": "transcript", "academic transcripts": "transcript",
    "resume": "resume", "cv": "resume", "curriculum vitae": "resume",
    "statement of purpose": "sop", "sop": "sop",
    "recorded video response": "video", "video response": "video",
}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS audit_drafts (
        plan_key TEXT PRIMARY KEY, preview_id TEXT UNIQUE NOT NULL, data TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS audit_plans (
        plan_key TEXT PRIMARY KEY, data TEXT NOT NULL
    )""")


def term_key(term):
    value = normalize_name(term)
    year = re.search(r"20\d{2}", value).group()
    season = re.sub(r"[^\w]", "", value.replace(year, ""))
    aliases = {"autumn": "fall", "秋": "fall", "秋季": "fall", "春": "spring", "春季": "spring"}
    return year + ":" + aliases.get(season, season)


def material_key(name):
    if letters.is_recommendation(name):
        return "recommendations"
    text = unicodedata.normalize("NFKD", normalize_name(name))
    value = "".join(char for char in text if not unicodedata.combining(char))
    value = re.sub(r"[^\w]+", " ", value).strip()
    return MATERIAL_NAMES.get(value, value or normalize_name(name))


def make_plan(report):
    target = report["target"]
    groups = {}
    for row in report["requirements"]["materials"] or []:
        groups.setdefault(material_key(row["name"]), []).append(row)
    tasks = []
    for key, rows in groups.items():
        if key == "recommendations":
            pick = letters.resolve(rows)
            if pick and (pick["policy"] == "required" or pick["conflict"]):
                tasks.append({"id":key,"name":letters.NAME,"total":pick.get("count"),"url":pick["url"],
                              "quote":pick["quote"],"conflict":pick["conflict"]})
            continue
        required = [row for row in rows if row["applicable"] and row["policy"] == "required"]
        if not required:
            continue
        counts = {row["count"] for row in required if row["count"] is not None}
        conflict = len(counts) > 1 or any(
            row["applicable"] and row["policy"] in {"optional", "not_required", "not_accepted"}
            for row in rows
        )
        pick = next((row for row in required if row["count"] is not None), required[0])
        tasks.append({
            "id": key, "name": pick["name"], "total": next(iter(counts), None) if not conflict else None,
            "url": pick["url"], "quote": pick["quote"], "conflict": conflict,
        })
    deadline_rows = report["requirements"]["deadlines"] or []
    disputed = deadline_conflicts(deadline_rows)
    dates = {}
    for row in deadline_rows:
        kind = row["kind"]
        if kind not in ROUND_LABELS or not row["applicable"]:
            continue
        round_name = row.get("round") or ""
        group = (kind, "" if kind == "final" else normalize_name(round_name))
        if group in disputed:
            continue
        key = (kind, row["date"])
        suffix = f" · {round_name}" if round_name else ""
        dates.setdefault(key, {
            "date": row["date"], "kind": kind, "label": ROUND_LABELS[kind] + suffix,
            "url": row["url"], "quote": row["quote"],
        })
    return {
        "id": target["program_id"] + ":" + term_key(target["term"]),
        "title": target["name"], "term": target["term"], "tasks": tasks,
        "dates": sorted(dates.values(), key=lambda item: (item["date"], item["kind"])),
        "review_dates": bool(disputed) or any(not row["applicable"] or row["kind"] == "unknown" for row in deadline_rows),
    }


def stage_plan(db, report):
    if not isinstance(report, dict):
        raise ValueError("没有可保存的核查结果。")
    plan = make_plan(report)
    if not plan["tasks"] and not plan["dates"]:
        return None
    preview = uuid4().hex
    db.execute("""INSERT INTO audit_drafts VALUES (?, ?, ?)
                  ON CONFLICT(plan_key) DO UPDATE SET preview_id=excluded.preview_id, data=excluded.data""",
               (plan["id"], preview, json.dumps(plan, ensure_ascii=False)))
    return {
        "id": preview, "tasks": len(plan["tasks"]), "dates": len(plan["dates"]),
        "review_dates": plan["review_dates"],
    }


def import_plan(db, preview):
    if not isinstance(preview, str) or not re.fullmatch(r"[0-9a-f]{32}", preview):
        raise ValueError("请先完成一次官网核查。")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT plan_key, data FROM audit_drafts WHERE preview_id=?", (preview,)).fetchone()
        if not row:
            raise ValueError("这份核查结果已更新，请使用最近一次结果。")
        db.execute("INSERT INTO audit_plans VALUES (?, ?) ON CONFLICT(plan_key) DO UPDATE SET data=excluded.data", row)
    plan = json.loads(row[1])
    return {"id": plan["id"], "tasks": len(plan["tasks"]), "dates": len(plan["dates"])}


def update_progress(db, data):
    plan_id, task_id, count = data["plan_id"], data["task_id"], data["count"]
    if not isinstance(plan_id, str) or not isinstance(task_id, str) or type(count) is not int or not 0 <= count <= 100:
        raise ValueError("请输入有效的已准备数量。")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM audit_plans WHERE plan_key=?", (plan_id,)).fetchone()
        task = next((item for item in json.loads(row[0])["tasks"] if item["id"] == task_id), None) if row else None
        if task is None or task["total"] is None:
            raise ValueError("该材料的所需数量尚未核实，不能更新份数。")
        db.execute("""INSERT INTO progress VALUES (?, ?, ?) ON CONFLICT(program_id, item_id)
                      DO UPDATE SET count=excluded.count""", ("audit:" + plan_id, task_id, count))
    return {"count": count, "done": count >= task["total"]}


def saved_plans(db):
    plans = [json.loads(row[0]) for row in db.execute("SELECT data FROM audit_plans ORDER BY plan_key")]
    counts = {(program, task): count for program, task, count in db.execute(
        "SELECT program_id, item_id, count FROM progress WHERE program_id LIKE 'audit:%'"
    )}
    today = date.today().isoformat()
    events = []
    for plan in plans:
        dates = plan["dates"]
        future = next((item["date"] for item in dates if item["date"] >= today), None)
        plan["due"] = future or (dates[-1]["date"] if dates else None)
        for task in plan["tasks"]:
            task["count"] = counts.get(("audit:" + plan["id"], task["id"]), 0)
            task["done"] = task["total"] is not None and task["count"] >= task["total"]
        plan["tasks"].sort(key=lambda task: (task["done"], task["name"].casefold()))
        events.extend(dict(item, title=plan["title"] + " · " + item["label"]) for item in dates)
    plans.sort(key=lambda plan: (plan["due"] is None, bool(plan["due"] and plan["due"] < today), plan["due"] or "", plan["title"]))
    return {"plans": plans, "events": sorted(events, key=lambda event: (event["date"], event["title"]))}
