"""Five-state decisions, source-based project fit and decision matrix helpers."""

import re

UNKNOWN = "待确认"
PASS = "满足"
FAIL = "不满足"
CONDITIONAL = "条件性满足"
OPTIONAL = "非强制要求"
LABELS = {"gpa":"GPA", "toefl":"TOEFL", "ielts":"IELTS", "gre":"GRE",
          "background":"本科专业", "prerequisites":"先修课", "deadlines":"申请截止",
          "materials":"材料", "scholarships":"奖学金"}
QUESTIONS = {
    "gpa": "请提供 GPA 和成绩单使用的满分量表。",
    "toefl": "如使用 TOEFL，请补充版本、考试日期、量表、总分及官网要求的单项成绩。",
    "ielts": "如使用 IELTS，请补充版本、考试日期、总分及官网要求的单项成绩。",
    "gre": "请核实 GRE 是必交、可选、无需提交，还是学校不接收。",
    "background": "请填写本科专业；相近学位能否申请需核对项目的认可范围。",
    "prerequisites": "请补充已修课程、成绩单课程代码或校方已认可的等效课程。",
    "waiver": "请补充第一语言、授课语言及申请豁免所需事实，或核对校方审批要求。",
    "deadlines": "请核对入学季、申请人类别、对应轮次及截止时区。",
}
CLUSTERS = (
    ("集成电路与半导体", r"integrated circuits?|digital ic|analog ic|vlsi|semiconductors?|electronic circuits|芯片|半导体|集成电路|电路设计"),
    ("通信与信号处理", r"communication systems?|digital communications?|signal processing|通信|信号处理"),
    ("电气与计算机工程", r"electrical and computer engineering|\bece\b|电气工程|电子工程|电子信息"),

    ("医疗器械", r"medical devices?|instrumentation|medical equipment|medtech|regulatory|wearables?|医疗器械|仪器|监管|可穿戴"),
    ("医学影像", r"(?:medical|biomedical) imag|radiolog|\bMRI\b|医[学學疗療](?:影像|成像)"),
    ("计算机视觉", r"computer vision|machine vision|计算机视觉|電腦視覺"),
    ("AI 与数据", r"artificial intelligence|machine learning|data science|deep learning|\bai\b|人工智能|机器学习|数据"),
    ("生物医学研究", r"research|thesis|biomaterial|tissue engineering|研究|科研|材料|组织工程"),
    ("机器人与控制", r"robot|automation|control (?:system|theory)|(?:decision|systems)\s*(?:&|and)\s*controls?\b|机器人|機器人|智能控制|控制理论|自动化"),
    ("嵌入式与边缘计算", r"embedded systems?|edge (?:ai|computing)|嵌入式|边缘(?:计算|人工智能)|邊緣運算"),
    ("临床与康复", r"clinical|rehab|prosthe|临床|康复|假肢"),
    ("工程实践", r"design project|capstone|practicum|placement|internship|faculty.mentored projects|industry|design|实习|实践|工程设计"),
)


