import argparse, json, os, re
from pathlib import Path
import psycopg
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parent
VERIFY_BY = "CareCompass research audit 2026-12-20"
CANONICAL_SPECIALISTS = {
    1:"Primary Care Physician", 2:"Nephrologist", 3:"Endocrinologist",
    4:"Ophthalmologist", 5:"Podiatrist", 6:"Audiologist", 7:"Dentist",
    8:"Dermatologist", 12:"Neurologist", 17:"Physical Trainer", 19:"Registered Dietitian",
}
VARCHAR_LIMIT = 240

def load_jsonl(name):
    p=ROOT/name
    if not p.exists(): return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]

def clean(v):
    if v is None: return None
    s=re.sub(r"\s+"," ",str(v)).strip()
    return s or None

def clip(v,n=VARCHAR_LIMIT):
    s=clean(v)
    return s if not s or len(s)<=n else s[:n]

def norm_title(v):
    s=(v or "").casefold()
    s=re.sub(r"[^a-z0-9]+"," ",s)
    return re.sub(r"\s+"," ",s).strip()

def norm_doi(v):
    if not v: return None
    s=str(v).strip().lower()
    s=re.sub(r"^https?://(dx\.)?doi\.org/","",s)
    s=re.sub(r"^doi:\s*","",s)
    return s.strip().rstrip(".") or None

def joinish(v):
    if not v: return None
    if isinstance(v,str): return clean(v)
    if isinstance(v,list):
        vals=[]
        for x in v:
            if isinstance(x,dict):
                vals.append(" / ".join(str(y) for y in x.values() if y not in (None,"")))
            else:
                vals.append(str(x))
        return clean("; ".join(x for x in vals if x))
    if isinstance(v,dict):
        return clean("; ".join(f"{k}: {val}" for k,val in v.items()))
    return clean(v)

def infer_subtype(*parts):
    s=" ".join(str(x or "") for x in parts).lower()
    if re.search(r"\btype\s*2\s+diabetes\b|\bt2d\b|\btype\s*ii\s+diabetes\b",s):
        return "Type 2 Diabetes"
    if re.search(r"\btype\s*1\s+diabetes\b|\bt1d\b|\btype\s*i\s+diabetes\b",s):
        return "Type 1 Diabetes"
    return "Diabetes"

def condition_id(subtype):
    return 1 if subtype=="Type 1 Diabetes" else 2 if subtype=="Type 2 Diabetes" else None

def db_status(item):
    norm=item.get("normalized") or {}
    if norm:
        return "fulltext_reverified" if norm.get("secondary_reverification") else "fulltext_verified"
    man=item.get("manifest") or {}
    return "fulltext_unstructured" if man.get("fulltext_recovered") else "metadata_only"

def source_url_for(pmid, raw=None, manifest=None):
    for obj in (raw or {}, manifest or {}):
        u=obj.get("source_url") or obj.get("fulltext_source_url")
        if u: return u
    return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "https://pubmed.ncbi.nlm.nih.gov/"

def missing_payload(mapping, keys):
    missing=[k for k in keys if mapping.get(k) in (None,"",[],{})]
    return {"missing_fields":missing} if missing else {}

def normalized_files():
    rows=load_jsonl("normalized_fulltext_01.jsonl")
    rows += load_jsonl("secondary_reverified_normalized.jsonl")
    for i in range(1,6):
        rows += load_jsonl(f"new100_final_{i:02d}.jsonl")
    return rows

