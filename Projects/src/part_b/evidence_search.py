"""Bounded official-source discovery for unresolved admissions checks."""

import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import unquote, urlsplit

from part_a.official_pages import official_url
from part_a.retrieval import search_candidates

TOPICS = {
    "gpa": ("minimum undergraduate GPA grading scale", ("gpa", "grade", "transcript")),
    "toefl": ("TOEFL iBT score scale academic English waiver", ("english", "language", "toefl")),
    "ielts": ("IELTS Academic minimum English waiver", ("english", "language", "ielts")),
    "waiver": ("English proficiency test exemption waiver eligibility", ("english", "language", "waiver", "exemption")),
    "gre": ("GRE test scores optional minimum", ("gre", "test", "scores")),
    "background": ("degree eligibility academic background", ("eligibility", "requirements", "background")),
    "prerequisites": ("graduate admission academic prerequisites undergraduate preparation", ("prerequisite", "prerequisites", "admissions", "eligibility", "preparation")),
    "deadlines": ("application deadline priority regular final rounds", ("deadline", "deadlines", "timeline", "dates", "rounds", "closing")),
    "features": ("master's degree curriculum course list concentrations electives", ("curriculum", "courses", "course", "focus", "concentrations", "electives", "tracks", "syllabus", "handbook")),
    "scholarships": ("scholarship application deadline graduate funding", ("scholarship", "funding", "financial")),
    "materials": ("application checklist required documents recommendation letters", ("checklist", "documents", "requirements")),
    "recommendations": ("master's admissions letters of recommendation how many required application documents", ("recommendation", "recommendations", "referees", "references", "apply", "admissions", "checklist")),
}
DUKE_MS_CURRICULUM = "https://bme.duke.edu/academics/masters/ms-bme/"
DUKE_CONCENTRATIONS = "https://bme.duke.edu/academics/masters/concentrations/"
PREFERRED = ("recommendations", "gpa", "toefl", "ielts", "waiver", "gre", "prerequisites", "background", "deadlines", "materials", "features", "scholarships")
GATECH_ROBOTICS = "gatech_robotics_ms_fall_2027"
GATECH_ECE = "gatech_ece_ms_fall_2027"
GATECH_ECE_APPLY = "https://ece.gatech.edu/future-students/graduate-admissions"
GATECH_ECE_PORTAL = "https://gradapp.gatech.edu/portal/program-info?cmd=view-program&program=b9c471fc-5084-0e9d-491a-07ba52522650"
GATECH_ROBOTICS_PAGE = "https://gradapp.gatech.edu/portal/program-info?cmd=view-program&program=5171155d-9683-f390-46cc-79b84dfcf333"
GATECH_ENGLISH = "https://grad.gatech.edu/english-proficiency"
MICHIGAN_BME = "umich_bme_fall_2027"
MICHIGAN_BME_PAGE = "https://bme.umich.edu/academics/graduate/graduate-admissions/"
MICHIGAN_BME_MS = "https://bme.umich.edu/academics/graduate/masters/masters-ms-and-mse/"
MICHIGAN_BME_APPLY = MICHIGAN_BME_MS + "graduate-admissions-copy/"
MICHIGAN_BME_CURRICULUM = MICHIGAN_BME_MS + "graduate-curriculum-copy/"
MICHIGAN_ENGLISH = "https://rackham.umich.edu/admissions/applying/tests/"
GATECH_ROBOTICS_CURRICULUM = "https://robotics.gatech.edu/node/142"
NUS_BME_CURRICULUM = "https://cde.nus.edu.sg/bme/curriculum/"
JHU_BME = "jhu_bme_fall_2027"
JHU_BME_PROGRAM = "https://www.bme.jhu.edu/academics/graduate/masters-programs/masters-program/"
JHU_BME_APPLY = JHU_BME_PROGRAM + "apply-to-the-masters-program/"
JHU_BME_COURSES = JHU_BME_PROGRAM + "masters-focus-areas-courses/"
JHU_BME_CATALOGUE = "https://e-catalogue.jhu.edu/engineering/full-time-residential-programs/degree-programs/biomedical-engineering/biomedical-engineering-master-science-engineering/"
JHU_ENGLISH = "https://engineering.jhu.edu/admissions/graduate-admissions/full-time-programs/how-to-apply/international-students/english-proficiency-policy-test-waiver-eligibility/"
PROGRAM_CURRICULA = {
    "bu_me_ms_fall_2027": ("https://www.bu.edu/eng/academics/explore-degree-programs/masters-of-science-ms-in-mechanical-engineering-me/",
                           "tech", ("Decision & Control", "Robotics", "artificial intelligence and machine learning")),
    "duke_me_ms_fall_2027": ("https://mems.duke.edu/academics/masters/study-tracks/", "course",
                             ("Computer Vision", "Introduction to Robotics", "Introduction to Machine Learning")),
    GATECH_ECE: ("https://ece.gatech.edu/academics/graduate/graduate-student-handbook/master-of-science-degree",
                               "tech", ("Digital Signal Processing", "Systems & Controls", "Computer Systems & Software")),
}
ADMISSIONS_SOURCES = {
    **{key:(url,) for key,(url,_,_) in PROGRAM_CURRICULA.items()},
    JHU_BME: (JHU_BME_APPLY, JHU_ENGLISH, JHU_BME_COURSES, JHU_BME_CATALOGUE),
    GATECH_ROBOTICS: (GATECH_ROBOTICS_PAGE, GATECH_ENGLISH, GATECH_ROBOTICS_CURRICULUM),
    GATECH_ECE: (GATECH_ECE_APPLY, GATECH_ENGLISH, GATECH_ECE_PORTAL, PROGRAM_CURRICULA[GATECH_ECE][0]),
    "nus_bme_fall_2027": (NUS_BME_CURRICULUM,),
    MICHIGAN_BME: (MICHIGAN_BME_APPLY, MICHIGAN_BME_MS, MICHIGAN_ENGLISH, MICHIGAN_BME_CURRICULUM),
    "uiuc_ece_meng_fall_2027": ("https://ece.illinois.edu/admissions/graduate/meng-degree",
                                "https://ece.illinois.edu/admissions/graduate/graduate-dates-and-deadlines"),
}


