"""Targeted full-text expansion for demographic/clinical clustering fields.

Finds new, non-duplicate human primary diabetes papers with substantive full text
and unusually rich age/BMI/sex/race/comorbidity/severity information.
"""
import json, os, re, time
from collections import defaultdict
import psycopg

import research_demographic_expansion_base as base

TARGET_PER_SPECIALIST = 4
TARGET_TOTAL = 44
DEMOGRAPHIC_TERM = (
    '(BMI[Title/Abstract] OR "body mass index"[Title/Abstract] OR obesity[Title/Abstract] '
    'OR race[Title/Abstract] OR ethnicity[Title/Abstract] OR demographic*[Title/Abstract] '
    'OR comorbid*[Title/Abstract] OR "clinical characteristics"[Title/Abstract] '
    'OR "baseline characteristics"[Title/Abstract] OR severity[Title/Abstract] '
    'OR stage[Title/Abstract] OR "risk factors"[Title/Abstract])'
)

SPECIALISTS = [(name, sid, query) for name, sid, _, query in base.SPECIALISTS]

COMMON_COMORBIDITIES = {
    "hypertension": r"hypertension|high blood pressure",
    "obesity": r"\bobes(?:e|ity)\b",
    "chronic_kidney_disease": r"chronic kidney disease|\bckd\b",
    "cardiovascular_disease": r"cardiovascular disease|\bcvd\b|coronary artery disease|ischemic heart disease",
    "heart_failure": r"heart failure|congestive heart failure",
    "dyslipidemia": r"dyslipid|hyperlipid",
    "retinopathy": r"diabetic retinopathy|\bretinopathy\b",
    "neuropathy": r"diabetic neuropathy|peripheral neuropathy|polyneuropathy",
    "nephropathy": r"diabetic nephropathy|\bnephropathy\b",
    "peripheral_arterial_disease": r"peripheral arterial disease|\bPAD\b",
    "depression": r"\bdepression\b|depressive disorder",
}

SEVERITY_PATTERNS = [
    r"\b(?:CKD|chronic kidney disease|diabetic kidney disease)\s*stage\s*[1-5](?:[ab])?\b",
    r"\b(?:mild|moderate|severe|advanced)\s+(?:non[- ]?proliferative\s+)?(?:diabetic\s+)?(?:retinopathy|neuropathy|nephropathy|periodontitis|foot ulcer|diabetic foot ulcer|kidney disease)\b",
    r"\b(?:mild|moderate|severe)\s+NPDR\b",
    r"\bproliferative\s+diabetic\s+retinopathy\b",
    r"\b(?:Wagner|Texas)\s+(?:grade|stage)?\s*[0-5]\b",
    r"\b(?:diabetic\s+)?(?:foot|ulcer)\s+(?:Wagner|Texas)?\s*(?:grade|stage)\s*[0-5]\b",
]



def direct_specialist_support(title,specialist):
    t=(title or "").casefold()
    rules={
        "Primary Care Physician":r"primary care|family medicine|general practice|care management|primary health|community health",
        "Endocrinologist":r"endocrin|diabetes clinic|glyc(?:a|e)mic control|insulin|continuous glucose|hba1c|diabetes management|metabolic control",
        "Ophthalmologist":r"retin|ophthalm|ocular|vision|fundus|macular|eye",
        "Nephrologist":r"kidney|renal|nephro|albumin|egfr",
        "Neurologist":r"neuropath|neurolog|nerve|neural|autonomic|gait|balance",
        "Podiatrist":r"diabetic foot|foot ulcer|foot care|offload|amputation|plantar|charcot|lower extremity",
        "Physical Trainer":r"exercise|physical activ|walking|mobility|fitness|muscle|sarcopen|strength|training|sedentary",
        "Registered Dietitian":r"diet|nutrition|meal|food|carbohydrate|protein|fibre|fiber|dietary",
        "Dentist":r"periodont|dental|oral|tooth|teeth|xerost|gingiv",
        "Dermatologist":r"skin|cutaneous|dermat|prurit|wound|ulcer",
        "Audiologist":r"hearing|audi|vestib|cochle|deaf|sensorineural",
    }
    return bool(re.search(rules[specialist],t,re.I))

def get_known_pmids():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pmid FROM case_studies WHERE pmid IS NOT NULL")
            return {str(row[0]) for row in cur.fetchall() if row[0]}