def load_corpus():
    metadata=load_jsonl("pubmed154_metadata.jsonl")
    manifests=load_jsonl("screened154_manifest.jsonl")
    reruns=load_jsonl("secondary_rerun_manifest.jsonl")
    new_manifest=load_jsonl("new100_manifest.jsonl")
    raw=[]
    for a,b in [(1,40),(41,80),(81,120),(121,154)]:
        raw += load_jsonl(f"fulltext154_{a:03d}_{b:03d}.jsonl")

    meta_by={str(x["pmid"]):x for x in metadata}
    man_by={str(x["pmid"]):x for x in manifests}
    raw_by={str(x["pmid"]):x for x in raw}
    rerun_by={str(x["pmid"]):x for x in reruns}
    newman_by={str(x["pmid"]):x for x in new_manifest}
    norm_by={}
    for x in normalized_files():
        pmid=str((x.get("study") or {}).get("pmid") or "")
        if pmid: norm_by[pmid]=x

    corpus=[]
    for man in sorted(manifests,key=lambda x:x.get("screening_index",999999)):
        pmid=str(man.get("pmid") or "")
        meta=meta_by.get(pmid,{})
        rawx=raw_by.get(pmid,{})
        norm=norm_by.get(pmid)
        if norm:
            st=dict(norm.get("study") or {})
            sid=norm.get("specialist_id") or man.get("specialist_id")
            sname=norm.get("specialist_name") or man.get("specialist_name")
            status=st.get("verification_status") or "fulltext_extracted"
        else:
            title=meta.get("title") or man.get("title")
            subtype=infer_subtype(title,meta.get("abstract"))
            st={
                "study_name":title,
                "publication_year":meta.get("year") or man.get("year"),
                "study_start_year":None, "study_end_year":None,
                "country":None, "healthcare_setting":None, "study_design":None,
                "condition_name":"Diabetes", "condition_subtype":subtype,
                "specialist_focus":man.get("specialist_name"),
                "total_sample_size":None,
                "study_focus":meta.get("abstract") or rawx.get("intro_objective"),
                "study_description":rawx.get("methods"),
                "study_conclusion":rawx.get("conclusions") or rawx.get("discussion"),
                "study_limitations":rawx.get("limitations"),
                "source_url":source_url_for(pmid,rawx,man),
                "doi":meta.get("doi") or man.get("doi"),
                "pmid":pmid,
                "authors":joinish(meta.get("authors")),
                "publication_type":joinish(meta.get("publication_types")),
                "funding_source":joinish(meta.get("grants")),
                "conflict_of_interest_statement":meta.get("coi"),
                "source_database":"PubMed",
                "extracted_by":"CareCompass research audit",
                "verification_status":"fulltext_recovered_unstructured" if man.get("fulltext_recovered") else "screened_metadata_only",
                "directness":None, "schema_version":"2.0",
            }
            sid=man.get("specialist_id"); sname=man.get("specialist_name")
            status=st["verification_status"]
        st["specialist_focus"]=st.get("specialist_focus") or sname
        corpus.append({
            "origin":"original154","pmid":pmid,"study":st,
            "specialist_id":int(sid) if sid else None,"specialist_name":sname,
            "normalized":norm,"metadata":meta,"manifest":man,
            "raw":rawx,"rerun":rerun_by.get(pmid),
            "new_manifest":None,"verification_status":status,
        })

    newrows=[]
    for i in range(1,6): newrows += load_jsonl(f"new100_final_{i:02d}.jsonl")
    for norm in newrows:
        st=dict(norm.get("study") or {})
        pmid=str(st.get("pmid") or "")
        corpus.append({
            "origin":"new100","pmid":pmid,"study":st,
            "specialist_id":int(norm.get("specialist_id")) if norm.get("specialist_id") else None,
            "specialist_name":norm.get("specialist_name"),
            "normalized":norm,"metadata":None,"manifest":None,"raw":None,"rerun":None,
            "new_manifest":newman_by.get(pmid),
            "verification_status":st.get("verification_status") or "fulltext_extracted_cleaned",
        })
    return corpus

def specialist_ids_from_focus(focus):
    s=(focus or "").lower()
    out=set()
    rules=[
      (1,r"primary care|\bpcp\b|family medicine|general practice"),
      (2,r"nephrolog|kidney|renal"),
      (3,r"endocrin"),
      (4,r"ophthalm|eye care"),
      (5,r"podiatr"),
      (6,r"audiolog"),
      (7,r"dentist|dental"),
      (8,r"dermatolog"),
      (12,r"neurolog"),
      (17,r"physical trainer"),
      (19,r"dietitian"),
    ]
    for sid,pat in rules:
        if re.search(pat,s): out.add(sid)
    return sorted(out)

