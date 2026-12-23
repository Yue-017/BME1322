"""Reviewed Fall 2027 ECE facts for the two programme records."""

from part_b.admissions import FIELDS
from part_b import recommendation_letters as letters
from part_a.retrieval import get_program
from part_b.evidence_search import GATECH_ROBOTICS, GATECH_ROBOTICS_PAGE, GATECH_ENGLISH, MICHIGAN_BME, MICHIGAN_BME_PAGE, MICHIGAN_ENGLISH
from part_b.evidence_search import MICHIGAN_BME_MS, MICHIGAN_BME_APPLY
from part_b.evidence_search import GATECH_ECE
from part_b.evidence_search import GATECH_ROBOTICS_CURRICULUM, NUS_BME_CURRICULUM, JHU_BME, JHU_BME_PROGRAM, JHU_BME_APPLY, JHU_BME_COURSES, PROGRAM_CURRICULA, curriculum_clauses
from part_b.language_policy import NUS_ME_ID, NUS_ME_PAGE, NUS_ENGLISH, NUS_CDE_INTAKES, build_nus_me_policy, jhu_bme_policy, gatech_ece_policy, gatech_ece_preparation
from audit_plan import material_key
from reviewed_policy_sources import REGIONAL_IDS, snapshot

UCSD = "ucsd_ece_ms_fall_2027"
UIUC = "uiuc_ece_meng_fall_2027"
UCSD_PAGE = "https://ece.ucsd.edu/graduate/graduate-admissions"
UIUC_PAGE = "https://ece.illinois.edu/admissions/graduate/meng-degree"
UCSD_LANGUAGE = "https://www.grad.ucsd.edu/admissions/requirements/international-students/english-proficiency.html"
UIUC_LANGUAGE = "https://grad.illinois.edu/admissions/international-applicants"
UIUC_CALENDAR = "https://www.registrar.illinois.edu/fall-2027-academic-calendar/"
UIUC_CURRICULUM = "https://ece.illinois.edu/academics/grad/meng-campus/curriculum"
UIUC_CAMPUS = "https://ece.illinois.edu/academics/grad/meng-campus"
UIUC_DEADLINES = "https://ece.illinois.edu/admissions/graduate/graduate-dates-and-deadlines"
IDS = {UCSD, UIUC, GATECH_ROBOTICS, MICHIGAN_BME, NUS_ME_ID, JHU_BME, *REGIONAL_IDS, *PROGRAM_CURRICULA}
CURRICULUM = {
    MICHIGAN_BME: (MICHIGAN_BME_MS, (
        ("Biomedical Imaging and Ultrasonics", "solid background in signal processing and imaging science"),
        ("Bioelectrics and Neural Engineering", "Bioelectrics and Neural Engineering"),
        ("Biomaterials and Regenerative Medicine", "Biomaterials and Regenerative Medicine"),
        ("Biomechanics and Biotransport", "Biomechanics and Biotransport"),
        ("Biotechnology and Systems Biology", "Biotechnology and Systems Biology"),
    )),
    JHU_BME: (JHU_BME_COURSES, (("Biomedical Data Science","Biomedical Data Science"),
                             ("Imaging & Medical Devices","Imaging & Medical Devices"),
                             ("Neuroengineering","Neuroengineering"))),
    GATECH_ROBOTICS: (GATECH_ROBOTICS_CURRICULUM, (
        ("CS 7641 Machine Learning", "Machine Learning"),
        ("CS 6476 Computer Vision", "Computer Vision"),
        ("ME 6401 Linear Control Systems", "Linear Control Systems"),
        ("ECE 6258 Digital Image Processing", "multidimensional signal processing"),
    )),
    "nus_bme_fall_2027": (NUS_BME_CURRICULUM, (
        ("BN5212 Advanced Machine Learning for Biomedical Engineering and Sciences", "Advanced Machine Learning for Biomedical Engineering and Sciences"),
        ("BN5211 Medical Robotics", "Medical Robotics"),
        ("BN5207 Medical Imaging Systems", "Medical Imaging Systems"),
    )),
}


