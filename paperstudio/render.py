"""Publish one paper from declarative data. No per-paper Python or JavaScript."""
from __future__ import annotations

import json
from collections import defaultdict
import re
from .terms import inventory
from .workspace import code
from pathlib import Path
from urllib.parse import urlparse

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .presentation import ROOT, display, local, make_course, web_image


def safe_url(url):
    try:
        u = urlparse(str(url or ""))
        if u.scheme in ("https", "http") and u.hostname and not u.username and not u.password:
            return u.geturl()
    except ValueError:
        pass
    return ""


def tag(k):
    k = str(k)
    if k.startswith("u") and k[1:].isdigit():
        return "§"+str(int(k[1:])+1).zfill(3)
    if k.startswith("ref"):
        return "["+k[3:]+"]"
    if k.startswith("t"):return "表"+k[1:]
    if k.startswith("f"):return "图"+k[1:]
    return k


def build(paper: dict, archive: Path, output: Path, course=None):
    archive, output = Path(archive).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    if not paper.get("units"):
        raise ValueError("没有可供阅读的句段")
    static = ROOT/"static"
    css = "\n".join((static/f).read_text("utf-8-sig") for f in ("reader.css","style.css","course.css","reading.css","depth.css","typeset.css","comfort.css"))
    scripts = [(static/f).read_text("utf-8-sig") for f in ("typeset.vendor.js","typeset.js","state.js","reader.js","credential.js","ask.js","studio.js","guides.js","course.js","depth.js","reading.js")]
    course = course if course is not None else (make_course(paper, archive, output) if paper.get('slides') else dict(slides=[],modules=[],files={}))
    scripts.extend((static/f).read_text("utf-8-sig") for f in ("layout.js","recipe.js","reading_eval.js"))
    for wm,sl in zip(course['slides'],paper.get('slides',[])):
        wm['source_ids']=list(dict.fromkeys(sl['anchors']+([sl['figure']] if sl.get('figure') else [])))
    sections, anchors = defaultdict(list), defaultdict(list)
    for u in paper["units"]:sections[u["section"]].append(u)
    unit_ids = {u["id"] for u in paper["units"]}
    images, floating = {}, []
    for a in paper.get("assets",[]):
        if a.get("path"):
            images[a["id"]] = web_image(local(archive,a["path"]))
        if a.get("after") in unit_ids:anchors[a["after"]].append(a)
        else:floating.append(a)
    runtime = {k:paper.get(k) for k in ("id","doi","year","title","title_zh","relations","concepts")}
    runtime.update(terms=inventory(paper),code=code(paper),claims=paper.get("claims",[]),source_type=paper.get("source_type","pdf"))
    from . import atlas
    runtime['story_map']=atlas.snapshot(paper,archive)
    runtime["lessons"]={r["anchor"]:r for r in paper.get("explanations",[])}
    runtime["phrases"]=paper.get("phrases",[])
    runtime["memory"]=paper.get("reading_memory") or paper.get("overview",{}).get("lead","")[:600]
    runtime["depth"]={u["id"]:u["detail"] for u in paper["units"] if u.get("detail")}
    runtime["concepts"]=[dict(name=t["name"],definition=t["brief"],anchors=t["anchors"],id=t["id"]) for t in runtime["terms"]]
    runtime["guides"]=[]
    for guide in paper.get("guides",[]):
        rv=dict(guide)
        if "layers" in rv:
            rv["layers"]=[dict(layer,src=web_image(local(archive,layer["path"]))) for layer in guide["layers"]]
        runtime["guides"].append(rv)
    runtime["focus"] = {u["id"]:[u.get("focus_en",[]),u.get("focus_zh",[])] for u in paper["units"]}
    runtime["ref_context"] = {r["id"]:{"summary":r.get("summary",""),"url":safe_url(r.get("url")),"depth":r.get("depth","bibliography")} for r in paper.get("references",[])}
    env=Environment(loader=FileSystemLoader(ROOT/"templates"),autoescape=select_autoescape(default=True),trim_blocks=True,lstrip_blocks=True)
    env.filters.update(disp=display,tag=tag)
    html=env.get_template("reader.html.j2").render(p=paper,css=css,icons=(static/"icons.svg").read_text("utf-8-sig"),scripts=scripts,
            refurls={k:v["url"] for k,v in runtime["ref_context"].items()},doi=safe_url("https://doi.org/"+paper["doi"]) if paper.get("doi") else "",
            sections=sections,anchors=anchors,images=images,floating=floating,runtime=runtime,course=course)
    if paper.get('source_type')=='abstract':
        html=html.replace('全文导读','摘要导读').replace('P. 1</a>','摘要</a>').replace('原文第$'+'{esc(ctx.dataset.p)}页','摘要').replace('原文第$'+'{x.el.dataset.p}页','摘要').replace('PAPER STUDIO　/','会议或文献摘要　/')
    from .teaching import enhance
    html=enhance(html)
    (output/"reader.html").write_text(html,"utf-8",newline="")
    # Live publications derive their hosted edition from the verified reader.
    # Temporary exports stay self-contained and need no shared library folder.
    (output/"analysis.json").write_text(json.dumps(paper,ensure_ascii=False,indent=2),"utf-8")
    return {"reader":"reader.html","deck":"course.pptx" if course["slides"] else None,"analysis":"analysis.json","slides":len(course["slides"]),"frames":sum(len(s["frames"]) for s in course["slides"])}
