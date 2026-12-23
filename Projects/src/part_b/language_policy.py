"""Reviewed, source-gated language policies and their applicant-side evaluation."""

import re
from calendar import monthrange
from datetime import date
from .evidence_search import JHU_BME, JHU_BME_APPLY, JHU_ENGLISH, GATECH_ECE, GATECH_ECE_APPLY, GATECH_ENGLISH

JHU_ACCEPTED = "Accepted English Language Proficiency tests include the TOEFL, IELTS, or Cambridge English exam"
JHU_TOEFL = "5.0 (internet-based 1-6 scale), 100 (internet-based 0-120 scale)"
JHU_IELTS = "Academic Band Score equal to 7 is recommended but not required for admission"
JHU_VALIDITY = "applicants must report valid test scores that are within two years of the test date"

DUKE_PROGRAM_ID = "duke_bme_fall_2027"
DUKE_ECE_ID = "duke_ece_ms_fall_2027"
DUKE_ECE_PAGE = "https://gradschool.duke.edu/academics/programs-degrees/electrical-and-computer-engineering-ms/"
DUKE_ENGLISH = "https://gradschool.duke.edu/admissions/application-instructions/english-language-proficiency-test-scores/"
DUKE_FAQS = "https://gradschool.duke.edu/admissions/admissions-faqs/"
NUS_PROGRAM = "https://cde.nus.edu.sg/bme/admission/"
NUS_ENGLISH = "https://cde.nus.edu.sg/graduate/graduate-programmes-by-coursework/admission-requirement/"
NUS_ME_ID = "nus_me_fall_2027"
NUS_ME_PAGE = "https://cde.nus.edu.sg/me/graduate/msc-me/"
NUS_CDE_INTAKES = "https://cde.nus.edu.sg/graduate/graduate-programmes-by-coursework/application-period/"
POLYU_PROGRAM = "https://www.polyu.edu.hk/study/pg/tpg/2027/47002-bmf-bmp"
POLYU_TAUGHT_PROJECTS = {
    "polyu_bme_fall_2027": POLYU_PROGRAM,
    "polyu_bmi_fall_2027": "https://www.polyu.edu.hk/study/pg/tpg/2027/47007-bmf-bmp",
    "polyu_ece_fall_2027": "https://www.polyu.edu.hk/study/pg/tpg/2027/46010-ee-eet",
}
POLYU_ENGLISH = "https://www.polyu.edu.hk/study/pg/taught-postgraduate/admission-requirements-tpg"
ETS_SCALE = "https://www.ets.org/toefl/test-takers/ibt/scores/understand-scores.html"
SWITCH = "2026-01-21"
GATECH_TERM_CALENDAR = "https://registrar.gatech.edu/info/tentative-five-term-school-calendar"
GATECH_ECE_PREPARATION = "are encouraged to take undergraduate ECE courses as preparation"
NTU_IC_ID = "ntu_ic_fall_2027"
NTU_IC_EEE = "https://www.ntu.edu.sg/eee/eee-students/graduate/prospective-students/detail/master-of-science-in-integrated-circuits-and-microelectronics"
NTU_IC_ADMISSIONS = "https://www.ntu.edu.sg/admissions/graduate/programme/master-of-science-in-integrated-circuits-and-microelectronics"
NTU_GUIDE = "https://www.ntu.edu.sg/admissions/graduate/cwadmissionguide"
VERSIONS = {
    "toefl": {"ibt_center", "ibt_home", "ibt_paper", "mybest", "essentials", "other"},
    "ielts": {"academic_center", "academic_online", "academic_ukvi", "general", "indicator", "one_skill_retake", "other"},
}


def evidence_at(pages, url, quote):
    if any(page["url"].rstrip("/") == url.rstrip("/") and quote in " ".join(page["text"].split()) for page in pages):
        return {"url": url, "quote": quote}
    return None