def curriculum_evidence(project):
    if project["program_id"] not in CURRICULUM or " ".join(project["term"].casefold().split()) not in {"fall 2027", "2027 fall", "2027-08", "august 2027"}:
        return []
    url, courses = CURRICULUM[project["program_id"]]
    kind = "tech" if project["program_id"] in {JHU_BME, MICHIGAN_BME} else "course"
    return [dict(feature=kind,value=name,quote=quote,url=url,policy="unknown",applicable=True,reviewed_on="2026-12-23")
            for name,quote in courses]


def reviewed_jhu(record):
    rules = {"prerequisites": [
        {"url":JHU_BME_PROGRAM,"name":name,"quote":"Successful applicants generally complete college-level coursework in physics, chemistry, mathematics, and biology.",
         "policy":"preferred","applicable":True,"reviewed_on":"2026-12-23"}
        for name in ("physics","chemistry","mathematics","biology")
    ]}
    existing_rules = (record or {}).get("rules", {})
    has_program_minimum = any(item.get("policy") == "required" and item.get("minimum") is not None
                              and item.get("url", "").rstrip("/") in (JHU_BME_PROGRAM.rstrip("/"),JHU_BME_APPLY.rstrip("/"))
                              for exam in ("toefl","ielts") for item in existing_rules.get(exam) or [])
    if (record or {}).get("language") or has_program_minimum:
        return rules, None
    policy = jhu_bme_policy()
    for field in ("toefl", "ielts", "waiver"):
        rules[field] = [dict(row,reviewed_on="2026-12-23") for row in policy[field]]
    policy["excluded"] = {field:sorted(versions) for field,versions in policy["excluded"].items()}
    label = {key:policy[key] for key in ("name","study_waiver","excluded")}
    return rules, label


def reviewed_nus_me():
    policy = build_nus_me_policy(
        {"url":NUS_ME_PAGE,"quote":"TOEFL (Internet-based test): 85 or IELTS (Academic): 6.0"},
        {"url":NUS_ENGLISH,"quote":"4.5 (for TOEFL iBT®) or 6.0 (for IELTS (Academic))"},
        {"url":NUS_CDE_INTAKES,"quote":"Master of Science (Mechanical Engineering): 1 Oct 2026 - 28 Feb 2027"},
        {"url":NUS_ENGLISH,"quote":"valid at the beginning of the application period"},
        {"url":NUS_ENGLISH,"quote":"completed their degree programme taught entirely in English"},
        {"url":NUS_ENGLISH,"quote":"Oneskill retake) are unacceptable except for IELTS UKVI (Academic)."},
    )
    rules = dict.fromkeys(FIELDS)
    for exam in ("toefl", "ielts"):
        rules[exam] = [dict(row,reviewed_on="2026-12-23") for row in policy[exam]]
    rules["waiver"] = [dict(row,applicable=True,policy="unknown",reviewed_on="2026-12-23") for row in policy["waiver"]]
    metadata = {key:policy[key] for key in ("name","study_waiver")}
    metadata["excluded"] = {exam:sorted(values) for exam,values in policy["excluded"].items()}
    return rules, metadata