def existing_maps(cur):
    cur.execute("""SELECT case_study_id,study_code,study_name,pmid,doi,specialist_focus
                   FROM case_studies ORDER BY case_study_id""")
    rows=[{"id":r[0],"code":r[1],"title":r[2],"pmid":r[3],"doi":r[4],"focus":r[5]} for r in cur.fetchall()]
    by_pmid={str(r["pmid"]):r for r in rows if r["pmid"]}
    by_doi={norm_doi(r["doi"]):r for r in rows if norm_doi(r["doi"])}
    by_title={norm_title(r["title"]):r for r in rows if norm_title(r["title"])}
    return rows,by_pmid,by_doi,by_title

def match_existing(item,maps):
    rows,by_pmid,by_doi,by_title=maps
    st=item["study"]; pmid=str(st.get("pmid") or item.get("pmid") or "")
    if pmid and pmid in by_pmid: return by_pmid[pmid],"pmid"
    doi=norm_doi(st.get("doi"))
    if doi and doi in by_doi: return by_doi[doi],"doi"
    title=norm_title(st.get("study_name"))
    if title and title in by_title: return by_title[title],"title"
    return None,None

def study_values(item):
    st=item["study"]
    subtype=st.get("condition_subtype") or infer_subtype(st.get("study_name"),st.get("study_focus"),st.get("study_description"))
    status=db_status(item)
    main={
      "study_name":clean(st.get("study_name")) or f"PubMed {item.get('pmid')}",
      "publication_year":st.get("publication_year"),
      "study_start_year":st.get("study_start_year"),
      "study_end_year":st.get("study_end_year"),
      "country":clip(st.get("country"),100),
      "healthcare_setting":clean(st.get("healthcare_setting")),
      "study_design":clip(st.get("study_design"),150),
      "condition_name":clip(st.get("condition_name") or "Diabetes",150),
      "condition_subtype":clip(subtype,150),
      "specialist_focus":clean(st.get("specialist_focus") or item.get("specialist_name")),
      "total_sample_size":st.get("total_sample_size"),
      "study_focus":clean(st.get("study_focus")),
      "study_description":clean(st.get("study_description")),
      "study_conclusion":clean(st.get("study_conclusion")),
      "study_limitations":clean(st.get("study_limitations")),
      "source_url":clean(st.get("source_url")) or source_url_for(item.get("pmid"),item.get("raw"),item.get("manifest")),
      "doi":clip(st.get("doi"),255),
      "pmid":clip(st.get("pmid") or item.get("pmid"),50),
      "authors":clean(st.get("authors")),
      "publication_type":clip(st.get("publication_type"),100),
      "funding_source":clean(st.get("funding_source")),
      "conflict_of_interest_statement":clean(st.get("conflict_of_interest_statement")),
      "source_database":clip(st.get("source_database") or "PubMed",150),
      "extracted_by":clip(st.get("extracted_by") or "CareCompass research audit",150),
      "verified_by":VERIFY_BY,
      "verification_status":clip(status,30),
      "directness":clip(st.get("directness"),30),
      "schema_version":clip(st.get("schema_version") or "2.0",20),
      "condition_id":condition_id(subtype),
    }
    main["missing_data"]=missing_payload(main,[
      "publication_year","study_design","condition_subtype","specialist_focus","total_sample_size",
      "study_description","study_conclusion","doi","pmid"
    ])
    return main

STUDY_UPDATE_COLUMNS=[
 "study_name","publication_year","study_start_year","study_end_year","country","healthcare_setting",
 "study_design","condition_name","condition_subtype","specialist_focus","total_sample_size","study_focus",
 "study_description","study_conclusion","study_limitations","source_url","doi","pmid","condition_id","authors",
 "publication_type","funding_source","conflict_of_interest_statement","source_database","extracted_by","verified_by",
 "verification_status","directness","schema_version","missing_data"
]

def update_study(cur,case_id,vals):
    sets=[]
    params=[]
    for c in STUDY_UPDATE_COLUMNS:
        if c=="missing_data":
            sets.append(f"{c}=COALESCE(%s,{c})"); params.append(Jsonb(vals[c]))
        elif vals.get(c) is not None:
            sets.append(f"{c}=%s"); params.append(vals[c])
    sets.append("updated_at=now()")
    params.append(case_id)
    cur.execute("UPDATE case_studies SET "+",".join(sets)+" WHERE case_study_id=%s",params)