def curriculum_clauses(program_id, term, pages=None):
    if program_id not in PROGRAM_CURRICULA or " ".join(term.casefold().split()) not in {"fall 2027", "2027 fall"}:
        return []
    url, kind, names = PROGRAM_CURRICULA[program_id]
    normalized = next((" ".join(page["text"].split()) for page in pages or [] if page["url"].rstrip("/") == url.rstrip("/")), "")
    clauses = []
    for name in names:
        exact = re.search(re.escape(name),normalized,re.I)
        if pages is not None and not exact:
            continue
        item = dict(url=url,value=name,quote=exact[0] if exact else name,feature=kind, policy="unknown",applicable=True)
        if pages is None:
            item["reviewed_on"] = "2026-12-23"
        clauses.append(item)
    return clauses


def source_scope(program, url):
    """Describe the URL's likely role without treating it as proof of applicability."""
    parts = urlsplit(url)
    if url.rstrip("/") == program["program_url"].rstrip("/"):
        return "target_program"
    host = parts.hostname or ""
    if host.split(".",1)[0] in {"grad", "gradschool", "graduatestudies", "rackham"} and not re.search(r"programs?-degrees|degree-programs",parts.path,re.I):
        return "graduate_school"
    if host.startswith(("engineering.", "eng.", "ece.", "bme.", "cde.")) or re.search(r"/engineering/|/eng/",parts.path,re.I):
        return "school_or_department"
    return "other_official_page"