def policy_name(program, term):
    name = program.get("program_id", "")
    cycle = " ".join(term.lower().split())
    if name == JHU_BME and cycle in {"fall 2027", "2027 fall"}:
        return "jhu_bme"
    if name == GATECH_ECE and cycle in {"fall 2027", "2027 fall"}:
        return "gatech_ece"
    if name == DUKE_PROGRAM_ID and cycle in {"fall 2027", "2027 fall"}:
        return "duke"
    if name == DUKE_ECE_ID and cycle in {"fall 2027", "2027 fall"}:
        return "duke_ece"
    if name in POLYU_TAUGHT_PROJECTS and cycle in {"fall 2027", "2027 fall", "2027-09"}:
        return "polyu"
    if name == "nus_bme_fall_2027" and cycle in {"fall 2027", "2027 fall", "2027-08", "august 2027"}:
        return "nus"
    if name == NUS_ME_ID and cycle in {"fall 2027", "2027 fall", "2027-08", "august 2027"}:
        return "nus_me"
    if name == NTU_IC_ID and cycle in {"fall 2027", "2027 fall", "2027-08", "august 2027"}:
        return "ntu_ic"
    return None


def reviewed_language(program, term, pages):
    name = policy_name(program, term)
    if name == "jhu_bme":
        return jhu_bme_policy(pages)
    if name == "gatech_ece":
        return gatech_ece_policy(pages)
    if name == "duke":
        return duke_policy(pages)
    if name == "duke_ece":
        target = evidence_at(pages, DUKE_ECE_PAGE, "TOEFL, IELTS, or Duolingo English Test required")
        policy = duke_policy(pages) if target else None
        if policy:
            for exam in ("toefl", "ielts"):
                for row in policy[exam]:
                    row["supporting_evidence"].append(target)
        return policy
    if name == "polyu":
        programme_url = POLYU_TAUGHT_PROJECTS[program["program_id"]]
        applies = evidence_at(pages, programme_url, "the University’s minimum English language requirement for admission purpose")
        if applies:
            policy = polyu_policy(pages)
            if policy:
                policy["waiver"].append(applies)
                for field in ("toefl", "ielts"):
                    for row in policy[field]:
                        row["supporting_evidence"].append(applies)
            return policy
    if name == "nus":
        return nus_policy(pages)
    if name == "nus_me":
        return nus_me_policy(pages)
    if name == "ntu_ic":
        return ntu_ic_policy(program, pages)
    return None


def exam_rule(primary, extra, minimum, scale, versions, **conditions):
    return {
        **primary, "supporting_evidence": extra, "minimum": minimum, "scale": scale, "metric": "total",
        "policy": "required", "applicable": True, "conditions": {"versions": sorted(versions), **conditions},
    }


def gatech_ece_policy(pages=None):
    """Join the ECE department exam table to the Institute's cutoff for the scale change."""
    def proof(url, quote):
        return evidence_at(pages,url,quote) if pages is not None else {"url":url,"quote":quote}

    old = proof(GATECH_ECE_APPLY,"90 or higher Total score 19 or higher Listening, Reading, Writing, Speaking")
    new = proof(GATECH_ECE_APPLY,"4.5 or higher Total score 4 or higher Listening, Reading, Writing sections 3.5 or higher Speaking")
    ielts = proof(GATECH_ECE_APPLY,"7 or higher Overall band score 6.5 or higher Listening, Reading, and Speaking 5.5 or higher Writing")
    accepted = proof(GATECH_ECE_APPLY,"IELTS Academic/IELTS Home Test/IELTS One-skill Test")
    switch = proof(GATECH_ENGLISH,"before January 21, 2026")
    validity = proof(GATECH_ECE_APPLY,"English proficiency results must be within two years")
    if not all((old,new,ielts,accepted,switch,validity)):
        return None
    calendar = {"url":GATECH_TERM_CALENDAR,"quote":"First Day of Classes"}
    supporting = [switch,validity,calendar]
    options = {"valid_years":2,"term_start":"2027-08-23"}
    versions = {"ibt_center","ibt_home"}
    return {"name":"gatech_ece","study_waiver":False,"waiver":[validity],
            "toefl":[exam_rule(old,supporting,90,120,versions, test_before=SWITCH,
                               section_minima=dict.fromkeys(("reading","listening","speaking","writing"),19),**options),
                     exam_rule(new,supporting,4.5,6,versions,test_from=SWITCH,
                               section_minima={"reading":4,"listening":4,"speaking":3.5,"writing":4},**options)],
            "ielts":[exam_rule(ielts,supporting+[accepted],7,9,{"academic_center","one_skill_retake"},
                               section_minima={"reading":6.5,"listening":6.5,"speaking":6.5,"writing":5.5},**options)],
            "excluded":{"toefl":{"mybest"},"ielts":{"general"}},"exclusions_evidence":None}


