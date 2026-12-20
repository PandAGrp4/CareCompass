"""Temporary read-only full-text locator/extractor for the 154 screened diabetes papers.
Order: Europe PMC fullTextXML -> OpenAlex OA landing page -> DOI publisher HTML.
Prints compact section/table evidence to logs. Does not modify database.
"""
import html, json, re, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from html.parser import HTMLParser

PMIDS = """23064384,24128283,30402776,31338751,34071684,37515636,39356275,41432616,7634518,24797988,25195497,30548930,30968070,32134026,32380406,37366296,37809241,39532695,40550775,40817763,41789954,11413928,14724534,17047349,21049764,21716540,23565457,24623500,24773124,25266293,25303022,27921026,34943248,35993628,37606477,11421550,17686093,26546580,26612189,27170633,27176141,27321331,28318938,29685824,34237470,34608564,36089458,36759836,39647665,41996132,14581984,17263768,28520833,30975344,31014687,31377925,32543302,33165837,33252579,34144907,34403198,36480099,36950087,39394368,9630291,12032118,17564559,19046239,21303964,24009452,27291338,30007296,30178527,30636266,35251673,37084653,37304203,39569316,40303548,40931579,41598592,42445837,42648400,16922709,19968592,21186178,22522615,26049172,26989446,29483946,32413414,32473990,34363598,37486701,3780379,37927653,37990753,40359373,40386990,40395272,42432891,42663556,9653597,21873560,25493265,25634940,27215770,29171557,31122111,33567586,34963031,35059244,36542382,37330638,38512333,42297720,22396810,25154308,25682850,27034962,31429183,33048829,33105947,33316312,34540078,37586286,37605234,40725667,42496055,12710553,15745726,16809752,23230095,23640349,25567820,27951589,28994631,30428760,33302778,36654698,37301508,40290828,15674301,23466761,23796131,24722497,27026388,30270717,31690537,31849506,33789909,36318919,40345156,41276175""".split(",")

UA={"User-Agent":"CareCompassResearchExtraction/2.0 (educational research audit)"}

def clean(s):
    return re.sub(r"\s+"," ",s or "").strip()

def clip(s,n):
    s=clean(s)
    return s if len(s)<=n else s[:n-1].rstrip()+"…"

def get(url, accept=None, timeout=45):
    headers=dict(UA)
    if accept: headers["Accept"]=accept
    req=urllib.request.Request(url,headers=headers)
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return r.geturl(), r.headers.get("Content-Type",""), r.read()

def post(url,data,timeout=60):
    req=urllib.request.Request(url,data=urllib.parse.urlencode(data).encode(),headers=UA)
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return r.read()

def pubmed_meta():
    out={}
    url="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    for i in range(0,len(PMIDS),70):
        root=ET.fromstring(post(url,{"db":"pubmed","id":",".join(PMIDS[i:i+70]),"retmode":"xml","tool":"CareCompass","email":"carecompass@example.invalid"}))
        for pa in root.findall("PubmedArticle"):
            pmid=clean("".join(pa.find(".//MedlineCitation/PMID").itertext()))
            art=pa.find(".//Article")
            if not art: continue
            doi=None; pmc=None
            for aid in pa.findall(".//PubmedData/ArticleIdList/ArticleId"):
                typ=aid.attrib.get("IdType"); val=clean("".join(aid.itertext()))
                if typ=="doi": doi=val
                elif typ=="pmc": pmc=val
            title=clean("".join(art.find("ArticleTitle").itertext())) if art.find("ArticleTitle") is not None else ""
            out[pmid]={"title":title,"doi":doi,"pmcid":pmc}
    return out

class SectParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip=0; self.in_heading=False; self.heading_buf=[]; self.current="BODY"; self.sections={"BODY":[]}; self.tables=[]; self.in_table=False; self.table_buf=[]
    def handle_starttag(self,tag,attrs):
        t=tag.lower()
        if t in ("script","style","nav","svg"): self.skip+=1
        if t in ("h1","h2","h3","h4","h5","h6") and not self.skip:
            self.in_heading=True; self.heading_buf=[]
        if t=="table" and not self.skip:
            self.in_table=True; self.table_buf=[]
    def handle_endtag(self,tag):
        t=tag.lower()
        if t in ("script","style","nav","svg") and self.skip: self.skip-=1
        if t in ("h1","h2","h3","h4","h5","h6") and self.in_heading:
            h=clean(" ".join(self.heading_buf))
            if h:
                self.current=h[:180]; self.sections.setdefault(self.current,[])
            self.in_heading=False
        if t=="table" and self.in_table:
            val=clean(" ".join(self.table_buf))
            if len(val)>30: self.tables.append(val)
            self.in_table=False
    def handle_data(self,data):
        if self.skip: return
        val=clean(data)
        if not val: return
        if self.in_heading: self.heading_buf.append(val); return
        self.sections.setdefault(self.current,[]).append(val)
        if self.in_table: self.table_buf.append(val)