def reviewed_us_language(pid):
    gatech = pid == GATECH_ROBOTICS
    url = GATECH_ROBOTICS_PAGE if gatech else MICHIGAN_BME_PAGE
    central = GATECH_ENGLISH if gatech else MICHIGAN_ENGLISH
    rules = dict.fromkeys(FIELDS)
    def rule(quote, policy="required", **details):
        return dict(url=url, quote=quote, policy=policy, applicable=True, **details)

    validity = [{"url":central,"quote":"two years from the test date"}]
    if gatech:
        validity.append({"url":"https://registrar.gatech.edu/info/tentative-five-term-school-calendar","quote":"First Day of Classes"})

    def score(quote, minimum, scale, versions, **conditions):
        return rule(quote, minimum=minimum, scale=scale, metric="total", supporting_evidence=validity,
                    conditions={"versions":versions,"valid_years":2,**({"term_start":"2027-08-23"} if gatech else {}),**conditions})

    versions = ["ibt_center", "ibt_home"]
    old_sections = dict.fromkeys(("reading","listening","writing","speaking"),19) if gatech else {}
    new_sections = {"reading":4,"listening":4,"writing":4,"speaking":3.5} if gatech else {}
    ielts_sections = {"reading":6.5,"listening":6.5,"speaking":6.5,"writing":5.5} if gatech else {}
    rules["toefl"] = [
        score("90 or higher Total score" if gatech else "Before January 21, 2026 = 84.",90 if gatech else 84,120,versions,
              test_before="2026-01-21",section_minima=old_sections),
        score("4.5 or higher Total score" if gatech else "January 21, 2026 and after = 4.5.",4.5,6,versions,
              test_from="2026-01-21",section_minima=new_sections),
    ]
    rules["ielts"] = [score("7 or higher Overall band score" if gatech else "IELTS Including IELTS At Home",7 if gatech else 6.5,9,
                           ["academic_center"] if gatech else ["academic_center","one_skill_retake"],section_minima=ielts_sections)]
    rules["waiver"] = [dict(rule("If English was the language of instruction for your degree program" if gatech else
                                 "the language of instruction is English only",policy="unknown"),url=central)]
    deadline = "2027-02-01" if gatech else "2027-01-15"
    rules["deadlines"] = [rule("February 1, 2027" if gatech else "Master’s – January 15, 2027", policy="unknown",
                               kind="final",date=deadline,round=None)]
    if not gatech:
        rules["gre"] = [rule("neither required nor accepted",policy="not_accepted",metric="total",minimum=None,scale=None)]
        rules["gpa"] = [rule("Recommended minimum 3.2 GPA (4.0 scale)",policy="preferred",metric="total",minimum=3.2,scale=4)]
        rules["gpa"][0]["url"] = MICHIGAN_BME_APPLY
        rules["materials"] = [dict(rule("Three letters of recommendation",name="推荐信",count=3),url=MICHIGAN_BME_APPLY)]
        rules["prerequisites"] = [
            dict(rule(name,policy="preferred",name=name),url=MICHIGAN_BME_APPLY)
            for name in ("Biology Course with Lab or Physiology Course with Lab","Biological Science","Physics (2 terms)",
                         "Mathematics (through ordinary differential equations)","Minimum of 4 engineering courses")
        ]
    return rules, {"name":pid,"study_waiver":False,"excluded":{"toefl":["mybest"] if gatech else [],"ielts":[]}}