def bmi_info(blob):
    s=base.clean(blob)
    patterns=[
        # Tables that report completeness first: "BMI 37 (100%) 21.5 ± 3.5".
        r"\bBMI\s+\d{1,7}\s*\(\s*\d{1,3}(?:\.\d+)?\s*%\s*\)\s+(\d{2}(?:\.\d+)?)\s*(?:±|\+/-)\s*(\d{1,2}(?:\.\d+)?)",
        r"\bbody mass index\s+\d{1,7}\s*\(\s*\d{1,3}(?:\.\d+)?\s*%\s*\)\s+(\d{2}(?:\.\d+)?)\s*(?:±|\+/-)\s*(\d{1,2}(?:\.\d+)?)",
        r"\bBMI(?:\s*\(?kg\s*/?\s*m\s*(?:2|²)\)?)?\s*(?:,|:|=)?\s*(\d{2}(?:\.\d+)?)\s*(?:±|\+/-)\s*(\d{1,2}(?:\.\d+)?)",
        r"\bbody mass index(?:\s*\(?kg\s*/?\s*m\s*(?:2|²)\)?)?\s*(?:,|:|=)?\s*(\d{2}(?:\.\d+)?)\s*(?:±|\+/-)\s*(\d{1,2}(?:\.\d+)?)",
        r"\bmean\s+BMI(?:\s*\(?kg\s*/?\s*m\s*(?:2|²)\)?)?\s*(?:was|of|:|=)?\s*(\d{2}(?:\.\d+)?)",
    ]
    for p in patterns:
        m=re.search(p,s,re.I)
        if not m:
            continue
        mean=float(m.group(1))
        if 12 <= mean <= 70:
            sd=float(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) else None
            return mean,sd,m.group(0)
    return None,None,None

def table_age_info(tables):
    blob=base.clean(" ".join(tables))
    mean,amin,amax=base.age_info(blob)
    if mean is None:
        patterns=[
            # Tables that report completeness first: "Age 37 (100%) 14.0 ± 2.6".
            r"\bAge\s+\d{1,7}\s*\(\s*\d{1,3}(?:\.\d+)?\s*%\s*\)\s+(\d{1,3}(?:\.\d+)?)\s*(?:±|\+/-)",
            r"\bAge\s*(?:\(years?\)|,?\s*years?)?\s*(?:mean\s*±\s*SD)?\s*[:=]?\s*(\d{1,3}(?:\.\d+)?)\s*(?:±|\+/-)",
        ]
        for p in patterns:
            m=re.search(p,blob,re.I)
            if m:
                val=float(m.group(1))
                if 0 <= val <= 100:
                    mean=val
                    break
    return mean,amin,amax

def baseline_tables(tables):
    preferred=[]
    for t in tables:
        low=t.casefold()
        if any(x in low for x in ("baseline","characteristics","demographic","medical history","comorbid")):
            preferred.append(t)
    return preferred or tables[:8]


