import json
import unittest
from pathlib import Path

import test_integrated
from part_b import admissions, language_policy as language


DUKE_TEXT = """
If your first language is not English, you must submit scores
TOEFL iBT Home Edition, IELTS Online
your score report must be dated August 1, 2024 or later
where the sole language of instruction is English and in a country where English is the primary spoken language.
you must have studied fulltime for two years or more
The two years of study must be completed prior to the start of the program.
For exams taken before January 21, 2026, we generally seek scores no less than a minimum TOEFL iBT score of 90.
For exams taken on or after January 21, 2026, we generally seek scores no less than a minimum TOEFL iBT score of 5.
ETS only reports TOEFL scores for up to two years after the test date.
7.0 for the IELTS Academic
"""
POLYU_TEXT = """
If you are not a native speaker of English, and your Bachelor's degree or equivalent qualification
where the medium of instruction is not English
taken in a single sitting within 2 years
80 out of 120 / 4.5 out of 6 (For tests taken on or after 21 Jan 2026)
6.0 or above in the International English Language Testing System (IELTS) Academic module.
TOEFL iBT Home Edition, the IELTS Online, IELTS indicator test, and IELTS one skill retake results will not be considered
"""
NUS_TEXT = """
Applicants whose first language is not English are required
completed their degree programme taught entirely in English, situated in an English speaking country/territory
All other graduate coursework programmes
4.5 (for TOEFL iBT®) or 6.0 (for IELTS (Academic))
only valid for 2 years after the test and should be valid at the beginning of the application period
(e.g.MyBestscores) of the TOEFL or IELTS (Eg. Oneskill retake) are unacceptable except for IELTS UKVI (Academic).
"""


DUKE_COURSES = """
What are the minimum admissions criteria for students without undergraduate degree in biomedical engineering?
The minimum requirement is that the students have taken the following college-level courses:
Multivariable Calculus
Introduction to Physics (mechanics) (or with accepted AP credit)
Introduction to Chemistry (or with accepted AP credits)
"""

