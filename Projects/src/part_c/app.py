"""Local checklist UI using only the Python standard library."""
import html
import os
import secrets, hashlib, re
from http.cookies import SimpleCookie
from contextvars import ContextVar
from contextlib import closing
import json
import sqlite3
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from urllib.parse import parse_qs, quote, unquote, urlparse

from checklist import build_checklist

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from part_b.recommend import recommend, catalog
from part_b.advisor import advise, review
from part_b.extract import extract, restore, match
from part_a.retrieval import list_programs, search_candidates
from part_b.admissions import audit, catalog as audit_catalog
from part_b.deepseek import configured
from audit_plan import import_plan, initialize, saved_plans, stage_plan, update_progress
from decision_store import initialize as initialize_decisions
from decision_store import check, list_state, mark_seen, matrix, monitor_forever, remember, toggle
from document_text import course_rows, decode_document
import workspace

PROGRAM = json.loads((HERE / "sample_program.json").read_text(encoding="utf-8"))
DB = Path(os.environ.get("COMPASS_DB", HERE / "progress.sqlite3"))
MAX_MATERIAL_BYTES = 10 * 1024 * 1024
MATERIAL_TYPES = {"cv", "ps", "transcript", "recommendation", "language", "other"}
MATERIAL_EXTENSIONS = {".pdf", ".docx", ".txt"}


device = ContextVar("device")