def insert_study(cur,code,vals):
    cols=["study_code"]+STUDY_UPDATE_COLUMNS
    values=[code]+[Jsonb(vals[c]) if c=="missing_data" else vals.get(c) for c in STUDY_UPDATE_COLUMNS]
    ph=",".join(["%s"]*len(cols))
    cur.execute(f"INSERT INTO case_studies ({','.join(cols)}) VALUES ({ph}) RETURNING case_study_id",values)
    return cur.fetchone()[0]

def upsert_patient(cur,case_id,item,row,idx):
    pmid=item.get("pmid") or item["study"].get("pmid") or f"CASE{case_id}"
    key=f"AUDIT:{pmid}:PAT:{idx:03d}"
    fields={
      "patient_group":clip(row.get("patient_group"),255),
      "factor_type":clip(row.get("factor_type"),100),
      "factor_name":clip(row.get("factor_name"),150),
      "sex":clip(row.get("sex"),50), "gender":clip(row.get("gender"),100),
      "race":clip(row.get("race"),150), "ethnicity":clip(row.get("ethnicity"),150),
      "age_min":row.get("age_min"),"age_max":row.get("age_max"),
      "mean_age":row.get("mean_age"),"median_age":row.get("median_age"),
      "diabetes_type":clip(row.get("diabetes_type"),100),
      "years_since_diagnosis":row.get("years_since_diagnosis"),
      "duration_min":row.get("duration_min"),"duration_max":row.get("duration_max"),
      "comorbidity":clean(row.get("comorbidity")),
      "disease_stage":clip(row.get("disease_stage"),100),
      "patients_in_group":row.get("patients_in_group"),
      "percentage_of_study":row.get("percentage_of_study"),
      "count_basis":clip(row.get("count_basis"),100),
      "outcome_name":clip(row.get("outcome_name"),255),
      "outcome_value":row.get("outcome_value"),"outcome_unit":clip(row.get("outcome_unit"),100),
      "statistical_result":clean(row.get("statistical_result")),
      "result_summary":clean(row.get("result_summary")),
      "factor_role":clip(row.get("factor_role"),100),
      "notes":clean(row.get("notes") or (("Source location: "+str(row.get("source_location"))) if row.get("source_location") else None)),
      "sex_distribution":row.get("sex_distribution"),
      "race_ethnicity_distribution":row.get("race_ethnicity_distribution"),
      "comorbidities":row.get("comorbidities"),
      "inclusion_criteria":clean(row.get("inclusion_criteria")),
      "exclusion_criteria":clean(row.get("exclusion_criteria")),
    }
    miss=missing_payload(fields,["patient_group","factor_type","factor_name","age_min","age_max","mean_age","diabetes_type","patients_in_group"])
    cols=["case_study_id","source_record_key"]+list(fields.keys())+["missing_data","verified_by","verification_status"]
    vals=[case_id,key]
    for c in fields:
        v=fields[c]
        if c in ("sex_distribution","race_ethnicity_distribution") and v is not None: v=Jsonb(v)
        vals.append(v)
    vals += [Jsonb(miss),VERIFY_BY,db_status(item)]
    update_cols=[c for c in cols if c not in ("case_study_id","source_record_key")]
    sql=f"""INSERT INTO case_study_patient_data ({','.join(cols)}) VALUES ({','.join(['%s']*len(cols))})
            ON CONFLICT (source_record_key) DO UPDATE SET
            {','.join(c+'=EXCLUDED.'+c for c in update_cols)}, updated_at=now()"""
    cur.execute(sql,vals)

