"""Run from project root. Default evaluation is offline and entirely synthetic."""
from datetime import date
from pathlib import Path
import argparse
import json
from part_b.matcher import compare
from part_b.advisor import complete

DAY = date(2026,12,22)
CASES = [
    ("gpa",3.2,3.2,4,4,"达到总分线"),
    ("gpa",3.2,3.1,4,4,"低于总分线"),
    ("gpa",3.2,86,4,100,"待核实"),
    ("gpa",3.2,3.8,None,4,"待核实"),
    ("toefl",100,95,None,None,"低于总分线"),
    ("toefl",100,5,None,None,"待核实"),
    ("toefl",100,100,None,None,"达到总分线"),
    ("ielts",7,7.5,None,None,"达到总分线"),
    ("ielts",7,None,None,None,"待核实"),
    ("ielts",None,8,None,None,"待核实"),
    ("gre","GRE not required",None,None,None,"可选"),
    ("gre","GRE required",None,None,None,"需补 GRE"),
    ("gre","GRE not accepted","330",None,None,"不采纳"),
    ("gre","GRE required unless waived",None,None,None,"待核实"),
    ("date","November 1, 2026",None,None,None,"该轮日期已过"),
    ("date","2026-12-22",None,None,None,"今日，核实时区"),
    ("date","February 1",None,None,None,"日期待核实"),
    ("date","2026-12-24",None,None,None,"剩余 2 天"),
]


def evaluate(live=False):
    cases = []
    for key,need,score,base,scale,gold in CASES:
        fact = {"value":need,"source_url":"synthetic"}
        requirements = {"gpa_scale":{"value":base}}
        if key=="date":
            requirements["deadlines"]=[fact]
        else:
            requirements["gre" if key=="gre" else "min_"+key]=fact
        profile = {key:score,"scale":scale}
        if key=="toefl":
            profile.update(gre="V165 Q170",research="First author, imaging study")
        result = compare({"requirements":requirements},profile,DAY)
        predicted = result["rows"][["gpa","toefl","ielts","gre","date"].index(key)][3]
        cases.append(dict(field=key,requirements=requirements,profile=profile,gold=gold,rules=predicted))
    systems = ["rules"]
    if live:
        inputs = [{k:c[k] for k in ("field","requirements","profile")} for c in cases]
        response = complete("逐项独立判断指定字段。日期按本地日历日，GPA和TOEFL仅比较相同量表。"
                            "按输入顺序返回 JSON 对象，键 predictions 值为字符串数组，使用给定标签。",
                            dict(today=str(DAY),labels=sorted({c["gold"] for c in cases}),cases=inputs),True)
        answers = response["predictions"]
        if not isinstance(answers,list) or len(answers)!=len(cases):
            raise ValueError("模型未按顺序返回相同数量的标签")
        for case,answer in zip(cases,answers):
            case["baseline"]=answer
        systems.append("baseline")
    totals = {name:sum(c[name]==c["gold"] for c in cases) for name in systems}
    output = dict(synthetic=True,today=str(DAY),total=len(cases),correct=totals,cases=cases)
    path = Path("results") / ("evaluation_live.json" if live else "evaluation_offline.json")
    path.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding="utf8")
    print(totals,len(cases),path)
    if totals["rules"]!=len(cases):
        raise SystemExit(1)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true",help="Send synthetic cases in one paid DeepSeek call")
    evaluate(parser.parse_args().live)