def reviewed(project):
    pid = project["program_id"]
    if pid in REGIONAL_IDS:
        return snapshot(project)
    if pid == NUS_ME_ID and project["term"].casefold().strip() in {"2027 fall", "fall 2027", "2027-08", "august 2027"}:
        return reviewed_nus_me()
    if " ".join(project["term"].casefold().split()) not in {"2027 fall", "fall 2027"}:
        return None
    if pid in {GATECH_ROBOTICS, MICHIGAN_BME}:
        rules, policy = reviewed_us_language(pid)
        for rows in rules.values():
            for item in rows or []:
                item["reviewed_on"] = "2026-12-23"
        return rules, policy
    if pid not in {UCSD, UIUC}:
        return None
    url = UCSD_PAGE if pid == UCSD else UIUC_PAGE
    rules = dict.fromkeys(FIELDS)
    def rule(quote, policy="required", **extra):
        return dict(url=url, quote=quote, policy=policy, applicable=True, **extra)

    rules["gpa"] = [rule("Minimum cumulative GPA of 3.0" if pid == UCSD else "Minimum 3.0 GPA (4.0 scale)", minimum=3.0, scale=4, metric="total")]
    rules["gre"] = [rule("submitting GRE scores is not required" if pid == UCSD else "GRE scores are not required, but preferred",
                         policy="not_required" if pid == UCSD else "preferred", minimum=None, scale=None, metric="total")]
    rules["materials"] = [
        rule("Three Letters of Recommendation" if pid == UCSD else "3 letters of recommendation", name="推荐信", count=3),
        rule("Statement of Purpose" if pid == UCSD else "Statement of purpose", name="个人陈述", count=1),
        rule("Scanned unofficial copies of transcripts" if pid == UCSD else "Official transcripts", name="成绩单", count=None),
        rule("Resume/CV (recommended)" if pid == UCSD else "Current resume or curriculum vitae",
             policy="preferred" if pid == UCSD else "required", name="简历", count=1),
    ]
    def feature(source, kind, value, quote=None):
        return dict(rule(quote or value,policy="unknown",feature=kind,value=value),url=source)

    if pid == UCSD:
        rules["features"] = [
            feature(UCSD_PAGE,"tech","Electronic Circuits and Systems"),
            feature(UCSD_PAGE,"tech","Machine Learning and Data Science"),
            feature(UCSD_PAGE,"tech","Intelligent Systems Robotics and Controls"),
            feature(UCSD_PAGE,"practice","coursework-based and thesis options"),
        ]
        validity = [{"url":UCSD_LANGUAGE,"quote":"Scores are valid for two years from the test date"}]
        rules["materials"].append(rule("Pay the non-refundable application fee", name="申请费", count=1))
        rules["deadlines"] = [rule("M.S.: January 6th, 2027",policy="unknown",kind="final",date="2027-01-06",round=None)]
        rules["ielts"] = [rule("with a minimum Band Score of 7", minimum=7, scale=9, metric="total",
                               conditions={"versions":["academic_center"],"valid_years":2}, supporting_evidence=validity)]
        rules["toefl"] = [
            rule("85 on the previous scale", minimum=85, scale=120, metric="total", conditions={"versions":["ibt_center"],"test_before":"2026-01-21","valid_years":2},supporting_evidence=validity),
            rule("minimum score of 4.5", minimum=4.5, scale=6, metric="total", conditions={"versions":["ibt_center"],"test_from":"2026-01-21","valid_years":2},supporting_evidence=validity),
        ]
        rules["waiver"] = [rule("English is not the sole language of instruction listed", policy="unknown", name=None)]
        status = {"name":"ucsd_ece","study_waiver":False,"excluded":{"toefl":[],"ielts":[]}}
        return rules, status
    rules["deadlines"] = [
        rule("On-campus M.Eng. applications are open Apply by November 1 for Spring 2027. Apply by May 1 for Fall 2027.",
             policy="unknown",kind="final",date="2027-05-01",round=None,delivery="on_campus",
             supporting_evidence=[{"url":UIUC_DEADLINES,"quote":"May 1 for admission to fall semesters"}]),
    ]
    rules["waiver"] = [rule("TOEFL/IELTS scores (international students only)", policy="unknown")]
    validity = [
        {"url":UIUC_LANGUAGE,"quote":"within two years of the beginning of the proposed admission term"},
        {"url":UIUC_CALENDAR,"quote":"First day of instruction for Fall POT 1"},
        {"url":UIUC_PAGE,"quote":"TOEFL/IELTS scores (international students only)"},
    ]
    def school_score(quote, minimum, full, scale, versions, **extra):
        item = rule(quote, minimum=minimum,scale=scale,metric="total",
                    conditions={"versions":versions,"valid_years":2,"term_start":"2027-08-23","full_minimum":full,**extra},
                    supporting_evidence=validity)
        return dict(item,url=UIUC_LANGUAGE)
    toefl_versions = ["ibt_center","ibt_home"]
    rules["toefl"] = [
        school_score("79 (for scores dated prior to 1/21/2026)",79,103,120,toefl_versions,test_before="2026-01-21"),
        school_score("4.0 (for scores dated after 1/20/2026)",4.0,5.0,6,toefl_versions,test_from="2026-01-21"),
    ]
    rules["ielts"] = [school_score("IELTS Academic Exam",6.5,7.5,9,["academic_center"])]
    rules["features"] = [
        feature(UIUC_CURRICULUM,"course","ECE 482 Digital IC Design","Digital IC Design"),
        feature(UIUC_CURRICULUM,"course","ECE 483 Analog IC Design","Analog IC Design"),
        feature(UIUC_CURRICULUM,"course","ECE 401 Signal Processing","Signal Processing"),
        feature(UIUC_CURRICULUM,"course","ECE 449 Machine Learning","Machine Learning"),
        feature(UIUC_CAMPUS,"practice","project-based circuit design and prototyping","project planning"),
        feature(UIUC_PAGE,"career","electrical and computer engineering professionals","professional master’s degree"),
        feature(UIUC_CAMPUS,"mode","coursework","professionally-oriented degree"),
    ]
    return rules, {"name":"uiuc_ece_meng","study_waiver":False,"excluded":{"toefl":[],"ielts":[]}}


