"""Find high-information diabetes cohort papers for clustering geometry, not specialist labels."""
import json, os, re, time
from collections import defaultdict, Counter
from pathlib import Path
import psycopg

import research_demographic_expansion_base as base
from targeted_demographic_expansion import (
    table_age_info, baseline_tables, bmi_info, explicit_sex_distribution,
    explicit_race_distribution, comorbidity_info, severity_info,
)

ROOT=Path(__file__).resolve().parent
TARGET=40
MAX_PER_COUNTRY=7

FILTER='AND humans[MeSH Terms] AND hasabstract[text] AND (ffrft[Filter]) AND (journal article[pt] OR clinical trial[pt] OR observational study[pt] OR comparative study[pt])'
QUERIES=[
    f'((diabetes[Title] OR diabetic[Title] OR "type 2 diabetes"[Title/Abstract] OR "type 1 diabetes"[Title/Abstract]) AND (BMI[Title/Abstract] OR "body mass index"[Title/Abstract]) AND ("baseline characteristics"[Title/Abstract] OR demographic*[Title/Abstract] OR cohort[Title/Abstract])) {FILTER}',
    f'((diabetes[Title] OR diabetic[Title]) AND (BMI[Title/Abstract] OR "body mass index"[Title/Abstract]) AND (race[Title/Abstract] OR ethnicity[Title/Abstract] OR racial[Title/Abstract] OR ethnic[Title/Abstract])) {FILTER}',
    f'((diabetes[Title] OR diabetic[Title]) AND (BMI[Title/Abstract] OR obesity[Title/Abstract]) AND (comorbid*[Title/Abstract] OR complication*[Title/Abstract] OR severity[Title/Abstract] OR stage[Title/Abstract])) {FILTER}',
    f'(("type 1 diabetes"[Title/Abstract] OR T1D[Title/Abstract]) AND (BMI[Title/Abstract] OR "body mass index"[Title/Abstract]) AND (cohort[Title/Abstract] OR cross-sectional[Title/Abstract] OR baseline[Title/Abstract])) {FILTER}',
]

def known_pmids():
    out=set()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pmid FROM case_studies WHERE pmid IS NOT NULL")
            out={str(x[0]) for x in cur.fetchall() if x[0]}
    m=ROOT/"research_targeted"/"demographic_targeted_clean_manifest.jsonl"
    if m.exists():
        for line in m.read_text(encoding="utf-8").splitlines():
            if line.strip():
                x=json.loads(line)
                if x.get("pmid"): out.add(str(x["pmid"]))
    return out

def eligible_diabetes_cohort(meta):
    title=(meta.get("title") or "").casefold()
    if "gestational" in title or "prediabet" in title or "pre-diabet" in title:
        return False
    return bool(re.search(r"\\btype\\s*[12]\\b|\\bt[12]d\\b|\\bdiabetic\\b", title))

def build_record(meta,ft):
    rec=base.normalize(meta,ft,"Demographic Reference",None)
    tables=ft.get("tables_raw",[])
    baseline=base.clean(" ".join(baseline_tables(tables)))
    mean_age,age_min,age_max=table_age_info(tables)
    bmi,bmi_sd,bmi_source=bmi_info(baseline)
    sex=explicit_sex_distribution(tables)
    race=explicit_race_distribution(tables)
    comorb=comorbidity_info(tables)
    severity=severity_info(base.clean(" ".join(tables[:20])))

    patient=rec["patient_data"][0]
    patient["mean_age"]=mean_age
    patient["age_min"]=age_min
    patient["age_max"]=age_max
    patient["mean_bmi"]=bmi
    patient["bmi_sd"]=bmi_sd
    patient["sex_distribution"]=sex
    patient["race_ethnicity_distribution"]=race
    patient["comorbidities"]=comorb
    patient["severity_markers"]=severity
    patient["demographic_source_excerpt"]=base.clip(
        " ".join(x for x in [bmi_source or "",baseline[:6500]] if x),7500
    ) or None

    fields={
        "age":any(x is not None for x in (mean_age,age_min,age_max)),
        "bmi":bmi is not None,
        "sex":bool(sex),
        "race_ethnicity":bool(race),
        "comorbidities":bool(comorb),
        "severity_stage":bool(severity),
    }
    rec["targeted_demographic_fields"]=fields
    rec["targeted_field_count"]=sum(fields.values())
    rec["demographic_reference"]=True
    rec["specialist_support_eligible"]=False
    rec["completeness"]=round(base.completeness(rec),4)
    return rec