def xml_article(data):
    root=ET.fromstring(data)
    art=root if root.tag.endswith("article") else root.find(".//article")
    if art is None: return None
    sections={}
    tables=[]
    for sec in art.findall(".//sec"):
        title=clean("".join(sec.find("title").itertext())) if sec.find("title") is not None else "UNTITLED"
        body=clean(" ".join("".join(p.itertext()) for p in sec.findall("./p")))
        if body: sections.setdefault(title,[]).append(body)
    for tw in art.findall(".//table-wrap"):
        val=clean(" ".join(tw.itertext()))
        if len(val)>30: tables.append(val)
    alltext=clean(" ".join(art.itertext()))
    return sections,tables,alltext

def choose_sections(sections, keys, limit=6000):
    vals=[]
    for title,parts in sections.items():
        lt=title.lower()
        if any(k in lt for k in keys):
            vals.extend(parts)
    return clip(" ".join(vals),limit)

def normalize_sections(sections):
    return {k:[clean(x) for x in v if clean(x)] for k,v in sections.items() if any(clean(x) for x in v)}

def extract_from_sections(sections,tables,alltext,source_url,source_type):
    sections=normalize_sections(sections)
    methods=choose_sections(sections,["method","material","participant","patient","population","design","setting"],7000)
    results=choose_sections(sections,["result","finding"],7000)
    discussion=choose_sections(sections,["discussion"],4500)
    conclusions=choose_sections(sections,["conclusion"],3500)
    limitations=choose_sections(sections,["limitation","strength"],3500)
    intro=choose_sections(sections,["introduction","background","objective","aim"],3500)
    tab=clip(" ".join(tables[:8]),8000)
    return {
      "fulltext_available": True,
      "source_type": source_type,
      "source_url": source_url,
      "fulltext_chars": len(alltext),
      "intro_objective": intro,
      "methods": methods,
      "results": results,
      "discussion": discussion,
      "conclusions": conclusions,
      "limitations": limitations,
      "tables": tab,
    }

def openalex(pmid):
    try:
        _,_,raw=get("https://api.openalex.org/works/pmid:"+pmid,accept="application/json",timeout=25)
        return json.loads(raw.decode("utf-8","ignore"))
    except Exception:
        return {}

def try_html(url,source_type):
    try:
        final,ctype,raw=get(url,accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",timeout=40)
        if "pdf" in ctype.lower() or raw[:4]==b"%PDF": return None
        text=raw.decode("utf-8","ignore")
        if len(text)<5000: return None
        p=SectParser(); p.feed(text)
        sections={k:[clean(" ".join(v))] for k,v in p.sections.items() if clean(" ".join(v))}
        alltext=clean(" ".join(" ".join(v) for v in p.sections.values()))
        if len(alltext)<9000: return None
        low=alltext.lower()
        if sum(x in low for x in ["method","results","discussion","conclusion"])<2: return None
        return extract_from_sections(sections,p.tables,alltext,final,source_type)
    except Exception:
        return None

def main():
    meta=pubmed_meta()
    for idx,pmid in enumerate(PMIDS,1):
        m=meta.get(pmid,{})
        rec={"pmid":pmid,"title":m.get("title"),"doi":m.get("doi"),"pmcid":m.get("pmcid"),
             "fulltext_available":False,"source_type":None,"source_url":None,"fulltext_chars":0,
             "intro_objective":"","methods":"","results":"","discussion":"","conclusions":"","limitations":"","tables":"",
             "attempts":[]}
        # 1) Europe PMC XML
        pmc=m.get("pmcid")
        if pmc:
            url=f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML"
            rec["attempts"].append(url)
            try:
                final,ctype,raw=get(url,accept="application/xml,text/xml",timeout=45)
                parsed=xml_article(raw)
                if parsed:
                    sections,tables,alltext=parsed
                    if len(alltext)>9000:
                        rec.update(extract_from_sections(sections,tables,alltext,final,"Europe PMC fullTextXML"))
            except Exception:
                pass

        # 2) OpenAlex OA landing pages
        if not rec["fulltext_available"]:
            oa=openalex(pmid)
            locs=[]
            for loc in [oa.get("best_oa_location")] + (oa.get("locations") or []):
                if not loc: continue
                for key in ("landing_page_url","pdf_url"):
                    u=loc.get(key)
                    if u and u.startswith("http") and u not in locs: locs.append(u)
            for u in locs[:5]:
                if u.lower().endswith(".pdf"): continue
                rec["attempts"].append(u)
                got=try_html(u,"OpenAlex OA HTML")
                if got:
                    rec.update(got); break

        # 3) DOI publisher HTML
        if not rec["fulltext_available"] and m.get("doi"):
            u="https://doi.org/"+m["doi"]
            rec["attempts"].append(u)
            got=try_html(u,"Publisher HTML via DOI")
            if got: rec.update(got)

        rec["attempts"]=rec["attempts"][:8]
        print("FULLTEXT154_JSON "+json.dumps(rec,ensure_ascii=False,separators=(",",":")),flush=True)
        time.sleep(.05)

if __name__=="__main__":
    main()