def discover(program, target, pages, attempted, gaps, *, second_pass=False):
    """Use public metadata only. Candidates are links until their HTML is read."""
    missing = [field for field in PREFERRED if field in gaps]
    is_language_gap = any(field in gaps for field in ("toefl", "ielts", "waiver"))
    search_fields = (["toefl"] if is_language_gap else []) + [field for field in ("features", "prerequisites") if field in gaps]
    # Preserve the old ceiling of five search queries per pass. Give both critical fields a slot.
    urgent = [k for k in ("deadlines","recommendations") if k in gaps]
    if urgent:
        search_fields = (urgent + search_fields)[:5]
    else:
        other = next((k for k in missing if k not in {"toefl","ielts","waiver","features","prerequisites"}), None)
        if other:
            search_fields.append(other)
    query_specs = [(field,f'{target["name"]} {TOPICS[field][0] if field != "toefl" else "graduate English proficiency TOEFL IELTS minimum scores waiver"}'[:300])
                   for field in search_fields]
    if "toefl" in search_fields and len(query_specs)<5:
        query_specs.append(("toefl", f'{target.get("university") or program["domain"]} graduate school international admissions English proficiency test policy TOEFL IELTS'.strip()[:300]))
    query_specs = [(field, (query + " " + str(target.get("term", "")) + " closing date application period")[:350]
                    if field == "deadlines" else query) for field,query in query_specs]
    if second_pass:
        query_specs = [(field,query+" official policy program requirements") for field,query in query_specs]
    configured = bool(os.getenv("TAVILY_API_KEY", "").strip())

    def search(query):
        try:
            return [row["url"] for row in search_candidates(query, [program["domain"]], 3)], False
        except (RuntimeError, ValueError):
            return [], True

    rankings = {field:{} for field in search_fields}
    if program.get("program_id") == "duke_bme_fall_2027" and "features" in missing:
        rankings["features"].update({DUKE_MS_CURRICULUM:15, DUKE_CONCENTRATIONS:14})
    search_failed = False
    if configured:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for (field,_), (urls, failed) in zip(query_specs, pool.map(search, [query for _,query in query_specs])):
                search_failed |= failed
                for index, url in enumerate(urls):
                    rankings[field][url] = max(rankings[field].get(url, 0), 9 - index)

    links = {url:"" for url in program.get("team_review", {}).get("source_urls", [])}
    for page in pages:
        links.update(page.get("links", {}))
    for field in search_fields:
        keywords = set(TOPICS[field][1])
        field_words = {word for word in re.findall(r"[a-z]+", (target.get("field") or "").casefold()) if len(word) > 3}
        if field == "toefl":
            keywords.update(TOPICS["ielts"][1])
            keywords.update(("proficiency", "international"))
        for url, label in links.items():
            path = unquote(urlsplit(url).path).casefold()
            if any(part in path for part in ("/admitted", "/current-students", "/english-language-support-program/", "/news/", "/undergraduate/")):
                continue
            words = set(re.findall(r"[a-z]+", (path + " " + label).casefold()))
            matches = len(words & keywords)
            if field == "features" and field_words and field_words <= words and (
                "department web page" in label.casefold() or words & {"masters", "master", "mse", "ms", "msc"}
            ):
                rankings[field][url] = max(rankings[field].get(url, 0), 17)
            if matches:
                weight = 4 * matches + int(bool(words & {"admission", "admissions", "application", "graduate", "masters"}))
                if field == "features" and words & {"curriculum", "electives", "concentrations"}:
                    weight += 5
                if field == "prerequisites" and words & {"prerequisite", "prerequisites", "preparation"}:
                    weight += 5
                if field == "toefl" and "proficiency" in words:
                    weight += 5
                rankings[field][url] = max(rankings[field].get(url, 0), weight)
    visited = {url.rstrip("/") for url in attempted}
    def relevant_url(url):
        parts = urlsplit(url)
        if any(segment in parts.path for segment in ("/undergraduate/", "/summer/", "/high-school/", "/bachelors/", "/non-degree/")):
            return False
        if program.get("program_id") == JHU_BME and ((parts.hostname or "").startswith("cbid.")
                or any(section in parts.path for section in ("cbid", "engineering-professionals", "applied-biomedical-engineering"))):
            return False
        return not (str(target["degree"]).casefold() in {"ms", "msc", "mse"} and (parts.hostname or "").startswith("meng."))

    candidates = {field:[url for url in sorted(ranking, key=lambda link: (-ranking[link], link))
                        if official_url(url, program["domain"]) and not urlsplit(url).path.lower().endswith(".pdf")
                        and relevant_url(url)]
                  for field,ranking in rankings.items()}
    selected = {field:[] for field in search_fields}
    for field in [*search_fields, *(field for field in ("features", "toefl") if field in selected)]:
        if sum(map(len, selected.values())) >= 6:
            break
        url = next((url for url in candidates[field] if url.rstrip("/") not in visited),None)
        if url:
            visited.add(url.rstrip("/"))
            selected[field].append(url)
    urls = [url for items in selected.values() for url in items]
    return urls[:6], {
        "mode": "tavily_and_official_links" if configured else "official_links",
        "queries": [query for _,query in query_specs] if configured else [],
        "search_failed": search_failed,
        "selected_by_topic": selected,
    }