def score(rec):
    f=rec["targeted_demographic_fields"]
    return (
        4*int(f["bmi"]) + 3*int(f["age"]) + 2*int(f["race_ethnicity"]) +
        2*int(f["comorbidities"]) + 2*int(f["severity_stage"]) + int(f["sex"]) +
        rec["completeness"]
    )

def main():
    used=known_pmids()
    ids=[]
    seen=set()
    for q in QUERIES:
        for pmid in base.esearch(q,retmax=220):
            if pmid not in seen and pmid not in used:
                ids.append(pmid); seen.add(pmid)
        time.sleep(.6)
    base.emit("GEOMETRY_SEARCH_POOL",{"unique_candidate_pmids":len(ids)})

    metas=[]
    for i in range(0,len(ids),70):
        metas.extend(base.pubmed_batch(ids[i:i+70]))
        time.sleep(.6)
    metas=[m for m in metas if str(m.get("pmid")) not in used and base.acceptable_meta(m) and eligible_diabetes_cohort(m)]
    # Recent papers first only as a tie breaker; richness decides acceptance.
    metas.sort(key=lambda m:(-(m.get("year") or 0),str(m.get("pmid"))))
    base.emit("GEOMETRY_METADATA_POOL",{"acceptable_metadata":len(metas)})

    candidates=[]
    # Work in chunks so we can stop once there is a large enough rich pool.
    for start in range(0,len(metas),60):
        batch=metas[start:start+60]
        ftmap=base.fulltext_batch(batch)
        for meta in batch:
            ft=ftmap.get(meta.get("pmcid"))
            if not ft: continue
            rec=build_record(meta,ft)
            f=rec["targeted_demographic_fields"]
            # Condition is already a model feature, so a directly extractable
            # age + BMI pair is sufficient geometry. Extra context improves ranking.
            if not f["age"] or not f["bmi"]:
                continue
            if rec["completeness"]<1/3:
                continue
            if len(rec["evidence"]["methods_excerpt"])<300 or len(rec["evidence"]["results_excerpt"])<200:
                continue
            candidates.append(rec)
        if len(candidates)>=120:
            break

    candidates.sort(key=lambda r:(-score(r),-r["targeted_field_count"],-(r["study"].get("publication_year") or 0)))
    selected=[]
    country_counts=Counter()
    for rec in candidates:
        country=rec["study"].get("country") or "Unknown"
        if country_counts[country]>=MAX_PER_COUNTRY:
            continue
        selected.append(rec); country_counts[country]+=1
        if len(selected)>=TARGET: break
    # If country cap prevents filling, fill from remaining high-information papers.
    if len(selected)<TARGET:
        chosen={str(x["study"]["pmid"]) for x in selected}
        for rec in candidates:
            if str(rec["study"]["pmid"]) in chosen: continue
            selected.append(rec); chosen.add(str(rec["study"]["pmid"]))
            if len(selected)>=TARGET: break

    field_counts=defaultdict(int)
    for rec in selected:
        for k,v in rec["targeted_demographic_fields"].items(): field_counts[k]+=int(v)
        base.emit("GEOMETRY_PAPER_JSON",rec)

    base.emit("GEOMETRY_EXPANSION_SUMMARY",{
        "requested":TARGET,"accepted":len(selected),
        "unique_pmids":len({str(x["study"]["pmid"]) for x in selected}),
        "rich_candidate_pool":len(candidates),
        "field_coverage":dict(field_counts),
        "papers_with_4plus_fields":sum(x["targeted_field_count"]>=4 for x in selected),
        "papers_with_5plus_fields":sum(x["targeted_field_count"]>=5 for x in selected),
        "countries":dict(country_counts),
        "mean_completeness":round(sum(x["completeness"] for x in selected)/len(selected),4) if selected else 0,
        "minimum_completeness":round(min((x["completeness"] for x in selected),default=0),4),
    })

if __name__=="__main__":
    main()
