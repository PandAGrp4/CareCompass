"""Re-extract clustering demographics from the already-verified full-text corpus."""
import json, os, time
from collections import defaultdict
import psycopg
from psycopg.rows import dict_row

import research_demographic_expansion_base as base
from targeted_demographic_expansion import (
    table_age_info, baseline_tables, bmi_info, explicit_sex_distribution,
    explicit_race_distribution, comorbidity_info, severity_info,
)

def main():
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT pl.case_study_id, pl.pmid, pl.normalized_record,
                       s.study_name, s.condition_subtype, s.total_sample_size,
                       s.verification_status
                FROM case_study_source_payloads pl
                JOIN case_studies s USING(case_study_id)
                WHERE pl.normalized_record IS NOT NULL
                ORDER BY pl.case_study_id
            """)
            rows=[dict(x) for x in cur.fetchall()]

    metas=[]
    by_pmc={}
    for row in rows:
        norm=row.get("normalized_record") or {}
        st=(norm.get("study") or {})
        pmcid=st.get("pmcid")
        if not pmcid:
            continue
        meta={
            "pmid":str(row["pmid"]),
            "pmcid":pmcid,
            "title":row["study_name"],
            "year":st.get("publication_year"),
            "doi":st.get("doi"),
            "authors":[],
            "affiliations":[],
            "journal":st.get("journal"),
            "publication_types":[],
            "grants":[],
            "coi":"",
        }
        metas.append(meta); by_pmc[pmcid]=row

    ftmap=base.fulltext_batch(metas)
    counts=defaultdict(int); emitted=0
    for meta in metas:
        ft=ftmap.get(meta["pmcid"])
        if not ft: continue
        row=by_pmc[meta["pmcid"]]
        tables=ft.get("tables_raw",[])
        mean_age,age_min,age_max=table_age_info(tables)
        bmi,bmi_sd,bmi_source=bmi_info(base.clean(" ".join(baseline_tables(tables))))
        sex=explicit_sex_distribution(tables)
        race=explicit_race_distribution(tables)
        comorb=comorbidity_info(tables)
        severity=severity_info(base.clean(" ".join(tables[:20])))
        fields={
            "age":mean_age is not None or age_min is not None or age_max is not None,
            "bmi":bmi is not None,
            "sex":bool(sex),
            "race_ethnicity":bool(race),
            "comorbidities":bool(comorb),
            "severity_stage":bool(severity),
        }
        for k,v in fields.items(): counts[k]+=int(v)
        rec={
            "case_study_id":row["case_study_id"],
            "pmid":str(row["pmid"]),
            "pmcid":meta["pmcid"],
            "study_name":row["study_name"],
            "condition_subtype":row["condition_subtype"],
            "sample_size":row["total_sample_size"],
            "verification_status":row["verification_status"],
            "mean_age":mean_age,"age_min":age_min,"age_max":age_max,
            "mean_bmi":bmi,"bmi_sd":bmi_sd,
            "sex_distribution":sex,
            "race_ethnicity_distribution":race,
            "comorbidities":comorb,
            "severity_markers":severity,
            "targeted_demographic_fields":fields,
            "source_excerpt":base.clip(" ".join(x for x in [bmi_source or "",base.clean(" ".join(baseline_tables(tables)))[:5000]] if x),6000),
            "source_url":ft["source_url"],
            "fulltext_source_type":ft["source_type"],
        }
        base.emit("EXISTING_DEMOGRAPHIC_JSON",rec); emitted+=1
    base.emit("EXISTING_DEMOGRAPHIC_SUMMARY",{
        "normalized_records":len(rows),"with_pmcid":len(metas),
        "fulltexts_retrieved":len(ftmap),"profiles_emitted":emitted,
        "field_coverage":dict(counts),
    })

if __name__=="__main__": main()
