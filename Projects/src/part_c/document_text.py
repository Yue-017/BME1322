"""Local document decoding and conservative course extraction."""

import csv
import io
import re
import subprocess
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

COURSES = {
    "Linear Algebra": r"linear algebra|线性代数|線性代數",
    "Probability": r"probability(?: theory)?|概率(?:论|論)?|機率論",
    "Statistics": r"statistics|统计学|統計學",
    "Programming": r"programming(?: fundamentals)?|程序设计|程式設計|编程(?:基础)?|程式設計",
    "Multivariable Calculus": r"multivariable calculus|多元微积分|多元微積分",
    "Calculus": r"calculus|微积分|微積分",
    "Introduction to Physics (mechanics)": r"introduction to physics\s*\(mechanics\)",
    "Introduction to Chemistry": r"introduction to chemistry",
    "Mechanics": r"mechanics|工程力学|工程力學",
    "Physics": r"(?:general|university|college) physics|大学物理|大學物理",
    "Chemistry": r"general chemistry|普通化学|普通化學",
    "Data Structures": r"data structures|数据结构|資料結構",
    "Signal Processing": r"signal processing|信号处理|訊號處理",
    "Biomaterials": r"biomaterials|生物材料",
}
CODED = re.compile(r"^([A-Z]{2,8}[- ]?\d{2,5}[A-Z]?)\s+([^\d].{2,110})")
CREDIT_COLUMNS = {"credits", "credit", "units", "学分", "學分"}
COURSE_COLUMNS = ("course", "course_name", "course name", "course title", "name", "title", "课程名称", "課程名稱", "课程", "課程")
GRADE_COLUMNS = {"grade", "grades", "mark", "成绩", "成績"}
UNFINISHED = {
    "in progress":"in_progress", "ongoing":"in_progress", "在修":"in_progress", "修读中":"in_progress",
    "planned":"planned", "计划修读":"planned", "計劃修讀":"planned",
    "w":"not_completed", "withdrawn":"not_completed", "i":"not_completed", "incomplete":"not_completed",
    "f":"not_completed", "u":"not_completed", "np":"not_completed", "fail":"not_completed",
    "不及格":"not_completed", "未通过":"not_completed", "未通過":"not_completed",
}
GRADE = re.compile(r"[A-F][+-]?|P|S|U|NP|Pass|Fail|\d{1,3}(?:\.\d+)?%?|优|良|中|及格|不及格|通过|通過", re.I)
YEAR = r"(?:20\d{2}|['’]?\d{2})(?:\s*[-–—/至]\s*(?:20\d{2}|['’]?\d{2}))?"
SEASON = r"(?:fall|autumn|spring|summer|winter)"
TERM = re.compile(
    rf"(?:(?:academic year|term|semester)\s*[:：]?\s*)?"
    rf"(?:{YEAR}[\s/-]*{SEASON}(?:\s+(?:term|semester))?|{SEASON}(?:\s+(?:term|semester))?[\s/-]*{YEAR}|"
    rf"{YEAR}\s*(?:学年|學年|年)?\s*(?:第?\s*[一二三123]\s*(?:学期|學期)|"
    rf"[春夏秋冬](?:季)?(?:学期|學期)?|学年|學年)|"
    rf"{YEAR}\s+(?:semester|term)\s*[123]|(?:semester|term)\s*[123])",
    re.IGNORECASE,
)
SUMMARY = re.compile(
    r"(?:academic transcript|transcript of records|course title|course name|课程名称|課程名稱|"
    r"(?:cumulative |term |semester |overall )?(?:gpa|total credits(?: earned)?|credits earned)"
    r"(?:\s*[:=：]?\s*\d+(?:\.\d+)?)?|(?:学分合计|學分合計|平均绩点|平均績點|总学分|總學分)"
    r"(?:\s*[:：]?\s*\d+(?:\.\d+)?)?)",
    re.IGNORECASE,
)


def transcript_metadata(value):
    label = unicodedata.normalize("NFKC", value).strip(" \t:：()[]")
    return bool(TERM.fullmatch(label) or SUMMARY.fullmatch(label))


def remove_transcript_metadata(value):
    return "\n".join(line for line in value.splitlines() if not transcript_metadata(line.split("|", 1)[0]))


def transcript_table_row(columns):
    # Layout text omits the Term cell on subsequent courses within a semester.
    if columns and (not columns[0] or transcript_metadata(columns[0])):
        columns = columns[1:]
    if len(columns) not in (3, 4):
        return None
    *course, credits, grade = columns
    grade = unicodedata.normalize("NFKC", grade)
    status = UNFINISHED.get(grade.casefold())
    if not re.fullmatch(r"\d{1,2}(?:\.\d+)?", credits) or not (status or GRADE.fullmatch(grade)):
        return None
    return " ".join(course), status or "completed"


