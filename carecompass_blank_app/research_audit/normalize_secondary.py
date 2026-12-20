"""Normalize reproducibly re-fetched secondary full-text papers under the same audit standard."""
import json
from pathlib import Path
from expand_research import fulltext_batch, normalize, completeness

ROOT = Path(__file__).resolve().parent
SUCCESS_PMIDS = {"35251673","37304203","39569316","40303548","40931579","42445837","22522615","40386990"}

def load_jsonl(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]

def clean_subtype(title, old):
    t=(title or "").lower()
    if "type 2 diabetes" in t or "t2d" in t or "type ii diabetes" in t:
        return "Type 2 Diabetes"
    if "type 1 diabetes" in t or "t1d" in t or "type i diabetes" in t:
        return "Type 1 Diabetes"
    return old or "Diabetes"

def main():
    metadata=load_jsonl(ROOT/"pubmed154_metadata.jsonl")
    manifest=load_jsonl(ROOT/"screened154_manifest.jsonl")
    mm={str(x["pmid"]):x for x in metadata}
    sm={str(x["pmid"]):x for x in manifest}
    metas=[mm[p] for p in SUCCESS_PMIDS if p in mm]
    ftmap=fulltext_batch(metas)
    accepted=[]
    for meta in metas:
        p=str(meta["pmid"])
        ft=ftmap.get(meta.get("pmcid"))
        if not ft:
            continue
        man=sm[p]
        rec=normalize(meta,ft,man["specialist_name"],man["specialist_id"])
        st=rec["study"]
        st["condition_subtype"]=clean_subtype(st["study_name"],st["condition_subtype"])
        for pd in rec.get("patient_data",[]): pd["diabetes_type"]=st["condition_subtype"]
        comp=completeness(rec)
        rec["completeness"]=round(comp,4)
        rec["secondary_reverification"]=True
        rec["study"]["verification_status"]="secondary_fulltext_reverified"
        if comp >= 1/3:
            accepted.append(rec)
            print("SECONDARY_NORMALIZED_JSON "+json.dumps(rec,ensure_ascii=False,separators=(",",":")),flush=True)
    summary={"target_reproducible_secondary":len(SUCCESS_PMIDS),"retrieved":len(ftmap),"accepted_1_3":len(accepted),
             "mean_completeness":round(sum(x["completeness"] for x in accepted)/len(accepted),4) if accepted else 0,
             "minimum_completeness":round(min((x["completeness"] for x in accepted),default=0),4)}
    print("SECONDARY_NORMALIZED_SUMMARY "+json.dumps(summary,separators=(",",":")),flush=True)

if __name__=="__main__": main()