def upsert_care(cur,case_id,item,row,idx):
    pmid=item.get("pmid") or item["study"].get("pmid") or f"CASE{case_id}"
    key=f"AUDIT:{pmid}:CARE:{idx:03d}"
    fields={
      "specialist_id":item.get("specialist_id"),
      "patient_group":clip(row.get("patient_group") or "Study population",255),
      "specialist_care_type":clip(row.get("specialist_care_type"),255),
      "reason_for_care":clean(row.get("reason_for_care")),
      "reason_for_referral":clean(row.get("reason_for_referral")),
      "treatment_or_intervention":clean(row.get("treatment_or_intervention")),
      "test_or_monitoring":clean(row.get("test_or_monitoring")),
      "care_frequency":clip(row.get("care_frequency"),150),
      "number_receiving_care":row.get("number_receiving_care"),
      "percent_receiving_care":row.get("percent_receiving_care"),
      "clinical_outcome":clean(row.get("clinical_outcome")),
      "outcome_value":row.get("outcome_value"),"outcome_unit":clip(row.get("outcome_unit"),100),
      "patient_group_conclusion":clean(row.get("patient_group_conclusion")),
      "care_implication":clean(row.get("care_implication")),
      "evidence_role":clip(row.get("evidence_role") or "direct research finding",100),
      "notes":clean(row.get("notes")),
      "care_type":clip(row.get("care_type") or "research outcome",255),
      "outcome_name":clip(row.get("outcome_name"),255),
      "effect_measure":clip(row.get("effect_measure"),100),
      "effect_estimate":row.get("effect_estimate"),
      "confidence_interval_lower":row.get("confidence_interval_lower"),
      "confidence_interval_upper":row.get("confidence_interval_upper"),
      "p_value":row.get("p_value"),
      "statistical_result":clean(row.get("statistical_result")),
      "result_summary":clean(row.get("result_summary")),
      "evidence_direction":clip(row.get("evidence_direction") or "unavailable",30),
      "directness":clip(row.get("directness"),30),
      "source_location":clean(row.get("source_location")),
    }
    miss=missing_payload(fields,["outcome_name","effect_measure","effect_estimate","p_value","statistical_result","evidence_direction"])
    cols=["case_study_id","source_record_key"]+list(fields.keys())+["missing_data","verified_by","verification_status"]
    vals=[case_id,key]+list(fields.values())+[Jsonb(miss),VERIFY_BY,db_status(item)]
    update_cols=[c for c in cols if c not in ("case_study_id","source_record_key")]
    sql=f"""INSERT INTO case_study_care_findings ({','.join(cols)}) VALUES ({','.join(['%s']*len(cols))})
            ON CONFLICT (source_record_key) DO UPDATE SET
            {','.join(c+'=EXCLUDED.'+c for c in update_cols)}, updated_at=now()"""
    cur.execute(sql,vals)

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
    cur.execute("""CREATE INDEX IF NOT EXISTS case_study_source_payloads_case_study_id_idx
                   ON case_study_source_payloads(case_study_id)""")

def upsert_payload(cur,case_id,item):
    pmid=item.get("pmid") or item["study"].get("pmid") or str(case_id)
    key=f"AUDIT:{pmid}:SOURCE"
    norm=item.get("normalized")
    screening_manifest={
      "screened154":item.get("manifest"),
      "secondary_rerun":item.get("rerun"),
      "new100_manifest":item.get("new_manifest"),
    }
    screening_manifest={k:v for k,v in screening_manifest.items() if v is not None}
    evidence=(norm or {}).get("evidence") if norm else None
    quality=(norm or {}).get("screening_quality") if norm else None
    completeness=(norm or {}).get("completeness") if norm else None
    st=item["study"]
    ftchars=st.get("fulltext_chars") or ((item.get("raw") or {}).get("fulltext_chars"))
    fttype=st.get("fulltext_source_type") or ((item.get("raw") or {}).get("source_type"))
    secondary=bool((norm or {}).get("secondary_reverification"))
    vals=[case_id,key,clip(pmid,100),clip(item["origin"],50),
          Jsonb(item["metadata"]) if item.get("metadata") else None,
          Jsonb(screening_manifest) if screening_manifest else None,
          Jsonb(item["raw"]) if item.get("raw") else None,
          Jsonb(norm) if norm else None,
          Jsonb(evidence) if evidence else None,
          Jsonb(quality) if quality else None,
          completeness,ftchars,clip(fttype,120),secondary]
    cur.execute("""
      INSERT INTO case_study_source_payloads
      (case_study_id,source_record_key,pmid,origin,pubmed_metadata,screening_manifest,
       raw_fulltext_extract,normalized_record,normalized_evidence,screening_quality,
       completeness,fulltext_chars,fulltext_source_type,secondary_reverification)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
      ON CONFLICT (source_record_key) DO UPDATE SET
       case_study_id=EXCLUDED.case_study_id, pmid=EXCLUDED.pmid, origin=EXCLUDED.origin,
       pubmed_metadata=EXCLUDED.pubmed_metadata, screening_manifest=EXCLUDED.screening_manifest,
       raw_fulltext_extract=EXCLUDED.raw_fulltext_extract, normalized_record=EXCLUDED.normalized_record,
       normalized_evidence=EXCLUDED.normalized_evidence, screening_quality=EXCLUDED.screening_quality,
       completeness=EXCLUDED.completeness, fulltext_chars=EXCLUDED.fulltext_chars,
       fulltext_source_type=EXCLUDED.fulltext_source_type,
       secondary_reverification=EXCLUDED.secondary_reverification, updated_at=now()
    """,vals)

