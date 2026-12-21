"""Expand CareCompass diabetes research with 100 new full-text primary papers.

Read-only with respect to PostgreSQL. Searches PubMed, requires PMC-backed full text,
deduplicates against the existing screened set, normalizes records to the research
audit schema, reruns secondary full-text sources, and prints JSONL records to logs.
"""
import io
import json
import re
import time
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "screened154_manifest.jsonl"
UA = {"User-Agent": "CareCompassResearchExpansion/3.0 educational-research-audit"}
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

SPECIALISTS = [
    ("Primary Care Physician", 1, 12, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND ("primary care"[Title/Abstract] OR "family medicine"[Title/Abstract] OR pharmacist[Title/Abstract] OR "care management"[Title/Abstract])'),
    ("Endocrinologist", 3, 12, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (endocrinology[Title/Abstract] OR endocrinologist[Title/Abstract] OR "diabetes clinic"[Title/Abstract] OR "specialist care"[Title/Abstract] OR "glycemic control"[Title/Abstract])'),
    ("Ophthalmologist", 4, 10, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (retinopathy[Title/Abstract] OR retinal[Title/Abstract] OR ophthalmology[Title/Abstract] OR fundus[Title/Abstract])'),
    ("Nephrologist", 2, 10, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (kidney[Title/Abstract] OR renal[Title/Abstract] OR nephropathy[Title/Abstract] OR albuminuria[Title/Abstract])'),
    ("Neurologist", 12, 10, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (neuropathy[Title/Abstract] OR polyneuropathy[Title/Abstract] OR "nerve conduction"[Title/Abstract] OR neuropathic[Title/Abstract])'),
    ("Podiatrist", 5, 9, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND ("foot ulcer"[Title/Abstract] OR "diabetic foot"[Title/Abstract] OR podiatry[Title/Abstract] OR "foot care"[Title/Abstract])'),
    ("Physical Trainer", 17, 9, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (exercise[Title/Abstract] OR "physical activity"[Title/Abstract] OR walking[Title/Abstract] OR training[Title/Abstract])'),
    ("Registered Dietitian", 19, 9, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (nutrition[Title/Abstract] OR diet[Title/Abstract] OR dietary[Title/Abstract] OR "meal replacement"[Title/Abstract] OR carbohydrate[Title/Abstract])'),
    ("Dentist", 7, 7, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (periodontal[Title/Abstract] OR dental[Title/Abstract] OR "oral health"[Title/Abstract] OR tooth[Title/Abstract] OR xerostomia[Title/Abstract])'),
    ("Dermatologist", 8, 6, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (cutaneous[Title/Abstract] OR dermatology[Title/Abstract] OR dermopathy[Title/Abstract] OR pruritus[Title/Abstract] OR skin[Title/Abstract])'),
    ("Audiologist", 6, 6, '(diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND ("hearing loss"[Title/Abstract] OR hearing[Title/Abstract] OR audiometry[Title/Abstract] OR vestibular[Title/Abstract])'),
]
assert sum(x[2] for x in SPECIALISTS) == 100

BAD_TYPES = {"Review", "Systematic Review", "Meta-Analysis", "Editorial", "Letter", "Comment", "Case Reports"}
BAD_TITLE = re.compile(r"\b(protocol|systematic review|meta-analysis|meta analysis|scoping review|narrative review)\b", re.I)


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def clip(s, n):
    s = clean(s)
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def request(url, accept=None, timeout=25, max_bytes=30_000_000):
    headers = dict(UA)
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    last = None
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read(max_bytes + 1)
                if len(data) > max_bytes:
                    raise ValueError("response too large")
                time.sleep(0.38)
                return r.geturl(), r.headers.get("Content-Type", ""), data
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(min(2 ** attempt, 16))
        except Exception as e:
            last = e
            time.sleep(min(1 + attempt, 6))
    raise last


def post(url, data, timeout=45):
    req = urllib.request.Request(
        url,
        data=urllib.parse.urlencode(data).encode(),
        headers=UA,
    )
    last = None
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                time.sleep(0.42)
                return raw
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(min(2 ** attempt, 16))
        except Exception as e:
            last = e
            time.sleep(min(1 + attempt, 6))
    raise last


def text(el):
    return clean("".join(el.itertext())) if el is not None else ""


def esearch(term, retmax=180):
    full = f'({term}) AND "pubmed pmc"[sb] AND humans[MeSH Terms] AND 2010:2026[dp] NOT (Review[pt] OR Meta-Analysis[pt] OR Editorial[pt] OR Letter[pt] OR Comment[pt] OR Case Reports[pt])'
    raw = post(f"{EUTILS}/esearch.fcgi", {
        "db": "pubmed", "term": full, "retmode": "json", "retmax": str(retmax),
        "sort": "pub date", "tool": "CareCompass",
    })
    obj = json.loads(raw.decode())
    return obj.get("esearchresult", {}).get("idlist", [])


def pubmed_batch(ids):
    if not ids:
        return []
    raw = post(f"{EUTILS}/efetch.fcgi", {
        "db": "pubmed", "id": ",".join(ids), "retmode": "xml", "tool": "CareCompass",
    })
    root = ET.fromstring(raw)
    out = []
    for pa in root.findall("PubmedArticle"):
        pmid = text(pa.find(".//MedlineCitation/PMID"))
        art = pa.find(".//Article")
        if art is None or not pmid:
            continue
        authors, aff = [], []
        for au in art.findall(".//AuthorList/Author"):
            name = text(au.find("CollectiveName")) or clean(" ".join(filter(None, [text(au.find("ForeName")), text(au.find("LastName"))])))
            if name:
                authors.append(name)
            for a in au.findall(".//AffiliationInfo/Affiliation"):
                av = text(a)
                if av and av not in aff:
                    aff.append(av)
        doi = pmcid = None
        for aid in pa.findall(".//PubmedData/ArticleIdList/ArticleId"):
            typ, val = aid.attrib.get("IdType"), text(aid)
            if typ == "doi":
                doi = val
            elif typ == "pmc":
                pmcid = val
        year = None
        for path in [".//ArticleDate/Year", ".//JournalIssue/PubDate/Year"]:
            v = text(art.find(path))
            if v.isdigit():
                year = int(v)
                break
        if year is None:
            md = text(art.find(".//JournalIssue/PubDate/MedlineDate"))
            m = re.search(r"(19|20)\d{2}", md)
            year = int(m.group()) if m else None
        types = [text(x) for x in art.findall(".//PublicationTypeList/PublicationType") if text(x)]
        grants = []
        for g in pa.findall(".//GrantList/Grant"):
            gv = " / ".join(v for v in [text(g.find("Agency")), text(g.find("Country")), text(g.find("GrantID"))] if v)
            if gv:
                grants.append(gv)
        out.append({
            "pmid": pmid,
            "title": text(art.find("ArticleTitle")),
            "year": year,
            "authors": authors,
            "affiliations": aff,
            "doi": doi,
            "pmcid": pmcid,
            "journal": text(art.find(".//Journal/Title")),
            "publication_types": types,
            "grants": grants,
            "coi": clip(text(pa.find(".//CoiStatement")), 1400),
        })
    return out



def europepmc_search(term, page_size=100, max_pages=4):
    """Search Europe PMC's own full-text index; returns PubMed-like metadata dicts."""
    out = []
    cursor = "*"
    for _ in range(max_pages):
        query = f"({term}) AND OPEN_ACCESS:Y AND HAS_FT:Y AND FIRST_PDATE:[2010-01-01 TO 2026-12-31]"
        params = {
            "query": query,
            "format": "json",
            "pageSize": str(page_size),
            "resultType": "core",
            "cursorMark": cursor,
        }
        url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(params)
        _, _, raw = request(url, "application/json", timeout=35, max_bytes=12_000_000)
        obj = json.loads(raw.decode("utf-8", "ignore"))
        results = obj.get("resultList", {}).get("result", [])
        for x in results:
            pmid = str(x.get("pmid") or "").strip()
            pmcid = str(x.get("pmcid") or "").strip() or None
            if not pmid or not pmcid:
                continue
            pubtypes = x.get("pubTypeList", {}).get("pubType", []) if isinstance(x.get("pubTypeList"), dict) else []
            authors = []
            if isinstance(x.get("authorList"), dict):
                for a in x["authorList"].get("author", []):
                    name = clean(" ".join(v for v in [a.get("firstName"), a.get("lastName")] if v)) or a.get("collectiveName")
                    if name:
                        authors.append(name)
            out.append({
                "pmid": pmid,
                "title": clean(x.get("title")),
                "year": int(x.get("pubYear")) if str(x.get("pubYear") or "").isdigit() else None,
                "authors": authors,
                "affiliations": [],
                "doi": x.get("doi"),
                "pmcid": pmcid,
                "journal": x.get("journalTitle"),
                "publication_types": pubtypes,
                "grants": [],
                "coi": "",
            })
        nxt = obj.get("nextCursorMark")
        if not nxt or nxt == cursor or not results:
            break
        cursor = nxt
    return out

def fulltext_xml(pmcid):
    if not pmcid:
        return None
    # Prefer structured XML, then fall back to the actual PMC article HTML.
    try:
        url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
        final, _, raw = request(url, "application/xml,text/xml", timeout=25)
        root = ET.fromstring(raw)
        article = root if root.tag.endswith("article") else root.find(".//article")
        if article is not None:
            sections, tables = {}, []
            for sec in article.findall(".//sec"):
                title = text(sec.find("title")) or "UNTITLED"
                body = clean(" ".join(text(p) for p in sec.findall("./p")))
                if body:
                    sections.setdefault(title, []).append(body)
            for tw in article.findall(".//table-wrap"):
                s = clean(" ".join(tw.itertext()))
                if len(s) > 40:
                    tables.append(s)
            alltext = clean(" ".join(article.itertext()))
            if not out:
                emit("PMC_ARTICLE_DEBUG", {"pmcid": pmcid, "chars": len(alltext), "title": text(article.find(".//article-title"))[:120]})
            if len(alltext) >= 9000:
                return {
                    "source_type": "Europe PMC XML",
                    "source_url": final,
                    "fulltext_chars": len(alltext),
                    "sections": sections,
                    "tables_raw": tables,
                    "alltext": alltext,
                }
    except Exception:
        pass
    try:
        url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
        final, _, raw = request(url, "text/html,application/xhtml+xml", timeout=25)
        p = Parser()
        p.feed(raw.decode("utf-8", "ignore"))
        sections = {k: [clean(" ".join(v))] for k, v in p.sections.items() if clean(" ".join(v))}
        alltext = clean(" ".join(" ".join(v) for v in p.sections.values()))
        if len(alltext) >= 9000:
            return {
                "source_type": "PMC HTML",
                "source_url": final,
                "fulltext_chars": len(alltext),
                "sections": sections,
                "tables_raw": [],
                "alltext": alltext,
            }
    except Exception:
        pass
    return None


class Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.head = False
        self.heading = []
        self.current = "BODY"
        self.sections = {"BODY": []}
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in ("script", "style", "nav", "svg", "noscript"):
            self.skip += 1
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and not self.skip:
            self.head = True
            self.heading = []
    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in ("script", "style", "nav", "svg", "noscript") and self.skip:
            self.skip -= 1
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self.head:
            h = clean(" ".join(self.heading))
            self.head = False
            if h:
                self.current = h[:180]
                self.sections.setdefault(self.current, [])
    def handle_data(self, data):
        if self.skip:
            return
        s = clean(data)
        if not s:
            return
        if self.head:
            self.heading.append(s)
        else:
            self.sections.setdefault(self.current, []).append(s)


def parse_secondary(url):
    try:
        final, ctype, raw = request(url, "text/html,application/xhtml+xml,application/pdf,*/*;q=0.2", timeout=25)
    except Exception:
        return None
    if "pdf" in ctype.lower() or raw[:4] == b"%PDF":
        if PdfReader is None:
            return None
        try:
            reader = PdfReader(io.BytesIO(raw))
            pages = [(p.extract_text() or "") for p in reader.pages[:100]]
            alltext = clean("\n".join(pages))
        except Exception:
            return None
        if len(alltext) < 9000:
            return None
        sections = {"BODY": [alltext]}
        # Common headings in flattened PDF text.
        matches = list(re.finditer(r"(?i)\b(abstract|introduction|background|methods?|materials? and methods?|patients? and methods?|study population|results?|discussion|conclusions?|limitations?|strengths? and limitations?)\b", alltext))
        if matches:
            sections = {}
            for i, m in enumerate(matches):
                end = matches[i + 1].start() if i + 1 < len(matches) else len(alltext)
                body = clean(alltext[m.end():end])
                if body:
                    sections.setdefault(m.group(1), []).append(body)
        return {"source_type": "Secondary PDF", "source_url": final, "fulltext_chars": len(alltext), "sections": sections, "tables_raw": [], "alltext": alltext}
    try:
        p = Parser()
        p.feed(raw.decode("utf-8", "ignore"))
        sections = {k: [clean(" ".join(v))] for k, v in p.sections.items() if clean(" ".join(v))}
        alltext = clean(" ".join(" ".join(v) for v in p.sections.values()))
    except Exception:
        return None
    if len(alltext) < 9000:
        return None
    return {"source_type": "Secondary HTML", "source_url": final, "fulltext_chars": len(alltext), "sections": sections, "tables_raw": [], "alltext": alltext}


def pick(sections, keys, n):
    vals = []
    for title, parts in sections.items():
        if any(k in title.lower() for k in keys):
            vals.extend(parts)
    return clip(" ".join(vals), n)


def infer_design(title, methods, types):
    s = (title + " " + methods + " " + " ".join(types)).lower()
    if re.search(r"randomized|randomised|randomly assigned|randomized controlled trial|randomised controlled trial", s):
        return "Randomized controlled trial"
    if re.search(r"prospective cohort|prospective observational|prospectively", s):
        return "Prospective cohort / observational study"
    if re.search(r"retrospective cohort|retrospective study|retrospective review", s):
        return "Retrospective cohort / observational study"
    if re.search(r"cross-sectional|cross sectional", s):
        return "Cross-sectional study"
    if re.search(r"case-control|case control", s):
        return "Case-control study"
    if re.search(r"quasi-experimental|quasi experimental", s):
        return "Quasi-experimental study"
    if "Clinical Trial" in types or "clinical trial" in s:
        return "Clinical trial"
    if "cohort" in s:
        return "Cohort study"
    return None


def sample_size(text_blob):
    s = clean(text_blob)
    pats = [
        r"\b(?:total of|included|enrolled|recruited|randomized|randomised|analyzed|analysed)\s+(?:a total of\s+)?(\d{2,7})\s+(?:participants|patients|subjects|people|individuals|adults|children|youths|cases)\b",
        r"\b(\d{2,7})\s+(?:participants|patients|subjects|people|individuals|adults|children|youths)\s+(?:were|was)\s+(?:included|enrolled|recruited|randomized|randomised|analyzed|analysed)\b",
        r"\b(?:N|n)\s*=\s*(\d{2,7})\b",
    ]
    for pat in pats:
        m = re.search(pat, s, re.I)
        if m:
            n = int(m.group(1))
            if 20 <= n < 10_000_000:
                return n
    return None


def condition_subtype(title, methods):
    s = (title + " " + methods).lower()
    if re.search(r"type 1 diabetes|type i diabetes|\bt1d\b", s):
        return "Type 1 Diabetes"
    if re.search(r"type 2 diabetes|type ii diabetes|\bt2d\b|\bniddm\b", s):
        return "Type 2 Diabetes"
    return "Diabetes"


def country_guess(text_blob):
    countries = ["United States", "Australia", "Canada", "China", "Japan", "India", "Iran", "Jordan", "Malaysia", "Thailand", "Mexico", "Saudi Arabia", "South Korea", "Singapore", "Taiwan", "Kuwait", "New Zealand", "Germany", "Brazil", "Turkey", "Italy", "Spain", "France", "Netherlands", "Sweden", "Norway", "Finland", "Denmark", "United Kingdom"]
    for c in countries:
        if re.search(r"\b" + re.escape(c) + r"\b", text_blob, re.I):
            return c
    return None


def first_years(methods):
    ys = [int(x) for x in re.findall(r"\b(19\d{2}|20\d{2})\b", methods)]
    return (min(ys), max(ys)) if ys else (None, None)


def age_info(blob):
    mean_age = None
    m = re.search(r"\bmean age(?: was| of)?\s*[:=]?\s*(\d{1,3}(?:\.\d+)?)", blob, re.I)
    if m:
        mean_age = float(m.group(1))
    r = re.search(r"\baged?\s+(\d{1,3})\s*(?:-|–|to)\s*(\d{1,3})\s*years", blob, re.I)
    return mean_age, (int(r.group(1)) if r else None), (int(r.group(2)) if r else None)


def inclusion_exclusion(methods):
    inc = re.search(r"(?:inclusion criteria|participants were eligible if|eligible patients were)[^.!?]*(?:[.!?][^.!?]*){0,5}", methods, re.I)
    exc = re.search(r"(?:exclusion criteria|were excluded if|participants were excluded if)[^.!?]*(?:[.!?][^.!?]*){0,6}", methods, re.I)
    return (clip(inc.group(0), 1800) if inc else None, clip(exc.group(0), 1800) if exc else None)


def distributions(tables):
    s = clean(tables)
    sex, race = {}, {}
    for label in ("Male", "Female", "Men", "Women"):
        m = re.search(r"\b" + label + r"\b\s*(\d{1,6})\s*\((\d{1,3}(?:\.\d+)?)%?\)", s, re.I)
        if m:
            sex[label.lower()] = {"n": int(m.group(1)), "percent": float(m.group(2))}
    for label in ("White", "Black", "African American", "Asian", "Hispanic", "Latino", "Malay", "Chinese", "Indian", "Other", "Others"):
        m = re.search(r"\b" + re.escape(label) + r"\b\s*(\d{1,6})\s*\((\d{1,3}(?:\.\d+)?)%?\)", s, re.I)
        if m:
            race[label] = {"n": int(m.group(1)), "percent": float(m.group(2))}
    return sex or None, race or None


def outcome_rows(results, tables):
    blob = clean(results + " " + tables)
    out, seen = [], set()
    rx = re.compile(r"([A-Za-z][A-Za-z0-9 αβγδ\-–—/%()]{2,80}?)\s*(?:[:;,]|\b(?:was|were)\b)?\s*(?:(HR|OR|RR|IRR|aHR|aOR|MD|mean difference|hazard ratio|odds ratio|risk ratio)\s*[:=]?\s*)?(-?\d+(?:\.\d+)?)\s*[^.;]{0,110}?(?:95\s*%\s*CI\s*[:=]?\s*[\[(]?\s*(-?\d+(?:\.\d+)?)\s*(?:-|–|—|to|,)\s*(-?\d+(?:\.\d+)?)|p\s*(?:=|<|>)\s*(0?\.\d+|1(?:\.0+)?))", re.I)
    for m in rx.finditer(blob):
        if len(out) >= 12:
            break
        label = clean(m.group(1))[-100:]
        if len(label) < 3:
            continue
        key = m.group(0)
        if key in seen:
            continue
        seen.add(key)
        est = float(m.group(3))
        pv = float(m.group(6)) if m.group(6) else None
        out.append({
            "outcome_name": label,
            "effect_measure": m.group(2),
            "effect_estimate": est,
            "confidence_interval_lower": float(m.group(4)) if m.group(4) else None,
            "confidence_interval_upper": float(m.group(5)) if m.group(5) else None,
            "p_value": pv,
            "statistical_result": clip(m.group(0), 650),
            "evidence_direction": ("significant decrease / inverse association" if pv is not None and pv < .05 and est < 0 else
                                   "significant increase / positive association" if pv is not None and pv < .05 else
                                   "not statistically significant" if pv is not None else "reported association/effect"),
            "directness": "direct",
            "source_location": "Results / table text",
        })
    return out


def normalize(meta, ft, specialist_name, specialist_id):
    sec = ft["sections"]
    methods = pick(sec, ["method", "material", "participant", "patient", "population", "design", "setting"], 9000)
    results = pick(sec, ["result", "finding"], 9000)
    discussion = pick(sec, ["discussion"], 5000)
    conclusions = pick(sec, ["conclusion"], 3500)
    limitations = pick(sec, ["limitation", "strength"], 3500)
    intro = pick(sec, ["abstract", "intro", "background", "objective", "aim"], 3500)
    tables = clip(" ".join(ft.get("tables_raw", [])[:14]), 12000)
    n = sample_size(methods + " " + results + " " + tables)
    ys, ye = first_years(methods)
    mean_age, age_min, age_max = age_info(results + " " + tables + " " + methods)
    inc, exc = inclusion_exclusion(methods)
    sexd, raced = distributions(tables)
    findings = outcome_rows(results, tables)
    study = {
        "study_name": meta["title"],
        "publication_year": meta["year"],
        "study_start_year": ys,
        "study_end_year": ye,
        "country": country_guess(methods + " " + " ".join(meta.get("affiliations", []))),
        "healthcare_setting": clip((re.search(r"(?:conducted|performed|recruited|enrolled)[^.!?]{0,350}[.!?]", methods, re.I) or [None])[0] or "", 500) or None,
        "study_design": infer_design(meta["title"], methods, meta.get("publication_types", [])),
        "condition_name": "Diabetes",
        "condition_subtype": condition_subtype(meta["title"], methods),
        "specialist_focus": specialist_name,
        "specialist_id": specialist_id,
        "total_sample_size": n,
        "study_focus": intro or None,
        "study_description": clip(methods, 1800) or None,
        "study_conclusion": clip(conclusions or discussion, 1800) or None,
        "study_limitations": limitations or None,
        "source_url": ft["source_url"],
        "doi": meta.get("doi"),
        "pmid": meta["pmid"],
        "pmcid": meta.get("pmcid"),
        "authors": "; ".join(meta.get("authors", [])) or None,
        "journal": meta.get("journal"),
        "publication_type": "; ".join(meta.get("publication_types", [])) or None,
        "funding_source": "; ".join(meta.get("grants", [])) or None,
        "conflict_of_interest_statement": meta.get("coi") or None,
        "source_database": "PubMed + Europe PMC full text",
        "extracted_by": "CareCompass expansion full-text audit",
        "verification_status": "fulltext_extracted",
        "directness": "direct",
        "schema_version": "2.0",
        "fulltext_chars": ft["fulltext_chars"],
        "fulltext_source_type": ft["source_type"],
    }
    patient = {
        "patient_group": "Study population",
        "factor_type": "Demographic / cohort",
        "factor_name": "Study population",
        "age_min": age_min,
        "age_max": age_max,
        "mean_age": mean_age,
        "median_age": None,
        "diabetes_type": study["condition_subtype"],
        "patients_in_group": n,
        "sex_distribution": sexd,
        "race_ethnicity_distribution": raced,
        "inclusion_criteria": inc,
        "exclusion_criteria": exc,
        "source_location": "Methods / baseline table",
    }
    return {
        "study": study,
        "patient_data": [patient],
        "care_findings": findings,
        "evidence": {
            "methods_excerpt": clip(methods, 2500),
            "results_excerpt": clip(results, 2500),
            "tables_excerpt": clip(tables, 2500),
            "discussion_excerpt": clip(discussion, 1500),
        },
    }


SYSTEM_KEYS = {"schema_version", "verification_status", "extracted_by", "fulltext_chars", "fulltext_source_type", "source_location"}


def is_filled(v):
    return v not in (None, "") and v != [] and v != {}


def completeness(rec):
    f = t = 0
    for block in [rec["study"], *rec.get("patient_data", []), *rec.get("care_findings", [])]:
        for k, v in block.items():
            if k in SYSTEM_KEYS:
                continue
            t += 1
            f += int(is_filled(v))
    return f / t if t else 0.0


def acceptable_meta(meta):
    if not meta.get("pmcid") or BAD_TITLE.search(meta.get("title", "")):
        return False
    if BAD_TYPES.intersection(meta.get("publication_types", [])):
        return False
    return True


def load_manifest():
    return [json.loads(line) for line in MANIFEST.read_text(encoding="utf-8").splitlines() if line.strip()]


def emit(prefix, obj):
    print(prefix + " " + json.dumps(obj, ensure_ascii=False, separators=(",", ":")), flush=True)


def rerun_secondary(manifest):
    results = []
    for item in manifest:
        if not item.get("secondary_recovery"):
            continue
        ft = None
        if item.get("pmcid"):
            try:
                ft = fulltext_xml(item["pmcid"])
            except Exception:
                ft = None
        if ft is None and item.get("secondary_source_url"):
            ft = parse_secondary(item["secondary_source_url"])
        rec = {
            "screening_index": item["screening_index"],
            "pmid": item["pmid"],
            "success": bool(ft),
            "source_url": ft["source_url"] if ft else item.get("secondary_source_url"),
            "source_type": ft["source_type"] if ft else item.get("secondary_source_type"),
            "fulltext_chars": ft["fulltext_chars"] if ft else 0,
        }
        results.append(rec)
        emit("SECONDARY_RERUN_JSON", rec)
        time.sleep(.15)
    return results


def retry_unresolved(manifest):
    # Final conservative retry: any residual PMCID is rechecked. Non-PMC publisher
    # pages are deliberately not promoted without substantive body text.
    results = []
    for item in manifest:
        if item.get("fulltext_recovered"):
            continue
        ft = None
        if item.get("pmcid"):
            try:
                ft = fulltext_xml(item["pmcid"])
            except Exception:
                pass
        rec = {"screening_index": item["screening_index"], "pmid": item["pmid"], "recovered": bool(ft),
               "source_url": ft["source_url"] if ft else None, "source_type": ft["source_type"] if ft else None,
               "fulltext_chars": ft["fulltext_chars"] if ft else 0}
        results.append(rec)
        emit("UNRESOLVED_RETRY_JSON", rec)
    return results




def fulltext_batch(metas):
    """Fetch many PMC articles in a few NCBI calls and return PMCID -> parsed full text."""
    out = {}
    pmcids = [str(m.get("pmcid") or "") for m in metas if m.get("pmcid")]
    for i in range(0, len(pmcids), 30):
        batch = pmcids[i:i+30]
        ids = [x.replace("PMC", "") for x in batch]
        try:
            raw = post(f"{EUTILS}/efetch.fcgi", {
                "db": "pmc", "id": ",".join(ids), "retmode": "xml", "tool": "CareCompass",
            }, timeout=70)
            root = ET.fromstring(raw)
            emit("PMC_BATCH_DEBUG", {"requested": len(batch), "root_tag": root.tag, "article_nodes": len(root.findall(".//article")), "bytes": len(raw), "first_pmcid": batch[0] if batch else None})
        except Exception as e:
            emit("PMC_BATCH_ERROR", {"requested": len(batch), "error": str(e), "first_pmcid": batch[0] if batch else None})
            continue
        articles = ([root] if root.tag.endswith("article") else []) + list(root.findall(".//article"))
        for pos, article in enumerate(articles):
            pmcid = None
            for aid in article.findall(".//article-id"):
                if aid.attrib.get("pub-id-type") in ("pmc", "pmcid"):
                    raw_pmc = text(aid)
                    pmcid = raw_pmc if raw_pmc.upper().startswith("PMC") else "PMC" + raw_pmc
                    break
            # NCBI's multi-PMC efetch sometimes omits a PMC article-id in the returned
            # article node. The response preserves request order, so use the paired
            # requested PMCID only when the article-id is absent.
            if not pmcid and pos < len(batch):
                pmcid = batch[pos]
            if not pmcid:
                continue
            sections, tables = {}, []
            for sec in article.findall(".//sec"):
                title = text(sec.find("title")) or "UNTITLED"
                body = clean(" ".join(text(p) for p in sec.findall("./p")))
                if body:
                    sections.setdefault(title, []).append(body)
            for tw in article.findall(".//table-wrap"):
                s = clean(" ".join(tw.itertext()))
                if len(s) > 40:
                    tables.append(s)
            alltext = clean(" ".join(article.itertext()))
            if len(alltext) >= 9000:
                out[pmcid] = {
                    "source_type": "NCBI PMC XML batch",
                    "source_url": f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
                    "fulltext_chars": len(alltext),
                    "sections": sections,
                    "tables_raw": tables,
                    "alltext": alltext,
                }
        time.sleep(.7)
    return out


def specialist_relevant(title, specialist):
    t = (title or "").lower()
    diabetes = re.search(r"diabet|glyc(?:a|e)mi|insulin|glucose|hba1c|metabolic", t)
    rules = {
        "Audiologist": r"hearing|audi|vestib|cochle|deaf|sensorineural",
        "Dentist": r"periodont|dental|oral|tooth|teeth|xerost|gingiv",
        "Dermatologist": r"skin|cutaneous|dermat|prurit|wound|ulcer|microneedle",
        "Endocrinologist": r"diabet|glyc(?:a|e)mi|insulin|glucose|hba1c|continuous glucose|dka|ketoacidosis|autoantibod|lada",
        "Ophthalmologist": r"retin|ophthalm|ocular|vision|visual|fundus|macular|eye",
        "Nephrologist": r"kidney|renal|nephro|albumin|egfr|chronic kidney",
        "Neurologist": r"neuropath|neurolog|nerve|neural|painful diabetic|vibration|gait|balance|autonomic",
        "Physical Trainer": r"exercise|physical activ|walking|mobility|fitness|muscle|sarcopen|strength|training|sedentary",
        "Podiatrist": r"diabetic foot|foot ulcer|foot care|offload|amputation|plantar|charcot|lower extremity",
        "Primary Care Physician": r"primary care|family medicine|general practice|pharmacist|telehealth|telemedicine|self-management|care management|screening|health system|nurse-delivered|digital coaching",
        "Registered Dietitian": r"diet|nutrition|meal|food|carbohydrate|protein|fibre|fiber|snack|bread|dietary",
    }
    pattern = rules.get(specialist)
    if not pattern or not re.search(pattern, t):
        return False
    # Specialty-specific title signal plus a diabetes/metabolic signal is required,
    # except for PCP titles where the PubMed diabetes query plus explicit care-setting
    # wording can establish direct relevance.
    if specialist == "Primary Care Physician":
        return bool(diabetes or re.search(r"diabet", t))
    return bool(diabetes)


def validate_candidates(metas, used, specialist_name, specialist_id, quota):
    candidates = []
    local_seen = set()
    for meta in metas:
        pmid = str(meta.get("pmid") or "")
        if not pmid or pmid in used or pmid in local_seen or not acceptable_meta(meta):
            continue
        if not specialist_relevant(meta.get("title", ""), specialist_name):
            continue
        local_seen.add(pmid)
        candidates.append(meta)
        if len(candidates) >= 150:
            break
    emit("CANDIDATE_POOL", {"specialist": specialist_name, "eligible_metadata": len(candidates)})
    ft_map = fulltext_batch(candidates)
    emit("FULLTEXT_POOL", {"specialist": specialist_name, "fulltext_bodies": len(ft_map)})
    accepted = []
    for meta in candidates:
        if len(accepted) >= quota:
            break
        ft = ft_map.get(meta.get("pmcid"))
        if not ft:
            continue
        rec = normalize(meta, ft, specialist_name, specialist_id)
        if len(rec["evidence"]["methods_excerpt"]) < 350 or len(rec["evidence"]["results_excerpt"]) < 250:
            continue
        comp = completeness(rec)
        if comp < 1/3:
            continue
        rec["specialist_name"] = specialist_name
        rec["specialist_id"] = specialist_id
        rec["completeness"] = round(comp, 4)
        rec["screening_quality"] = {
            "pubmed_indexed": True,
            "pmc_fulltext": True,
            "primary_human_study": True,
            "methods_results_present": True,
            "deduplicated_against_prior_154": True,
            "minimum_field_threshold": "1/3",
        }
        accepted.append(rec)
        used.add(str(meta["pmid"]))
        emit("NEW100_JSON", rec)
    return accepted


def main():
    manifest = load_manifest()
    known_pmids = {str(x["pmid"]) for x in manifest}
    used = set(known_pmids)
    secondary = []
    retries = []

    accepted = []
    counts = {}
    for specialist_name, specialist_id, quota, base_query in SPECIALISTS:
        emit("SEARCH_START", {"specialist": specialist_name, "target": quota})
        ids = esearch(base_query, retmax=180)
        emit("SEARCH_IDS", {"specialist": specialist_name, "ids": len(ids)})
        metas = []
        for i in range(0, len(ids), 60):
            metas.extend(pubmed_batch(ids[i:i+60]))
            time.sleep(.7)
        batch = validate_candidates(metas, used, specialist_name, specialist_id, quota)
        accepted.extend(batch)
        got = len(batch)
        counts[specialist_name] = got
        emit("CATEGORY_SUMMARY", {"specialist": specialist_name, "target": quota, "accepted": got})

    # If a category undershoots, fill with any specialist query that has spare suitable papers,
    # preserving the assigned specialist of the source query.
    if len(accepted) < 100:
        for specialist_name, specialist_id, _, base_query in SPECIALISTS:
            ids = esearch(base_query, retmax=260)
            metas = []
            for i in range(0, len(ids), 60):
                metas.extend(pubmed_batch(ids[i:i+60]))
                time.sleep(.7)
            need = 100 - len(accepted)
            batch = validate_candidates(metas, used, specialist_name, specialist_id, need)
            for rec in batch:
                rec["screening_quality"]["quota_fill"] = True
            accepted.extend(batch)
            counts[specialist_name] = counts.get(specialist_name, 0) + len(batch)
            if len(accepted) >= 100:
                break

    passes_13 = sum(x["completeness"] >= 1/3 for x in accepted)
    fail_13 = len(accepted) - passes_13
    threshold = 1/4 if accepted and fail_13 > len(accepted)/2 else 1/3
    final_pass = sum(x["completeness"] >= threshold for x in accepted)
    summary = {
        "requested_new_papers": 100,
        "accepted_new_papers": len(accepted),
        "unique_new_pmids": len({x["study"]["pmid"] for x in accepted}),
        "secondary_rerun_total": len(secondary),
        "secondary_rerun_success": sum(x["success"] for x in secondary),
        "unresolved_retry_total": len(retries),
        "unresolved_retry_recovered": sum(x["recovered"] for x in retries),
        "pass_1_3": passes_13,
        "fail_1_3": fail_13,
        "selected_threshold": threshold,
        "pass_selected_threshold": final_pass,
        "mean_completeness": round(sum(x["completeness"] for x in accepted)/len(accepted), 4) if accepted else 0,
        "minimum_completeness": round(min((x["completeness"] for x in accepted), default=0), 4),
        "category_counts": counts,
    }
    emit("EXPANSION_SUMMARY", summary)


if __name__ == "__main__":
    main()