def connect():
    folder = DB.parent / "private"
    folder.mkdir(exist_ok=True)
    connection = sqlite3.connect(folder / (device.get() + ".sqlite3"))
    connection.execute("CREATE TABLE IF NOT EXISTS progress (program_id TEXT, item_id TEXT, count INTEGER NOT NULL, PRIMARY KEY(program_id, item_id))")
    connection.execute("""CREATE TABLE IF NOT EXISTS materials (
        id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL,
        filename TEXT NOT NULL, content BLOB NOT NULL,
        uploaded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    initialize(connection)
    initialize_decisions(connection)
    workspace.initialize(connection)
    return connection


class Handler(BaseHTTPRequestHandler):
    def parse_request(self):
        if not super().parse_request():
            return False
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            self.send_error(403)
            return False
        cookies = SimpleCookie()
        cookies.load(self.headers.get("Cookie",""))
        token = cookies["ms_device"].value if "ms_device" in cookies else ""
        self.new_cookie = None
        if not re.fullmatch("[a-f0-9]{64}",token):
            path = urlparse(self.path).path
            if self.command == "GET" and path == "/health":
                return True
            if self.command != "GET" or path not in ("/", "/audit", "/audit-plan", "/decisions"):
                self.send_error(403)
                return False
            token = self.new_cookie = secrets.token_hex(32)
        device.set(hashlib.sha256(token.encode()).hexdigest())
        return True

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            self.send_json(200, {"launcher_ready": True, "evidence_revision": 3, "decision_features": True, "unified_workspace": True, "deepseek": configured(),
                                 "tavily": bool(os.getenv("TAVILY_API_KEY", "").strip())})
            return
        if path == "/workspace.js":
            body = (HERE / "workspace.js").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/api/workspace":
            with closing(connect()) as db, db:
                self.send_json(200,workspace.state(db))
            return
        if path == "/api/audit/catalog":
            self.send_json(200, {"programs": audit_catalog(), "deepseek": configured()})
            return
        if path == "/api/decisions":
            with closing(connect()) as connection:
                self.send_json(200, list_state(connection))
            return
        if path == "/api/audit-plans":
            with closing(connect()) as connection:
                self.send_json(200, saved_plans(connection))
            return
        if path == "/api/materials":
            with closing(connect()) as connection:
                connection.row_factory = sqlite3.Row
                rows = connection.execute(
                    "SELECT id, category, filename, LENGTH(content) AS size, uploaded_at "
                    "FROM materials ORDER BY id DESC"
                ).fetchall()
            self.send_json(200, {"materials": [dict(row) for row in rows]})
            return
        if path.startswith("/api/materials/") and path.rsplit("/", 1)[-1].isdigit():
            self.download_material(path.rsplit("/", 1)[-1])
            return
        if urlparse(self.path).path == "/api/program-catalog":
            self.send_json(200, {"programs": catalog()})
            return
        compatibility = {"/audit-plan":"tasks", "/decisions":"advice"}
        if path == "/audit":
            query = parse_qs(urlparse(self.path).query)
            compatibility[path] = "form" if query.get("view") == ["profile"] else "search"
        if path in compatibility:
            requested = parse_qs(urlparse(self.path).query).get("program",[""])[0]
            location = "/?section=" + compatibility[path] + ("&program="+quote(requested,safe="") if requested else "")
            self.send_response(303)
            if self.new_cookie:
                self.send_header("Set-Cookie", f"ms_device={self.new_cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")
            self.send_header("Location",location)
            self.end_headers()
            return
        pages = {"/":"index.html"}
        if path in pages:
            body = (HERE / pages[path]).read_bytes().replace(b"__DEVICE_ID__",device.get()[:16].encode())
            self.send_response(200)
            if self.new_cookie:
                self.send_header("Set-Cookie", f"ms_device={self.new_cookie}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if urlparse(self.path).path != "/legacy":
            self.send_error(404)
            return
        with closing(connect()) as connection, connection:
            rows = connection.execute("SELECT item_id, count FROM progress WHERE program_id = ?", (PROGRAM["program_id"],)).fetchall()
        checklist = build_checklist(PROGRAM["program_id"], PROGRAM["requirements"], dict(rows))
        cards = []
        for item in checklist["items"]:
            name = html.escape(item["name"])
            item_id = html.escape(item["id"], quote=True)
            status = "已完成" if item["completed"] else "待完成"
            source = item["source_url"]
            source_html = f'<a href="{html.escape(source, quote=True)}" target="_blank" rel="noopener noreferrer">查看来源</a>' if urlparse(source).scheme in ("http", "https") else "来源待补充"
            cards.append(f'''<div class="item"><div><strong>{name}</strong><p>{status} · 需要 {item['required_count']} 份 · {source_html}</p></div><label>已准备 <input type="number" min="0" name="{item_id}" value="{item['completed_count']}" required> 份</label></div>''')
        title = html.escape(PROGRAM["name"])
        deadline = html.escape(PROGRAM.get("deadline") or "待确认")
        term = html.escape(PROGRAM.get("term") or "待确认")
        page = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>申请材料清单</title><style>body{{font-family:system-ui,sans-serif;background:#f4f6fa;color:#17233b;margin:0}} main{{max-width:760px;margin:48px auto;padding:0 24px}} .panel{{background:white;border-radius:14px;padding:28px;box-shadow:0 5px 25px #18345a10}} h1{{margin:0 0 8px}} .muted,p{{color:#59677c}} .item{{display:flex;justify-content:space-between;gap:16px;align-items:center;border-top:1px solid #e5eaf1;padding:18px 0}} .item p{{margin:6px 0 0;font-size:14px}} input{{width:58px;padding:8px;border:1px solid #b9c6d6;border-radius:6px}} button{{background:#2459a8;color:white;border:0;border-radius:7px;padding:11px 20px;cursor:pointer}} a{{color:#2459a8}} @media(max-width:500px){{.item{{align-items:start;flex-direction:column}}}}</style></head><body><main><h1>申请材料清单</h1><p class="muted">{title} · {term} · 截止日期 {deadline}</p><div class="panel"><p>示例数据为虚构内容。填写已准备的数量并保存进度。</p><form method="post" action="/save">{''.join(cards)}<button type="submit">保存进度</button></form></div></main></body></html>'''
        body = page.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_program_search(self):
        if self.headers.get_content_type() != "application/json":
            self.send_json(415, {"error": "请通过项目搜索页面提交。"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError
            body = json.loads(self.rfile.read(length))
            query = body.get("query", "").strip()
            domains = body.get("domains", "").split()
            if not 1 <= len(query) <= 300 or len(domains) > 5:
                raise ValueError
        except (ValueError, AttributeError, TypeError):
            self.send_json(400, {"error": "请输入 1–300 个字符的关键词，最多指定 5 个学校域名。"})
            return
        try:
            results = search_candidates(query, domains) if domains else search_candidates(query)
        except ValueError:
            self.send_json(400, {"error": "请使用 duke.edu 这类学校域名，用空格隔开。"})
            return
        except RuntimeError as error:
            self.send_json(503, {"error": str(error)})
            return
        self.send_json(200, {"results": results})

    def download_material(self, material_id):
        with closing(connect()) as connection:
            row = connection.execute(
                "SELECT filename, content FROM materials WHERE id = ?", (material_id,)
            ).fetchone()
        if row is None:
            self.send_json(404, {"error": "材料不存在。"})
            return
        filename, content = row
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(filename, safe=""))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def upload_material(self):
        if self.headers.get_content_type() != "application/octet-stream":
            self.send_json(415, {"error": "请通过材料窗口上传。"})
            return
        category = self.headers.get("X-Material-Type", "")
        filename = unquote(self.headers.get("X-Filename", ""))
        if (
            category not in MATERIAL_TYPES or not 1 <= len(filename) <= 200
            or any(char in "/\\" or ord(char) < 32 for char in filename)
            or (Path(filename).suffix.lower() not in MATERIAL_EXTENSIONS
                and not (category=="transcript" and Path(filename).suffix.lower()==".csv"))
        ):
            self.send_json(400, {"error": "请选择材料类型和有效的 PDF、DOCX 或 TXT 文件。"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= MAX_MATERIAL_BYTES:
            self.close_connection = True
            self.send_json(413, {"error": "文件必须大于 0 且不超过 10 MB。"})
            return
        content = self.rfile.read(length)
        if len(content) != length:
            self.send_json(400, {"error": "上传未完成，请重试。"})
            return
        with closing(connect()) as connection, connection:
            record = connection.execute(
                "INSERT INTO materials(category, filename, content) VALUES (?, ?, ?)",
                (category, filename, content),
            )
            material_id = record.lastrowid
        self.send_json(201, {"id": material_id})

    def do_DELETE(self):
        path = urlparse(self.path).path
        material_id = path.rsplit("/", 1)[-1]
        if not path.startswith("/api/materials/") or not material_id.isdigit():
            self.send_json(404, {"error": "材料不存在。"})
            return
        if self.headers.get("X-Material-Action") != "delete":
            self.send_json(403, {"error": "请通过材料窗口删除。"})
            return
        with closing(connect()) as connection, connection:
            connection.execute("DELETE FROM materials WHERE id = ?", (material_id,))
        self.send_json(200, {"deleted": True})

    def read_draft(self, data):
        with closing(connect()) as db:
            row = db.execute("SELECT filename,content FROM materials WHERE id=? AND category IN ('cv','ps')",
                             (int(data["id"]),)).fetchone()
        if not row:
            raise RuntimeError("当前空间没有这份文书。")
        name, raw = row
        try:
            text = decode_document(name, raw)
            if not text.strip() or len(text)>20000:
                raise ValueError
            return dict(text=text.strip())
        except Exception:
            raise RuntimeError("无法完整载入，请复制最多两万字到文书框。扫描件需先识别文字。") from None

    def do_POST(self):
        path = urlparse(self.path).path
        if path.startswith("/api/workspace/"):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get_content_type()!="application/json" or not 0 < length <= 400000:
                    raise ValueError("请求格式无效。")
                data = json.loads(self.rfile.read(length))
                action = path.rsplit("/",1)[-1]
                with closing(connect()) as db, db:
                    if action == "migrate":
                        workspace.migrate(db,data)
                        result = workspace.state(db)
                    elif action == "profile":
                        workspace.save_profile(db,data)
                        result = workspace.state(db)
                    elif action == "courses":
                        workspace.upload_courses(db,data)
                        result = workspace.state(db)
                    elif action == "project":
                        result = workspace.shortlist(db,data["program_id"],data["term"])
                    elif action == "project-url":
                        result = workspace.shortlist_url(db,data)
                    elif action == "check":
                        result = workspace.commit_recheck(db,workspace.recheck(db,data["id"]))
                    elif action == "transition":
                        result = workspace.transition(db,data["id"],data["stage"],confirmed=data.get("confirmed") is True,outcome=data.get("outcome",""))
                    elif action == "manual-task":
                        result = workspace.register_task(db,data)
                    elif action == "task":
                        result = workspace.change_task(db,data)
                    elif action == "agent":
                        result = workspace.agent(db,data)
                    else:
                        self.send_json(404,{"error":"无此工作台操作。"})
                        return
                self.send_json(200,result)
            except (ValueError,KeyError,TypeError,OverflowError) as error:
                self.send_json(400,{"error":str(error)[:180]})
            except RuntimeError as error:
                self.send_json(503,{"error":str(error)[:180]})
            return
        if path == "/api/course-document":
            try:
                with closing(connect()) as db:
                    length=int(self.headers.get("Content-Length","0"))
                    if not 0<length<=4096 or self.headers.get_content_type()!="application/json":
                        raise ValueError("请求格式无效。")
                    id=json.loads(self.rfile.read(length))["id"]
                    row=db.execute("SELECT filename,content FROM materials WHERE id=? AND category='transcript'",(id,)).fetchone()
                if not row:
                    raise ValueError("请先在申请材料上传成绩单。")
                self.send_json(200,{"courses":course_rows(*row)})
            except (ValueError,KeyError,TypeError) as error:
                self.send_json(400,{"error":str(error)})
            return
        if path == "/api/transcript":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                filename = unquote(self.headers.get("X-Filename", ""))
                if self.headers.get_content_type() != "application/octet-stream" or not 0 < length <= MAX_MATERIAL_BYTES:
                    raise ValueError("请选择不超过 10 MB 的成绩单文件。")
                data = self.rfile.read(length)
                if len(data) != length:
                    raise ValueError("文件读取未完成。")
                self.send_json(200, {"courses":course_rows(filename,data)})
            except (ValueError, OSError) as error:
                self.send_json(400, {"error":str(error)})
            return
        if path in ("/api/decisions/compare", "/api/decisions/watch", "/api/decisions/check", "/api/decisions/seen"):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get_content_type() != "application/json" or not 0 < length <= 12000:
                    raise ValueError("请求格式无效。")
                data = json.loads(self.rfile.read(length))
                with closing(connect()) as connection:
                    if path == "/api/decisions/compare":
                        result = {"programs":matrix(connection,data["ids"],data.get("preferences",{}))}
                    elif path == "/api/decisions/check":
                        result = check(connection,data["id"],force=True)
                    else:
                        with connection:
                            if path == "/api/decisions/seen":
                                mark_seen(connection,data["id"])
                                result = {"seen":True}
                            else:
                                result = toggle(connection,data["id"],data.get("enabled") is True)
                self.send_json(200,result)
            except (ValueError, KeyError, TypeError, RuntimeError) as error:
                self.send_json(400,{"error":str(error)[:180]})
            return
        if path in ("/api/audit", "/api/audit-plans", "/api/audit-plans/progress"):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get_content_type() != "application/json" or not 0 < length <= 32768:
                    raise ValueError("请使用有效的 JSON 请求。")
                payload = json.loads(self.rfile.read(length))
                if path == "/api/audit":
                    result = audit(payload)
                    with closing(connect()) as connection, connection:
                        result["plan_preview"] = stage_plan(connection, result)
                        result["decision_id"] = remember(connection,result)
                else:
                    with closing(connect()) as connection:
                        result = (import_plan(connection, payload["preview_id"]) if path == "/api/audit-plans"
                                  else update_progress(connection, payload))
            except (ValueError, KeyError, TypeError, OverflowError) as error:
                self.send_json(400, {"error": str(error)[:160]})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            else:
                self.send_json(200, result)
            return
        actions = {"/api/recommend":recommend,"/api/read-draft":self.read_draft,"/api/review":review,"/api/advise":advise, "/api/extract":extract, "/api/restore":restore, "/api/match":match}
        if self.path in actions:
            if self.headers.get_content_type() != "application/json" or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_json(403, {"error": "请从 127.0.0.1:8501 访问。"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 180000:
                    raise ValueError
                action = actions[self.path]
                result = action(json.loads(self.rfile.read(length)))
            except (ValueError, KeyError, TypeError, AttributeError):
                return self.send_json(400, {"error": "请检查所选项目和问题长度。"})
            except RuntimeError as error:
                return self.send_json(503, {"error": str(error)})
            return self.send_json(200, result)
        if urlparse(self.path).path == "/api/materials":
            self.upload_material()
            return
        if urlparse(self.path).path == "/api/program-search":
            self.handle_program_search()
            return
        if self.path != "/save":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > 16384:
                raise ValueError("Invalid request size")
            values = parse_qs(self.rfile.read(length).decode("utf-8"))
            progress = {item["id"]: int(values[item["id"]][0]) for item in PROGRAM["requirements"]}
            build_checklist(PROGRAM["program_id"], PROGRAM["requirements"], progress)
        except (ValueError, KeyError, UnicodeError):
            self.send_error(400, "Invalid progress")
            return
        with closing(connect()) as connection, connection:
            connection.executemany("INSERT INTO progress VALUES (?, ?, ?) ON CONFLICT(program_id, item_id) DO UPDATE SET count=excluded.count", [(PROGRAM["program_id"], item_id, count) for item_id, count in progress.items()])
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()


if __name__ == "__main__":
    if sys.platform == "win32":
        ThreadingHTTPServer.allow_reuse_address = False
    port = int(os.environ.get("COMPASS_PORT", "8501"))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 10048:
            sys.exit(f"{port} 端口已占用。请先停止旧服务。")
        raise
    print(f"打开 http://127.0.0.1:{server.server_port} ，按 Ctrl+C 停止。", flush=True)
    stop_monitor = Event()
    Thread(target=monitor_forever,args=(DB.parent / "private",stop_monitor),daemon=True).start()
    try:
        server.serve_forever()
    finally:
        stop_monitor.set()
        server.server_close()