def gatech_ece_preparation():
    return dict(url=GATECH_ECE_APPLY,quote=GATECH_ECE_PREPARATION,name="本科 ECE 课程准备",
                policy="preferred",applicable=True,unless_ece_degree=True)


def jhu_bme_policy(pages=None):
    """An accepted test can meet the language route without making its preferred score mandatory."""
    def proof(url, quote):
        return evidence_at(pages,url,quote) if pages is not None else {"url":url,"quote":quote}

    applies = proof(JHU_BME_APPLY,JHU_ACCEPTED)
    old_and_new = proof(JHU_ENGLISH,JHU_TOEFL)
    ielts = proof(JHU_ENGLISH,JHU_IELTS)
    validity = proof(JHU_ENGLISH,JHU_VALIDITY)
    if not all((applies,old_and_new,ielts,validity)):
        return None
    def reference(primary, minimum, scale, versions, **dating):
        rule = exam_rule(primary,[applies,validity],minimum,scale,versions,valid_years=2,reference_only=True,**dating)
        return dict(rule,policy="preferred")

    versions = {"ibt_center","ibt_home"}
    return {"name":"jhu_bme","study_waiver":False,"waiver":[applies],
            "toefl":[reference(old_and_new,100,120,versions,test_before=SWITCH),
                     reference(old_and_new,5,6,versions,test_from=SWITCH)],
            "ielts":[reference(ielts,7,9,{"academic_center","academic_online"})],
            "excluded":{"toefl":{"essentials","mybest"},"ielts":{"general"}},"exclusions_evidence":None}


def duke_policy(pages):
    source = lambda quote: evidence_at(pages, DUKE_ENGLISH, quote)
    age = source("your score report must be dated August 1, 2024 or later")
    versions = source("TOEFL iBT Home Edition, IELTS Online")
    native = source("If your first language is not English, you must submit scores")
    waiver = source("where the sole language of instruction is English and in a country where English is the primary spoken language.")
    study = source("you must have studied fulltime for two years or more")
    until_entry = source("The two years of study must be completed prior to the start of the program.")
    before = source("For exams taken before January 21, 2026, we generally seek scores no less than a minimum TOEFL iBT score of 90.")
    after = source("For exams taken on or after January 21, 2026, we generally seek scores no less than a minimum TOEFL iBT score of 5.")
    toefl_expiry = source("ETS only reports TOEFL scores for up to two years after the test date.")
    ielts = source("7.0 for the IELTS Academic")
    if not all((age, versions, native, before, after, toefl_expiry, ielts)):
        return None
    toefl_versions = {"ibt_center", "ibt_home"}
    paper = evidence_at(pages, DUKE_FAQS, "TOEFL Internet-based Test (IBT) Paper Edition")
    if paper:
        toefl_versions.add("ibt_paper")
    exclusions = evidence_at(pages, DUKE_FAQS, "we do not currently accept TOEFL Essentials, TOEFL MyBest, or IELTS Indicator scores.")
    score_scale = {"url": ETS_SCALE, "quote": "As of January 21, 2026, TOEFL iBT score reports feature a new 1 – 6 scale"}
    waiver_sources = [row for row in (native, waiver, study, until_entry) if row]
    return {
        "name": "duke", "waiver": waiver_sources, "study_waiver": bool(waiver and study and until_entry),
        "toefl": [
            exam_rule(before, [age, versions, toefl_expiry, score_scale] + ([paper] if paper else []), 90, 120,
                      toefl_versions, test_before=SWITCH, report_from="2024-08-01", valid_years=2),
            exam_rule(after, [age, versions, toefl_expiry, score_scale] + ([paper] if paper else []), 5, 6,
                      toefl_versions, test_from=SWITCH, report_from="2024-08-01", valid_years=2),
        ],
        "ielts": [
            exam_rule(ielts, [age, versions], 7, 9, {"academic_center", "academic_online"}, report_from="2024-08-01")
        ],
        "excluded": {"toefl": {"essentials", "mybest"} if exclusions else set(),
                     "ielts": {"general", "indicator"} if exclusions else {"general"}},
        "exclusions_evidence": exclusions,
    }


