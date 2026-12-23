"""Reviewed language facts used when an official site is temporarily unreadable."""

from part_b.language_policy import (
    POLYU_TAUGHT_PROJECTS, POLYU_ENGLISH, NUS_ENGLISH, NUS_PROGRAM, SWITCH, exam_rule, policy_name,
)

REVIEWED = "2026-12-23"
REGIONAL_IDS = {*POLYU_TAUGHT_PROJECTS, "nus_bme_fall_2027"}


def summary(url, value):
    return {"url":url,"quote":"官网人工复核摘要："+value,"reviewed_on":REVIEWED}


def snapshot(project):
    name = policy_name(project,project["term"])
    if name not in {"polyu","nus"} or project["program_id"] not in REGIONAL_IDS:
        return None
    if name == "polyu":
        scope = summary(POLYU_TAUGHT_PROJECTS[project["program_id"]],"该项目明确指向港理工授课型通用英语要求。")
        grade = summary(POLYU_ENGLISH,"考点 TOEFL iBT 旧制 80，新制 4.5；IELTS Academic 6.0。单场，成绩两年内。")
        toefl = [
            exam_rule(grade,[scope],80,120,{"ibt_center"},test_before=SWITCH,valid_years=2,single_sitting=True),
            exam_rule(grade,[scope],4.5,6,{"ibt_center"},test_from=SWITCH,valid_years=2,single_sitting=True),
        ]
        ielts = [exam_rule(grade,[scope],6,9,{"academic_center"},valid_years=2,single_sitting=True)]
        excluded = {"toefl":["ibt_home","mybest"],"ielts":["academic_online","indicator","one_skill_retake","general"]}
        waiver = [scope,summary(POLYU_ENGLISH,"按第一语言及本科学位授课语言判断是否触发提交条件。")]
    else:
        scope = summary(NUS_PROGRAM,"生物医学工程授课型硕士指向 CDE 招生要求；2027 年 8 月入学的申请于 2026-10-01 开放。")
        grade = summary(NUS_ENGLISH,"学院其他授课型项目档为 TOEFL iBT 4.5 或 IELTS Academic 6.0；成绩需在该项目申请开放日有效。")
        toefl = [exam_rule(grade,[scope],4.5,6,{"ibt_center"},test_from=SWITCH,valid_years=2,valid_on="2026-10-01")]
        ielts = [exam_rule(grade,[scope],6,9,{"academic_center","academic_ukvi"},valid_years=2,valid_on="2026-10-01")]
        excluded = {"toefl":["mybest"],"ielts":["general","one_skill_retake"]}
        waiver = [scope,summary(NUS_ENGLISH,"可按全英语学位和地区条件申请豁免；项目页列有联合办学例外。")]
    for item in toefl+ielts:
        item["reviewed_on"] = REVIEWED
    return {"toefl":toefl,"ielts":ielts,"waiver":[dict(item,policy="unknown",applicable=True) for item in waiver]}, {
        "name":name,"study_waiver":True,"excluded":excluded,
    }
