"""Offline paired stress test. Synthetic excerpts, a deliberately empty model response and no network."""
import csv
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from part_b import admissions as a, recommendation_letters as letters

URL = 'https://robotics.example.edu/masters/apply'
PROGRAM = dict(program_id="sample", name="MS in Robotics", domain="example.edu", degree="MS",
               verification="program_listing", term="2027 Fall", program_url=URL)

CASES = [
    ("R1","Three letters of recommendation are required.",3),
    ("R2","Letters of Recommendation\n3 required",3),
    ("R3","Two academic references are required.",2),
    ("R4","Applicants must submit two referee reports.",2),
    ("R5","Number of recommendations required: 3",3),
    ("R6","申請人須提交兩封推薦信。",2),
    ("R7","Letters of recommendation (2 required)",2),
    ("R8","Two letters of recommendation are required. GRE is optional.",2),
    ("R9","Up to three letters of recommendation may be submitted.",None),
    ("R10","PhD applicants must submit three letters of recommendation.",None),
    ("R11","Two letters of recommendation are optional.",None),
    ("R12","Two letters of recommendation are required.\nThree letters of recommendation are required.",None),
    ("D1","Fall 2027 final application deadline: December 15, 2026","2026-12-15"),
    ("D2","Fall 2027\nPriority application deadline\nJanuary 5, 2027","2027-01-05"),
    ("D3","Fall 2027 application deadline: 15 February 2027","2027-02-15"),
    ("D4","Fall 2027 application deadline: 2027-03-01","2027-03-01"),
    ("D5","2027年秋季申請截止日期：2027年2月25日","2027-02-25"),
    ("D6","Fall 2027 application deadline: January 15",None),
    ("D7","Fall 2026 application deadline: January 15, 2026",None),
    ("D8","Fall 2027 scholarship deadline: January 15, 2027",None),
    ("D9","Fall 2027 application deadline: February 30, 2027",None),
    ("D10","Fall 2027 final application deadline: January 5, 2027\nFall 2027 final application deadline: January 7, 2027",None),
]

def observe(key, excerpt):
    rules = a.clean_rules({}, [])
    page = dict(id="S1",url=URL,text=excerpt,truncated=False)
    a.apply_reviewed_rules(rules,PROGRAM,PROGRAM["term"],[page])
    if key.startswith("R"):
        row = letters.resolve(rules["materials"])
        if row and not row["conflict"] and row["policy"] == "required":
            return row.get("count")
    else:
        dates = [r for r in rules["deadlines"] or [] if r["applicable"] and r["kind"]!="unknown"]
        if len(dates)==1:
            return dates[0]["date"]
    return None

def run():
    output = []
    for key, excerpt, expected in CASES:
        actual = observe(key,excerpt)
        output.append([key,excerpt,expected,actual,int(actual==expected)])
    return output

if __name__ == "__main__":
    rows=run()
    with (ROOT/"results"/"field_recovery.csv").open("w",encoding="utf-8-sig",newline="") as dest:
        writer=csv.writer(dest)
        writer.writerow(["id","synthetic_excerpt","expected","actual","correct"])
        writer.writerows(rows)
    print("Passed",sum(r[-1] for r in rows),"/",len(rows),"mismatches",[(r[0],r[3]) for r in rows if not r[-1]])
