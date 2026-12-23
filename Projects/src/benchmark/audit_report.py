"""Reproduce report counts locally. Never contacts the model or changes the source CSVs."""
import csv
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "results"


def read(name, split=None):
    with (RESULTS / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return [r for r in csv.DictReader(stream) if not split or r["split"] == split]


def total(rows, key):
    return sum(int(r[key]) for r in rows)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit():
    fields = read("field_audit", "test")
    cases = read("replay30")
    gpa = read("eligibility", "test")
    summaries = []
    paired = {}
    for ref in read("results", "test"):
        name = ref["method"]
        rows = [r for r in fields if r["method"] == name]
        checks = [r for r in gpa if r["method"] == name]
        paired[name] = {(r["program"], r["field"]): r for r in rows}
        require(len(rows) == len(paired[name]) == 24 and len(checks) == 6, name)
        known = [r for r in rows if r["reference"] != ""]
        unknown = [r for r in rows if r["reference"] == ""]
        values = dict(method=name, n=len(rows), correct=total(rows, "correct"),
                      known=len(known), known_correct=total(known, "correct"),
                      known_omitted=len(known)-total(known, "answered"),
                      unknown=len(unknown), blank_correct=total(unknown, "correct"),
                      answered=total(rows, "answered"), unsupported=total(rows, "unsupported"),
                      cited=total(rows, "citation_ok"), gpa_hits=total(checks, "hits"),
                      calls=total(checks, "calls"),
                      excluding_columbia=total([r for r in rows if r["program"] != "columbia_bme"], "correct"))
        for key in ("n", "correct", "answered", "unsupported", "cited"):
            require(values[key] == int(ref[key]), f"{name} mismatch: {key}")
        require(values["known"] == 18 and values["unknown"] == 6, "reference count")
        require(round(values["gpa_hits"]/24*100, 2) == float(ref["gpa_accuracy"]), name)
        summaries.append(values)
    require(set(paired) == {"Baseline", "Prompt", "RAG", "Full"}, "methods")
    changes = []
    for key, a in paired["RAG"].items():
        b = paired["Full"][key]
        require(a["reference"] == b["reference"], str(key))
        if a["correct"] != b["correct"]:
            changes.append([*key, a["reference"], a["response"], b["response"], int(b["correct"])-int(a["correct"])])
    require(len({r["id"] for r in cases}) == len(cases) == 30, "case IDs")
    for method in ("RAG", "Full", "local"):
        missed = [r["id"] for r in cases if r["expected"] != r[method]]
        print(method, "replay hits", 30-len(missed), "missed", missed)
    flow = read("before_after")
    for stage in ("live", "final"):
        rows = [r for r in flow if r["stage"] == stage]
        require(len(rows) == 8, "workflow count")
        print(stage, {k: sum(int(r[k]) > 0 for r in rows) for k in ("events", "materials")})
    with (RESULTS / "report_audit.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    with (RESULTS / "paired_changes.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["program", "field", "reference", "RAG", "Full", "delta_correct"])
        writer.writerows(changes)
    print("Paired changes", changes)


if __name__ == "__main__":
    audit()