def explicit_sex_distribution(tables):
    blob=base.clean(" ".join(baseline_tables(tables)))
    pair_patterns=[
        r"\bMale\s+Female\s+(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)\s+(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)",
        r"\bMen\s+Women\s+(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)\s+(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)",
        r"\bMale\b[^.;|]{0,25}?(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)[^.;|]{0,50}?\bFemale\b[^.;|]{0,25}?(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)",
        r"\bFemale\b[^.;|]{0,25}?(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)[^.;|]{0,50}?\bMale\b[^.;|]{0,25}?(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)",
    ]
    for idx,p in enumerate(pair_patterns):
        m=re.search(p,blob,re.I)
        if not m:
            continue
        n1,p1,n2,p2=int(m.group(1)),float(m.group(2)),int(m.group(3)),float(m.group(4))
        if not (0 <= p1 <=100 and 0 <= p2 <=100 and 80 <= p1+p2 <= 120):
            continue
        total=n1+n2
        if total <= 0:
            continue
        pct1=round(100.0*n1/total,2)
        pct2=round(100.0*n2/total,2)
        if idx==3:
            return {"female":{"n":n1,"percent":pct1},"male":{"n":n2,"percent":pct2}}
        return {"male":{"n":n1,"percent":pct1},"female":{"n":n2,"percent":pct2}}

    m=re.search(r"\bMen\s*\(n\s*=\s*(\d{1,7})\)\s+Women\s*\(n\s*=\s*(\d{1,7})\)",blob,re.I)
    if m:
        male,female=int(m.group(1)),int(m.group(2))
        total=male+female
        if total:
            return {"male":{"n":male,"percent":round(100*male/total,2)},
                    "female":{"n":female,"percent":round(100*female/total,2)}}

    single_patterns=[
        (r"\b(?:sex|gender)[^.;|]{0,24}?\bmale\b[^.;|]{0,18}?(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)","male"),
        (r"\b(?:sex|gender)[^.;|]{0,24}?\bfemale\b[^.;|]{0,18}?(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)","female"),
        (r"\bmale\b\s*(?:,?\s*n\s*\(%\))?\s*(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)","male"),
        (r"\bfemale\b\s*(?:,?\s*n\s*\(%\))?\s*(\d{1,7})\s*\((\d{1,3}(?:\.\d+)?)\s*%?\)","female"),
    ]
    for pat,label in single_patterns:
        m=re.search(pat,blob,re.I)
        if not m:
            continue
        n=int(m.group(1))
        pct=float(m.group(2))
        if not (0 < pct <= 100):
            continue
        total=max(n,round(n*100.0/pct))
        other=max(total-n,0)
        if label=="male":
            return {"male":{"n":n,"percent":round(pct,2)},
                    "female":{"n":other,"percent":round(100-pct,2)}}
        return {"female":{"n":n,"percent":round(pct,2)},
                "male":{"n":other,"percent":round(100-pct,2)}}

    m=re.search(r"\b(?:participants|patients|cohort)[^.;]{0,80}?\b(\d{1,3}(?:\.\d+)?)\s*%\s+(?:were\s+)?(male|female|men|women)\b",blob,re.I)
    if m:
        pct=float(m.group(1))
        label=m.group(2).casefold()
        if 0<=pct<=100:
            male=pct if label in ("male","men") else 100-pct
            return {"male":{"percent":round(male,2)},
                    "female":{"percent":round(100-male,2)}}
    return None

def explicit_race_distribution(tables):
    blob=base.clean(" ".join(baseline_tables(tables)))
    labels=[
        ("White","white"),("Black","black"),("African American","black"),
        ("Hispanic","hispanic"),("Latino","hispanic"),("Asian","asian"),
        ("American Indian","american_indian"),("Alaska Native","alaska_native"),
        ("Native Hawaiian","native_hawaiian"),("Pacific Islander","pacific_islander"),
    ]
    out={}
    for label,key in labels:
        # Require the demographic label to be immediately followed by n(%) or a percent.
        p1=rf"\b{re.escape(label)}\b\s+(\d{{1,7}})\s*\((\d{{1,3}}(?:\.\d+)?)\s*%?\)"
        p2=rf"\b{re.escape(label)}\b\s+(\d{{1,3}}(?:\.\d+)?)\s*%"
        m=re.search(p1,blob,re.I)
        if m:
            pct=float(m.group(2))
            if 0<=pct<=100: out[key]={"n":int(m.group(1)),"percent":pct}
            continue
        m=re.search(p2,blob,re.I)
        if m:
            pct=float(m.group(1))
            if 0<=pct<=100: out[key]={"percent":pct}
    return out or None


def comorbidity_info(tables):
    out={}
    for table in baseline_tables(tables):
        low=table.casefold()
        if "95% ci" in low and not any(x in low for x in ("baseline","characteristics","comorbid","medical history")):
            continue
        for key,pat in COMMON_COMORBIDITIES.items():
            patterns=[
                rf"(?:{pat})\s+(\d{{1,7}})\s*\((\d{{1,3}}(?:\.\d+)?)\s*%?\)",
                rf"(?:{pat})\s+(\d{{1,3}}(?:\.\d+)?)\s*%",
            ]
            for p in patterns:
                m=re.search(p,table,re.I)
                if not m: continue
                if m.lastindex==2:
                    pct=float(m.group(2))
                    if 0<=pct<=100: out[key]={"n":int(m.group(1)),"percent":pct}
                else:
                    pct=float(m.group(1))
                    if 0<=pct<=100: out[key]={"percent":pct}
                break
    return out or None