def decode_document(name, body):
    extension = Path(name).suffix.lower()
    if extension == ".pdf":
        result = subprocess.run(["pdftotext","-enc","UTF-8","-layout","-","-"], input=body,
                                capture_output=True, check=True, timeout=20)
        return result.stdout.decode("utf-8")
    if extension == ".docx":
        # Read paragraph and table text locally, in document order. No Office installation needed.
        try:
            with zipfile.ZipFile(io.BytesIO(body)) as doc:
                entry = doc.getinfo("word/document.xml")
                if entry.file_size > 12_000_000:
                    raise ValueError("DOCX 正文过大")
                xml = doc.read(entry)
            if b"<!DOCTYPE" in xml.upper():
                raise ValueError("不支持带自定义声明的 DOCX")
            root = ET.fromstring(xml)
        except (zipfile.BadZipFile,KeyError,ET.ParseError,RuntimeError) as error:
            raise ValueError("请上传有效且未加密的 DOCX 文件。") from error
        def content(node):
            return "".join(t.text or "" for t in node.iter() if t.tag.endswith("}t"))
        lines = []
        for block in root.findall("./{*}body/*"):
            if block.tag.endswith("}p"):
                lines.append(content(block))
            elif block.tag.endswith("}tbl"):
                for row in block.findall("./{*}tr"):
                    lines.append(" | ".join(content(c) for c in row.findall("./{*}tc")))
        return "\n".join(lines)
    if extension in {".txt",".csv"}:
        try:
            return body.decode("utf-8-sig")
        except UnicodeDecodeError:
            return body.decode("gb18030")
    raise ValueError("支持 PDF、DOCX、TXT 或 CSV。")


def course_rows(name, data):
    try:
        text = decode_document(name, data)
    except (ValueError, ImportError, OSError, subprocess.SubprocessError) as error:
        raise ValueError("无法读取成绩单文本。PDF 需要可复制文字及 pdftotext；也可上传 TXT 或 CSV。") from error
    if not text.strip():
        raise ValueError("未发现可读取文字。扫描件请先做文字识别。")
    output = {}
    structured = False
    if name.lower().endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        structured = any(key.strip().casefold() in COURSE_COLUMNS for key in (reader.fieldnames or []))
        for row in reader:
            fields = {key.strip().casefold():value for key,value in row.items() if key and value is not None}
            title = next((fields[key].strip() for key in COURSE_COLUMNS if fields.get(key)), "")
            if title and not transcript_metadata(title):
                desc = next((fields[key] for key in ("description","course_description","课程描述") if fields.get(key)), "")
                code = fields.get("code") or fields.get("course_code") or fields.get("课程代码") or ""
                grade = next((fields[key].strip().casefold() for key in ("status", "grade", "成绩", "成績") if fields.get(key)), "")
                output.setdefault(title.casefold(), {"title":title[:120],"code":code[:30],"description":desc[:500],
                                                     "matched_alias":None,"status":UNFINISHED.get(grade, "completed")})
            if len(output) >= 100:
                break
    if not structured:
        table = False
        for line in text.splitlines()[:1000]:
            if not line.strip():
                continue
            columns = re.split(r"\s*\|\s*|\s{2,}|\t+",line.strip())
            headers = {unicodedata.normalize("NFKC", col).casefold() for col in columns}
            if headers.intersection(COURSE_COLUMNS) and headers.intersection(CREDIT_COLUMNS) and headers.intersection(GRADE_COLUMNS):
                table = True
                continue
            table_row = transcript_table_row(columns) if table else None
            head, status = table_row if table_row else (columns[0], "completed")
            if not head or transcript_metadata(head):
                continue
            desc = columns[1] if not table_row and "|" in line and len(columns) > 1 else ""
            candidate = CODED.match(head)
            if not table_row and not candidate and len(columns)>1 and re.fullmatch(r"[A-Z]{2,8}[- ]?\d{2,5}[A-Z]?",head):
                candidate = CODED.match(head + " " + columns[1])
                if "|" in line:
                    desc = columns[2] if len(columns)>2 else ""
            if candidate:
                code,title = candidate.groups()
                if transcript_metadata(code):
                    continue
                title = re.sub(r"\s+[A-F][+-]?\s*$","",title).strip()
            else:
                code,title = "",head
            if transcript_metadata(title):
                continue
            matched = next((label for label,pattern in COURSES.items() if re.search(pattern,title,re.I)), None)
            if not table_row and not candidate and (not matched or len(title)>100):
                continue
            key = title.casefold()
            previous = output.get(key)
            if previous is None or (status == "completed" and previous["status"] != "completed"):
                output[key] = {"title":title[:120],"code":code[:30],"description":desc[:500],"matched_alias":matched,"status":status}
            if len(output)>=100:
                break
    return list(output.values())