def polyu_policy(pages):
    source = lambda quote: evidence_at(pages, POLYU_ENGLISH, quote)
    required = source("If you are not a native speaker of English, and your Bachelor's degree or equivalent qualification")
    medium = source("where the medium of instruction is not English")
    age = source("taken in a single sitting within 2 years")
    toefl = source("80 out of 120 / 4.5 out of 6 (For tests taken on or after 21 Jan 2026)")
    ielts = source("6.0 or above in the International English Language Testing System (IELTS) Academic module.")
    exclusions = source("TOEFL iBT Home Edition, the IELTS Online, IELTS indicator test, and IELTS one skill retake results will not be considered")
    if not all((required, medium, age, toefl, ielts, exclusions)):
        return None
    return {
        "name": "polyu", "waiver": [required, medium], "study_waiver": True,
        "toefl": [
            exam_rule(toefl, [age, exclusions], 80, 120, {"ibt_center"}, test_before=SWITCH, valid_years=2,
                      single_sitting=True),
            exam_rule(toefl, [age, exclusions], 4.5, 6, {"ibt_center"}, test_from=SWITCH, valid_years=2,
                      single_sitting=True),
        ],
        "ielts": [exam_rule(ielts, [age, exclusions], 6, 9, {"academic_center"}, valid_years=2, single_sitting=True)],
        "excluded": {"toefl": {"ibt_home", "mybest"}, "ielts": {"academic_online", "indicator", "one_skill_retake", "general"}},
        "exclusions_evidence": exclusions,
    }


def nus_policy(pages):
    intake = evidence_at(pages, NUS_PROGRAM, "Online Application for Aug 2027 intake: 1 Oct 2026")
    exception = evidence_at(pages, NUS_PROGRAM, "no language waiver will be granted to 2+2 / 3+1 / 4+0 / dual-degree program")
    native = evidence_at(pages, NUS_ENGLISH, "Applicants whose first language is not English are required")
    waiver = evidence_at(pages, NUS_ENGLISH, "completed their degree programme taught entirely in English, situated in an English speaking country/territory")
    courses = evidence_at(pages, NUS_ENGLISH, "All other graduate coursework programmes")
    english_text = next((" ".join(page["text"].split()) for page in pages
                         if page["url"].rstrip("/") == NUS_ENGLISH.rstrip("/")), "")
    # Read the score from the corresponding row only; do not borrow another programme's threshold.
    other_coursework_row = english_text.partition("All other graduate coursework programmes")[2][:300]
    threshold_match = re.search(
        r"\b4\.5\s*\(\s*for\s+TOEFL\s+iBT®?\s*\)\s+or\s+6\.0\s*"
        r"\(\s*(?:for\s+)?IELTS\s*\(Academic\)\s*\)", other_coursework_row, re.I
    )
    thresholds = {"url":NUS_ENGLISH, "quote":threshold_match.group()} if threshold_match else None
    age = evidence_at(pages, NUS_ENGLISH, "only valid for 2 years after the test and should be valid at the beginning of the application period")
    exclusions = evidence_at(pages, NUS_ENGLISH, "(e.g.MyBestscores) of the TOEFL or IELTS (Eg. Oneskill retake) are unacceptable except for IELTS UKVI (Academic).")
    if not all((intake, exception, native, waiver, courses, thresholds, age)):
        return None
    return {
        "name": "nus", "waiver": [native, waiver, exception], "study_waiver": True,
        "toefl": [exam_rule(thresholds, [intake, courses, age], 4.5, 6, {"ibt_center"},
                           test_from=SWITCH, valid_years=2, valid_on="2026-10-01")],
        "ielts": [exam_rule(thresholds, [intake, courses, age] + ([exclusions] if exclusions else []), 6, 9,
                           {"academic_center", "academic_ukvi"} if exclusions else {"academic_center"},
                           valid_years=2, valid_on="2026-10-01")],
        "excluded": {"toefl": {"mybest"} if exclusions else set(),
                     "ielts": {"general", "one_skill_retake"} if exclusions else {"general"}},
        "exclusions_evidence": exclusions,
    }


