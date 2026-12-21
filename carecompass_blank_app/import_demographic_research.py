"""Import targeted demographic research and clean paper profiles transactionally.

Adds only research-owned rows. User/intake/survey tables are read for verification only.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import os

import psycopg
from psycopg.types.json import Jsonb

ROOT=Path(__file__).resolve().parent
DATA=ROOT/"research_targeted"
VERIFY_BY="CareCompass demographic research expansion 2026-12-20"

def load_jsonl_glob(pattern):
    rows=[]
    for path in sorted(DATA.glob(pattern)):
        rows.extend(json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip())
    return rows

def clip(value,n):
    if value is None: return None
    s=re.sub(r"\s+"," ",str(value)).strip()
    return s[:n] if len(s)>n else s

def clean(value):
    if value is None: return None
    s=re.sub(r"\s+"," ",str(value)).strip()
    return s or None

def norm_doi(value):
    s=(value or "").strip().lower()
    s=re.sub(r"^https?://(dx\.)?doi\.org/","",s)
    s=re.sub(r"^doi:\s*","",s)
    return s.rstrip(".") or None

def norm_title(value):
    return re.sub(r"\s+"," ",re.sub(r"[^a-z0-9]+"," ",(value or "").casefold())).strip()

def explicit_condition_from_title(title):
    s=(title or "").casefold()
    if re.search(r"\btype\s*1\b|\bt1d\b",s):
        return ("Type 1 Diabetes",1)
    if re.search(r"\btype\s*2\b|\bt2d\b",s):
        return ("Type 2 Diabetes",2)
    return (None,None)

def condition_id(subtype,title):
    explicit,explicit_id=explicit_condition_from_title(title)
    if explicit_id is not None:
        return explicit_id
    s=(subtype or "").casefold()
    if re.search(r"\btype\s*1\b|\bt1d\b",s): return 1
    if re.search(r"\btype\s*2\b|\bt2d\b",s): return 2
    return None

def resolved_subtype(study):
    explicit,_=explicit_condition_from_title(study.get("study_name"))
    return explicit or study.get("condition_subtype") or "Diabetes"

def repair_condition_fields(cur,case_id,rec):
    explicit,explicit_id=explicit_condition_from_title(rec.get("study",{}).get("study_name"))
    if explicit is None:
        return False
    cur.execute(
        "UPDATE case_studies SET condition_subtype=%s, condition_id=%s, updated_at=now() "
        "WHERE case_study_id=%s AND (condition_subtype IS DISTINCT FROM %s OR condition_id IS DISTINCT FROM %s)",
        (explicit,explicit_id,case_id,explicit,explicit_id)
    )
    return cur.rowcount > 0

def ensure_profile_table(cur):
    cur.execute("""
      CREATE TABLE IF NOT EXISTS case_study_demographic_profiles (
        demographic_profile_id BIGSERIAL PRIMARY KEY,
        case_study_id BIGINT NOT NULL UNIQUE REFERENCES case_studies(case_study_id) ON DELETE CASCADE,
        mean_age NUMERIC,
        age_min NUMERIC,
        age_max NUMERIC,
        mean_bmi NUMERIC,
        bmi_sd NUMERIC,
        sex_distribution JSONB,
        race_ethnicity_distribution JSONB,
        comorbidities JSONB,
        severity_markers JSONB,
        sample_size INTEGER,
        field_count INTEGER NOT NULL DEFAULT 0,
        demographic_rich BOOLEAN NOT NULL DEFAULT FALSE,
        specialist_support_eligible BOOLEAN NOT NULL DEFAULT FALSE,
        source_kind VARCHAR(50) NOT NULL,
        extraction_version VARCHAR(80),
        source_excerpt TEXT,
        source_url TEXT,
        verification_status VARCHAR(30),
        verified_by VARCHAR(150),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
      )
    """)
    cur.execute("""CREATE INDEX IF NOT EXISTS case_study_demographic_profiles_source_kind_idx
                   ON case_study_demographic_profiles(source_kind)""")

def ensure_payload_table(cur):
    cur.execute("""
    CREATE TABLE IF NOT EXISTS case_study_source_payloads (
      payload_id BIGSERIAL PRIMARY KEY,
      case_study_id BIGINT NOT NULL REFERENCES case_studies(case_study_id) ON DELETE CASCADE,
      source_record_key TEXT NOT NULL UNIQUE,
      pmid VARCHAR(100),
      origin VARCHAR(50) NOT NULL,
      pubmed_metadata JSONB,
      screening_manifest JSONB,
      raw_fulltext_extract JSONB,
      normalized_record JSONB,
      normalized_evidence JSONB,
      screening_quality JSONB,
      completeness NUMERIC,
      fulltext_chars INTEGER,
      fulltext_source_type VARCHAR(120),
      secondary_reverification BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """)

def profile_values_from_record(rec,source_kind,case_id=None):
    pd=(rec.get("patient_data") or [{}])[0]
    fields=rec.get("targeted_demographic_fields") or {}
    field_count=sum(bool(v) for v in fields.values())
    return {
      "case_study_id":case_id,
      "mean_age":pd.get("mean_age"),"age_min":pd.get("age_min"),"age_max":pd.get("age_max"),
      "mean_bmi":pd.get("mean_bmi"),"bmi_sd":pd.get("bmi_sd"),
      "sex_distribution":pd.get("sex_distribution"),
      "race_ethnicity_distribution":pd.get("race_ethnicity_distribution"),
      "comorbidities":pd.get("comorbidities"),
      "severity_markers":pd.get("severity_markers"),
      "sample_size":rec.get("study",{}).get("total_sample_size") or pd.get("patients_in_group"),
      "field_count":field_count,
      "demographic_rich": bool(
          (fields.get("age") and fields.get("bmi")) or
          (field_count>=2 and any(fields.get(k) for k in ("bmi","comorbidities","severity_stage")))
      ),
      "specialist_support_eligible":bool(rec.get("specialist_support_eligible")),
      "source_kind":source_kind,
      "extraction_version":rec.get("demographic_reextraction_version") or "targeted-demographics-v2",
      "source_excerpt":pd.get("demographic_source_excerpt"),
      "source_url":rec.get("study",{}).get("source_url"),
      "verification_status":"fulltext_verified",
    }

def profile_values_from_existing(rec):
    f=rec.get("targeted_demographic_fields") or {}
    count=sum(bool(v) for v in f.values())
    return {
      "case_study_id":rec["case_study_id"],
      "mean_age":rec.get("mean_age"),"age_min":rec.get("age_min"),"age_max":rec.get("age_max"),
      "mean_bmi":rec.get("mean_bmi"),"bmi_sd":rec.get("bmi_sd"),
      "sex_distribution":rec.get("sex_distribution"),
      "race_ethnicity_distribution":rec.get("race_ethnicity_distribution"),
      "comorbidities":rec.get("comorbidities"),"severity_markers":rec.get("severity_markers"),
      "sample_size":rec.get("sample_size"),"field_count":count,
      "demographic_rich":bool((f.get("age") and f.get("bmi")) or count>=3),
      "specialist_support_eligible":False,
      "source_kind":"existing_fulltext_reextract","extraction_version":"targeted-demographics-v2",
      "source_excerpt":rec.get("source_excerpt"),"source_url":rec.get("source_url"),
      "verification_status":clip(rec.get("verification_status") or "fulltext_verified",30),
    }

PROFILE_COLS=[
 "case_study_id","mean_age","age_min","age_max","mean_bmi","bmi_sd","sex_distribution",
 "race_ethnicity_distribution","comorbidities","severity_markers","sample_size","field_count",
 "demographic_rich","specialist_support_eligible","source_kind","extraction_version",
 "source_excerpt","source_url","verification_status","verified_by"
]

def upsert_profile(cur,v):
    vals=[]
    for col in PROFILE_COLS:
        if col=="verified_by": val=VERIFY_BY
        else: val=v.get(col)
        if col in {"sex_distribution","race_ethnicity_distribution","comorbidities","severity_markers"} and val is not None:
            val=Jsonb(val)
        vals.append(val)
    update=[c for c in PROFILE_COLS if c!="case_study_id"]
    cur.execute(f"""
      INSERT INTO case_study_demographic_profiles ({','.join(PROFILE_COLS)})
      VALUES ({','.join(['%s']*len(PROFILE_COLS))})
      ON CONFLICT (case_study_id) DO UPDATE SET
        {','.join(c+'=EXCLUDED.'+c for c in update)},updated_at=now()
    """,vals)

def existing_maps(cur):
    cur.execute("SELECT case_study_id,pmid,doi,study_name FROM case_studies")
    rows=cur.fetchall()
    return (
      {str(r[1]):r[0] for r in rows if r[1]},
      {norm_doi(r[2]):r[0] for r in rows if norm_doi(r[2])},
      {norm_title(r[3]):r[0] for r in rows if norm_title(r[3])},
    )

def find_existing(rec,maps):
    st=rec["study"]; by_pmid,by_doi,by_title=maps
    pmid=str(st.get("pmid") or "")
    if pmid and pmid in by_pmid: return by_pmid[pmid]
    doi=norm_doi(st.get("doi"))
    if doi and doi in by_doi: return by_doi[doi]
    title=norm_title(st.get("study_name"))
    if title and title in by_title: return by_title[title]
    return None

def next_codes(cur):
    cur.execute("SELECT study_code FROM case_studies")
    nums=[]
    for (code,) in cur.fetchall():
        m=re.fullmatch(r"CC(\d+)",code or "")
        if m: nums.append(int(m.group(1)))
    return max(nums,default=0)+1

def insert_study(cur,rec,code,source_kind):
    st=rec["study"]
    subtype=resolved_subtype(st)
    status="fulltext_verified"
    missing={"missing_fields":[k for k in ("publication_year","country","study_design","total_sample_size")
                               if st.get(k) in (None,"")]}
    cols=[
      "study_code","study_name","publication_year","study_start_year","study_end_year","country",
      "healthcare_setting","study_design","condition_name","condition_subtype","specialist_focus",
      "total_sample_size","study_focus","study_description","study_conclusion","study_limitations",
      "source_url","doi","pmid","condition_id","authors","publication_type","funding_source",
      "conflict_of_interest_statement","source_database","extracted_by","verified_by",
      "verification_status","directness","schema_version","missing_data"
    ]
    vals=[
      code,clean(st.get("study_name")),st.get("publication_year"),st.get("study_start_year"),st.get("study_end_year"),
      clip(st.get("country"),100),clean(st.get("healthcare_setting")),clip(st.get("study_design"),150),
      clip(st.get("condition_name") or "Diabetes",150),clip(subtype,150),
      clean(st.get("specialist_focus") if source_kind!="geometry_reference" else "Demographic Reference"),
      st.get("total_sample_size"),clean(st.get("study_focus")),clean(st.get("study_description")),
      clean(st.get("study_conclusion")),clean(st.get("study_limitations")),clean(st.get("source_url")),
      clip(st.get("doi"),255),clip(st.get("pmid"),50),condition_id(subtype,st.get("study_name")),
      clean(st.get("authors")),clip(st.get("publication_type"),100),clean(st.get("funding_source")),
      clean(st.get("conflict_of_interest_statement")),clip(st.get("source_database") or "PubMed",150),
      clip(st.get("extracted_by") or "CareCompass demographic expansion",150),VERIFY_BY,status,
      clip(st.get("directness") or "direct",30),clip(st.get("schema_version") or "2.0",20),Jsonb(missing)
    ]
    cur.execute(f"INSERT INTO case_studies ({','.join(cols)}) VALUES ({','.join(['%s']*len(cols))}) RETURNING case_study_id",vals)
    return cur.fetchone()[0]

def upsert_patient(cur,case_id,rec,source_kind):
    pd=(rec.get("patient_data") or [{}])[0]
    pmid=str(rec["study"].get("pmid"))
    key=f"DEMO:{pmid}:PAT:001"
    status="fulltext_verified"
    cols=[
      "case_study_id","source_record_key","patient_group","factor_type","factor_name",
      "age_min","age_max","mean_age","median_age","diabetes_type","patients_in_group",
      "sex_distribution","race_ethnicity_distribution","inclusion_criteria","exclusion_criteria",
      "notes","missing_data","verified_by","verification_status"
    ]
    vals=[
      case_id,key,clip(pd.get("patient_group") or "Study population",255),clip(pd.get("factor_type"),100),
      clip(pd.get("factor_name"),150),pd.get("age_min"),pd.get("age_max"),pd.get("mean_age"),pd.get("median_age"),
      clip(pd.get("diabetes_type"),100),pd.get("patients_in_group"),
      Jsonb(pd.get("sex_distribution")) if pd.get("sex_distribution") is not None else None,
      Jsonb(pd.get("race_ethnicity_distribution")) if pd.get("race_ethnicity_distribution") is not None else None,
      clean(pd.get("inclusion_criteria")),clean(pd.get("exclusion_criteria")),
      clean((pd.get("notes") or "")+" Source: "+str(pd.get("source_location") or "full text")),
      Jsonb({}),VERIFY_BY,status
    ]
    updates=[c for c in cols if c not in ("case_study_id","source_record_key")]
    cur.execute(f"""INSERT INTO case_study_patient_data ({','.join(cols)})
                    VALUES ({','.join(['%s']*len(cols))})
                    ON CONFLICT (source_record_key) DO UPDATE SET
                    {','.join(c+'=EXCLUDED.'+c for c in updates)},updated_at=now()""",vals)

def upsert_care_findings(cur,case_id,rec):
    pmid=str(rec["study"].get("pmid"))
    sid=rec.get("specialist_id") if rec.get("specialist_support_eligible") else None
    for idx,row in enumerate(rec.get("care_findings") or [],1):
        key=f"DEMO:{pmid}:CARE:{idx:03d}"
        cols=[
          "case_study_id","source_record_key","specialist_id","patient_group","care_type",
          "outcome_name","effect_measure","effect_estimate","confidence_interval_lower",
          "confidence_interval_upper","p_value","statistical_result","result_summary",
          "evidence_direction","directness","source_location","evidence_role","missing_data",
          "verified_by","verification_status"
        ]
        vals=[
          case_id,key,sid,"Study population","research outcome",clip(row.get("outcome_name"),255),
          clip(row.get("effect_measure"),100),row.get("effect_estimate"),row.get("confidence_interval_lower"),
          row.get("confidence_interval_upper"),row.get("p_value"),clean(row.get("statistical_result")),
          clean(row.get("result_summary")),clip(row.get("evidence_direction") or "reported",30),
          clip(row.get("directness") or "direct",30),clean(row.get("source_location")),
          "direct research finding",Jsonb({}),VERIFY_BY,"fulltext_verified"
        ]
        updates=[c for c in cols if c not in ("case_study_id","source_record_key")]
        cur.execute(f"""INSERT INTO case_study_care_findings ({','.join(cols)})
                        VALUES ({','.join(['%s']*len(cols))})
                        ON CONFLICT (source_record_key) DO UPDATE SET
                        {','.join(c+'=EXCLUDED.'+c for c in updates)},updated_at=now()""",vals)

def upsert_specialist(cur,case_id,rec):
    sid=rec.get("specialist_id")
    if not sid or not rec.get("specialist_support_eligible"): return False
    cur.execute("""
      INSERT INTO case_study_specialists
      (case_study_id,specialist_id,specialist_role,evidence_basis,category_reason,
       qualifies_for_target,review_status,missing_data,verified_by,updated_at)
      VALUES (%s,%s,'research evidence','literature','Direct title/domain relevance in targeted demographic expansion',
              TRUE,'verified',%s,%s,now())
      ON CONFLICT (case_study_id,specialist_id,specialist_role) DO UPDATE SET
        evidence_basis=EXCLUDED.evidence_basis,category_reason=EXCLUDED.category_reason,
        qualifies_for_target=TRUE,review_status='verified',verified_by=EXCLUDED.verified_by,updated_at=now()
    """,(case_id,sid,Jsonb({}),VERIFY_BY))
    return True

def upsert_payload(cur,case_id,rec,origin):
    st=rec["study"]; pmid=str(st.get("pmid")); key=f"{origin.upper()}:{pmid}:SOURCE"
    manifest={
      "targeted_demographic_fields":rec.get("targeted_demographic_fields"),
      "targeted_field_count":rec.get("targeted_field_count"),
      "demographic_priority_count":rec.get("demographic_priority_count"),
      "demographic_reference":rec.get("demographic_reference"),
      "specialist_support_eligible":rec.get("specialist_support_eligible"),
    }
    vals=[
      case_id,key,clip(pmid,100),clip(origin,50),None,Jsonb(manifest),None,Jsonb(rec),
      Jsonb(rec.get("evidence")) if rec.get("evidence") else None,
      Jsonb(rec.get("screening_quality")) if rec.get("screening_quality") else None,
      rec.get("completeness"),st.get("fulltext_chars"),clip(st.get("fulltext_source_type"),120),False
    ]
    cur.execute("""
      INSERT INTO case_study_source_payloads
      (case_study_id,source_record_key,pmid,origin,pubmed_metadata,screening_manifest,
       raw_fulltext_extract,normalized_record,normalized_evidence,screening_quality,
       completeness,fulltext_chars,fulltext_source_type,secondary_reverification)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
      ON CONFLICT (source_record_key) DO UPDATE SET
       case_study_id=EXCLUDED.case_study_id,screening_manifest=EXCLUDED.screening_manifest,
       normalized_record=EXCLUDED.normalized_record,normalized_evidence=EXCLUDED.normalized_evidence,
       screening_quality=EXCLUDED.screening_quality,completeness=EXCLUDED.completeness,
       fulltext_chars=EXCLUDED.fulltext_chars,fulltext_source_type=EXCLUDED.fulltext_source_type,
       updated_at=now()
    """,vals)

def load_data():
    targeted=load_jsonl_glob("demographic_targeted_clean_*.jsonl")
    geometry=load_jsonl_glob("geometry_reference_*.jsonl")
    existing=load_jsonl_glob("existing_demographic_enrichment_*.jsonl")
    context=load_jsonl_glob("clinical_context_*.jsonl")
    severity=load_jsonl_glob("severity_balance_*.jsonl")
    # Manifest files don't match the numbered patterns because patterns end in *.jsonl,
    # so exclude anything without the expected full-record key structure.
    targeted=[x for x in targeted if isinstance(x,dict) and "study" in x]
    geometry=[x for x in geometry if isinstance(x,dict) and "study" in x]
    existing=[x for x in existing if isinstance(x,dict) and "case_study_id" in x]
    context=[x for x in context if isinstance(x,dict) and "study" in x]
    severity=[x for x in severity if isinstance(x,dict) and "study" in x]
    return targeted,geometry,existing,context,severity

def main():
    targeted,geometry,existing,context,severity=load_data()
    if len(targeted)!=44: raise RuntimeError(f"Expected 44 cleaned targeted papers, got {len(targeted)}")
    if len(geometry)!=19: raise RuntimeError(f"Expected 19 geometry papers, got {len(geometry)}")
    if len(existing)!=108: raise RuntimeError(f"Expected 108 existing enrichments, got {len(existing)}")
    if len(context)!=30: raise RuntimeError(f"Expected 30 clinical-context papers, got {len(context)}")
    if len(severity)!=18: raise RuntimeError(f"Expected 18 severity-balance papers, got {len(severity)}")

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
      with conn.cursor() as cur:
        ensure_payload_table(cur); ensure_profile_table(cur)
        before={}
        for table in ("case_studies","case_study_patient_data","case_study_care_findings",
                      "case_study_specialists","case_study_source_payloads","case_study_demographic_profiles",
                      "user_database_information","patient_intake_information","patient_health_survey"):
            cur.execute(f"SELECT COUNT(*) FROM {table}"); before[table]=cur.fetchone()[0]

        for rec in existing:
            upsert_profile(cur,profile_values_from_existing(rec))

        maps=existing_maps(cur); next_code=next_codes(cur)
        stats={"inserted_studies":0,"matched_existing":0,"patient_upserts":0,"care_upserts":0,
               "specialist_links":0,"payload_upserts":0,"profile_upserts":len(existing),
               "condition_repairs":0}
        for source_kind,origin,records in [
            ("targeted_specialist","targeted_demographic",targeted),
            ("geometry_reference","demographic_geometry",geometry),
            ("clinical_context_reference","clinical_context",context),
            ("severity_balance_reference","severity_balance",severity),
        ]:
          for rec in records:
            case_id=find_existing(rec,maps)
            if case_id:
                stats["matched_existing"]+=1
            else:
                case_id=insert_study(cur,rec,f"CC{next_code:04d}",source_kind); next_code+=1
                stats["inserted_studies"]+=1
                st=rec["study"]
                if st.get("pmid"): maps[0][str(st["pmid"])]=case_id
                if norm_doi(st.get("doi")): maps[1][norm_doi(st["doi"])]=case_id
                if norm_title(st.get("study_name")): maps[2][norm_title(st["study_name"])]=case_id
            if repair_condition_fields(cur,case_id,rec):
                stats["condition_repairs"]+=1
            upsert_patient(cur,case_id,rec,source_kind); stats["patient_upserts"]+=1
            upsert_care_findings(cur,case_id,rec); stats["care_upserts"]+=len(rec.get("care_findings") or [])
            if upsert_specialist(cur,case_id,rec): stats["specialist_links"]+=1
            upsert_payload(cur,case_id,rec,origin); stats["payload_upserts"]+=1
            upsert_profile(cur,profile_values_from_record(rec,source_kind,case_id)); stats["profile_upserts"]+=1

        after={}
        for table in before:
            cur.execute(f"SELECT COUNT(*) FROM {table}"); after[table]=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM case_study_demographic_profiles
                       WHERE mean_bmi IS NOT NULL"""); bmi_profiles=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM case_study_demographic_profiles
                       WHERE mean_age IS NOT NULL OR age_min IS NOT NULL OR age_max IS NOT NULL"""); age_profiles=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM case_study_demographic_profiles
                       WHERE sex_distribution IS NOT NULL"""); sex_profiles=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM case_study_demographic_profiles
                       WHERE race_ethnicity_distribution IS NOT NULL"""); race_profiles=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM case_study_demographic_profiles
                       WHERE comorbidities IS NOT NULL"""); comorb_profiles=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM case_study_demographic_profiles
                       WHERE severity_markers IS NOT NULL"""); severity_profiles=cur.fetchone()[0]
        cur.execute("""SELECT COUNT(*) FROM case_study_demographic_profiles d
                       LEFT JOIN case_studies s USING(case_study_id) WHERE s.case_study_id IS NULL"""); orphans=cur.fetchone()[0]

        print("DEMOGRAPHIC_IMPORT_RESULT "+json.dumps({
          "stats":stats,"before":before,"after":after,
          "profile_coverage":{"age":age_profiles,"bmi":bmi_profiles,"sex":sex_profiles,
                              "race_ethnicity":race_profiles,"comorbidities":comorb_profiles,
                              "severity_stage":severity_profiles},
          "orphan_profiles":orphans
        }),flush=True)
      conn.commit()

if __name__=="__main__":
    main()