class ApplicantConditions(unittest.TestCase):
    def assert_exam(self, policy, field, expected, total, day, scale=None, version=None, asof="2026-12-22", **fields):
        exam = {"total":total, "test_date":day, "version":version or ("ibt_center" if field == "toefl" else "academic_center"), **fields}
        if scale is not None:
            exam["scale"] = scale
        parsed = admissions.parse_profile({field:exam})
        actual = language.compare_language(policy,field,parsed[field],asof)
        self.assertEqual(expected, actual[0], actual)

    def test_duke_scale_transition_and_ielts_report_date(self):
        policy=language.duke_policy([{"url":language.DUKE_ENGLISH,"text":DUKE_TEXT}])
        self.assertIsNotNone(policy)
        self.assert_exam(policy,"toefl","满足",90,"2026-01-20",120)
        self.assert_exam(policy,"toefl","满足",5,"2026-01-21",6,version="ibt_home")
        self.assert_exam(policy,"toefl","不满足",4.5,"2026-01-21",6)
        self.assert_exam(policy,"toefl","信息不足",100,"2026-01-21",120)
        self.assert_exam(policy,"toefl","不满足",94,"2024-12-21",120)
        self.assert_exam(policy,"toefl","信息不足",5,None,6)
        self.assert_exam(policy,"ielts","满足",7,"2024-07-31",report_date="2024-08-01")
        self.assert_exam(policy,"ielts","不满足",7,"2024-07-31",report_date="2024-07-31")
        self.assert_exam(policy,"ielts","信息不足",7,"2024-07-31")
        self.assert_exam(policy,"ielts","满足",7,"2026-12-01",version="academic_online")
        self.assert_exam(policy,"ielts","不满足",7,"2026-12-01",version="general")
        self.assertIsNone(language.reviewed_language({"program_id":language.DUKE_PROGRAM_ID},"2028 Fall",[]))
        self.assertIsNone(language.duke_policy([{"url":language.DUKE_ENGLISH,"text":"no evidence"}]))

    def test_polyu_version_and_single_sitting(self):
        policy=language.polyu_policy([{"url":language.POLYU_ENGLISH,"text":POLYU_TEXT}])
        self.assertIsNotNone(policy)
        self.assert_exam(policy,"toefl","满足",4.5,"2026-01-21",6,single_sitting=True)
        self.assert_exam(policy,"toefl","满足",80,"2026-01-20",120,single_sitting=True)
        self.assert_exam(policy,"toefl","不满足",5,"2026-01-21",6,version="ibt_home",single_sitting=True)
        self.assert_exam(policy,"ielts","不满足",7,"2026-01-21",version="one_skill_retake",single_sitting=True)
        self.assert_exam(policy,"ielts","信息不足",7,"2026-01-21")
        self.assert_exam(policy,"ielts","不满足",7,"2026-01-21",single_sitting=False)
        self.assert_exam(policy,"ielts","满足",7,"2024-12-22",single_sitting=True)
        self.assert_exam(policy,"ielts","不满足",7,"2024-12-21",single_sitting=True)

    def test_nus_uses_opening_date_and_joint_degree_exception(self):
        policy=language.nus_policy([
            {"url":language.NUS_ENGLISH,"text":NUS_TEXT},
            {"url":language.NUS_PROGRAM,"text":(
                "Online Application for Aug 2027 intake: 1 Oct 2026. "
                "no language waiver will be granted to 2+2 / 3+1 / 4+0 / dual-degree program"
            )},
        ])
        self.assertIsNotNone(policy)
        self.assert_exam(policy,"ielts","满足",6,"2024-10-01",version="academic_ukvi")
        self.assert_exam(policy,"ielts","不满足",6,"2024-09-30")
        self.assert_exam(policy,"ielts","信息不足",6,"2026-10-02")
        self.assert_exam(policy,"toefl","满足",4.5,"2026-09-20",6)
        profile=admissions.parse_profile({"english_first":False,"english_degree":True,"english_country":True,
                                          "waiver_excluded_program":True})
        self.assertEqual(language.compare_waiver(policy,profile)[0],"不满足")
        status,reason=language.compare_waiver(policy,dict(profile,waiver_excluded_program=False))
        self.assertEqual(status,"信息不足")
        self.assertIn("符合",reason)

    def test_duke_waiver_distinguishes_eligibility_and_confirmation(self):
        policy=language.duke_policy([{"url":language.DUKE_ENGLISH,"text":DUKE_TEXT}])
        profile=admissions.parse_profile({"english_first":False,"english_only":True,"english_country":True,
                                         "english_fulltime_months":24})
        status, reason=language.compare_waiver(policy,profile)
        self.assertEqual(status,"信息不足")
        self.assertIn("符合",reason)
        self.assertEqual(language.compare_waiver(policy,dict(profile,english_fulltime_months=23))[0],"不满足")
        self.assertEqual(language.compare_waiver(policy,dict(profile,english_first=True))[0],"满足")

    def test_course_scope_equivalence_and_ap(self):
        pages=[{"url":admissions.DUKE_FAQ,"text":DUKE_COURSES}]
        rows=admissions.verified_duke_prerequisites({"program_id":admissions.DUKE_PROGRAM_ID},"2027 Fall",pages)
        self.assertEqual(len(rows),3)
        profile=admissions.parse_profile({"major":"Mechanical Engineering", "bme_degree":False,
            "coursework":"Multivariable Calculus","recognized_ap":"Introduction to Physics (mechanics)",
            "recognized_courses":"Introduction to Chemistry"})
        self.assertEqual(admissions.compare_prerequisites(rows,profile)[0],"满足")
        self.assertEqual(admissions.compare_prerequisites(rows,dict(profile,recognized_courses="General Chemistry"))[0],"信息不足")
        self.assertEqual(admissions.compare_prerequisites(rows,dict(profile,recognized_courses="",coursework_complete=True))[0],"不满足")
        self.assertEqual(admissions.compare_prerequisites(rows,dict(profile,bme_degree=True))[0],"满足")
        self.assertEqual(admissions.compare_prerequisites(rows,dict(profile,bme_degree=None))[0],"信息不足")
        self.assertEqual(admissions.compare_prerequisites(rows,dict(profile,major="BME",bme_degree=False))[0],"信息不足")

    def test_polyu_common_rule_needs_specific_programme_scope_for_three_projects(self):
        school_page = {"url":language.POLYU_ENGLISH,"text":POLYU_TEXT}
        statement = "you are expected to fulfil the University’s minimum English language requirement for admission purposes."
        exam = admissions.parse_profile({"ielts":{"total":6,"version":"academic_center",
            "test_date":"2026-09-20","single_sitting":True}})["ielts"]
        for pid, url in language.POLYU_TAUGHT_PROJECTS.items():
            with self.subTest(program=pid):
                program = admissions.get_program(pid)
                self.assertIn(language.POLYU_ENGLISH,admissions.proposed_urls(program))
                self.assertIsNone(language.reviewed_language(program,"Fall 2027",[school_page]))
                other_program = {"url":"https://www.polyu.edu.hk/other-programme","text":statement}
                self.assertIsNone(language.reviewed_language(program,"Fall 2027",[school_page,other_program]))
                policy = language.reviewed_language(program,"Fall 2027",[school_page,{"url":url,"text":statement}])
                self.assertEqual(language.compare_language(policy,"ielts",exam,"2026-12-22")[0],"满足")
                self.assertEqual(policy["ielts"][0]["url"],language.POLYU_ENGLISH)
                self.assertIn(url,{row["url"] for row in policy["ielts"][0]["supporting_evidence"]})

    def test_nus_does_not_take_score_from_adjacent_programme_row(self):
        text = NUS_TEXT.replace(
            "All other graduate coursework programmes\n4.5 (for TOEFL iBT®) or 6.0 (for IELTS (Academic))",
            "4.5 (for TOEFL iBT®) or 6.0 (for IELTS (Academic))\nAll other graduate coursework programmes",
        )
        programme = {"url":language.NUS_PROGRAM,"text":(
            "Online Application for Aug 2027 intake: 1 Oct 2026. "
            "no language waiver will be granted to 2+2 / 3+1 / 4+0 / dual-degree program"
        )}
        self.assertIsNone(language.nus_policy([programme,{"url":language.NUS_ENGLISH,"text":text}]))

    def test_ntu_ic_uses_the_test_format_and_formal_ielts_cutoff(self):
        text = (
            "For applicants whose native language is not English, TOEFL/IELTS score is to be submitted. "
            "Test dates must be within 2 years or less from the date of application. "
            "≥ 563 (paper-based) ≥ 85 (internet-based, for exams taken before January 21, 2026) "
            "≥ 4.5 (internet-based, for exams taken on or after January 21, 2026) "
            "IELTS Score (Test date must be within 2 years or less from the date of application): ≥ 6.0"
        )
        program = {"program_id":language.NTU_IC_ID, "program_url":language.NTU_IC_ADMISSIONS}
        policy = language.reviewed_language(program,"2027 Fall",[{"url":language.NTU_IC_EEE,"text":text}])
        self.assertIsNotNone(policy)
        self.assert_exam(policy,"toefl","满足",90,"2026-01-20",120)
        self.assert_exam(policy,"toefl","信息不足",101,"2026-11-03",120)
        self.assert_exam(policy,"toefl","满足",4.5,"2026-11-03",6)
        self.assert_exam(policy,"ielts","满足",6,"2026-11-03")
        self.assert_exam(policy,"ielts","不满足",5.5,"2026-11-03")
        self.assertIsNone(language.reviewed_language(program,"2027 Fall",[{"url":"https://example.edu/other","text":text}]))

    def test_profile_matrix(self):
        fixture = Path(__file__).with_name("fixtures") / "applicant_profiles.json"
        data = json.loads(fixture.read_text(encoding="utf-8"))
        program = {"program_id": admissions.DUKE_PROGRAM_ID}
        pages = [
            {"id":"S1", "url":admissions.DUKE_PROGRAM, "text":
                "Undergraduate GPA calculated on 4.0 scale required. GRE Scores: GRE General (Optional)."},
            {"id":"S2", "url":admissions.DUKE_FAQ, "text":
                "Master of Science (MS) program, we require a minimum GPA of 3.2 from an undergraduate program. "
                + DUKE_COURSES},
            {"id":"S3", "url":admissions.DUKE_ENGLISH, "text":DUKE_TEXT},
            {"id":"S4", "url":admissions.DUKE_DATES, "text":
                "Biomedical Engineering master's applicants: Applications submitted by November 3 are guaranteed "
                "the earliest review and decision. Applications submitted by February 1, 2027 are guaranteed "
                "review on a space-available basis."},
        ]
        raw = {"gre": [{"source_id":"S1", "quote":"GRE Scores: GRE General (Optional)",
                         "scope":"applicable", "metric":"total", "policy":"optional"}]}
        rules = admissions.clean_rules(raw, pages)
        admissions.apply_reviewed_rules(rules, program, "2027 Fall", pages)
        policy = admissions.apply_language_policy(rules, program, "2027 Fall", pages)
        self.assertEqual(len(data["cases"]), 12)
        self.assertEqual(
            {(case["region"],case["payload"]["profile"]["gpa"]) for case in data["cases"]},
            {(region,gpa) for region in ("美本","港本","陆本") for gpa in (3.2,3.5,3.8,3.9)},
        )
        for case in data["cases"]:
            with self.subTest(id=case["id"]):
                payload = case["payload"]
                results = admissions.compare(rules, admissions.parse_profile(payload["profile"]), payload["asof"], policy)
                by_field = {result["field"]:result["status"] for result in results}
                self.assertEqual({key:by_field[key] for key in case["expected"]}, case["expected"])

    def test_experience_threshold_requires_literal_evidence(self):
        page={"id":"S1","url":"https://example.edu","text":"At least 6 months of research experience are required."}
        rule={"source_id":"S1","quote":page["text"],"scope":"applicable","policy":"required","min_months":6}
        rules=admissions.clean_rules({"research":[rule]},[page])
        row=rules["research"][0]
        for months,expected in [(None,"信息不足"),(5,"不满足"),(6,"满足")]:
            profile=admissions.parse_profile({"research_months":months,"research":"Example project"})
            self.assertEqual(admissions.compare_experience("research",[row],profile)[0],expected)
        altered=admissions.clean_rules({"research":[dict(rule,min_months=9)]},[page])
        self.assertIsNone(altered["research"][0]["min_months"])
        profile=admissions.parse_profile({"internships":"Example internship"})
        self.assertIn("简历",admissions.compare_experience("internships",[],profile)[1])

