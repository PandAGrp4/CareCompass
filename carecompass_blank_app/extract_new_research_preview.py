"""Temporary read-only extractor for the 154 screened diabetes papers.
Fetches PubMed metadata/abstracts and PMC section text when available.
Writes JSONL to deployment logs. Does not modify the database.
"""
import json, re, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
import database

PMIDS = """23064384,24128283,30402776,31338751,34071684,37515636,39356275,41432616,7634518,24797988,25195497,30548930,30968070,32134026,32380406,37366296,37809241,39532695,40550775,40817763,41789954,11413928,14724534,17047349,21049764,21716540,23565457,24623500,24773124,25266293,25303022,27921026,34943248,35993628,37606477,11421550,17686093,26546580,26612189,27170633,27176141,27321331,28318938,29685824,34237470,34608564,36089458,36759836,39647665,41996132,14581984,17263768,28520833,30975344,31014687,31377925,32543302,33165837,33252579,34144907,34403198,36480099,36950087,39394368,9630291,12032118,17564559,19046239,21303964,24009452,27291338,30007296,30178527,30636266,35251673,37084653,37304203,39569316,40303548,40931579,41598592,42445837,42648400,16922709,19968592,21186178,22522615,26049172,26989446,29483946,32413414,32473990,34363598,37486701,3780379,37927653,37990753,40359373,40386990,40395272,42432891,42663556,9653597,21873560,25493265,25634940,27215770,29171557,31122111,33567586,34963031,35059244,36542382,37330638,38512333,42297720,22396810,25154308,25682850,27034962,31429183,33048829,33105947,33316312,34540078,37586286,37605234,40725667,42496055,12710553,15745726,16809752,23230095,23640349,25567820,27951589,28994631,30428760,33302778,36654698,37301508,40290828,15674301,23466761,23796131,24722497,27026388,30270717,31690537,31849506,33789909,36318919,40345156,41276175""".split(",")

def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()

def txt(el):
    return clean("".join(el.itertext())) if el is not None else ""

def clip(s, n):
    s=clean(s)
    return s if len(s)<=n else s[:n-1].rstrip()+"…"

def fetch(db, ids):
    url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    body=urllib.parse.urlencode({"db":db,"id":",".join(ids),"retmode":"xml","tool":"CareCompass","email":"carecompass@example.invalid"}).encode()
    req=urllib.request.Request(url,data=body,headers={"User-Agent":"CareCompassResearchExtraction/1.0"})
    with urllib.request.urlopen(req,timeout=90) as r:
        return r.read()

def pubyear(art):
    for path in [".//ArticleDate/Year",".//JournalIssue/PubDate/Year"]:
        v=txt(art.find(path))
        if v.isdigit(): return int(v)
    m=re.search(r"(19|20)\d{2}",txt(art.find(".//JournalIssue/PubDate/MedlineDate")))
    return int(m.group()) if m else None

def secmap(art):
    out={}
    arr=[]
    for a in art.findall(".//Abstract/AbstractText"):
        lab=(a.attrib.get("Label") or a.attrib.get("NlmCategory") or "UNLABELED").upper()
        val=txt(a)
        if val:
            out.setdefault(lab,[]).append(val); arr.append(val)
    return {k:" ".join(v) for k,v in out.items()}, " ".join(arr)

def section_text(article, keys):
    vals=[]
    for sec in article.findall(".//sec"):
        title=txt(sec.find("title")).lower()
        if any(k in title for k in keys):
            vals.append(txt(sec))
    return clip(" ".join(vals), 3500)

def main():
    with database.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT specialist_id, specialist_name FROM specialists ORDER BY specialist_id")
            specialists={name:int(i) for i,name in cur.fetchall()}
            cur.execute("SELECT condition_id, condition_name FROM medical_conditions ORDER BY condition_id")
            conditions={name:int(i) for i,name in cur.fetchall()}
    print("RESEARCH_DB_MAP "+json.dumps({"specialists":specialists,"conditions":conditions},separators=(",",":")),flush=True)

    records={}
    for i in range(0,len(PMIDS),70):
        root=ET.fromstring(fetch("pubmed",PMIDS[i:i+70]))
        for pa in root.findall("PubmedArticle"):
            pmid=txt(pa.find(".//MedlineCitation/PMID")); art=pa.find(".//Article")
            if not pmid or art is None: continue
            secs, abstract=secmap(art)
            authors=[]; aff=[]
            for au in art.findall(".//AuthorList/Author"):
                coll=txt(au.find("CollectiveName"))
                name=coll or clean(" ".join(filter(None,[txt(au.find("ForeName")),txt(au.find("LastName"))])))
                if name: authors.append(name)
                for a in au.findall(".//AffiliationInfo/Affiliation"):
                    av=txt(a)
                    if av and av not in aff: aff.append(av)
            doi=None; pmc=None
            for aid in pa.findall(".//PubmedData/ArticleIdList/ArticleId"):
                typ=aid.attrib.get("IdType"); val=txt(aid)
                if typ=="doi": doi=val
                elif typ=="pmc": pmc=val
            if not doi:
                for eid in art.findall(".//ELocationID"):
                    if eid.attrib.get("EIdType")=="doi": doi=txt(eid)
            pubtypes=[txt(x) for x in art.findall(".//PublicationTypeList/PublicationType") if txt(x)]
            grants=[]
            for g in pa.findall(".//GrantList/Grant"):
                v=" / ".join(x for x in [txt(g.find("Agency")),txt(g.find("Country")),txt(g.find("GrantID"))] if x)
                if v: grants.append(v)
            rec={"pmid":pmid,"title":txt(art.find("ArticleTitle")),"year":pubyear(art),"authors":authors,
                 "affiliations":aff,"doi":doi,"pmcid":pmc,"journal":txt(art.find(".//Journal/Title")),
                 "publication_types":pubtypes,"abstract_sections":secs,"abstract":clip(abstract,5000),
                 "grants":grants,"coi":clip(txt(pa.find(".//CoiStatement")),1200)}
            records[pmid]=rec
            print("PUBMED154_JSON "+json.dumps(rec,ensure_ascii=False,separators=(",",":")),flush=True)
        time.sleep(.35)

    pmcs=[r["pmcid"] for r in records.values() if r.get("pmcid")]
    ids=[p.replace("PMC","") for p in pmcs]
    for i in range(0,len(ids),35):
        batch=ids[i:i+35]
        try:
            root=ET.fromstring(fetch("pmc",batch))
            for art in root.findall(".//article"):
                pmcid=None
                for aid in art.findall(".//article-id"):
                    if aid.attrib.get("pub-id-type")=="pmc": pmcid="PMC"+txt(aid)
                if not pmcid: continue
                rec={"pmcid":pmcid,
                     "methods":section_text(art,["method","material","participant","patient"]),
                     "results":section_text(art,["result","finding"]),
                     "conclusion":section_text(art,["conclusion"]),
                     "limitations":section_text(art,["limitation"])}
                print("PMC154_JSON "+json.dumps(rec,ensure_ascii=False,separators=(",",":")),flush=True)
        except Exception as e:
            print("PUBMED154_WARN "+json.dumps({"pmc_batch":batch,"error":str(e)},separators=(",",":")),flush=True)
        time.sleep(.35)

if __name__=="__main__":
    main()
