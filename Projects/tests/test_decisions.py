import json
import io
import sqlite3
import unittest
from contextlib import closing
from unittest.mock import patch

import test_integrated
from decision_store import check, compare_snapshots, initialize, list_state, matrix, remember, signatures, toggle, to_record
from document_text import course_rows
from part_b.admissions import FIELDS, clean_rules, compare, compare_prerequisites, parse_profile
from part_b.decision import describe


URL="https://example.edu/program/"
TARGET={"program_id":"sample_msc","term":"2027 Fall","name":"Sample BME MS","url":URL}
BASE={"url":URL,"text":"TOEFL total minimum 85 points.","truncated":False}
NEXT=dict(BASE,text="TOEFL total minimum 90 points.")

def minimum(value, metric="total", scale=120, policy="required"):
    return {"metric":metric,"minimum":value,"scale":scale,"applicable":True,
            "policy":policy,"url":URL,"quote":f"The required {metric} score is {value}."}

def report(value,page,profile=None):
    resolved=profile or parse_profile({"toefl":{"total":88,"scale":120,"applicable":True}})
    rules=dict.fromkeys(FIELDS)
    rules["toefl"]=[minimum(value)]
    outcomes=compare(rules,resolved,"2026-12-22")
    return {"target":TARGET,"asof":"2026-12-22","source_signatures":signatures([page]),
            "profile":resolved,"requirements":rules,"results":outcomes,
            "decision":describe(outcomes,rules,resolved)}

def database():
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE progress (program_id TEXT, item_id TEXT, count INTEGER, PRIMARY KEY(program_id,item_id))")
    db.execute("CREATE TABLE audit_plans (plan_key TEXT PRIMARY KEY, data TEXT NOT NULL)")
    initialize(db)
    return db


