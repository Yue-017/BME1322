import json
import sqlite3
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
import test_integrated

import decision_store
import audit_plan
import workspace

URL="https://gradschool.duke.edu/academics/programs-degrees/biomedical-engineering-ms/"
PID="duke_bme_fall_2027"


def audit_record(project, minimum=3.2, deadline="2027-02-01"):
    return {"target":{"program_id":PID,"term":project["term"],"name":project["name"],"url":URL},
            "requirements":{
                "gpa":[{"metric":"total","minimum":minimum,"scale":4,"policy":"required","applicable":True,
                        "url":URL,"quote":"GPA requirement"}],
                "materials":[{"name":"Letters of Recommendation","count":3,"policy":"required","applicable":True,"url":URL,"quote":"Three letters of recommendation are required."}],
                "deadlines":[{"kind":"final","date":deadline,"applicable":True,"url":URL,"quote":"Final deadline"}],
            },"results":[],"profile":{},"source_signatures":{}}


def create_db():
    db=sqlite3.connect(":memory:")
    db.execute("CREATE TABLE progress (program_id TEXT,item_id TEXT,count INTEGER,PRIMARY KEY(program_id,item_id))")
    audit_plan.initialize(db)
    decision_store.initialize(db)
    workspace.initialize(db)
    return db