def describe(results, rules, profile, *, alternatives=False):
    fields = {}
    for original in results:
        row = dict(original)
        row["status"] = row["status"] if row["status"] in {PASS, FAIL, OPTIONAL, CONDITIONAL} else UNKNOWN
        field = row["field"]
        evidence = rules.get(field) or []
        applicable = [item for item in evidence if item.get("applicable")]
        policies = {item.get("policy") for item in applicable}
        if field in {"gpa","gre","research","internships"} and policies and policies <= {"optional","preferred","not_required","not_accepted"}:
            row["status"] = OPTIONAL
            thresholds = [item["minimum"] for item in applicable
                          if item.get("policy") == "preferred" and item.get("minimum") is not None]
            if thresholds:
                row["reason"] = "官网推荐值 " + " / ".join(f"{value:g}" for value in sorted(set(thresholds))) + "，供申请准备参考。"
                bands = {item.get("scale") for item in applicable if item.get("minimum") is not None}
                if field == "gpa" and profile.get("gpa") is not None and bands == {profile.get("gpa_scale")} and None not in bands:
                    relation = "达到" if profile["gpa"] >= max(thresholds) else "低于"
                    row["reason"] += f"你的 GPA {relation}这个推荐值。"
            elif field == "gre":
                row["reason"] = "官网注明 GRE 不接收。" if "not_accepted" in policies else "官网未将 GRE 列为必交。"
        if field == "waiver" and (("符合已核实的豁免申请条件" in row["reason"]) or row["status"] == PASS):
            if row["status"] != PASS:
                row["status"] = CONDITIONAL
        if field == "materials" and applicable and "required" not in policies and policies <= {"optional","preferred","not_required"}:
            row["status"], row["reason"] = OPTIONAL, "已核实的这组材料属于可选或推荐项。"
        if row["status"] in {UNKNOWN,CONDITIONAL} and field in QUESTIONS:
            if applicable and field in {"gpa", "toefl", "ielts"} and profile.get(field if field=="gpa" else field):
                row["question"] = "请检查本项的来源和适用范围；若已有成绩，请按提示补全缺失字段。"
            else:
                row["question"] = QUESTIONS[field]
        if field == "materials" and applicable and "required" in policies:
            row["label"] = "申请材料清单（官网）"
            required_names = list(dict.fromkeys(item["name"] + (f" {item['count']} 份" if item.get("count") is not None else "")
                                                for item in applicable if item.get("policy")=="required"))
            row["status"] = PASS
            row["reason"] = "已核实条目：" + "、".join(required_names) + "。准备进度见正式申请待办。"
        if field in {"toefl","ielts"}:
            totals = []
            for item in applicable:
                if item.get("metric")!="total" or item.get("minimum") is None:
                    continue
                clause = f"{item['minimum']:g}" + (f"/{item['scale']:g}" if item.get("scale") is not None else "")
                if item.get("conditions", {}).get("reference_only"):
                    clause += "（推荐值）"
                full = item.get("conditions",{}).get("full_minimum")
                if full:
                    clause += f"（研究生院 Limited；Full {full:g}）"
                labels = {"reading":"阅读", "listening":"听力", "speaking":"口语", "writing":"写作"}
                sections = item.get("conditions", {}).get("section_minima", {})
                if sections:
                    clause += "（" + "、".join(f"{labels[key]} {value:g}" for key,value in sections.items()) + "）"
                totals.append(clause)
            if totals:
                row["official_threshold"] = " / ".join(dict.fromkeys(totals))
                if any(item.get("conditions", {}).get("reference_only") for item in applicable):
                    row["threshold_label"] = "官网推荐分数"
        fields[field] = row

    language = [fields[name] for name in ("toefl", "ielts") if name in fields]
    accepted = [row for row in language if row["status"] == PASS]
    waiver = fields.get("waiver", {}).get("status")
    alternatives = alternatives or any(
        re.search(r"toefl.{0,130}(?:\bor\b|或).{0,65}ielts|ielts.{0,110}(?:\bor\b|或).{0,65}toefl", item.get("quote", ""), re.I)
        for field in ("toefl", "ielts", "waiver") for item in rules.get(field) or []
    )
    if accepted and alternatives:
        paths = "、".join(row["label"] for row in accepted)
        status, reason = PASS, "已通过 " + paths + " 路径，语言要求满足。"
        for row in language:
            if row["status"] == UNKNOWN:
                row["status"] = OPTIONAL
                row["reason"] = "已有达标的 " + paths + " 替代路径，这一项无需另外核查。"
                row.pop("question", None)
    elif waiver == PASS:
        status, reason = CONDITIONAL, "按已核实的适用条件，可能无需提交语言考试。"
    elif alternatives and any(row["status"] == CONDITIONAL for row in language):
        paths = "、".join(row["label"] for row in language if row["status"] == CONDITIONAL)
        status, reason = CONDITIONAL, "已有可用的 " + paths + " 考试路径，具体结果和提交条件见下方。"
        if any(row.get("threshold_label") == "官网推荐分数" and row["status"] == CONDITIONAL for row in language):
            for row in language:
                if row["status"] == UNKNOWN and profile.get(row["field"],{}).get("total") is None:
                    row.update(status=OPTIONAL,reason="如使用上方可用的考试路径，无需另外填写这项考试。")
                    row.pop("question",None)
    elif waiver == CONDITIONAL:
        status, reason = CONDITIONAL, "当前资料符合申请豁免的条件，等待校方确认。"
    elif len(language) == 2 and all(row["status"] == FAIL for row in language):
        status, reason = UNKNOWN, "所填两种考试均未达线。请核对学校是否允许其他考试或豁免。"
    else:
        status, reason = UNKNOWN, "请核对可接受的考试路径、分数及适用范围。"
    fields["language"] = {"field":"language","label":"语言要求（替代路径）","status":status,"reason":reason}
    hard = [fields[field]["status"] for field in ("gpa","background","prerequisites","gre","deadlines") if field in fields]
    if status == PASS or status == CONDITIONAL:
        hard.append(status)
    else:
        hard.append(UNKNOWN)
    overall = FAIL if FAIL in hard else UNKNOWN if UNKNOWN in hard else CONDITIONAL if CONDITIONAL in hard else PASS
    return {"overall":overall, "rows":list(fields.values())}