def upsert_specialist_link(cur,case_id,sid,role,status,reason):
    if not sid: return
    cur.execute("""
      INSERT INTO case_study_specialists
      (case_study_id,specialist_id,specialist_role,notes,evidence_basis,category_reason,
       qualifies_for_target,review_status,missing_data,verified_by,updated_at)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
      ON CONFLICT (case_study_id,specialist_id,specialist_role) DO UPDATE SET
       notes=EXCLUDED.notes,evidence_basis=EXCLUDED.evidence_basis,
       category_reason=EXCLUDED.category_reason,qualifies_for_target=EXCLUDED.qualifies_for_target,
       review_status=EXCLUDED.review_status,missing_data=EXCLUDED.missing_data,
       verified_by=EXCLUDED.verified_by,updated_at=now()
    """,(case_id,sid,"research evidence",None,"literature",reason,True,status,Jsonb({}),VERIFY_BY))

def dry_run(cur,corpus):
    maps=existing_maps(cur)
    matched=[]; fresh=[]
    match_modes={}
    for item in corpus:
        row,mode=match_existing(item,maps)
        if row:
            matched.append((item,row,mode)); match_modes[mode]=match_modes.get(mode,0)+1
        else: fresh.append(item)
    normalized=sum(1 for x in corpus if x.get("normalized"))
    patients=sum(len((x.get("normalized") or {}).get("patient_data") or []) for x in corpus)
    care=sum(len((x.get("normalized") or {}).get("care_findings") or []) for x in corpus)
    cur.execute("SELECT COUNT(*) FROM case_study_source_payloads" if table_exists(cur,"case_study_source_payloads") else "SELECT 0")
    payload_existing=cur.fetchone()[0]
    print("IMPORT_PLAN "+json.dumps({
      "corpus_records":len(corpus),
      "unique_pmids":len({x.get("pmid") for x in corpus if x.get("pmid")}),
      "normalized_records":normalized,
      "existing_case_studies":len(maps[0]),
      "matched_existing":len(matched),
      "match_modes":match_modes,
      "new_case_studies":len(fresh),
      "projected_case_studies":len(maps[0])+len(fresh),
      "normalized_patient_rows_to_upsert":patients,
      "normalized_care_rows_to_upsert":care,
      "payload_rows_to_upsert":len(corpus),
      "payload_rows_existing":payload_existing,
      "matched_sample":[{"pmid":x[0].get("pmid"),"existing_id":x[1]["id"],"mode":x[2],"title":x[0]["study"].get("study_name")} for x in matched[:20]],
    },ensure_ascii=False),flush=True)

def table_exists(cur,name):
    cur.execute("""SELECT EXISTS(SELECT 1 FROM information_schema.tables
                   WHERE table_schema='public' AND table_name=%s)""",(name,))
    return cur.fetchone()[0]

