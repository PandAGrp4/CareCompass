"""Temporary read-only full-text extractor for the 154 screened diabetes papers.
Uses actual accessible papers: Europe PMC XML first, then OpenAlex/Unpaywall OA HTML/PDF.
Does not modify the database.
"""
import io, json, re, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pypdf import PdfReader

PMIDS = """23064384,24128283,30402776,31338751,34071684,37515636,39356275,41432616,7634518,24797988,25195497,30548930,30968070,32134026,32380406,37366296,37809241,39532695,40550775,40817763,41789954,11413928,14724534,17047349,21049764,21716540,23565457,24623500,24773124,25266293,25303022,27921026,34943248,35993628,37606477,11421550,17686093,26546580,26612189,27170633,27176141,27321331,28318938,29685824,34237470,34608564,36089458,36759836,39647665,41996132,14581984,17263768,28520833,30975344,31014687,31377925,32543302,33165837,33252579,34144907,34403198,36480099,36950087,39394368,9630291,12032118,17564559,19046239,21303964,24009452,27291338,30007296,30178527,30636266,35251673,37084653,37304203,39569316,40303548,40931579,41598592,42445837,42648400,16922709,19968592,21186178,22522615,26049172,26989446,29483946,32413414,32473990,34363598,37486701,3780379,37927653,37990753,40359373,40386990,40395272,42432891,42663556,9653597,21873560,25493265,25634940,27215770,29171557,31122111,33567586,34963031,35059244,36542382,37330638,38512333,42297720,22396810,25154308,25682850,27034962,31429183,33048829,33105947,33316312,34540078,37586286,37605234,40725667,42496055,12710553,15745726,16809752,23230095,23640349,25567820,27951589,28994631,30428760,33302778,36654698,37301508,40290828,15674301,23466761,23796131,24722497,27026388,30270717,31690537,31849506,33789909,36318919,40345156,41276175""".split(",")

UA={"User-Agent":"CareCompassResearchExtraction/2.1 (educational research audit)"}

def clean(s):
    return re.sub(r"\s+"," ",s or "").strip()

def clip(s,n):
    s=clean(s)
    return s if len(s)<=n else s[:n-1].rstrip()+"…"

def request(url, accept=None, timeout=12, max_bytes=25_000_000):
    h=dict(UA)
    if accept: h["Accept"]=accept
    req=urllib.request.Request(url,headers=h)
    with urllib.request.urlopen(req,timeout=timeout) as r:
        data=r.read(max_bytes+1)
        if len(data)>max_bytes: raise ValueError("response too large")
        return r.geturl(), r.headers.get("Content-Type",""), data

def post(url,data,timeout=30):
    req=urllib.request.Request(url,data=urllib.parse.urlencode(data).encode(),headers=UA)
    with urllib.request.urlopen(req,timeout=timeout) as r: return r.read()

def pubmed_meta():
    out={}
    u="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    for i in range(0,len(PMIDS),70):
        root=ET.fromstring(post(u,{"db":"pubmed","id":",".join(PMIDS[i:i+70]),"retmode":"xml","tool":"CareCompass"}))
        for pa in root.findall("PubmedArticle"):
            pmid=clean("".join(pa.find(".//MedlineCitation/PMID").itertext()))
            art=pa.find(".//Article")
            if art is None: continue
            doi=None; pmc=None
            for aid in pa.findall(".//PubmedData/ArticleIdList/ArticleId"):
                typ=aid.attrib.get("IdType"); val=clean("".join(aid.itertext()))
                if typ=="doi": doi=val
                elif typ=="pmc": pmc=val
            title=clean("".join(art.find("ArticleTitle").itertext())) if art.find("ArticleTitle") is not None else ""
            out[pmid]={"title":title,"doi":doi,"pmcid":pmc}
    return out

class Parser(HTMLParser):
    def __init__(self):
        super().__init__(); self.skip=0; self.head=False; self.h=[]; self.cur="BODY"; self.sections={"BODY":[]}; self.tables=[]; self.intable=False; self.tb=[]
    def handle_starttag(self,tag,attrs):
        t=tag.lower()
        if t in ("script","style","nav","svg","noscript"): self.skip+=1
        if t in ("h1","h2","h3","h4","h5","h6") and not self.skip: self.head=True; self.h=[]
        if t=="table" and not self.skip: self.intable=True; self.tb=[]
    def handle_endtag(self,tag):
        t=tag.lower()
        if t in ("script","style","nav","svg","noscript") and self.skip: self.skip-=1
        if t in ("h1","h2","h3","h4","h5","h6") and self.head:
            h=clean(" ".join(self.h)); self.head=False
            if h: self.cur=h[:180]; self.sections.setdefault(self.cur,[])
        if t=="table" and self.intable:
            s=clean(" ".join(self.tb)); self.intable=False
            if len(s)>40: self.tables.append(s)
    def handle_data(self,data):
        if self.skip: return
        s=clean(data)
        if not s: return
        if self.head: self.h.append(s); return
        self.sections.setdefault(self.cur,[]).append(s)
        if self.intable: self.tb.append(s)

