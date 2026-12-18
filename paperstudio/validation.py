import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from lxml import etree, html
from .core import archive, bounded, digest, read, COLLECTIONS, rowkey


def inspect(pid,*,candidate=None):
    p=archive(pid);d=read(p/"paper.json") if candidate is None else candidate;info=read(p/"ingestion.json");errors=[];warnings=[]
    err=errors.append
    def require(path,s):
        if s is None or s=="" or s==[] or s=={} or isinstance(s,str) and not s.strip():err(f"{path}: missing")
    if not isinstance(d,dict):return {"ok":False,"errors":["paper.json must be an object"],"warnings":[]}
    if d.get("schema_version")!=1 or d.get("id")!=pid:err("Manifest schema or archive identity mismatch")
    if d.get("source_sha256")!=info["sha256"] or digest(p/("source.txt" if info.get("source_type")=="abstract" else "source.pdf"))!=info.get("stored_sha256",info["sha256"]):err("Source PDF fingerprint mismatch")
    if 'short_code' in d and not re.fullmatch('[A-Z0-9]{2,20}',str(d['short_code'])):err('invalid short_code')
    n=info["page_count"]
    for k in ("title","title_zh","authors","sections","units","claims"):require(k,d.get(k))
    for k in COLLECTIONS:
        if not isinstance(d.get(k),list) or any(not isinstance(r,dict) for r in d[k]):
            err(f"{k}: expected array of records")
    if errors:return {"ok":False,"errors":errors,"warnings":warnings}
    seen={}
    for k in COLLECTIONS:
        ss=set()
        for i,r in enumerate(d[k]):
            ident=rowkey(k,r)
            if not isinstance(ident,(tuple,str)) or not ident or isinstance(ident,tuple) and not all(isinstance(s,str) and s for s in ident):
                err(f"{k}[{i}]: missing stable identity");continue
            if ident in ss:err(f"{k}[{i}]: duplicate {ident}")
            ss.add(ident)
            if k in {"sections","units","references","assets","slides"} and (not isinstance(ident,str) or not re.fullmatch(r"[a-zA-Z][\w.-]{0,80}",ident)):
                err(f"{k}[{i}]: bad DOM identifier")
        seen[k]=ss
    entities=seen["units"]|seen["assets"]|seen["references"]
    if len(entities)!=sum(len(seen[k]) for k in ("units","assets","references")):err("Anchor identities collide")
    def links(path,arr,targets,mandatory=False):
        if not isinstance(arr,list) or mandatory and not arr:err(path+": expected source IDs");return
        for a in arr:
            if not isinstance(a,str) or a not in targets:err(f"{path}: missing target {a}")
    def asset(path,rel):
        try:
            f=bounded(p,rel)
            if not f.is_file() or f.stat().st_size==0:err(f"{path}: missing file {rel}")
        except ValueError:err(f"{path}: invalid path {rel}")
    pages=set(range(1,n+1))
    if not isinstance(d.get("pages_reviewed"),list) or any(type(v)!=int for v in d["pages_reviewed"]) or set(d["pages_reviewed"])!=pages:err("Missing or invalid reviewed page: "+str(sorted(pages-set(v for v in (d.get("pages_reviewed") or []) if type(v)==int))))
    for i in pages:require(f"page_notes.{i}",(d.get("page_notes") or {}).get(str(i)))
    def page_ok(pg):return type(pg)==int and pg in pages or isinstance(pg,str) and re.fullmatch(r"\d+(?:[–-]\d+)?",pg) and all(1<=int(x)<=n for x in re.findall(r"\d+",pg))
    incoming=set()
    for u in d["units"]:
        k=u.get("id","?");require(k+".en",u.get("en"));require(k+".zh",u.get("zh"))
        if not re.fullmatch(r"u\d+",k) or not page_ok(u.get("page")) or u.get("section") not in seen["sections"]:err(k+": invalid ID, page or section")
        rs=u.get("refs",[]);links(k+".refs",rs,seen["references"]);incoming.update(v for v in rs if isinstance(v,str))
        for field in ("en","zh"):
            if str(u.get(field,"")).strip().lower() in {"todo","placeholder","待翻译","待补","略"}:err(k+"."+field+": placeholder")
    for a in d["assets"]:
        k=a["id"];require(k+".title",a.get("title"))
        if not page_ok(a.get("page")) or a.get("after") not in seen["units"]:err(k+": invalid source page or paragraph")
        if a.get("kind") not in {"figure","table"}:err(k+": invalid kind")
        if a.get("path"):asset(k,a["path"])
        elif not (a.get("kind")=="table" and a.get("rows")):err(k+": missing figure or table")
        rs=a.get("refs",[]);links(k+".refs",rs,seen["references"]);incoming.update(v for v in rs if isinstance(v,str))
    for r in d["references"]:
        k=r["id"];require(k+".original",r.get("original"))
        if r.get("depth") not in {"bibliography","abstract","fulltext"}:err(k+": invalid reading depth")
        if r.get("depth") in {"abstract","fulltext"}:
            if not r.get("url") and not r.get("path"):err(k+": missing inspected source")
            require(k+".summary",r.get("summary"))
        if r.get("path"):asset(k,r["path"])
        if r.get("url") and urlparse(r["url"]).scheme not in {"http","https"}:err(k+": invalid external URL")
        if k not in incoming:warnings.append(k+": no identified in-text citation; inspect original")
    for i,r in enumerate(d["relations"]):
        links(f"relations[{i}]",[r.get("from"),r.get("to")],entities,True);require(f"relations[{i}].why",r.get("why"))
        if r.get("from")==r.get("to"):err("Self-relation "+str(i))
    for c in d["concepts"]:
        require("concept.definition",c.get("definition"));links("concept.anchors",c.get("anchors"),entities,True)
    for c in d["claims"]:
        require("claim.text",c.get("text"));links("claim.sources",c.get("sources"),entities,True)
    ov=d.get("overview",{});require("overview.lead",ov.get("lead"));require("overview.limit",ov.get("limit"))
    for m in ov.get("metrics",[]):links("overview.metrics.sources",m.get("sources"),entities,True)
    for g in d.get("guides",[]):
        require("guide.title",g.get("title"));links("guide.start",[g.get("start")],seen["units"],True)
        if g.get("end"):links("guide.end",[g["end"]],seen["units"])
        if g.get("feature"):links("guide.feature",[g["feature"]],seen["units"])
        links("guide.sources",g.get("sources",[]),entities,True)
        for layer in g.get("layers",[]):
            if layer.get("path"):asset("guide layer",layer["path"])
    indexed={r["id"]:r for k in ("units","assets","references") for r in d[k]}
    for chk in d.get("checks",[]):
        c=chk.get("id","check");targets=chk.get("sources",[])
        links(c+".sources",targets,entities,True)
        if not isinstance(chk.get("values"),list) or not chk["values"]:err(c+": missing source literals");continue
        texts=" ".join(str(indexed.get(k,{}).get(f,"")) for k in targets for f in ("en","caption","rows","original"))
        for v in chk["values"]:
            if not isinstance(v,str) or not v.strip() or v not in texts:err(f"{c}: '{v}' not present in the specified original text/table")
    for u in d["units"]:
        if "page_end" in u and (not page_ok(u["page_end"]) or int(str(u['page']).split('–')[0].split('-')[0])>int(u["page_end"])):err(u["id"]+": invalid page_end")
    for a in d['assets']:
        rows=a.get("rows") or []
        if not rows:continue
        spans=a.get("header_spans") or [1]*len(rows[0])
        if len(spans)!=len(rows[0]) or any(type(v)!=int or v<1 for v in spans) or any(len(r)!=sum(spans) for r in rows[1:]):err(a['id']+": invalid table header width")
    for chk in d.get("bindings",[]):
        v=d
        try:
            for k in chk['path']:
                if isinstance(v,list) and isinstance(k,str):v=next(r for r in v if r.get('id')==k)
                else:v=v[k]
            if not isinstance(v,str) or not all(re.search(r'(?<![0-9.])'+re.escape(lit)+r'(?![0-9.])',v) for lit in chk["values"]):
                err("numeric binding mismatch: "+str(chk['path']))
        except (IndexError,KeyError,TypeError,StopIteration):err("invalid binding "+str(chk))
    for s in d["slides"]:
        k=s["id"]
        for f in ("module","title","lead","notes"):require(k+"."+f,s.get(f))
        links(k+".anchors",s.get("anchors"),entities,True)
        if s.get("figure") and s["figure"] not in seen["assets"]:err(k+": invalid figure")
        if s.get("equation"):require(k+".symbols",s.get("symbols"))
    if not any(u.get('note') for u in d['units']) and not d.get('terms') and not d.get('concepts'):
        warnings.append('缺少专门释义或段落解释，请核对阅读深度')
    from .lessons import check as check_lessons
    errors.extend(check_lessons(d))
    from .terms import check
    report=check(d);errors.extend(report["errors"]);warnings.extend(report["warnings"])
    phrase_ids=set()
    units={u["id"]:u for u in d["units"]}
    phrases=d.get("phrases",[])
    if not isinstance(phrases,list) or any(not isinstance(x,dict) for x in phrases):
        err("phrases: expected an array of phrase records");phrases=[]
    for i,phrase in enumerate(phrases):
        ident=phrase.get("id","")
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}",ident) or ident in phrase_ids:
            err(f"phrases[{i}]: invalid or duplicate ID")
        phrase_ids.add(ident)
        for field in ("quote","pattern","function"):
            require(f"phrase.{ident}.{field}",phrase.get(field))
        anchors=phrase.get("anchors") or ([phrase["anchor"]] if phrase.get("anchor") else [])
        links(f"phrase.{ident}.anchors",anchors,seen["units"],True)
        quote=phrase.get("quote","")
        # Preserve an exact original substring; never silently polish it into a new quotation.
        if anchors and quote and not any(quote in str(units[a].get("en","")) for a in anchors if a in units):
            err(f"phrase.{ident}: quote is not a verbatim source substring")
        if phrase.get("register") and phrase["register"] not in ("formal","neutral","technical","cautious","emphatic","contrastive"):
            err(f"phrase.{ident}: unknown register")
    return {"ok":not errors,"errors":errors,"warnings":warnings,"counts":{k:len(d[k]) for k in COLLECTIONS},"source_pages":n}


def inspect_outputs(stage:Path,d):
    problems=[]
    reader=stage/"reader.html";deck=stage/"course.pptx"
    if not reader.is_file() or (d["slides"] and not deck.is_file()):return ["Missing HTML or PPTX"]
    from .optimize import full_html
    t=html.fromstring(full_html(stage).encode("utf-8"),parser=html.HTMLParser(encoding="utf-8",huge_tree=True))
    ids=set(t.xpath("//*[@id]/@id"))
    for k in ("units","references","assets"):
        for r in d[k]:
            if r["id"] not in ids:problems.append("Missing HTML anchor "+r["id"])
    for url in t.xpath("//script[@src]/@src|//img[@src]/@src|//link[@rel='stylesheet']/@href"):
        if not url.startswith(("data:","#")):problems.append("External runtime asset "+url[:90])
    if not d['slides']:
        if deck.exists():problems.append("Unexpected deck for HTML-only release")
        return problems
    with zipfile.ZipFile(deck) as z:
        slides=sorted(x for x in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml",x))
        if len(slides)!=len(d["slides"]):problems.append("Unexpected PPTX slide count")
        for name in slides:etree.fromstring(z.read(name))
    return problems