def nus_me_policy(pages):
    legacy = evidence_at(pages, NUS_ME_PAGE, "TOEFL (Internet-based test): 85 or IELTS (Academic): 6.0")
    age = evidence_at(pages, NUS_ENGLISH, "only valid for 2 years after the test and should be valid at the beginning of the application period")
    eligible = evidence_at(pages, NUS_ENGLISH, "completed their degree programme taught entirely in English, situated in an English speaking country/territory")
    def match_at(url, pattern):
        for page in pages:
            if page["url"].rstrip("/") == url.rstrip("/") and (match := re.search(pattern, " ".join(page["text"].split()), re.I)):
                return {"url":url,"quote":match[0]}
        return None

    intake = match_at(NUS_CDE_INTAKES, r"Master of Science \(Mechanical Engineering\)(?:\s*\(opens in new tab\))?\s+1 Oct 2026\s*[-–]\s*28 Feb 2027")
    current = match_at(NUS_ENGLISH, r"All other graduate coursework programmes\s+4\.5\s*\(for\s+TOEFL iBT®?\)\s+or\s+6\.0\s*\((?:for\s+)?IELTS\s*\(Academic\)\)")
    if not all((legacy, age, eligible, intake, current)):
        return None
    excluded = match_at(NUS_ENGLISH, r"\(e\.g\.\s*MyBest\s*scores\).{0,150}except for IELTS UKVI \(Academic\)")
    return build_nus_me_policy(legacy, current, intake, age, eligible, excluded)


def build_nus_me_policy(legacy, current, intake, age, eligible, excluded):
    return {
        "name":"nus_me", "waiver":[eligible], "study_waiver":True,
        "toefl":[exam_rule(legacy, [intake,age],85,120,{"ibt_center"},test_before=SWITCH,valid_years=2,valid_on="2026-10-01"),
                 exam_rule(current, [legacy,intake,age],4.5,6,{"ibt_center"},test_from=SWITCH,valid_years=2,valid_on="2026-10-01")],
        "ielts":[exam_rule(current, [legacy,intake,age],6,9,{"academic_center","academic_ukvi"} if excluded else {"academic_center"},
                           valid_years=2,valid_on="2026-10-01")],
        "excluded":{"toefl":{"mybest"} if excluded else set(),"ielts":{"general","one_skill_retake"} if excluded else {"general"}},
        "exclusions_evidence":excluded,
    }


def ntu_ic_policy(program, pages):
    """The ICME programme and EEE mirror list multiple TOEFL formats separately."""
    for source in (NTU_IC_EEE, NTU_IC_ADMISSIONS, program["program_url"]):
        age = evidence_at(pages, source, "within 2 years or less from the date of application")
        applicable = evidence_at(pages, source, "For applicants whose native language is not English")
        before = evidence_at(pages, source, "85 (internet-based, for exams taken before January 21, 2026)")
        after = evidence_at(pages, source, "4.5 (internet-based, for exams taken on or after January 21, 2026)")
        ielts = evidence_at(pages, source, "IELTS Score (Test date must be within 2 years or less from the date of application): ≥ 6.0")
        if all((age, applicable, before, after, ielts)):
            return {
                "name":"ntu_ic","waiver":[applicable],"study_waiver":False,
                "toefl":[exam_rule(before,[age,applicable],85,120,{"ibt_center"},test_before=SWITCH,valid_years=2),
                         exam_rule(after,[age,applicable],4.5,6,{"ibt_center"},test_from=SWITCH,valid_years=2)],
                "ielts":[exam_rule(ielts,[applicable],6,9,{"academic_center"},valid_years=2)],
                "excluded":{"toefl":set(),"ielts":set()},"exclusions_evidence":None,
            }
    return None


