import io
import os
import unittest
import zipfile
from unittest.mock import patch
import test_integrated
from part_a.official_pages import evidence_excerpt
from part_b import admissions as a, evidence_search as search, deadline_recovery as dates
from benchmark.field_recovery import run, PROGRAM, URL
from audit_plan import make_plan
from document_text import decode_document
import workspace


class EvidenceRegression(unittest.TestCase):
    def test_synthetic(self):
        for key, excerpt, expected, actual, ok in run():
            with self.subTest(key=key):
                self.assertEqual(expected,actual)

    def test_two_gaps_separate_slots(self):
        with patch.dict(os.environ,TAVILY_API_KEY="fake"),patch.object(search,"search_candidates",return_value=[]):
            page=dict(links={URL+"/deadlines":"Application deadlines",URL+"/references":"References"})
            for second in (True,False):
                urls,trace=search.discover(PROGRAM,PROGRAM,[page],{URL},search.TOPICS,second_pass=second)
                self.assertIn(URL+'/deadlines',trace['selected_by_topic']['deadlines'])
                self.assertIn(URL+'/references',trace['selected_by_topic']['recommendations'])
                self.assertLessEqual(len(trace['queries']),5)

    def test_retry_includes_deadline(self):
        start=dict(id="S1",url=URL,text="Graduate application page",truncated=False)
        trace=dict(mode="official_links",queries=[],selected_by_topic={},search_failed=False)
        with patch.object(a,"configured",return_value=True),patch.object(a,"request_json",return_value={}),patch.object(a,"discover",side_effect=[([URL+"/more"],trace),([],trace)]) as d,patch.object(a,"retrieve_pages",return_value=([],[URL+"/more"])):
            report=a.audit({"program_id":"sample","term":"2027 Fall","profile":{}},program_override=PROGRAM,preloaded=([start],[]))
        self.assertIn("deadlines",d.call_args_list[1].args[4])
        self.assertIn("recommendations",report["followup"]["remaining_gaps"])

    def test_both_dates_scoped_and_not_schedulable(self):
        text="For 2027/28 Fall intake\nApplication Deadline\nNon-Local Applicants\n1 March 2027 (Round 2)\nLocal Applicants\n1 June 2027 (Round 3)"
        rules = a.clean_rules({},[])
        a.apply_reviewed_rules(rules,PROGRAM,"2027 Fall",[dict(url=URL,text=text)])
        self.assertEqual([x["category"] for x in rules["deadlines"]],["Non-Local Applicants","Local Applicants"])
        self.assertFalse(make_plan(dict(requirements=rules,target=PROGRAM))["dates"])

    def test_scope_and_catalog(self):
        p=a.get_program("uiuc_me_meng_fall_2027")
        self.assertFalse(dates.hints(p,"2028 Fall"))
        self.assertFalse(dates.hints(p,"2027 Spring"))
        self.assertTrue(dates.hints(p,"Fall 2027"))
        self.assertFalse(dates.recover(PROGRAM,"2027 Fall",[dict(url="https://other.edu",text="Fall 2027 application deadline: January 15, 2027")],a.delivery_modes))

    def test_prior_letter_not_lost_when_cv_read(self):
        old=dict(captured=1700000000,rules={"materials":[dict(name="推荐信",count=3,policy="required",url=URL,applicable=True)]})
        report=dict(unavailable_sources=[URL],requirements={"materials":[dict(name="CV",count=1,applicable=True)]})
        merged=workspace.preserve_unreachable_evidence(report,old)
        self.assertEqual(merged["requirements"]["materials"][1]["count"],3)
        self.assertIn("reviewed_on",merged["requirements"]["materials"][1])
        report["sources"]=[dict(url=URL)]
        self.assertEqual(len(workspace.preserve_unreachable_evidence(report,old)["requirements"]["materials"]),1)

    def test_long_page(self):
        text="a"*45000+"\nThree letters of recommendation are required."
        self.assertIn("Three letters of recommendation",evidence_excerpt(text))
        self.assertLessEqual(len(evidence_excerpt(text)),32000)

    def test_translated_material_label(self):
        quote="We require two referee reports."
        raw={"materials":[dict(source_id="S1",name="推荐信",quote=quote,scope="applicable",policy="required",count=7)]}
        rules=a.clean_rules(raw,[dict(id="S1",url=URL,text=quote)])
        self.assertEqual(rules["materials"][0]["count"],2)

    def test_intake_year_is_not_a_deadline_year(self):
        from datetime import date
        self.assertFalse(a.has_date("December 15 for Fall 2027",date(2027,12,15)))
        self.assertTrue(a.has_date("December 15, 2026 for Fall 2027",date(2026,12,15)))

    def test_table_and_optional_submission(self):
        row=a.letters.live_clauses(PROGRAM,[dict(url=URL,text="Letters of Recommendation\n3")])
        self.assertEqual(row[0]["count"],3)
        self.assertFalse(a.letters.live_clauses(PROGRAM,[dict(url=URL,text="You may submit two letters of recommendation.")]))

    def test_docx(self):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,"w") as z:
            z.writestr("word/document.xml",'<w:document xmlns:w="urn:test"><w:body><w:p><w:r><w:t>Year 2</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:t>Calculus</w:t></w:tc><w:tc><w:t>A</w:t></w:tc></w:tr></w:tbl></w:body></w:document>')
        self.assertEqual(decode_document("sample.docx",stream.getvalue()),"Year 2\nCalculus | A")
        with self.assertRaises(ValueError):
            decode_document("bad.docx",b"unreadable")
