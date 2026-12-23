import json
import sys
import unittest
from collections import Counter
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "part_c"))
import app
from part_a.retrieval import list_programs
from part_b import admissions
from part_a.official_pages import official_url
from part_b.recommend import recommend


class IntegratedProject(unittest.TestCase):
    def test_same_schema_and_us_replay(self):
        us = list_programs(include_regional=False)
        records = list_programs()
        self.assertEqual(len(us), 250)
        self.assertEqual(sum("audit" in record for record in us), 55)
        self.assertEqual(len(records), 272)
        self.assertEqual(len({p["program_id"] for p in records}), len(records))
        regional = records[250:]
        self.assertEqual(Counter("Singapore" if row["domain"].endswith(".sg") else "Hong Kong" for row in regional),
                         {"Hong Kong":13, "Singapore":9})
        self.assertEqual(len({row["domain"] for row in regional}), 8)
        self.assertTrue(all(row["verification"] != "ipeds_completions" for row in regional))
        for record in regional:
            self.assertTrue(official_url(record["program_url"], record["domain"]))
            self.assertIn("checked", record["audit"])
            self.assertTrue(all(official_url(item["evidence"]["url"], record["domain"]) for item in record["deadlines"]))
        self.assertIsNone(next(r for r in regional if r["program_id"] == "ntu_bme_fall_2027")["deadline"])
        self.assertIsNone(next(r for r in regional if r["program_id"] == "hkust_me_fall_2027")["deadline"])

    def test_regional_recommendation_and_language_inputs(self):
        with patch("part_b.recommend.search_candidates", return_value=[]) as search:
            choices = recommend({"profile":{"major":"机器人"},"question":"推荐新加坡机器人项目"},"2026-12-22")
        self.assertIn("nus_robotics_fall_2027",choices["ids"])
        self.assertTrue(all(key.startswith(("nus_", "ntu_", "sutd_")) for key in choices["ids"]))
        self.assertTrue(all(domain.endswith(".sg") for domain in search.call_args.args[1]))
        fixture = json.loads((ROOT / "tests/fixtures/applicant_profiles.json").read_text("utf-8"))
        self.assertEqual(len(fixture["cases"]),12)
        for case in fixture["cases"]:
            self.assertEqual(admissions.parse_profile(case["payload"]["profile"])["gpa_scale"],4)
        with self.assertRaises(ValueError):
            admissions.parse_profile({"toefl":{"scale":6,"total":95}})

    def test_existing_and_advanced_routes_attach_to_separate_devices(self):
        report={
            "target":{"program_id":"nus_bme_fall_2027","name":"NUS BME","term":"2027 Fall"},
            "requirements":{
                "materials":[{"name":"Transcripts","policy":"required","count":None,"applicable":True,
                              "url":"https://cde.nus.edu.sg/bme/admission/","quote":"Transcripts required."}],
                "deadlines":[{"date":"2027-02-28","kind":"final","applicable":True,
                              "url":"https://cde.nus.edu.sg/bme/admission/","quote":"28 Feb 2027"}],
            }
        }
        with TemporaryDirectory() as directory, patch.object(app,"DB",Path(directory)/"run.sqlite3"), \
                patch.object(app,"audit",return_value=report):
            with app.ThreadingHTTPServer(("127.0.0.1",0),app.Handler) as server:
                worker=Thread(target=server.serve_forever,daemon=True)
                worker.start()
                try:
                    with closing(HTTPConnection("127.0.0.1",server.server_port,timeout=5)) as client:
                        def get(path, cookie=None, data=None):
                            headers={"Cookie":cookie} if cookie else {}
                            if data is not None:
                                headers["Content-Type"]="application/json"
                            client.request("POST" if data is not None else "GET",path,json.dumps(data) if data is not None else None,headers)
                            response=client.getresponse()
                            return response.status,response.getheader("Set-Cookie"),response.read()
                        self.assertEqual(get("/health")[0],200)
                        self.assertEqual(get("/api/audit-plans")[0],403)
                        status,value,page=get("/")
                        self.assertEqual(status,200)
                        self.assertIn(b'id="targets"',page)
                        cookie=value.split(";",1)[0]
                        status,_,_=get("/audit")
                        self.assertEqual(status,303)
                        status,second,page=get("/")
                        self.assertEqual(status,200)
                        self.assertIn(b'workspace.js',page)
                        second=second.split(";",1)[0]
                        self.assertEqual(len(json.loads(get("/api/audit/catalog",cookie)[2])["programs"]),272)
                        response=json.loads(get("/api/audit",cookie,{})[2])
                        preview=response["plan_preview"]["id"]
                        self.assertEqual(get("/api/audit-plans",second,{"preview_id":preview})[0],400)
                        self.assertEqual(get("/api/audit-plans",cookie,{"preview_id":preview})[0],200)
                        events=json.loads(get("/api/audit-plans",cookie)[2])["events"]
                        self.assertEqual(events[0]["date"],"2027-02-28")
                        self.assertEqual(json.loads(get("/api/audit-plans",second)[2])["plans"],[])
                        self.assertEqual(get("/?section=calendar",cookie)[0],200)
                finally:
                    server.shutdown()
                    worker.join()