class Decisions(unittest.TestCase):
    def test_monitor_semantic_change_and_unchanged_skip(self):
        with closing(database()) as db:
            with db:
                id=remember(db,report(85,BASE))
                toggle(db,id,True)
            self.assertFalse(check(db,id)["checked"])
            with patch("decision_store.get_program",return_value={"program_id":"sample_msc"}), \
                patch("part_b.admissions.retrieve_pages",return_value=([NEXT],[])), \
                patch("part_b.admissions.audit",return_value=report(90,NEXT)) as audit:
                self.assertEqual(check(db,id,force=True)["changes"],1)
                self.assertEqual(check(db,id,force=True)["changes"],0)
                audit.assert_called_once()
            change=list_state(db)["alerts"][0]["changes"][0]
            self.assertEqual((change["before"]["value"][1],change["after"]["value"][1]),(85,90))
            self.assertIn("未达到",change["impact"])
            with patch("decision_store.get_program",return_value={"program_id":"sample_msc"}), \
                patch("part_b.admissions.retrieve_pages",return_value=([],[URL])):
                self.assertIn("保留",check(db,id,force=True)["message"])
            self.assertEqual(len(list_state(db)["alerts"]),1)

    def test_detects_admission_and_funding_changes(self):
        old = report(85,BASE)
        new = report(85,NEXT)
        for data, date, policy in ((old,"2027-02-01","required"),(new,"2027-01-15","optional")):
            data["requirements"]["gre"] = [minimum(None,policy=policy)]
            data["requirements"]["deadlines"] = [{"applicable":True,"kind":"final","date":date,"url":URL,"quote":date}]
            data["requirements"]["scholarships"] = [{"applicable":True,"kind":"final","round":"Merit Award","date":date,"url":URL,"quote":date}]
        new["requirements"]["materials"] = [{"applicable":True,"policy":"required","name":"Research Statement","count":1,
                                            "url":URL,"quote":"One research statement required."}]
        changes=compare_snapshots(to_record(old),to_record(new))
        self.assertEqual({item["field"] for item in changes},{"gre","deadlines","scholarships","materials"})
        self.assertTrue(all("提前" in item["impact"] for item in changes if item["field"] in {"deadlines","scholarships"}))

    def test_five_states_joint_score_and_alternatives(self):
        rules=dict.fromkeys(FIELDS)
        rules["gpa"]=[minimum(3.5,scale=4,policy="preferred")]
        rules["gre"]=[minimum(None,policy="optional")]
        rules["toefl"]=[minimum(100),minimum(23,"speaking",30)]
        rules["ielts"]=[dict(minimum(7,scale=9),quote="TOEFL or IELTS Academic are accepted.")]
        profile=parse_profile({"gpa":3.3,"gpa_scale":4,"toefl":{"total":104,"speaking":22,"scale":120,"applicable":True},
                               "ielts":{"total":7.5,"applicable":True}})
        outcome=describe(compare(rules,profile,"2026-12-22"),rules,profile)
        statuses={row["field"]:row["status"] for row in outcome["rows"]}
        self.assertEqual(statuses["gpa"],"非强制要求")
        self.assertEqual(statuses["gre"],"非强制要求")
        self.assertEqual(statuses["toefl"],"不满足")
        self.assertEqual(statuses["language"],"满足")
        self.assertEqual(statuses["background"],"待确认")
        waiver=describe([{"field":"waiver","status":"信息不足","reason":"符合已核实的豁免申请条件，等待校方确认。"}],{},profile)
        self.assertEqual(waiver["overall"],"条件性满足")
        page={"id":"S1","url":URL,"text":"A minimum GPA of 3.5 is preferred. Other results are assessed case by case."}
        raw={"gpa":[{"source_id":"S1","quote":page["text"],"scope":"applicable","policy":"preferred","metric":"total","minimum":3.5}]}
        self.assertFalse(clean_rules(raw,[page])["gpa"][0]["applicable"])

    def test_accepted_alternative_prevents_unused_exam_from_blocking_language(self):
        rules=dict.fromkeys(FIELDS)
        rules["toefl"]=[minimum(100)]
        rules["ielts"]=[dict(minimum(7,scale=9),quote="TOEFL or IELTS Academic are accepted.")]
        profile=parse_profile({"ielts":{"total":7.5,"applicable":True}})
        decision=describe(compare(rules,profile,"2026-12-22"),rules,profile,alternatives=True)
        status={row["field"]:row for row in decision["rows"]}
        self.assertEqual(status["language"]["status"],"满足")
        self.assertEqual(status["toefl"]["status"],"非强制要求")
        self.assertNotIn("question",status["toefl"])
        self.assertEqual(status["toefl"]["official_threshold"],"100/120")

    def test_curriculum_merge_preserves_numeric_tuition_and_duration_fields(self):
        from part_b.admissions import apply_reviewed_rules
        from part_b.evidence_search import GATECH_ECE, PROGRAM_CURRICULA
        source,_,names=PROGRAM_CURRICULA[GATECH_ECE]
        rules=dict.fromkeys(FIELDS)
        rules["features"]=[{"feature":"duration","value":12}]
        apply_reviewed_rules(rules,{"program_id":GATECH_ECE},"2027 Fall",[{"url":source,"text":" ".join(names)}])
        self.assertTrue(any(row["feature"]=="duration" and row["value"]==12 for row in rules["features"]))
        self.assertTrue(any(row["value"]=="Digital Signal Processing" for row in rules["features"]))

    def test_audit_retries_incomplete_course_evidence_in_same_check(self):
        from part_b import admissions
        target=dict(TARGET,program_url=URL,verification="program_listing",domain="example.edu",degree="MS",field="Engineering")
        first={"id":"S1","url":URL,"text":"Master of Science in Engineering applications.","truncated":False}
        second={"id":"S2","url":"https://example.edu/engineering/courses","text":"Advanced Control Systems","truncated":False}
        third={"id":"S3","url":"https://example.edu/engineering/electives","text":"Machine Learning Systems. Signal Processing Methods.","truncated":False}
        traces=[([s["url"]],{"mode":"official_links","search_failed":False,"queries":[],"selected_by_topic":{"features":[s["url"]]}})
                for s in (second,third)]
        def feature(sid,title):
            return {"source_id":sid,"quote":title,"scope":"applicable","feature":"course","value":title}
        extracts=[{}, {"features":[feature("S2",second["text"])]},
                  {"features":[feature("S3","Machine Learning Systems"),feature("S3","Signal Processing Methods")]}]
        with patch.object(admissions,"configured",return_value=True), patch.object(admissions,"request_json",side_effect=extracts), \
             patch.object(admissions,"discover",side_effect=traces), patch.object(admissions,"retrieve_pages",side_effect=[([second],[]),([third],[])]):
            result=admissions.audit({"program_id":target["program_id"],"term":target["term"]},preloaded=([first],[]),program_override=target)
        self.assertEqual(len(result["followup"]["rounds"]),2)
        self.assertNotIn("features",result["followup"]["remaining_gaps"])
        self.assertEqual(len(result["requirements"]["features"]),3)

    def test_toefl_explicit_date_windows_keep_new_and_old_scales_separate(self):
        from part_b.admissions import compare_numeric, numeric_conflict
        old = "TOEFL iBT score of 90 for tests taken before January 21, 2026."
        new = "TOEFL iBT score of 4.5 for tests taken on or after January 21, 2026."
        page = {"id":"S1","url":URL,"text":old+" "+new}
        facts = [{"source_id":"S1","quote":quote,"metric":"total","policy":"required","scope":"applicable","minimum":minimum}
                 for quote,minimum in ((old,90),(new,4.5))]
        rules = clean_rules({"toefl":facts},[page])["toefl"]
        self.assertEqual([row["scale"] for row in rules],[120,6])
        self.assertFalse(numeric_conflict(rules))
        exam = parse_profile({"toefl":{"total":5,"scale":6,"test_date":"2026-01-21","applicable":True}})
        self.assertEqual(compare_numeric("toefl",rules,exam)[0],"满足")
        self.assertTrue(numeric_conflict(rules+[dict(rules[-1],minimum=5.5)]))

    def test_discovery_reserves_sources_for_courses_admission_prereqs_and_language(self):
        from part_b.evidence_search import discover
        courses="https://example.edu/graduate/curriculum/electives"
        prereq="https://example.edu/ms/admissions/academic-prerequisites"
        english="https://example.edu/grad/english-proficiency"
        pages=[{"url":URL,"links":{courses:"Degree curriculum and elective courses",prereq:"Admissions prerequisites",english:"Graduate English proficiency TOEFL IELTS"}}]
        with patch.dict("os.environ",{"TAVILY_API_KEY":"test-key"}), \
             patch("part_b.evidence_search.search_candidates",return_value=[{"url":"https://example.edu/graduate/apply"}]) as search:
            urls, trace=discover({"domain":"example.edu"},{"name":"Example MS","degree":"MS"},pages,{URL},
                                 dict(gpa="missing",toefl="missing",deadlines="missing",features="missing",prerequisites="missing"))
        self.assertIn(courses,trace["selected_by_topic"]["features"])
        self.assertIn(prereq,trace["selected_by_topic"]["prerequisites"])
        self.assertIn(english,trace["selected_by_topic"]["toefl"])
        self.assertEqual(len(set(urls)),len(urls))
        self.assertTrue(any("curriculum" in call.args[0] for call in search.call_args_list))

    def test_tavily_read_recovers_only_requested_official_sources(self):
        from part_b.admissions import retrieve_pages
        body="This is an official admission requirement. " * 12
        other="https://other.edu/unrelated/"
        unrequested="https://example.edu/unrequested/"
        response={"results":[{"url":link,"raw_content":body} for link in (URL,other,unrequested)]}
        with patch.dict("os.environ",{"TAVILY_API_KEY":"test-key"}), \
             patch("part_b.admissions.read_page",side_effect=OSError), \
             patch("part_a.retrieval.urlopen",return_value=io.BytesIO(json.dumps(response).encode())) as call:
            pages, failed=retrieve_pages({"domain":"example.edu"},[URL,other])
        self.assertEqual([page["url"] for page in pages],[URL])
        self.assertEqual(pages[0]["via"],"tavily")
        self.assertEqual(failed,[other])
        self.assertEqual(json.loads(call.call_args.args[0].data)["urls"],[URL])

    def test_deadline_scope_uses_delivery_heading_and_keeps_same_scope_conflict(self):
        from part_b.admissions import deadline_conflicts
        quotes = ("Apply by May 1, 2027 for Fall admission.", "Apply by August 1, 2027 for Fall admission.",
                  "Apply by May 2, 2027 for Fall admission.")
        page = dict(id="S1", url="https://example.edu/program", text=
                    "On-campus M.Eng. applications are open " + quotes[0] +
                    " Online M.Eng. applications are open " + quotes[1] +
                    " On-campus M.Eng. applications are open " + quotes[2])
        raw = {"deadlines":[dict(source_id="S1", quote=quote, date=day, kind="final", scope="applicable")
                             for quote,day in zip(quotes,("2027-05-01","2027-08-01","2027-05-02"))]}
        campus = clean_rules(raw,[page],{"name":"ECE MEng (on-campus)"})["deadlines"]
        online = clean_rules(raw,[page],{"name":"ECE MEng (online)"})["deadlines"]
        self.assertEqual([row["date"] for row in campus],["2027-05-01","2027-05-02"])
        self.assertEqual([row["date"] for row in online],["2027-08-01"])
        self.assertTrue(deadline_conflicts(campus))
        self.assertFalse(deadline_conflicts(online))

    def test_transcript_excludes_term_headers_and_matches_course_names_only(self):
        text = "\n".join([
            "2023 Fall | Programming courses", "Introduction to Programming", "Linear Algebra",
            "2024 Spring  Data Structures summary", "Object-Oriented Programming", "2024 Fall",
            "Data Structures", "2025 Fall", "27fall | Calculus", "Fall 2027", "2024—2025学年第二学期",
            "Department note | courses include programming", "FALL2027 Programming summary",
            "ECON220  Financial Markets  3  A", "CS101 | Programming Fundamentals | Methods and types",
        ])
        parsed = course_rows("transcript.txt", text.encode())
        self.assertEqual([row["title"] for row in parsed], [
            "Introduction to Programming", "Linear Algebra", "Object-Oriented Programming", "Data Structures",
            "Financial Markets", "Programming Fundamentals",
        ])
        self.assertEqual(parsed[-1]["description"], "Methods and types")
        csv_data = b"term,course_name,code,description\n2027 Fall,27Fall,,Programming summary\n2024 Fall,Financial Markets,ECON220,Markets\n"
        self.assertEqual([row["title"] for row in course_rows("records.csv", csv_data)], ["Financial Markets"])

    def test_transcript_course_table_imports_all_rows_and_marks_unfinished_courses(self):
        rows = [
            ("2023 Fall", "Calculus I", 4, "A-"), ("", "Introduction to Programming", 4, "A"), ("", "Linear Algebra", 3, "A"),
            ("2024 Spring", "Calculus II", 4, "B+"), ("", "Object-Oriented Programming", 3, "A-"), ("", "Electronic Circuits", 4, "B+"),
            ("2024 Fall", "Probability and Statistics", 3, "B+"), ("", "Data Structures", 3, "B+"), ("", "Digital Logic Design", 3, "A-"),
            ("2025 Spring", "Signals and Systems", 4, "B+"), ("", "Embedded Systems", 3, "A"), ("", "Communication Systems", 3, "B"),
            ("2025 Fall", "Digital Signal Processing", 3, "A"), ("", "Machine Learning", 3, "A-"),
            ("2026 Spring", "Computer Vision", 3, "A-"), ("", "Control Theory", 3, "B+"),
            ("2026 Fall", "Operating Systems", 3, "In Progress"), ("2027 Spring", "Optimization Methods", 3, "Planned"),
        ]
        for separator in ("    ", " | "):
            with self.subTest(separator=separator):
                lines = [separator.join(("Term", "Course", "Credits", "Grade"))]
                lines.extend(separator.join((term, title, str(credits), grade)) for term, title, credits, grade in rows)
                parsed = course_rows("mock_transcript.txt", "\n".join(lines).encode())
                self.assertEqual([row["title"] for row in parsed], [row[1] for row in rows])
                self.assertEqual([row["status"] for row in parsed], ["completed"] * 16 + ["in_progress", "planned"])

    def test_transcript_and_matrix_data_coverage(self):
        parsed=course_rows("transcript.csv",b"course_name,code,description\nLinear Algebra,MATH202,Matrices and vector spaces\nProbability,STAT201,Random variables")
        self.assertEqual(parsed[0]["description"],"Matrices and vector spaces")
        self.assertEqual(course_rows("records.txt",b"CS101 Programming Fundamentals | Methods and types")[0]["code"],"CS101")
        self.assertEqual(course_rows("records.txt",b"Academic transcript\nGPA 3.5\nTotal credits 120"),[])
        related = parse_profile({"coursework":"Matrix Methods","coursework_complete":True,
                                "course_descriptions":"Matrix Methods | Vector spaces and eigenvalues."})
        check = compare_prerequisites([{"name":"Linear Algebra","applicable":True}],related)
        self.assertEqual(check[0],"信息不足")
        self.assertIn("Matrix Methods",check[1])

        data=report(85,BASE)
        data["requirements"]["features"]=[
            {"feature":"course","value":"Medical Imaging","applicable":True},
            {"feature":"career","value":"Medical imaging specialist","applicable":True},
            {"feature":"tuition","value":35000,"currency":"USD","applicable":True},
        ]
        with closing(database()) as db:
            with db:
                id=remember(db,data)
                second=dict(data, target=dict(TARGET,program_id="other_msc",name="BME 2"))
                second["requirements"]=dict(data["requirements"],features=None)
                other=remember(db,second)
            projects=matrix(db,[other,id],{"career":"医学影像","interests":"医学影像","budget":40000,"currency":"HKD"})
        self.assertEqual(projects[0]["fit"]["score"],100)
        self.assertIsNone(projects[0]["fit"]["dimensions"]["学费预算"]["score"])
        self.assertIsNone(projects[1]["fit"]["score"])