def xml_parse(raw):
    root=ET.fromstring(raw)
    art=root if root.tag.endswith("article") else root.find(".//article")
    if art is None: return None
    sections={}; tables=[]
    for sec in art.findall(".//sec"):
        te=sec.find("title"); title=clean("".join(te.itertext())) if te is not None else "UNTITLED"
        body=clean(" ".join("".join(p.itertext()) for p in sec.findall("./p")))
        if body: sections.setdefault(title,[]).append(body)
    for t in art.findall(".//table-wrap"):
        s=clean(" ".join(t.itertext()))
        if len(s)>40: tables.append(s)
    return sections,tables,clean(" ".join(art.itertext()))

def html_parse(raw):
    p=Parser(); p.feed(raw.decode("utf-8","ignore"))
    sections={k:[clean(" ".join(v))] for k,v in p.sections.items() if clean(" ".join(v))}
    alltext=clean(" ".join(" ".join(v) for v in p.sections.values()))
    return sections,p.tables,alltext

def pdf_parse(raw):
    reader=PdfReader(io.BytesIO(raw))
    pages=[]
    for p in reader.pages[:80]:
        try: pages.append(p.extract_text() or "")
        except Exception: pages.append("")
    text=clean("\n".join(pages))
    # split common headings, preserving heading as key
    matches=list(re.finditer(r"(?i)(?:^|\n|\s{2,})(abstract|introduction|background|methods?|materials? and methods?|patients? and methods?|study population|results?|discussion|conclusions?|limitations?|strengths? and limitations?)\s*[:\n]?", text))
    sections={}
    if matches:
        for i,m in enumerate(matches):
            key=m.group(1); start=m.end(); end=matches[i+1].start() if i+1<len(matches) else len(text)
            body=clean(text[start:end])
            if body: sections.setdefault(key,[]).append(body)
    else: sections={"BODY":[text]}
    return sections,[],text

def pick(sections, keys, n):
    vals=[]
    for title,parts in sections.items():
        if any(k in title.lower() for k in keys): vals.extend(parts)
    return clip(" ".join(vals),n)

def pack(sections,tables,alltext,url,typ):
    return {
      "fulltext_available":True,"source_type":typ,"source_url":url,"fulltext_chars":len(alltext),
      "intro_objective":pick(sections,["abstract","intro","background","objective","aim"],5000),
      "methods":pick(sections,["method","material","participant","patient","population","design","setting"],9000),
      "results":pick(sections,["result","finding"],9000),
      "discussion":pick(sections,["discussion"],6000),
      "conclusions":pick(sections,["conclusion"],4500),
      "limitations":pick(sections,["limitation","strength"],4500),
      "tables":clip(" ".join(tables[:12]),12000)
    }

def api_json(url):
    try:
        _,_,raw=request(url,accept="application/json",timeout=8,max_bytes=4_000_000)
        return json.loads(raw.decode("utf-8","ignore"))
    except Exception: return {}

def candidate_urls(pmid,doi):
    urls=[]
    oa=api_json("https://api.openalex.org/works/pmid:"+pmid)
    for loc in [oa.get("best_oa_location")] + (oa.get("locations") or []):
        if not loc: continue
        for k in ("pdf_url","landing_page_url"):
            u=loc.get(k)
            if u and u.startswith("http") and "pubmed.ncbi.nlm.nih.gov" not in u and u not in urls: urls.append(u)
    if doi:
        up=api_json("https://api.unpaywall.org/v2/"+urllib.parse.quote(doi,safe="") + "?email=research@example.com")
        loc=up.get("best_oa_location") or {}
        for k in ("url_for_pdf","url"):
            u=loc.get(k)
            if u and u.startswith("http") and u not in urls: urls.append(u)
    return urls[:6]

def extract_one(pmid,m):
    rec={"pmid":pmid,"title":m.get("title"),"doi":m.get("doi"),"pmcid":m.get("pmcid"),"fulltext_available":False,
         "source_type":None,"source_url":None,"fulltext_chars":0,"intro_objective":"","methods":"","results":"","discussion":"","conclusions":"","limitations":"","tables":"","attempts":[]}
    pmc=m.get("pmcid")
    if pmc:
        u=f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmc}/fullTextXML"; rec["attempts"].append(u)
        try:
            final,ctype,raw=request(u,accept="application/xml,text/xml",timeout=12)
            parsed=xml_parse(raw)
            if parsed and len(parsed[2])>7000: rec.update(pack(*parsed,final,"Europe PMC XML")); return rec
        except Exception: pass
    for u in candidate_urls(pmid,m.get("doi")):
        rec["attempts"].append(u)
        try:
            final,ctype,raw=request(u,accept="text/html,application/xhtml+xml,application/pdf,*/*;q=0.2",timeout=10)
            if "pdf" in ctype.lower() or raw[:4]==b"%PDF":
                parsed=pdf_parse(raw); typ="Open-access PDF"
            else:
                parsed=html_parse(raw); typ="Open-access HTML"
            if len(parsed[2])>7000:
                rec.update(pack(*parsed,final,typ)); return rec
        except Exception: continue
    rec["attempts"]=rec["attempts"][:8]
    return rec

def main():
    meta=pubmed_meta()
    with ThreadPoolExecutor(max_workers=12) as ex:
        futs={ex.submit(extract_one,p,meta.get(p,{})):p for p in PMIDS}
        for fut in as_completed(futs):
            p=futs[fut]
            try: rec=fut.result()
            except Exception as e: rec={"pmid":p,"fulltext_available":False,"error":str(e)}
            print("FULLTEXT154_FAST "+json.dumps(rec,ensure_ascii=False,separators=(",",":")),flush=True)

if __name__=="__main__": main()