def tags(value):
    return {label for label, pattern in CLUSTERS if re.search(pattern, value or "", re.I)}


def fit(features, profile, preferences, prerequisites):
    valid = [row for row in features if row.get("applicable")]
    course_features = [row for row in valid if row["feature"] in {"course","tech"}]
    def course_text(row):
        return str(row["value"]) + " " + row.get("quote", "")

    course_names = " ".join(course_text(row) for row in course_features)
    dimensions = {}

    def overlap(name, wanted, actual, kinds):
        known = tags(wanted)
        observed = tags(actual)
        matched = sorted(known & observed)
        sources = [row for row in valid if row["feature"] in kinds]
        relevant = [row for row in sources if tags(course_text(row)) & set(matched)]
        proof = list(dict.fromkeys((str(row["value"]),row["url"]) for row in (relevant or sources) if row.get("url")))[:4]
        evidence = [{"text":value,"url":url} for value,url in proof]
        if known and observed:
            dimensions[name] = {"score":round(100 * len(matched) / len(known)),
                                "reason":f"已核实的项目条目覆盖 {len(matched)}/{len(known)} 个已识别方向。" +
                                         ("重合方向为“" + "、".join(matched) + "”。" if matched else ""),
                                "evidence":evidence}
        else:
            if not wanted:
                reason = "档案未填写这一偏好。"
            elif not known:
                reason = "已读取档案偏好，暂未识别到可对照的主题。"
            elif not sources:
                reason = "已读取档案偏好，尚缺本项目的官网条目供对照。"
            else:
                reason = "已读取档案偏好和官网条目，暂未识别到可对照的项目主题。"
            dimensions[name] = {"score":None,"reason":reason,"evidence":evidence}

    overlap("课程与兴趣", preferences.get("interests"), course_names, {"course","tech"})
    overlap("职业目标", preferences.get("career"), " ".join(str(row["value"]) for row in valid if row["feature"]=="career"), {"career"})
    overlap("就业与实践", preferences.get("practice"), " ".join(str(row["value"]) for row in valid if row["feature"]=="practice"), {"practice"})

    required = {row["name"].casefold().strip() for row in prerequisites
                if row.get("applicable") and not row.get("major_condition")}
    course_list = list(dict.fromkeys(value.strip() for value in re.split(r"[\n,，;；]", profile.get("coursework") or "") if value.strip()))
    offered = {value.casefold() for value in course_list}
    if required and offered:
        names = required & offered
        dimensions["本科知识储备"] = {"score":round(100*len(names)/len(required)),
                                "reason":f"已填课程按名称匹配 {len(names)}/{len(required)} 项，等效课程需另审。"}
    else:
        reason = ("档案里还没有已确认的课程。上传后需要确认加入档案。" if not offered
                  else f"已读取 {len(offered)} 门已修课程。尚无可逐项核对的官方先修课清单。")
        dimensions["本科知识储备"] = {"score":None,"reason":reason}

    for key, label, preference in (
        ("tuition", "学费预算", "budget"), ("duration", "就读时长", "months"), ("mode", "培养类型", "mode")
    ):
        requested = preferences.get(preference)
        values = {row["value"] for row in valid if row["feature"] == key and (
            key != "tuition" or row.get("currency") == preferences.get("currency")
        )}
        if requested and len(values) == 1:
            value = next(iter(values))
            score = 100 if ((value == requested) if key == "mode" else value <= requested) else (
                0 if key == "mode" else round(100*requested/value)
            )
            dimensions[label] = {"score":score,"reason":f"官网值 {value}，你的偏好 {requested}。"}
        else:
            dimensions[label] = {"score":None,"reason":"缺少同口径或唯一的对照值。"}
    scores = [row["score"] for row in dimensions.values() if row["score"] is not None]
    project_topics = tags(course_names)
    tagged_sources = [(row,tags(course_text(row))) for row in course_features]
    related_courses, course_basis = [], []
    for title in course_list:
        topics = tags(title)
        if not topics.intersection(project_topics):
            continue
        related_courses.append(title)
        candidates = [(row,topics & source_topics) for row,source_topics in tagged_sources if row.get("url") and topics & source_topics]
        if candidates:
            best, shared = max(candidates,key=lambda item:len(item[1]))
            course_basis.append({"title":title,"text":str(best["value"]),"url":best["url"],"topics":sorted(shared)})
    return {"score":round(sum(scores)/len(scores)) if len(scores) >= 2 else None,
            "coverage":len(scores), "dimensions":dimensions,
            "course_background": {"total":len(course_list),"related":related_courses,"has_project_topics":bool(project_topics),"evidence":course_basis}}