def advance_years(day, years):
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def compare_language(policy, field, exam, submission):
    if exam.get("total") is None:
        return "信息不足", "请填写要核对的考试总分。"
    version = exam.get("version")
    if not version:
        return "信息不足", "请选择成绩单上的考试版本。"
    if version in policy["excluded"][field]:
        return "不满足", "该考试版本不在已核实的校方接收范围内。"
    matching = [row for row in policy[field] if row["metric"] == "total" and version in row["conditions"]["versions"]]
    if not matching:
        return "信息不足", "已核实的校方条款未明确接受此版本。"
    test_day = exam.get("test_date")
    if not test_day:
        return "信息不足", "请填写考试日期，以确定适用量表及有效期。"
    options = [row for row in matching if (
        not row["conditions"].get("test_before") or test_day < row["conditions"]["test_before"]
    ) and (not row["conditions"].get("test_from") or test_day >= row["conditions"]["test_from"])]
    if len(options) != 1:
        return "信息不足", "无法确定该考试日期适用的唯一分数规则。"
    row = options[0]
    conditions = row["conditions"]
    if test_day > submission:
        return "信息不足", "考试日期晚于拟提交日，请核对输入。"
    if conditions.get("single_sitting") and exam.get("single_sitting") is not True:
        if exam.get("single_sitting") is False:
            return "不满足", "校方要求全部分数来自同一次考试。"
        return "信息不足", "请确认分数是否来自同一次考试。"
    if earliest := conditions.get("report_from"):
        report_day = exam.get("report_date")
        if not report_day and test_day >= earliest:
            report_day = test_day
        if not report_day:
            return "信息不足", f"请填写成绩单日期，以核对 {earliest} 的有效期起点。"
        if report_day > submission:
            return "信息不足", "成绩单日期晚于拟提交日，请核对输入。"
        if report_day < earliest:
            return "不满足", f"成绩单早于该申请季要求的 {earliest}。"
    if years := conditions.get("valid_years"):
        expires = advance_years(date.fromisoformat(test_day), years).isoformat()
        reference = conditions.get("term_start") or conditions.get("valid_on", submission)
        if expires < reference:
            if policy["name"] in {"gatech_ece", "gatech_robotics_ms_fall_2027"} and conditions.get("term_start"):
                start = date.fromisoformat(reference)
                year, month = divmod(start.year * 12 + start.month - 4, 12)
                threshold = date(year, month + 1, min(start.day, monthrange(year, month + 1)[1]))
                if expires >= threshold.isoformat():
                    return "信息不足", f"成绩于 {expires} 到期，距开学不到三个月。请向 Georgia Tech 确认可否适用有效期例外。"
            basis = "预计入学学期开始日" if conditions.get("term_start") else "申请开放日" if "valid_on" in conditions else "拟提交日"
            return "不满足", f"截至{basis} {reference}，成绩已超过 {years} 年有效期。"
        if "valid_on" in conditions and test_day > reference:
            return "信息不足", f"考试日期晚于申请开放日 {reference}，请核实该阶段取得的成绩是否被接受。"
    minimum = row["minimum"]
    if exam["scale"] != row["scale"]:
        return "信息不足", f"该考试日期适用 {row['scale']:g} 分制，请输入成绩单的对应分数。"
    label = "校方参考线" if policy["name"] == "duke" and field == "toefl" else "校方门槛"
    band = f"{exam['total']:g}/{row['scale']:g}，{label} {minimum:g}/{row['scale']:g}"
    if conditions.get("reference_only"):
        relation = "达到" if exam["total"] >= minimum else "低于"
        return "条件性满足", (f"{exam['total']:g}/{row['scale']:g} {relation}学院推荐值 {minimum:g}/{row['scale']:g}。"
                              "考试版本和有效期已核对，正式送分或豁免由校方确认。")
    if exam["total"] < minimum:
        return "不满足", band + "。已核对版本和日期。"
    labels = {"reading":"阅读", "listening":"听力", "speaking":"口语", "writing":"写作"}
    minima = conditions.get("section_minima", {})
    for metric, threshold in minima.items():
        if exam.get(metric) is not None and exam[metric] < threshold:
            return "不满足", band + f"；{labels[metric]} {exam[metric]:g} 低于 {threshold:g}。"
    missing = [f"{labels[metric]}（最低 {threshold:g}）" for metric, threshold in minima.items() if exam.get(metric) is None]
    if missing:
        return "信息不足", band + "。请补充" + "、".join(missing) + "。"
    sections = [part for part in policy[field] if part["metric"] != "total"]
    for part in sections:
        if not part["applicable"] or part["minimum"] is None:
            return "信息不足", band + "。有单项条件需核对适用范围。"
        acceptable_scale = {row["scale"]}
        if field == "toefl" and row["scale"] == 120:
            acceptable_scale.add(30)
        if field == "toefl" and part["scale"] not in acceptable_scale:
            return "信息不足", band + "。单项量表尚未确认。"
        value = exam.get(part["metric"])
        if value is None:
            return "信息不足", band + "。请补充官网要求的单项成绩。"
        if value < part["minimum"]:
            return "不满足", band + f"；{labels.get(part['metric'],part['metric'])} {value:g} 低于 {part['minimum']:g}。"
    if full := conditions.get("full_minimum"):
        if exam["total"] < full:
            return "条件性满足", f"{exam['total']:g}/{row['scale']:g} 达到研究生院 Limited Status 分数线 {minimum:g}，低于 Full Status {full:g}。项目适用要求与分班测试须另核。"
        return "满足", f"{exam['total']:g}/{row['scale']:g} 达到研究生院 Full Status 分数线 {full:g}；已按预计入学日核查有效期，项目若有附加标准仍须另核。"
    return "满足", band + "。已核对版本、日期和已确认的单项要求。"


