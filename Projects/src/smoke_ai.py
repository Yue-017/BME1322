"""Exercise the original tabs against an isolated unified workspace."""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
import io

from playwright.sync_api import sync_playwright

sys.path.insert(0,"src/part_c")
import app
import workspace

def public_report(db,id):
    project=workspace.project_for(db,id)
    source=project["url"]
    return {
        "snapshot_id":id,"target":{"program_id":project["program_id"],"name":project["name"],
                                    "term":project["term"],"url":source},
        "profile":workspace.profile(db),"results":[],"source_signatures":{},
        "requirements":{
            "gpa":[{"applicable":True,"policy":"required","scale":4,"metric":"total","minimum":3.2,"quote":"Minimum GPA 3.2","url":source}],
            "materials":[{"applicable":True,"policy":"required","count":3,"name":"Letters of Recommendation","quote":"Letters required","url":source}],
            "deadlines":[{"applicable":True,"kind":"final","date":"2027-02-01","quote":"Final deadline","url":source}],
        },
    }

def review_response(req, timeout):
    context=json.loads(json.loads(req.data)["messages"][1]["content"])
    assert "draft" in context
    return io.BytesIO(b'{"choices":[{"message":{"content":"**reviewed**"}}]}')

with TemporaryDirectory() as temp, patch.object(app,"DB",Path(temp)/"test.sqlite3"), \
        patch.object(workspace,"recheck",side_effect=public_report), \
        patch("part_b.advisor.urlopen",side_effect=review_response), \
        patch.dict(os.environ,{"DEEPSEEK_API_KEY":"test-only","TAVILY_API_KEY":""}), sync_playwright() as engine:
    with app.ThreadingHTTPServer(("127.0.0.1",0),app.Handler) as server:
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        base=f"http://127.0.0.1:{server.server_port}"
        browser=engine.chromium.launch(channel="msedge")
        try:
            page=browser.new_page()
            page.set_default_timeout(6000)
            page.goto(base+"/?section=form")
            page.wait_for_load_state("networkidle")
            page.fill('[name=college]',"Fixture University")
            page.fill('[name=major]',"Biomedical Engineering")
            page.fill('[name=gpa]',"3.5")
            page.fill('[name=scale]',"4")
            page.click("#profileForm button.primary")
            page.locator("#profileView .profileline").filter(has_text="Fixture University").wait_for()
            page.locator('[data-page=chat]').click()
            page.fill("#chatForm input","推荐生物医学工程 MS")
            page.click("#chatForm button")
            page.wait_for_function("state.messages.at(-1)?.ids?.length>0")
            assert page.locator("#chatlog button").count()>0
            page.locator('[data-page=search]').click()
            page.fill("#catalogFilter","duke_bme_fall_2027")
            page.wait_for_function("catalogPrograms.length>0")
            page.evaluate("addGoal(catalogPrograms.find(x=>x.program_id==='duke_bme_fall_2027'),'2027 Fall')")
            page.get_by_text("候选项目已评估，尚未生成待办。").wait_for()
            page.locator('[data-page=tasks]').click()
            assert page.get_by_text("暂无任务。",exact=False).is_visible()
            page.locator('[data-page=advice]').click()
            page.once("dialog",lambda dialog:dialog.accept())
            page.get_by_role("button",name="确认加入正式申请",exact=True).click()
            page.get_by_role("button",name="标记已提交",exact=True).wait_for()
            page.locator('[data-page=tasks]').click()
            recommendation=page.get_by_role("checkbox",name="完成 推荐信 1",exact=True)
            recommendation.check()
            page.wait_for_function("fetch('/api/workspace').then(x=>x.json()).then(x=>x.tasks.some(t=>t.title==='推荐信 1'&&t.status==='done'))")
            page.reload()
            page.locator('[data-page=calendar]').click()
            page.locator("#calendar").get_by_text("最终轮",exact=False).first.wait_for()
            page.locator('[data-page=materials]').click()
            page.fill("#draft","Example draft for clinical imaging research.")
            page.click("#review")
            page.locator("#feedback").filter(has_text="reviewed").wait_for()
            page.evaluate("""async()=>{const r=await fetch('/api/materials',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Filename':'test.txt','X-Material-Type':'cv'},body:'test'});if(!r.ok)throw Error('upload failed')}""")
            assert page.evaluate("async()=> (await postLocal('read-draft',{id:1})).text")=="test"
            other=browser.new_page()
            other.goto(base+"/")
            assert other.evaluate("async()=> (await (await fetch('/api/materials')).json()).materials.length")==0
            assert other.evaluate("async()=> (await (await fetch('/api/workspace')).json()).tasks.length")==0
            other.goto(Path("report.html").resolve().as_uri())
            assert other.locator("svg").count()==16
            other.fill("input","Harvard")
            assert other.locator("article:visible").count()==5
            other.fill("input","")
            assert other.locator("article:visible").count()==77
            assert other.locator("#f4 svg").is_visible()
            print("PASS")
        finally:
            browser.close()
            server.shutdown()
            thread.join()