def apply(cur,corpus):
    ensure_payload_table(cur)
    maps=existing_maps(cur)
    cur.execute("SELECT study_code FROM case_studies")
    nums=[]
    for (code,) in cur.fetchall():
        m=re.fullmatch(r"CC(\d+)",code or "")
        if m: nums.append(int(m.group(1)))
    next_code=max(nums,default=0)+1

    stats={"matched":0,"inserted":0,"patient_upserts":0,"care_upserts":0,"payload_upserts":0,"specialist_links":0}
    corpus_case_ids={}
    for item in corpus:
        row,mode=match_existing(item,maps)
        vals=study_values(item)
        if row:
            case_id=row["id"]; update_study(cur,case_id,vals); stats["matched"]+=1
        else:
            code=f"CC{next_code:04d}"; next_code+=1
            case_id=insert_study(cur,code,vals); stats["inserted"]+=1
            # add to maps so a later exact duplicate would resolve
            newrow={"id":case_id,"code":code,"title":vals["study_name"],"pmid":vals["pmid"],"doi":vals["doi"],"focus":vals["specialist_focus"]}
            maps[0].append(newrow)
            if vals["pmid"]: maps[1][str(vals["pmid"])]=newrow
            if norm_doi(vals["doi"]): maps[2][norm_doi(vals["doi"])]=newrow
            if norm_title(vals["study_name"]): maps[3][norm_title(vals["study_name"])]=newrow
        corpus_case_ids[item.get("pmid") or f"case{case_id}"]=case_id

        review="verified" if item.get("normalized") else "screened"
        upsert_specialist_link(cur,case_id,item.get("specialist_id"),"research evidence",review,
                               f"{item['origin']} assigned specialist category")
        stats["specialist_links"]+=1 if item.get("specialist_id") else 0

        norm=item.get("normalized") or {}
        for i,rowx in enumerate(norm.get("patient_data") or [],1):
            upsert_patient(cur,case_id,item,rowx,i); stats["patient_upserts"]+=1
        for i,rowx in enumerate(norm.get("care_findings") or [],1):
            upsert_care(cur,case_id,item,rowx,i); stats["care_upserts"]+=1
        upsert_payload(cur,case_id,item); stats["payload_upserts"]+=1

    # Normalize specialist links for legacy studies too, without deleting anything.
    cur.execute("SELECT case_study_id,specialist_focus,verification_status FROM case_studies")
    for case_id,focus,status in cur.fetchall():
        for sid in specialist_ids_from_focus(focus):
            upsert_specialist_link(cur,case_id,sid,"research evidence",
                                   "verified" if status and status!="unverified" else "legacy",
                                   "Mapped from case_studies.specialist_focus")
    # Return counts before commit.
    counts={}
    for t in ["case_studies","case_study_patient_data","case_study_care_findings","case_study_specialists","case_study_source_payloads"]:
        cur.execute(f"SELECT COUNT(*) FROM {t}"); counts[t]=cur.fetchone()[0]
    cur.execute("SELECT COUNT(DISTINCT pmid) FROM case_studies WHERE pmid IS NOT NULL")
    counts["distinct_pmids"]=cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM case_studies WHERE verification_status='unverified'")
    counts["unverified_case_studies"]=cur.fetchone()[0]
    print("IMPORT_RESULT "+json.dumps({"stats":stats,"counts":counts}),flush=True)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--apply",action="store_true")
    args=ap.parse_args()
    corpus=load_corpus()
    if len(corpus)!=254:
        raise RuntimeError(f"Expected 254 corpus records, got {len(corpus)}")
    pmids=[x.get("pmid") for x in corpus]
    if len(set(pmids))!=254:
        dup=[x for x in set(pmids) if pmids.count(x)>1]
        raise RuntimeError(f"Duplicate corpus PMIDs: {dup[:20]}")
    bad_sid=[x.get("specialist_id") for x in corpus if x.get("specialist_id") not in CANONICAL_SPECIALISTS]
    if bad_sid: raise RuntimeError(f"Unexpected specialist ids: {sorted(set(bad_sid))}")
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with conn.cursor() as cur:
            if not args.apply:
                dry_run(cur,corpus)
                conn.rollback()
            else:
                apply(cur,corpus)
                conn.commit()

if __name__=="__main__": main()
