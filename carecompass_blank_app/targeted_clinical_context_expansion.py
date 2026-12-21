"""Targeted expansion for comorbidity and complication-severity clustering context.

These papers shape research geometry only. They do not create specialist labels.
"""
import json, os, re, time
from collections import Counter, defaultdict
from pathlib import Path
import psycopg

import research_demographic_expansion_base as base
from targeted_demographic_expansion import (
    table_age_info, baseline_tables, bmi_info, explicit_sex_distribution,
    explicit_race_distribution, comorbidity_info, severity_info,
)

ROOT=Path(__file__).resolve().parent
TARGET=30
MAX_PER_COUNTRY=6

FILTER='AND humans[MeSH Terms] AND hasabstract[text] AND ffrft[Filter] AND (journal article[pt] OR observational study[pt] OR clinical trial[pt] OR comparative study[pt])'
QUERIES=[
    f'(("type 2 diabetes"[Title/Abstract] OR T2D[Title/Abstract]) AND (comorbid*[Title/Abstract] OR multimorbid*[Title/Abstract] OR "microvascular complications"[Title/Abstract]) AND (baseline[Title/Abstract] OR demographic*[Title/Abstract] OR BMI[Title/Abstract])) {FILTER}',
    f'(("type 1 diabetes"[Title/Abstract] OR T1D[Title/Abstract]) AND (comorbid*[Title/Abstract] OR complication*[Title/Abstract]) AND (baseline[Title/Abstract] OR demographic*[Title/Abstract] OR BMI[Title/Abstract])) {FILTER}',
    f'((diabet*[Title/Abstract]) AND (retinopathy[Title/Abstract] OR nephropathy[Title/Abstract] OR neuropathy[Title/Abstract] OR "diabetic foot"[Title/Abstract]) AND (severity[Title/Abstract] OR stage[Title/Abstract] OR grade[Title/Abstract]) AND (baseline[Title/Abstract] OR BMI[Title/Abstract] OR demographic*[Title/Abstract])) {FILTER}',
    f'(("type 2 diabetes"[Title/Abstract]) AND (hypertension[Title/Abstract] OR "chronic kidney disease"[Title/Abstract] OR cardiovascular[Title/Abstract] OR neuropathy[Title/Abstract]) AND ("clinical characteristics"[Title/Abstract] OR "baseline characteristics"[Title/Abstract])) {FILTER}',
]

def known_pmids():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pmid FROM case_studies WHERE pmid IS NOT NULL")
            return {str(row[0]) for row in cur.fetchall() if row[0]}

def eligible_title(meta):
    title=(meta.get("title") or "").casefold()
    if "gestational" in title or "prediabet" in title or "pre-diabet" in title:
        return False
    return bool(re.search(r"\btype\s*[12]\b|\bt[12]d\b|\bdiabet",title))

def build_record(meta,ft):
    rec=base.normalize(meta,ft,"Clinical Context Reference",None)
    tables=ft.get("tables_raw",[])
    baseline=base.clean(" ".join(baseline_tables(tables)))
    mean_age,age_min,age_max=table_age_info(tables)
    bmi,bmi_sd,bmi_source=bmi_info(baseline)
    sex=explicit_sex_distribution(tables)
    race=explicit_race_distribution(tables)
    comorb=comorbidity_info(tables)
    severity=severity_info(base.clean(" ".join(tables[:24])))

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
        " ".join(x for x in [bmi_source or "",baseline[:7000]] if x),8000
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
    rec["clinical_context_reference"]=True
    rec["specialist_support_eligible"]=False
    rec["completeness"]=round(base.completeness(rec),4)
    return rec

def richness(rec):
    f=rec["targeted_demographic_fields"]
    return (
        4*int(f["comorbidities"]) + 4*int(f["severity_stage"]) +
        2*int(f["bmi"]) + 2*int(f["age"]) + int(f["sex"]) +
        int(f["race_ethnicity"]) + rec["completeness"]
    )

def main():
    used=known_pmids()
    ids=[]; seen=set()
    for query in QUERIES:
        for pmid in base.esearch(query,retmax=260):
            if pmid not in used and pmid not in seen:
                ids.append(pmid); seen.add(pmid)
        time.sleep(.6)
    base.emit("CONTEXT_SEARCH_POOL",{"candidate_pmids":len(ids)})

    metas=[]
    for i in range(0,len(ids),70):
        metas.extend(base.pubmed_batch(ids[i:i+70]))
        time.sleep(.6)
    metas=[
        meta for meta in metas
        if str(meta.get("pmid")) not in used
        and base.acceptable_meta(meta)
        and eligible_title(meta)
    ]
    metas.sort(key=lambda meta:(-(meta.get("year") or 0),str(meta.get("pmid"))))
    base.emit("CONTEXT_METADATA_POOL",{"acceptable_metadata":len(metas)})

    candidates=[]
    for start in range(0,len(metas),60):
        batch=metas[start:start+60]
        ftmap=base.fulltext_batch(batch)
        for meta in batch:
            ft=ftmap.get(meta.get("pmcid"))
            if not ft:
                continue
            rec=build_record(meta,ft)
            f=rec["targeted_demographic_fields"]
            if not (f["comorbidities"] or f["severity_stage"]):
                continue
            if not any(f[k] for k in ("age","bmi","sex","race_ethnicity")):
                continue
            if rec["completeness"] < 1/3:
                continue
            if len(rec["evidence"]["methods_excerpt"])<300 or len(rec["evidence"]["results_excerpt"])<200:
                continue
            candidates.append(rec)
        if len(candidates)>=100:
            break

    candidates.sort(key=lambda rec:(-richness(rec),-rec["targeted_field_count"],-(rec["study"].get("publication_year") or 0)))
    selected=[]; country_counts=Counter()
    for rec in candidates:
        country=rec["study"].get("country") or "Unknown"
        if country_counts[country]>=MAX_PER_COUNTRY:
            continue
        selected.append(rec); country_counts[country]+=1
        if len(selected)>=TARGET:
            break
    if len(selected)<TARGET:
        chosen={str(rec["study"]["pmid"]) for rec in selected}
        for rec in candidates:
            if str(rec["study"]["pmid"]) in chosen:
                continue
            selected.append(rec); chosen.add(str(rec["study"]["pmid"]))
            if len(selected)>=TARGET:
                break

    counts=defaultdict(int)
    for rec in selected:
        for key,value in rec["targeted_demographic_fields"].items():
            counts[key]+=int(value)
        base.emit("CONTEXT_PAPER_JSON",rec)

    base.emit("CONTEXT_EXPANSION_SUMMARY",{
        "requested":TARGET,
        "accepted":len(selected),
        "unique_pmids":len({str(rec["study"]["pmid"]) for rec in selected}),
        "rich_candidate_pool":len(candidates),
        "field_coverage":dict(counts),
        "papers_with_3plus_fields":sum(rec["targeted_field_count"]>=3 for rec in selected),
        "papers_with_4plus_fields":sum(rec["targeted_field_count"]>=4 for rec in selected),
        "countries":dict(country_counts),
        "mean_completeness":round(sum(rec["completeness"] for rec in selected)/len(selected),4) if selected else 0,
        "minimum_completeness":round(min((rec["completeness"] for rec in selected),default=0),4),
    })

if __name__=="__main__":
    main()
