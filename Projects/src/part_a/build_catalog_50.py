"""Expand the catalog from a local NCES IPEDS C2024_A.zip download."""
import csv
import io
import json
import sys
import zipfile
from pathlib import Path

SCHOOLS = """166683 mit mit.edu Massachusetts Institute of Technology
243744 stanford stanford.edu Stanford University
110635 berkeley berkeley.edu University of California, Berkeley
139755 gatech gatech.edu Georgia Institute of Technology
243780 purdue purdue.edu Purdue University
228778 utaustin utexas.edu University of Texas at Austin
145637 uiuc illinois.edu University of Illinois Urbana-Champaign
110680 ucsd ucsd.edu University of California San Diego
211440 cmu cmu.edu Carnegie Mellon University
190415 cornell cornell.edu Cornell University
170976 umich umich.edu University of Michigan–Ann Arbor
162928 jhu jhu.edu Johns Hopkins University
228723 tamu tamu.edu Texas A&M University
110662 ucla ucla.edu University of California, Los Angeles
147767 northwestern northwestern.edu Northwestern University
215062 upenn upenn.edu University of Pennsylvania
190150 columbia columbia.edu Columbia University
126614 colorado colorado.edu University of Colorado Boulder
163286 umd umd.edu University of Maryland, College Park
123961 usc usc.edu University of Southern California
198419 duke duke.edu Duke University
166027 harvard harvard.edu Harvard University
236948 uw washington.edu University of Washington
186131 princeton princeton.edu Princeton University
227757 rice rice.edu Rice University
240444 wisc wisc.edu University of Wisconsin–Madison
199193 ncsu ncsu.edu North Carolina State University
204796 osu osu.edu Ohio State University
214777 psu psu.edu Pennsylvania State University
110705 ucsb ucsb.edu University of California, Santa Barbara
164988 bu bu.edu Boston University
233921 vt vt.edu Virginia Tech
167358 northeastern northeastern.edu Northeastern University
110644 ucdavis ucdavis.edu University of California, Davis
110653 uci uci.edu University of California, Irvine
130943 udel udel.edu University of Delaware
174066 umn umn.edu University of Minnesota Twin Cities
221999 vanderbilt vanderbilt.edu Vanderbilt University
130794 yale yale.edu Yale University
104151 asu asu.edu Arizona State University
193900 nyu nyu.edu New York University
215293 pitt pitt.edu University of Pittsburgh
234076 uva virginia.edu University of Virginia
179867 washu washu.edu Washington University in St. Louis
153603 iastate iastate.edu Iowa State University
134130 ufl ufl.edu University of Florida
152080 notre_dame nd.edu University of Notre Dame
195030 rochester rochester.edu University of Rochester
217156 brown brown.edu Brown University
168421 wpi wpi.edu Worcester Polytechnic Institute"""
CIP = [
    ("14.1001", "ee", "Electrical and Electronics Engineering"),
    ("14.0901", "ce", "Computer Engineering"),
    ("14.1901", "me", "Mechanical Engineering"),
    ("14.4201", "robotics", "Mechatronics, Robotics, and Automation Engineering"),
    ("15.0405", "robotics", "Robotics Technology"),
    ("14.0501", "bme", "Biomedical and Medical Engineering"),
    ("11.0102", "ai", "Artificial Intelligence"),
    ("11.0701", "cs", "Computer Science"),
    ("14.2701", "systems", "Systems Engineering"),
    ("14.0201", "aero", "Aerospace Engineering"),
    ("30.7001", "data", "Data Science"),
    ("14.3501", "industrial", "Industrial Engineering"),
    ("14.1801", "materials", "Materials Engineering"),
    ("14.1201", "physics", "Engineering Physics"),
    ("14.0701", "chemical", "Chemical Engineering"),
    ("14.0801", "civil", "Civil Engineering"),
    ("14.1401", "environmental", "Environmental Engineering"),
    ("14.3701", "operations", "Operations Research"),
    ("30.1701", "behavioral", "Behavioral Sciences"),
    ("30.3001", "computational", "Computational Science"),
    ("30.2001", "international", "International and Global Studies"),
    ("14.0903", "software", "Computer Software Engineering"),
    ("14.4701", "nano", "Nanotechnology"),
    ("14.0101", "general", "General Engineering"),
    ("30.3301", "sustainability", "Sustainability Studies"),
]
# Keep related categories from duplicating the same official listing.
ALIASES = {"ece": ("ee", "ce"), "eecs": ("ee", "ce", "cs")}
HARVARD = [
    ("cse_sm", "SM", "Computational Science and Engineering", "https://seas.harvard.edu/masters-computational-science-and-engineering"),
    ("cse_me", "ME", "Computational Science and Engineering", "https://seas.harvard.edu/masters-computational-science-and-engineering"),
    ("data_sm", "SM", "Data Science", "https://seas.harvard.edu/masters-data-science"),
    ("design", "MDE", "Design Engineering", "https://seas.harvard.edu/office-academic-programs/graduate-policies-procedures-and-forms/sm-and-me-degrees"),
    ("dual", "MS/MBA", "Engineering Sciences", "https://seas.harvard.edu/office-academic-programs/graduate-policies-procedures-and-forms/sm-and-me-degrees"),
]
DATASET = "https://nces.ed.gov/ipeds/datacenter/data/C2024_A.zip"