def compare_waiver(policy, background):
    if policy["name"] == "jhu_bme":
        return "信息不足", "学院按国籍、学位所在国家或授课语言证明审核豁免，须在申请系统中提交。"
    if policy["name"] in {"umich_bme_fall_2027", "gatech_ece", "gatech_robotics_ms_fall_2027"}:
        if policy["name"] == "umich_bme_fall_2027" and background.get("english_first") is True:
            return "满足", "已填第一语言为英语，符合 Rackham 公布的豁免条件。"
        if background.get("english_degree") is True and background.get("english_only") is True:
            return "信息不足", "符合已核实的豁免申请条件。请提交成绩单或院校授课语言证明，由校方审核。"
        return "信息不足", "如计划申请豁免，请核对校方认可的授课语言证明及其他适用路径。"
    if policy["name"] in {"uiuc_ece_meng","ucsd_ece"}:
        return "信息不足", "请按学校的申请人身份和认可学历证据核对豁免；仅凭第一语言或授课语言不能自动确认。"
    if background.get("english_first") is True:
        return "满足", "按已申报的第一语言，校方语言考试提交条件不触发。"
    if policy["name"] == "polyu":
        if background.get("english_degree") is True:
            return "满足", "按已申报的本科学位授课语言，校方语言考试提交条件不触发。"
        if background.get("english_first") is False and background.get("english_degree") is False:
            return "不满足", "按当前背景需提交一项校方接受的语言考试成绩。"
        return "信息不足", "请补充第一语言及本科学位的授课语言。"
    if policy["name"] == "nus":
        excluded = background.get("waiver_excluded_program")
        if excluded is True:
            return "不满足", "所填联合培养或合作办学背景在项目公布的语言豁免例外内。"
        facts = [background.get("english_degree"), background.get("english_country")]
        if excluded is False and all(fact is True for fact in facts):
            return "信息不足", "符合已核实的豁免申请条件，仍待新国大确认。"
        if background.get("english_first") is False and False in facts:
            return "不满足", "当前资料未达到已核实的全英语学位豁免条件。"
        return "信息不足", "请补充学位授课语言、所在地区及是否属于联合培养或合作办学例外。"
    if policy["name"] == "nus_me":
        if background.get("english_degree") is True and background.get("english_country") is True:
            return "信息不足", "符合已核实的豁免申请条件，仍待新国大确认。"
        return "信息不足", "可补充学位授课语言及所在地区，核对学校公布的豁免条件。"
    eligible = policy["study_waiver"]
    if not eligible:
        if policy["name"] == "ntu_ic" and background.get("english_first") is False:
            return "信息不足", "按项目页原则需提交 TOEFL 或 IELTS，特殊豁免需学校另行确认。"
        return "信息不足", "尚未取得可判断的完整豁免条款。"
    facts = [background.get("english_only"), background.get("english_country")]
    months = background.get("english_fulltime_months")
    facts.append(months >= 24 if months is not None else None)
    if all(fact is True for fact in facts):
        return "信息不足", "符合已核实的豁免申请条件，豁免由 Duke 确认。"
    if background.get("english_first") is False and False in facts:
        return "不满足", "当前资料未达到已核实的全日制英语学习豁免条件。"
    return "信息不足", "请补充第一语言、全日制学习月数、唯一授课语言及所在地区语言情况。"