def effective(project, record):
    prefer_live = project["program_id"] in {*REGIONAL_IDS, NUS_ME_ID} and record and record.get("language")
    facts = None if prefer_live else reviewed(project)
    if project["program_id"] == GATECH_ECE and " ".join(project["term"].casefold().split()) in {"fall 2027", "2027 fall"}:
        fields = {"prerequisites":[dict(gatech_ece_preparation(),reviewed_on="2026-12-23")]}
        policy = None
        if not (record or {}).get("language"):
            policy = gatech_ece_policy()
            for field in ("toefl","ielts","waiver"):
                fields[field] = [dict(row, reviewed_on="2026-12-23") for row in policy[field]]
            policy = {"name":policy["name"],"study_waiver":policy["study_waiver"],
                      "excluded":{key:sorted(values) for key,values in policy["excluded"].items()}}
        facts = fields, policy
    if project["program_id"] == JHU_BME and " ".join(project["term"].casefold().split()) in {"fall 2027", "2027 fall"}:
        facts = reviewed_jhu(record)
    curriculum = curriculum_evidence(project)
    if record:
        live_values = {(item.get("feature"),item.get("value","")) for item in record.get("rules", {}).get("features") or [] if item.get("applicable")}
    else:
        live_values = set()
    curriculum += [row for row in curriculum_clauses(project["program_id"],project["term"])
                   if (row["feature"],row["value"]) not in live_values]
    program = project.get("public_source") or get_program(project["program_id"])
    catalogue = letters.catalogue_rules(program,project["term"])
    if not facts and not curriculum and not catalogue and not record:
        return record
    known, language = facts or ({},None)
    if curriculum:
        known = {**known,"features":[*(known.get("features") or []),*curriculum]}
    result = dict(record or {})
    rules = dict(result.get("rules", {}))
    if project["program_id"] == JHU_BME:
        rules["features"] = [item for item in rules.get("features") or [] if item.get("value", "").casefold() != "ai in medicine"]
    for field, checked in known.items():
        if not checked:
            continue
        if field == "materials":
            keys = {material_key(item["name"]) for item in checked}
            rules[field] = [dict(item,recommendation_priority=2) if letters.is_recommendation(item["name"]) else item for item in checked]
            rules[field] += [item for item in (record or {}).get("rules",{}).get(field) or []
                             if material_key(item["name"]) not in keys or letters.is_recommendation(item["name"])]
        elif field == "features":
            keys = {(item["feature"],item["value"]) for item in checked}
            rules[field] = checked + [item for item in rules.get(field) or [] if (item["feature"],item["value"]) not in keys]
        elif field == "prerequisites" and project["program_id"] == GATECH_ECE:
            rules[field] = checked + [item for item in rules.get(field) or [] if item["policy"] == "required" and item["url"].rstrip("/") != checked[0]["url"].rstrip("/")]
        elif field == "prerequisites" and project["program_id"] in {JHU_BME, MICHIGAN_BME}:
            # Keep explicit requirements from separate admissions clauses, while the programme's general preparation stays recommended.
            known_names = {item["name"].casefold() for item in checked}
            rules[field] = checked + [item for item in rules.get(field) or []
                                      if item["name"].casefold() not in known_names or item.get("policy") == "required"]
        elif field == "deadlines" and project["program_id"] == UIUC:
            scoped = [item for item in rules.get(field) or [] if item.get("delivery") == "on_campus" and item.get("applicable")]
            rules[field] = scoped if any(item.get("kind") == "final" for item in scoped) else checked + scoped
        else:
            rules[field] = checked
    materials = rules.get("materials") or []
    recommendation = letters.resolve(letters.applicable_rows(program,project["term"],materials))
    rules["materials"] = [row for row in materials if not letters.is_recommendation(row["name"])] + ([recommendation] if recommendation else []) or None
    result.update(rules=rules, language=language if language else result.get("language"))
    return result