class WorkspaceFlow(unittest.TestCase):
    def test_candidate_profile_plan_calendar_risk_and_outcome(self):
        with closing(create_db()) as db, db:
            workspace.save_profile(db,{"gpa":3.1,"gpa_scale":4})
            project=workspace.shortlist(db,PID,"2027 Fall")
            response=audit_record(project)
            response["snapshot_id"]=project["id"]
            workspace.commit_recheck(db,response)
            state=workspace.state(db)
            self.assertEqual(state["projects"][0]["stage"],"candidate")
            self.assertEqual(state["tasks"],[])
            def gpa():
                return next(x["status"] for x in workspace.state(db)["projects"][0]["decision"]["rows"] if x["field"]=="gpa")
            self.assertEqual(gpa(),"不满足")
            workspace.save_profile(db,{"gpa":3.5,"gpa_scale":4})
            self.assertEqual(gpa(),"满足")
            with self.assertRaises(ValueError):
                workspace.transition(db,project["id"],"planned")
            workspace.transition(db,project["id"],"planned",confirmed=True)
            state=workspace.state(db)
            recommendation=next(t for t in state["tasks"] if t["title"]=="推荐信 1")
            deadline=next(t for t in state["tasks"] if t["kind"]=="deadline")
            self.assertTrue(deadline["blocked"])
            with self.assertRaises(ValueError):
                workspace.change_task(db,{"id":deadline["id"],"status":"done"})
            workspace.change_task(db,{"id":recommendation["id"],"count":1})
            for task in state["tasks"]:
                if task["kind"] == "material" and task["id"] != recommendation["id"]:
                    workspace.change_task(db,{"id":task["id"],"status":"done"})
            workspace.change_task(db,{"id":deadline["id"],"due":"2027-01-25","priority":"low"})
            changed=audit_record(project,3.8,"2027-01-30")
            changed["requirements"]["materials"][0]["count"]=4
            changed["requirements"]["materials"][0]["quote"]="Four letters of recommendation are required."
            changed["snapshot_id"]=project["id"]
            workspace.commit_recheck(db,changed)
            final=workspace.state(db)
            by_id={t["id"]:t for t in final["tasks"]}
            self.assertEqual((by_id[recommendation["id"]]["status"],by_id[recommendation["id"]]["count"]),("done",1))
            self.assertIn("官网",by_id[recommendation["id"]]["risk"])
            self.assertEqual((by_id[deadline["id"]]["due"],by_id[deadline["id"]]["priority"]),("2027-01-25","low"))
            self.assertTrue(by_id[deadline["id"]]["blocked"])
            self.assertEqual(by_id[project["id"]+":material:recommendations:4"]["status"],"open")
            self.assertEqual(gpa(),"不满足")
            workspace.transition(db,project["id"],"submitted",confirmed=True)
            workspace.transition(db,project["id"],"decided",confirmed=True,outcome="候补")
            self.assertEqual(workspace.state(db)["projects"][0]["result"],"候补")

    def test_legacy_import_and_agent_do_not_write_before_confirmation(self):
        with closing(create_db()) as db,db:
            legacy={"profile":{"college":"Fixture University","gpa":"3.8/4"},"tasks":[{"text":"完成旧材料","done":True}],
                    "events":[{"title":"手动日期","date":"2027-01-15"}]}
            workspace.migrate(db,legacy)
            workspace.migrate(db,legacy)
            state=workspace.state(db)
            self.assertEqual(state["profile"]["institution"],"Fixture University")
            self.assertEqual((state["profile"]["gpa"],state["profile"]["gpa_scale"]),(3.8,4))
            self.assertEqual(len(state["tasks"]),2)
            self.assertEqual(state["tasks"][0]["status"],"done")
            action=workspace.agent(db,{"question":"新增待办：复核推荐信 2027-01-20"})
            self.assertEqual(action["proposal"]["due"],"2027-01-20")
            self.assertEqual(len(workspace.state(db)["tasks"]),2)
            task=workspace.register_task(db,action["proposal"])
            move=workspace.agent(db,{"question":"调整日期 复核推荐信 2027-01-22"})
            self.assertEqual(move["proposal"].get("id"),task["id"])
            self.assertEqual(workspace.state(db)["tasks"][-1]["due"],"2027-01-20")
            workspace.change_task(db,move["proposal"])
            self.assertEqual(workspace.state(db)["tasks"][-1]["due"],"2027-01-22")

    def test_http_workspace_lifecycle_uses_one_cookie_and_shared_tasks(self):
        from test_integrated import app
        def fixture(db,id):
            project=workspace.project_for(db,id)
            return dict(audit_record(project),snapshot_id=id)
        with TemporaryDirectory() as folder, patch.object(app,"DB",Path(folder)/"test.sqlite3"), \
                patch.object(workspace,"recheck",side_effect=fixture):
            with app.ThreadingHTTPServer(("127.0.0.1",0),app.Handler) as server:
                worker=Thread(target=server.serve_forever,daemon=True)
                worker.start()
                try:
                    with closing(HTTPConnection("127.0.0.1",server.server_port,timeout=5)) as client:
                        client.request("GET","/")
                        first=client.getresponse()
                        cookie=first.getheader("Set-Cookie").split(";",1)[0]
                        first.read()
                        def request(suffix, body=None, status=200):
                            headers={"Cookie":cookie}
                            if body is not None:
                                headers["Content-Type"]="application/json"
                            client.request("POST" if body is not None else "GET","/api/workspace"+suffix,
                                           json.dumps(body) if body is not None else None, headers)
                            response=client.getresponse()
                            value=json.load(response)
                            self.assertEqual(response.status,status,value)
                            return value
                        request("/migrate", {})
                        request("/profile",{"gpa":3.4,"gpa_scale":4})
                        client.request("POST","/api/materials",b"course_name,code,description\nLinear Algebra,MATH202,Vector spaces",
                                       {"Cookie":cookie,"Content-Type":"application/octet-stream",
                                        "X-Filename":"transcript.csv","X-Material-Type":"transcript"})
                        uploaded=client.getresponse()
                        material=json.load(uploaded)
                        self.assertEqual(uploaded.status,201)
                        client.request("POST","/api/course-document",json.dumps({"id":material["id"]}),
                                       {"Cookie":cookie,"Content-Type":"application/json"})
                        extracted=client.getresponse()
                        courses=json.load(extracted)["courses"]
                        self.assertEqual(extracted.status,200)
                        self.assertEqual(courses[0]["title"],"Linear Algebra")
                        request("/courses",{"coursework":courses[0]["title"],"course_descriptions":"Linear Algebra | Vector spaces"})
                        self.assertEqual(request("")["profile"]["coursework"],"Linear Algebra")
                        self.assertEqual(request("")["profile"]["gpa"],3.4)
                        p=request("/project",{"program_id":PID,"term":"2027 Fall"})
                        request("/check",{"id":p["id"]})
                        self.assertEqual(request("")["tasks"],[])
                        recommendation=request("/agent",{"question":"加入正式申请","project":p["id"]})
                        self.assertEqual(recommendation["proposal"]["action"],"plan")
                        self.assertEqual(request("")["projects"][0]["stage"],"candidate")
                        request("/transition",{"id":p["id"],"stage":"planned","confirmed":True})
                        planned=request("")
                        task=next(t for t in planned["tasks"] if t["title"]=="推荐信 1")
                        request("/task",{"id":task["id"],"count":1,"due":"2027-01-20"})
                        updated=request("")
                        same=next(t for t in updated["tasks"] if t["id"]==task["id"])
                        self.assertEqual((same["due"],same["status"]),("2027-01-20","done"))
                        self.assertGreater(updated["version"],planned["version"])
                finally:
                    server.shutdown()
                    worker.join()

    def test_transcript_terms_are_removed_from_saved_profile_and_imports(self):
        with closing(create_db()) as db:
            old = {"coursework":"2023 Fall\nLinear Algebra\n2024 Spring\nData Structures",
                   "course_descriptions":"2023 Fall | Programming summary\nLinear Algebra | Eigenvalues",
                   "interests":"Fall 2027 application"}
            db.execute("INSERT INTO workspace_profile VALUES (1,?)",(workspace.dump(old),))
            repaired=workspace.state(db)["profile"]
            self.assertEqual(repaired["coursework"],"Linear Algebra\nData Structures")
            self.assertEqual(repaired["course_descriptions"],"Linear Algebra | Eigenvalues")
            self.assertEqual(repaired["interests"],old["interests"])
            updated=workspace.upload_courses(db,{"coursework":"27fall\nMachine Learning"})
            self.assertEqual(updated["coursework"],"Linear Algebra\nData Structures\nMachine Learning")

    def test_ece_old_plan_recovers_verified_checklist_without_model(self):
        with closing(create_db()) as db:
            workspace.save_profile(db,{"gpa":3.5,"gpa_scale":4})
            ucsd=workspace.shortlist(db,"ucsd_ece_ms_fall_2027","2027 Fall")
            uiuc=workspace.shortlist(db,"uiuc_ece_meng_fall_2027","2027 Fall")
            ucsd["stage"]="planned"
            workspace.put_project(db,ucsd)
            workspace.put_task(db,workspace.empty_task(ucsd["id"]+":verify-materials",ucsd["id"],"risk","核实官方材料清单"))
            data=workspace.state(db)
            tasks=[task for task in data["tasks"] if task["project"] == ucsd["id"]]
            self.assertEqual(sorted(task["title"] for task in tasks if task["title"].startswith("推荐信")),["推荐信 1","推荐信 2","推荐信 3"])
            self.assertFalse(any(task["title"]=="核实官方材料清单" for task in tasks))
            self.assertFalse(any(task["project"]==uiuc["id"] for task in data["tasks"]))
            candidate=next(project for project in data["projects"] if project["id"]==uiuc["id"])
            official={item["key"]:item for item in candidate["official_materials"]}
            for key in ("sop","resume"):
                self.assertEqual(official[key]["policy"],"required")
                self.assertTrue(official[key]["url"])
            compared=decision_store.matrix(db,[ucsd["id"],uiuc["id"]],{})
            for item in compared:
                self.assertEqual(item["recommendations"][0]["count"],3)
                decisions={row["field"]:row["status"] for row in item["decision"]["rows"]}
                self.assertEqual(decisions["gpa"],"满足")
                self.assertEqual(decisions["gre"],"非强制要求")
            workspace.transition(db,uiuc["id"],"planned",confirmed=True)
            after=workspace.state(db)
            self.assertEqual([task["due"] for task in after["tasks"] if task["project"]==uiuc["id"] and task["kind"]=="deadline"], ["2027-05-01"])
            self.assertFalse(any(task["id"]==uiuc["id"]+":verify-date" for task in after["tasks"]))
            corrected=next(project for project in after["projects"] if project["id"]==uiuc["id"])
            self.assertFalse(corrected["date_conflict"])
            self.assertEqual([row["date"] for row in corrected["official_dates"]], ["2027-05-01"])
            failure=workspace.commit_recheck(db,{"snapshot_id":uiuc["id"],"sources":[],"requirements":{},
                                                 "unavailable_sources":[corrected["url"]]})
            self.assertTrue(failure["audit_failure"]["unavailable"])
            self.assertEqual(failure["official_dates"],corrected["official_dates"])
            sop_id=uiuc["id"]+":material:sop"
            workspace.change_task(db,{"id":sop_id,"status":"done"})
            refreshed=workspace.state(db)
            tasks={task["id"]:task for task in refreshed["tasks"]}
            self.assertEqual(tasks[sop_id]["status"],"done")
            self.assertEqual(tasks[ucsd["id"]+":material:sop"]["status"],"open")
            self.assertEqual(tasks[uiuc["id"]+":material:resume"]["status"],"open")

    def test_robotics_and_bme_use_their_own_language_rules(self):
        with closing(create_db()) as db:
            gatech=workspace.shortlist(db,"gatech_robotics_ms_fall_2027","2027 Fall")
            michigan=workspace.shortlist(db,"umich_bme_fall_2027","2027 Fall")
            def by_field(project):
                return {row["field"]:row for row in workspace.project_for(db,project["id"])["decision"]["rows"]}

            self.assertEqual(by_field(gatech)["ielts"]["display_status"],"待补个人成绩资料")
            workspace.save_profile(db,{"submission_date":"2026-12-22","ielts":{"total":7,"version":"academic_center",
                "test_date":"2026-10-15","reading":7,"listening":7,"speaking":7}})
            self.assertIn("写作（最低 5.5）",by_field(gatech)["ielts"]["reason"])
            self.assertEqual(by_field(michigan)["language"]["status"],"满足")
            workspace.save_profile(db,{"submission_date":"2026-12-22","ielts":{"total":7,"version":"academic_center",
                "test_date":"2026-10-15","reading":7,"listening":7,"speaking":7,"writing":5.5}})
            self.assertEqual(by_field(gatech)["language"]["status"],"满足")
            workspace.save_profile(db,{"submission_date":"2026-12-22","toefl":{"total":4.5,"scale":6,"version":"ibt_center",
                "test_date":"2026-10-15","reading":4,"listening":4,"speaking":3,"writing":4}})
            self.assertEqual(by_field(gatech)["toefl"]["status"],"不满足")
            self.assertIn("口语",by_field(gatech)["toefl"]["reason"])
            self.assertEqual(by_field(michigan)["language"]["status"],"满足")

    def test_gatech_ece_uses_scale_specific_sections_and_advisory_coursework(self):
        with closing(create_db()) as db:
            profile={"submission_date":"2026-12-23","major":"Electrical Engineering",
                     "toefl":{"total":5.5,"scale":6,"version":"ibt_center","test_date":"2026-08-20",
                              "reading":4,"listening":4,"writing":4,"speaking":3.5}}
            workspace.save_profile(db,profile)
            project=workspace.shortlist(db,"gatech_ece_ms_fall_2027","2027 Fall")
            rows={row["field"]:row for row in project["decision"]["rows"]}
            self.assertEqual(rows["language"]["status"],"满足")
            self.assertEqual(rows["prerequisites"]["status"],"非强制要求")
            self.assertIn("非 EE/CE",rows["prerequisites"]["reason"])
            self.assertIn("4.5/6",rows["toefl"]["official_threshold"])
            self.assertEqual(rows["ielts"]["status"],"非强制要求")
            workspace.save_profile(db,{**profile,"toefl":{**profile["toefl"],"speaking":3}})
            again={row["field"]:row for row in workspace.project_for(db,project["id"])["decision"]["rows"]}
            self.assertEqual(again["toefl"]["status"],"不满足")
            self.assertIn("口语",again["toefl"]["reason"])

    def test_partial_failed_fetch_keeps_only_previous_evidence_from_unread_sources(self):
        prior = {"rules":{"features":[{"url":"https://example.edu/courses/","applicable":True}],
                          "materials":[{"url":"https://example.edu/admissions/","applicable":True}]}}
        report = {"requirements":{"features":None,"materials":None},
                  "unavailable_sources":["https://example.edu/courses","https://example.edu/admissions"],
                  "sources":[{"url":"https://example.edu/admissions/"}]}
        merged=workspace.preserve_unreachable_evidence(report,prior)
        self.assertTrue(merged["requirements"]["features"])
        self.assertIsNone(merged["requirements"]["materials"])
        self.assertEqual(merged["followup"]["retained_fields"],["features"])

    def test_michigan_bme_comparison_and_plan_use_official_curriculum_and_three_letters(self):
        with closing(create_db()) as db:
            workspace.save_profile(db,{"interests":"Digital Signal Processing","coursework":"Digital Signal Processing"})
            project=workspace.shortlist(db,"umich_bme_fall_2027","2027 Fall")
            state=workspace.state(db)
            candidate=state["projects"][0]
            self.assertFalse(state["tasks"])
            self.assertEqual(candidate["course_fit"]["course_background"]["related"],["Digital Signal Processing"])
            self.assertEqual(candidate["course_fit"]["dimensions"]["课程与兴趣"]["score"],100)
            self.assertEqual([m["count"] for m in candidate["official_materials"] if m["key"]=="recommendations"],[3])
            compared=decision_store.matrix(db,[project["id"]],{})[0]
            self.assertEqual([item["count"] for item in compared["recommendations"]],[3])
            workspace.transition(db,project["id"],"planned",confirmed=True)
            self.assertEqual([t["title"] for t in workspace.state(db)["tasks"] if t["title"].startswith("推荐信")],
                             ["推荐信 1","推荐信 2","推荐信 3"])

    def test_jhu_bme_keeps_language_reference_scores_and_course_preparation_advisory(self):
        with closing(create_db()) as db:
            workspace.save_profile(db,{"submission_date":"2026-12-23",
                "toefl":{"total":5.5,"scale":6,"version":"ibt_center","test_date":"2026-08-20"},
                "interests":"Biomedical Data Science", "coursework":"Machine Learning"})
            project=workspace.shortlist(db,"jhu_bme_fall_2027","2027 Fall")
            rows={row["field"]:row for row in project["decision"]["rows"]}
            self.assertEqual(rows["toefl"]["status"],"条件性满足")
            self.assertEqual(rows["toefl"]["threshold_label"],"官网推荐分数")
            self.assertEqual(rows["prerequisites"]["status"],"非强制要求")
            self.assertTrue(rows["prerequisites"]["course_evidence"])
            self.assertEqual(project["course_fit"]["course_background"]["related"],["Machine Learning"])
            self.assertIn("masters-focus-areas-courses",project["course_fit"]["course_background"]["evidence"][0]["url"])

    def test_nus_me_retains_verified_language_when_school_pages_are_unavailable(self):
        with closing(create_db()) as db:
            workspace.save_profile(db,{"submission_date":"2026-12-22",
                "toefl":{"total":5.5,"scale":6,"version":"ibt_center","test_date":"2026-09-18"}})
            project=workspace.shortlist(db,"nus_me_fall_2027","2027 Fall")
            fallback=workspace.commit_recheck(db,{"snapshot_id":project["id"],"sources":[],"requirements":{},
                                                   "unavailable_sources":[project["url"]]})
            self.assertTrue(fallback["audit"]["reviewed"])
            rows={row["field"]:row for row in fallback["decision"]["rows"]}
            self.assertEqual(rows["language"]["status"],"满足")
            self.assertIn("4.5/6",rows["toefl"]["official_threshold"])
            self.assertEqual(rows["ielts"]["official_threshold"],"6/9")
            self.assertEqual(rows["ielts"]["status"],"非强制要求")

    def test_ece_language_comparison_reports_tier_and_course_sources(self):
        with closing(create_db()) as db:
            with db:
                workspace.save_profile(db,{"gpa":3.5,"gpa_scale":4,"interests":"集成电路",
                    "toefl":{"total":101,"scale":120,"test_date":"2026-01-18","version":"ibt_center"},
                    "ielts":{"total":7,"test_date":"2026-09-03","version":"academic_center"}})
                uc=workspace.shortlist(db,"ucsd_ece_ms_fall_2027","2027 Fall")
                ui=workspace.shortlist(db,"uiuc_ece_meng_fall_2027","2027 Fall")
            # Compare against the same planning date regardless of the day the suite runs.
            class FrozenDate:
                @staticmethod
                def today():
                    from datetime import date
                    return date(2026,12,22)
            with patch.object(workspace,"date",FrozenDate), db:
                workspace.evaluate(db,uc)
                workspace.evaluate(db,ui)
            rows=decision_store.matrix(db,[uc["id"],ui["id"]],{"interests":"集成电路"})
            by_program={row["target"]["program_id"]:row for row in rows}
            a={item["field"]:item for item in by_program[uc["program_id"]]["decision"]["rows"]}
            b={item["field"]:item for item in by_program[ui["program_id"]]["decision"]["rows"]}
            self.assertEqual(a["toefl"]["status"],"满足")
            self.assertEqual(a["ielts"]["status"],"满足")
            self.assertEqual(b["toefl"]["status"],"条件性满足")
            self.assertEqual(b["ielts"]["status"],"条件性满足")
            self.assertIn("Limited Status", b["ielts"]["reason"])
            self.assertEqual(b["language"]["status"],"条件性满足")
            basis=by_program[ui["program_id"]]["fit"]["dimensions"]["课程与兴趣"]["evidence"]
            self.assertTrue(any("Digital IC Design" in item["text"] and "illinois.edu" in item["url"] for item in basis))

    def test_regional_reviewed_sources_remain_explicit_and_live_evidence_takes_precedence(self):
        regional = ("polyu_bme_fall_2027","polyu_bmi_fall_2027","polyu_ece_fall_2027","nus_bme_fall_2027")
        class FrozenDate:
            @staticmethod
            def today():
                from datetime import date
                return date(2026,12,22)
        with closing(create_db()) as db, patch.object(workspace,"date",FrozenDate):
            with db:
                workspace.save_profile(db,{"ielts":{"total":6,"version":"academic_center",
                    "test_date":"2026-09-20","single_sitting":True}})
                for pid in regional:
                    workspace.shortlist(db,pid,"2027 Fall")
            state=workspace.state(db)
            for project in state["projects"]:
                result=next(row for row in project["decision"]["rows"] if row["field"]=="ielts")
                self.assertEqual(result["status"],"满足")
                self.assertIn("沿用官网复核记录",result["evidence_status"])
                self.assertIn("本轮未从实时正文核实完整条款",result["evidence_status"])
                self.assertTrue(result["sources"])
            self.assertEqual(state["tasks"],[])
            from ece_evidence import effective
            record={"language":{"name":"nus"},"rules":{"ielts":[{"minimum":6.5}]}}
            enriched = effective(state["projects"][-1],record)
            self.assertEqual(enriched["language"],record["language"])
            self.assertEqual(enriched["rules"]["ielts"],record["rules"]["ielts"])
            self.assertTrue(any("BN5212" in row["value"] for row in enriched["rules"]["features"]))

    def test_existing_recommendation_aggregate_migrates_to_numbered_tasks(self):
        with closing(create_db()) as db:
            project=workspace.shortlist(db,"ucsd_ece_ms_fall_2027","2027 Fall")
            id=project["id"]+":material:recommendations"
            parent=workspace.empty_task(id,project["id"],"material","推荐信","2027-01-03",total=3,priority="high")
            parent.update(count=2,manual_date=True,manual_priority=True)
            workspace.put_task(db,parent)
            dependency=workspace.empty_task("deadline",project["id"],"deadline","截止","2027-01-06",dependencies=[id])
            workspace.put_task(db,dependency)
            data=workspace.state(db)
            tasks=[task for task in data["tasks"] if task["kind"]=="material"]
            self.assertEqual(len(tasks),3)
            self.assertEqual([task["status"] for task in tasks],["done","done","open"])
            self.assertTrue(all(task["due"]=="2027-01-03" and task["manual_date"] for task in tasks))
            self.assertEqual(workspace.load(db,"workspace_tasks","deadline")["dependencies"],[task["id"] for task in tasks])
            self.assertTrue(workspace.load(db,"workspace_tasks",id)["archived"])
            self.assertEqual(len(workspace.state(db)["tasks"]),4)

    def test_external_candidate_limited_to_official_university_sources(self):
        with closing(create_db()) as db,db:
            with self.assertRaises(ValueError):
                workspace.shortlist_url(db,{"url":"https://example.com/program","name":"Fake","term":"2027 Fall"})
            candidate=workspace.shortlist_url(db,{"url":"https://bme.duke.edu/academics/masters/ms-bme/","name":"Duke BME MS","term":"2027 Fall"})
            self.assertEqual(candidate["stage"],"candidate")
            self.assertEqual(workspace.state(db)["tasks"],[])