def severity_info(blob):
    s=base.clean(blob)
    found=[]
    for pat in SEVERITY_PATTERNS:
        for m in re.finditer(pat,s,re.I):
            v=base.clean(m.group(0))
            if v and v.casefold() not in {x.casefold() for x in found}:
                found.append(v)
            if len(found)>=12:
                break
        if len(found)>=12:
            break
    return found or None


def enhance(meta,ft,specialist_name,specialist_id):
    rec=base.normalize(meta,ft,specialist_name,specialist_id)
    tables=base.clean(" ".join(ft.get("tables_raw",[])[:24]))
    sec=ft["sections"]
    methods=base.pick(sec,["method","material","participant","patient","population","design","setting"],12000)
    results=base.pick(sec,["result","finding"],12000)
    baseline=base.clean(tables+" "+methods+" "+results)
    patient=rec["patient_data"][0]

    mean_age,age_min,age_max=table_age_info(ft.get("tables_raw",[]))
    if mean_age is not None: patient["mean_age"]=mean_age
    if age_min is not None: patient["age_min"]=age_min
    if age_max is not None: patient["age_max"]=age_max
    bmi,bmi_sd,bmi_source=bmi_info(base.clean(" ".join(baseline_tables(ft.get("tables_raw",[])))))
    sex=explicit_sex_distribution(ft.get("tables_raw",[]))
    race=explicit_race_distribution(ft.get("tables_raw",[]))
    comorb=comorbidity_info(ft.get("tables_raw",[]))
    severity=severity_info(tables+" "+results+" "+methods)

    if sex: patient["sex_distribution"]=sex
    if race: patient["race_ethnicity_distribution"]=race
    patient["mean_bmi"]=bmi
    patient["bmi_sd"]=bmi_sd
    patient["comorbidities"]=comorb
    patient["severity_markers"]=severity
    patient["demographic_source_excerpt"]=base.clip(
        " ".join(x for x in [bmi_source or "", tables[:4500]] if x),5000
    ) or None

    target={
        "age": any(patient.get(k) is not None for k in ("mean_age","age_min","age_max")),
        "bmi": bmi is not None,
        "sex": bool(patient.get("sex_distribution")),
        "race_ethnicity": bool(patient.get("race_ethnicity_distribution")),
        "comorbidities": bool(comorb),
        "severity_stage": bool(severity),
    }
    rec["targeted_demographic_fields"]=target
    rec["targeted_field_count"]=sum(target.values())
    rec["demographic_priority_count"]=sum(target[k] for k in ("bmi","comorbidities","severity_stage"))
    rec["completeness"]=round(base.completeness(rec),4)
    return rec


def search_candidates(query,used):
    ids=base.esearch(f"({query}) AND {DEMOGRAPHIC_TERM}",retmax=260)
    metas=[]
    for i in range(0,len(ids),60):
        metas.extend(base.pubmed_batch(ids[i:i+60]))
        time.sleep(.6)
    out=[]
    seen=set()
    for meta in metas:
        pmid=str(meta.get("pmid") or "")
        if not pmid or pmid in used or pmid in seen or not base.acceptable_meta(meta):
            continue
        seen.add(pmid)
        out.append(meta)
        if len(out)>=90: break
    return out


def score_record(rec):
    t=rec["targeted_demographic_fields"]
    score=0
    score += 3 if t["bmi"] else 0
    score += 2 if t["comorbidities"] else 0
    score += 2 if t["severity_stage"] else 0
    score += 1 if t["age"] else 0
    score += 1 if t["sex"] else 0
    score += 1 if t["race_ethnicity"] else 0
    score += min(rec["completeness"],1.0)
    return score


