"""Balance disease-severity evidence with early/intermediate diabetes complication cohorts.

Papers shape clustering geometry only and do not add specialist labels.
"""
import json, os, re, time
from collections import Counter, defaultdict
import psycopg

import research_demographic_expansion_base as base
from targeted_demographic_expansion import (
    table_age_info, baseline_tables, bmi_info, explicit_sex_distribution,
    explicit_race_distribution, comorbidity_info, severity_info,
)
from research_model_common import canonical_severity

TARGET=20
MAX_PER_DOMAIN=6
FILTER='AND humans[MeSH Terms] AND hasabstract[text] AND ffrft[Filter] AND (journal article[pt] OR observational study[pt] OR clinical trial[pt] OR comparative study[pt])'
QUERIES=[
    f'((diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND ("mild nonproliferative diabetic retinopathy"[Title/Abstract] OR "moderate nonproliferative diabetic retinopathy"[Title/Abstract] OR "mild NPDR"[Title/Abstract] OR "moderate NPDR"[Title/Abstract])) {FILTER}',
    f'((diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND ("CKD stage 1"[Title/Abstract] OR "CKD stage 2"[Title/Abstract] OR "CKD stage 3"[Title/Abstract] OR "chronic kidney disease stage 3"[Title/Abstract])) {FILTER}',
    f'((diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND (mild[Title/Abstract] OR moderate[Title/Abstract]) AND (neuropathy[Title/Abstract] OR nephropathy[Title/Abstract]) AND (severity[Title/Abstract] OR stage[Title/Abstract] OR grade[Title/Abstract])) {FILTER}',
    f'((diabetes[Title/Abstract] OR diabetic[Title/Abstract]) AND ("Wagner grade 1"[Title/Abstract] OR "Wagner grade 2"[Title/Abstract] OR "Wagner 1"[Title/Abstract] OR "Wagner 2"[Title/Abstract]) AND (foot[Title/Abstract] OR ulcer[Title/Abstract])) {FILTER}',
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
    return "diabet" in title or "type 1" in title or "type 2" in title

def domain(rec):
    text=(rec["study"].get("study_name") or "").casefold()
    if "retin" in text: return "retinopathy"
    if "kidney" in text or "renal" in text or "nephro" in text: return "kidney"
    if "neuropath" in text: return "neuropathy"
    if "foot" in text or "ulcer" in text: return "foot"
    return "other"

def build_record(meta,ft):
    rec=base.normalize(meta,ft,"Severity Balance Reference",None)
    tables=ft.get("tables_raw",[])
    baseline=base.clean(" ".join(baseline_tables(tables)))
    mean_age,age_min,age_max=table_age_info(tables)
    bmi,bmi_sd,bmi_source=bmi_info(baseline)
    sex=explicit_sex_distribution(tables)
    race=explicit_race_distribution(tables)
    comorb=comorbidity_info(tables)
    severity=severity_info(base.clean(" ".join(tables[:26])+" "+(meta.get("title") or "")))
    level=canonical_severity(severity)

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
        "severity_stage":level is not None,
    }
    rec["targeted_demographic_fields"]=fields
    rec["targeted_field_count"]=sum(fields.values())
    rec["canonical_severity_level"]=level
    rec["severity_balance_reference"]=True
    rec["specialist_support_eligible"]=False
    rec["completeness"]=round(base.completeness(rec),4)
    return rec

def richness(rec):
    f=rec["targeted_demographic_fields"]
    return (
        5*int(f["severity_stage"]) + 2*int(f["age"]) + 2*int(f["bmi"]) +
        int(f["sex"]) + int(f["race_ethnicity"]) + int(f["comorbidities"]) +
        rec["completeness"]
    )

def main():
    used=known_pmids()
    ids=[]; seen=set()
    for query in QUERIES:
        for pmid in base.esearch(query,retmax=220):
            if pmid not in used and pmid not in seen:
                ids.append(pmid); seen.add(pmid)
        time.sleep(.5)
    base.emit("SEVERITY_SEARCH_POOL",{"candidate_pmids":len(ids)})

    metas=[]
    for i in range(0,len(ids),70):
        metas.extend(base.pubmed_batch(ids[i:i+70]))
        time.sleep(.5)
    metas=[m for m in metas if str(m.get("pmid")) not in used and base.acceptable_meta(m) and eligible_title(m)]
    metas.sort(key=lambda m:(-(m.get("year") or 0),str(m.get("pmid"))))
    base.emit("SEVERITY_METADATA_POOL",{"acceptable_metadata":len(metas)})

    candidates=[]
    for start in range(0,len(metas),60):
        batch=metas[start:start+60]
        ftmap=base.fulltext_batch(batch)
        for meta in batch:
            ft=ftmap.get(meta.get("pmcid"))
            if not ft: continue
            rec=build_record(meta,ft)
            # Balance only Early (0.0) and Intermediate (0.5); Advanced is already abundant.
            if rec["canonical_severity_level"] not in (0.0,0.5):
                continue
            if not any(rec["targeted_demographic_fields"][k] for k in ("age","bmi","sex","race_ethnicity")):
                continue
            if rec["completeness"]<1/3:
                continue
            if len(rec["evidence"]["methods_excerpt"])<300 or len(rec["evidence"]["results_excerpt"])<200:
                continue
            candidates.append(rec)

    candidates.sort(key=lambda r:(-richness(r),-r["targeted_field_count"],-(r["study"].get("publication_year") or 0)))
    selected=[]; domains=Counter()
    for rec in candidates:
        d=domain(rec)
        if domains[d]>=MAX_PER_DOMAIN: continue
        selected.append(rec); domains[d]+=1
        if len(selected)>=TARGET: break
    if len(selected)<TARGET:
        chosen={str(r["study"]["pmid"]) for r in selected}
        for rec in candidates:
            if str(rec["study"]["pmid"]) in chosen: continue
            selected.append(rec); chosen.add(str(rec["study"]["pmid"]))
            if len(selected)>=TARGET: break

    counts=defaultdict(int); levels=Counter()
    for rec in selected:
        for k,v in rec["targeted_demographic_fields"].items(): counts[k]+=int(v)
        levels[str(rec["canonical_severity_level"])]+=1
        base.emit("SEVERITY_PAPER_JSON",rec)

    base.emit("SEVERITY_EXPANSION_SUMMARY",{
        "requested":TARGET,"accepted":len(selected),
        "unique_pmids":len({str(r["study"]["pmid"]) for r in selected}),
        "candidate_pool":len(candidates),"levels":dict(levels),"domains":dict(domains),
        "field_coverage":dict(counts),
        "mean_completeness":round(sum(r["completeness"] for r in selected)/len(selected),4) if selected else 0,
        "minimum_completeness":round(min((r["completeness"] for r in selected),default=0),4),
    })

if __name__=="__main__":
    main()
