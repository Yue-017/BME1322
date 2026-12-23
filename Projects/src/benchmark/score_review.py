"""Create a label-free review sheet or compare one completed sheet with stored predictions."""
import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ["id","project","field","gpa","scale","last_gpa","gre","date","term","scope","label","source_url","reason","reviewer"]


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def task(case):
    scope = "保证审理轮" if case["project"]=="duke_me_ms" and case["field"]=="截止日期" else "该项目指定申请季"
    return {**{k:case[k] for k in FIELDS[:9]}, "scope":scope}


def main():
    parser = argparse.ArgumentParser()
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--new", type=Path)
    choice.add_argument("--score", type=Path)
    opts = parser.parse_args()
    cases = read(ROOT / "results/replay30.csv")
    if opts.new:
        with opts.new.open("x", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(task(c) for c in cases)
        return
    reviews = read(opts.score)
    rows = {r["id"].strip().zfill(2):r for r in reviews}
    if len(reviews) != 30 or set(rows) != {c["id"] for c in cases}:
        parser.error("需要 30 个不重复的原始编号")
    for c in cases:
        row = rows[c["id"]]
        for key, expected in task(c).items():
            if key != "id" and row[key].strip() != expected:
                parser.error(f"编号 {c['id']} 的 {key} 已改变，请按文本格式导入原表")
        if row["label"].strip() not in ("满足", "不满足", "信息不足") or not all(row[k].strip() for k in FIELDS[-3:]):
            parser.error(f"编号 {c['id']} 需要三态标签、依据网址、理由和复核人")
    for name in ["RAG","Full","local","expected"]:
        diff = [c["id"] for c in cases if c[name] != rows[c["id"]]["label"].strip()]
        print(name, "与所填标签一致", 30-len(diff), "/ 30，分歧编号", ", ".join(diff) or "无")


if __name__ == "__main__":
    main()