def build_records(archive_path, existing):
    with zipfile.ZipFile(archive_path) as archive:
        member = next(name for name in archive.namelist() if name.lower() == "c2024_a.csv")
        with io.TextIOWrapper(archive.open(member), encoding="utf-8-sig") as stream:
            awards = {
                (row["UNITID"], row["CIPCODE"]): int(row["CTOTALT"])
                for row in csv.DictReader(stream)
                if row["AWLEVEL"] == "7" and row["MAJORNUM"] == "1" and int(row["CTOTALT"]) > 0
            }

    records = []
    for line in SCHOOLS.splitlines():
        unit, short, domain, university = line.split(" ", 3)
        group = [
            item for item in existing
            if item["domain"] == domain and item["verification"] != "ipeds_completions"
            and not item.get("generated_harvard")
        ]
        profile_url = f"https://nces.ed.gov/ipeds/reported-data/{unit}"

        def record(key, field, degree, url, verification):
            return {
                "program_id": f"{short}_{key}", "university": university, "domain": domain,
                "degree": degree, "field": field, "name": f"{university} · {field}",
                "term": "2027 Fall" if verification == "program_listing" else None,
                "program_url": url, "verification": verification,
                "deadline": None, "deadlines": [],
                "admission": dict.fromkeys(("min_gpa", "gpa_scale", "gre", "min_toefl", "min_ielts")),
                "requirements": [], "evidence": {},
            }

        if short == "harvard":
            for key, degree, field, url in HARVARD:
                item = record(key, field, degree, url, "program_listing")
                item["generated_harvard"] = True
                group.append(item)

        used = set()
        for item in group:
            category = item["program_id"].split("_")[1]
            used.add(category)
            used.update(ALIASES.get(category, ()))
        for cip, category, field in CIP:
            if len(group) >= 5:
                break
            count = awards.get((unit, cip))
            if not count or category in used:
                continue
            item = record("ipeds_" + cip.replace(".", ""), field, "Master’s field", profile_url, "ipeds_completions")
            item["evidence"]["master_completions"] = {
                "url": DATASET, "reporting_period": "2023-07-01 to 2024-06-30",
                "unit_id": unit, "cip_code": cip, "award_level": 7, "first_major_awards": count,
            }
            group.append(item)
            used.add(category)
        if len(group) < 5:
            raise ValueError(f"{university} only has {len(group)} supported entries.")
        records.extend(group)
    return records


if __name__ == "__main__":
    catalog = Path(__file__).with_name("programs.json")
    records = build_records(sys.argv[1], json.loads(catalog.read_text(encoding="utf-8")))
    catalog.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