def main():
    used=get_known_pmids()
    accepted=[]
    category_counts={}
    field_counts=defaultdict(int)

    for specialist_name,specialist_id,base_query in SPECIALISTS:
        base.emit("TARGET_SEARCH_START",{"specialist":specialist_name,"target":TARGET_PER_SPECIALIST})
        metas=search_candidates(base_query,used)
        base.emit("TARGET_METADATA_POOL",{"specialist":specialist_name,"candidates":len(metas)})
        ftmap=base.fulltext_batch(metas)
        screened=[]
        for meta in metas:
            ft=ftmap.get(meta.get("pmcid"))
            if not ft: continue
            if not base.specialist_relevant(meta.get("title",""),specialist_name): continue
            rec=enhance(meta,ft,specialist_name,specialist_id)
            if len(rec["evidence"]["methods_excerpt"])<350 or len(rec["evidence"]["results_excerpt"])<250:
                continue
            if rec["completeness"] < 1/3:
                continue
            # Require at least two target factor families and at least one of the
            # current high-priority gaps (BMI/comorbidity/severity).
            if rec["targeted_field_count"] < 2 or rec["demographic_priority_count"] < 1:
                continue
            rec["specialist_name"]=specialist_name
            rec["specialist_id"]=specialist_id
            rec["specialist_support_eligible"]=direct_specialist_support(meta.get("title",""),specialist_name)
            rec["screening_quality"]={
                "pubmed_indexed":True,"pmc_fulltext":True,"primary_human_study":True,
                "methods_results_present":True,"deduplicated_against_live_database":True,
                "minimum_field_threshold":"1/3",
                "targeted_demographic_research":True,
            }
            screened.append(rec)
        screened.sort(key=lambda r:(-score_record(r),-r["targeted_field_count"],-r["completeness"],-(r["study"].get("publication_year") or 0)))
        picked=screened[:TARGET_PER_SPECIALIST]
        for rec in picked:
            used.add(str(rec["study"]["pmid"]))
            accepted.append(rec)
            for k,v in rec["targeted_demographic_fields"].items():
                field_counts[k]+=int(v)
            base.emit("TARGETED_PAPER_JSON",rec)
        category_counts[specialist_name]=len(picked)
        base.emit("TARGET_CATEGORY_SUMMARY",{"specialist":specialist_name,"accepted":len(picked),"screened_rich":len(screened)})

    # Fill shortages from categories with additional rich candidates, still specialist-labeled.
    if len(accepted)<TARGET_TOTAL:
        for specialist_name,specialist_id,base_query in SPECIALISTS:
            metas=search_candidates(base_query,used)
            ftmap=base.fulltext_batch(metas)
            rich=[]
            for meta in metas:
                ft=ftmap.get(meta.get("pmcid"))
                if not ft or not base.specialist_relevant(meta.get("title",""),specialist_name):
                    continue
                rec=enhance(meta,ft,specialist_name,specialist_id)
                if rec["completeness"]>=1/3 and rec["targeted_field_count"]>=2 and rec["demographic_priority_count"]>=1:
                    rec["specialist_name"]=specialist_name
                    rec["specialist_id"]=specialist_id
                    rec["specialist_support_eligible"]=direct_specialist_support(meta.get("title",""),specialist_name)
                    rec["screening_quality"]={"pubmed_indexed":True,"pmc_fulltext":True,"primary_human_study":True,
                        "methods_results_present":True,"deduplicated_against_live_database":True,
                        "minimum_field_threshold":"1/3","targeted_demographic_research":True,"quota_fill":True}
                    rich.append(rec)
            rich.sort(key=lambda r:(-score_record(r),-r["targeted_field_count"],-r["completeness"]))
            for rec in rich:
                if len(accepted)>=TARGET_TOTAL: break
                pmid=str(rec["study"]["pmid"])
                if pmid in used: continue
                used.add(pmid); accepted.append(rec)
                category_counts[specialist_name]=category_counts.get(specialist_name,0)+1
                for k,v in rec["targeted_demographic_fields"].items(): field_counts[k]+=int(v)
                base.emit("TARGETED_PAPER_JSON",rec)
            if len(accepted)>=TARGET_TOTAL: break

    summary={
        "requested":TARGET_TOTAL,
        "accepted":len(accepted),
        "unique_pmids":len({r["study"]["pmid"] for r in accepted}),
        "mean_completeness":round(sum(r["completeness"] for r in accepted)/len(accepted),4) if accepted else 0,
        "minimum_completeness":round(min((r["completeness"] for r in accepted),default=0),4),
        "category_counts":category_counts,
        "target_field_coverage":dict(field_counts),
        "papers_with_3plus_target_fields":sum(r["targeted_field_count"]>=3 for r in accepted),
        "papers_with_4plus_target_fields":sum(r["targeted_field_count"]>=4 for r in accepted),
    }
    base.emit("TARGETED_EXPANSION_SUMMARY",summary)


if __name__=="__main__":
    main()
