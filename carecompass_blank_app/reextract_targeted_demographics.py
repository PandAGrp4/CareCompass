"""Cleanly re-extract demographics from the fixed 44-paper targeted set."""
import json
from pathlib import Path
from collections import defaultdict

import research_demographic_expansion_base as base
from targeted_demographic_expansion import (
    table_age_info, baseline_tables, bmi_info, explicit_sex_distribution,
    explicit_race_distribution, comorbidity_info, severity_info,
)

ROOT=Path(__file__).resolve().parent
TARGET_DIR=ROOT/"research_targeted"

def load_records():
    rows=[]
    for path in sorted(TARGET_DIR.glob("demographic_targeted_raw_*.jsonl")):
        rows.extend(json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip())
    by={}
    for row in rows:
        pmid=str((row.get("study") or {}).get("pmid") or "")
        if pmid: by[pmid]=row
    return [by[k] for k in sorted(by)]

def main():
    recs=load_records()
    if len(recs)!=44:
        raise RuntimeError(f"Expected 44 targeted papers, found {len(recs)}")
    metas=[]
    pmcid_to_rec={}
    for rec in recs:
        st=rec["study"]
        pmcid=st.get("pmcid")
        if not pmcid:
            continue
        meta={
            "pmid":str(st["pmid"]),"pmcid":pmcid,"title":st.get("study_name"),
            "year":st.get("publication_year"),"doi":st.get("doi"),"authors":[],
            "affiliations":[],"journal":st.get("journal"),"publication_types":[],
            "grants":[],"coi":"",
        }
        metas.append(meta); pmcid_to_rec[pmcid]=rec

    ftmap=base.fulltext_batch(metas)
    counts=defaultdict(int); clean=[]
    for meta in metas:
        ft=ftmap.get(meta["pmcid"])
        if not ft:
            continue
        rec=pmcid_to_rec[meta["pmcid"]]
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
            " ".join(x for x in [bmi_source or "",baseline[:6000]] if x),7000
        ) or None

        fields={
            "age": any(x is not None for x in (mean_age,age_min,age_max)),
            "bmi": bmi is not None,
            "sex": bool(sex),
            "race_ethnicity": bool(race),
            "comorbidities": bool(comorb),
            "severity_stage": bool(severity),
        }
        rec["targeted_demographic_fields"]=fields
        rec["targeted_field_count"]=sum(fields.values())
        rec["demographic_priority_count"]=sum(fields[k] for k in ("bmi","comorbidities","severity_stage"))
        rec["demographic_reextraction_version"]="targeted-demographics-v2"
        for k,v in fields.items(): counts[k]+=int(v)
        clean.append(rec)
        base.emit("TARGETED_CLEAN_JSON",rec)

    summary={
        "expected":44,"retrieved":len(ftmap),"clean_records":len(clean),
        "field_coverage":dict(counts),
        "papers_with_3plus_target_fields":sum(r["targeted_field_count"]>=3 for r in clean),
        "papers_with_4plus_target_fields":sum(r["targeted_field_count"]>=4 for r in clean),
        "support_eligible":sum(bool(r.get("specialist_support_eligible")) for r in clean),
    }
    base.emit("TARGETED_CLEAN_SUMMARY",summary)

if __name__=="__main__":
    main()
