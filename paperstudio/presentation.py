"""Editable PPTX with local verification and optional native PowerPoint playback."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from . import deckcheck
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

ROOT = Path(__file__).resolve().parents[1]
FIELDS = "title lead notes module anchors body figure steps equation symbols".split()
NS_M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
NS_A14 = "http://schemas.microsoft.com/office/drawing/2010/main"


def slide_digest(slide):
    b = json.dumps({k: slide[k] for k in FIELDS if k in slide}, ensure_ascii=False,
                   separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(b).hexdigest()


def content_digest(paper, archive):
    """Binding of a hand-authored deck to the source assets and storyboard it illustrated."""
    meta = {k:paper.get(k) for k in ("title","title_zh","authors","year","doi","license","source_sha256")}
    serial = lambda value: json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True).encode()
    h=hashlib.sha256(serial(meta))
    for s in paper["slides"]:
        h.update(serial({"id":s["id"],"digest":slide_digest(s)}))
    # A display-legitimate change to a table or figure must invalidate the imported screenshots, too.
    for a in paper.get("assets",[]):
        h.update(serial(a))
        if a.get("path"):
            with local(Path(archive),a["path"]).open("rb") as f:
                for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    return h.hexdigest()


def local(archive, name):
    path = (archive / name).resolve()
    if not path.is_relative_to(archive.resolve()) or not path.is_file():
        raise ValueError(f"素材路径不存在或超出论文目录：{name}")
    return path


def display(value):
    if isinstance(value, dict):
        return "；".join(f"{k}：{display(v)}" for k, v in value.items())
    if isinstance(value, (tuple, list)):
        return "；".join(display(v) for v in value)
    return str(value or "")


def web_image(path, size=None):
    with Image.open(path) as im:
        if size is None and im.format == "WEBP":
            # Preserve the archived PowerPoint rendering and source-figure pixels byte for byte.
            im.verify()
            return "data:image/webp;base64," + base64.b64encode(Path(path).read_bytes()).decode()
        im = im.convert("RGB")
        if size:
            im.thumbnail(size, Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=89, method=4)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def deck_data(path):
    return {"name": path.name, "b": base64.b64encode(path.read_bytes()).decode()}


def rgb(v):
    return RGBColor.from_string(v)


def _text(slide, x, y, w, h, value, size, color="20362E", bold=False, step=0):
    if not value:
        return
    size = deckcheck.fitted(str(value),w,h,size,bold)
    box = slide.shapes.add_textbox(Pt(x), Pt(y), Pt(w), Pt(h))
    box.name = f"stage{step:02d}_{box.shape_id}"
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = Pt(0)
    tf.margin_top = tf.margin_bottom = Pt(0)
    tf.vertical_anchor = MSO_ANCHOR.TOP
    for i, line in enumerate(str(value).splitlines() or [""]):
        p = tf.paragraphs[0] if not i else tf.add_paragraph()
        p.line_spacing = Pt(size*1.30)
        p.space_after = Pt(2)
        run = p.add_run()
        run.text = line
        run.font.name = "Microsoft YaHei"
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = rgb(color)
        ea = OxmlElement("a:ea")
        ea.set("typeface", "Microsoft YaHei")
        run._r.get_or_add_rPr().append(ea)
    return box


def _rule(slide, x, y, w, h=1, color="AFBEB5"):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(x), Pt(y), Pt(w), Pt(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    shape.line.fill.background()


def _math(slide, x, y, w, h, equation):
    # Native Office Math, not a bitmap. Linear Unicode equations stay editable.
    eq = display(equation)
    shape = _text(slide, x, y, w, h, " ", 20)
    p = shape.text_frame.paragraphs[0]
    p.clear()
    foreign = etree.SubElement(p._p, "{"+NS_A14+"}m")
    paragraph = etree.SubElement(foreign, "{"+NS_M+"}oMathPara")
    math = etree.SubElement(paragraph, "{"+NS_M+"}oMath")
    run = etree.SubElement(math, "{"+NS_M+"}r")
    rpr = etree.SubElement(run, "{http://schemas.openxmlformats.org/drawingml/2006/main}rPr", sz="2050")
    etree.SubElement(rpr, "{http://schemas.openxmlformats.org/drawingml/2006/main}latin", typeface="Cambria Math")
    etree.SubElement(run, "{"+NS_M+"}t").text = eq


def _image(slide, path, x, y, w, h):
    with Image.open(path) as im:
        iw, ih = im.size
        ratio = min(w / iw, h / ih)
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "PNG")
    buf.seek(0)
    slide.shapes.add_picture(buf, Pt(x+(w-iw*ratio)/2), Pt(y+(h-ih*ratio)/2), Pt(iw*ratio), Pt(ih*ratio))


def generate(paper, archive, raw, manifest):
    pres = Presentation(ROOT / "templates/master.pptx")
    for ref in list(pres.slides._sldIdLst):
        pres.part.drop_rel(ref.rId)
        pres.slides._sldIdLst.remove(ref)
    pres.slide_width, pres.slide_height = Pt(960), Pt(540)
    assets = {a["id"]: a for a in paper.get("assets", [])}
    for i, (s, wm) in enumerate(zip(paper["slides"], manifest), 1):
        slide = pres.slides.add_slide(pres.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = rgb("FAFAF6")
        _rule(slide, 42, 42, 4, 43, "226953")
        _text(slide, 55, 14, 840, 19, f'PAPER STUDIO   /   {wm["mod"]:02d}   {s["module"]}', 12, "246849", True)
        _text(slide, 55, 42, 852, 57, s["title"], 27 if len(s["title"])<32 else 22, "163D31", True)
        _text(slide, 55, 107, 850, 48, s["lead"], 17)
        y = 169
        asset = assets.get(s.get("figure"))
        with_figure = bool(asset and asset.get("path"))
        if with_figure:
            _image(slide, local(archive, asset["path"]), 43, y, 500, 273)
            _text(slide, 47, 448, 495, 32, asset["title"], 12, "4A665B")
            x, w = 564, 347
        else:
            x, w = 55, 852
        body = [display(v) for v in s.get("body", [])]
        steps = [display(v) for v in s.get("steps", [])]
        if s.get("equation"):
            _math(slide, x, y, w, 46, s["equation"])
            y += 52
            if s.get("symbols"):
                _text(slide, x, y, w, 57, display(s["symbols"]), 14, "456455")
                y += 64
        slots = [(0,v) for v in body]+[(j+1,v) for j,v in enumerate(steps)]
        if not slots and not with_figure and not s.get("equation"):
            slots = [(0,s["notes"])]
        if slots:
            usable = 476-y
            size,heights=deckcheck.slot_heights(slots,w,usable)
            row_y = y
            for idx, ((st, txt), h) in enumerate(zip(slots,heights),1):
                _text(slide, x, row_y+2, 33, h-2, f"{idx:02d}", 13, "32745D", True, st)
                _text(slide, x+38, row_y, w-38, h-3, txt, size, step=st)
                row_y += h
        _rule(slide, 45, 490, 870)
        _text(slide, 48, 500, 612, 23, f'原文 p.{wm["pages"]}   ·   '+", ".join("§"+str(a+1) for a in wm["anchors"]), 11, "52665C")
        _text(slide, 804, 500, 106, 23, f'{i:02d} / {len(manifest):02d}', 11, "405749")
        slide.notes_slide.notes_text_frame.text = f'{s["title"]}\n\n{s["notes"]}\n\n原文页：{wm["pages"]}\n来源：'+", ".join(s["anchors"])+(f'\n公式：{display(s["equation"])}' if s.get("equation") else "")
    pres.save(raw)


def make_course(paper, archive, out):
    slides = paper["slides"]
    modules = list(dict.fromkeys(s["module"] for s in slides))
    positions = {a["id"]: a.get("page", "") for a in paper["units"]+paper.get("assets",[])+paper.get("references",[])}
    by_asset = {a["id"]:a.get("after") for a in paper.get("assets",[])}
    for r in paper.get("references",[]):
        by_asset[r["id"]]=next((u["id"] for u in paper["units"] if r["id"] in u.get("refs",[])),None)
    manifest = [dict(i=i, title=s["title"], mod=modules.index(s["module"])+1, module=s["module"],
                     anchors=list(dict.fromkeys(int(v[1:]) for a in s["anchors"] if (v:=by_asset.get(a,a)) and re.fullmatch(r"u\d+",v))), source_ids=s["anchors"],
                     pages="、".join(dict.fromkeys(str(positions[a]) for a in s["anchors"] if a in positions)),
                     stops=[display(v) for v in s.get("steps", [])], note=s["notes"], sub=s["lead"])
                for i,s in enumerate(slides,1)]
    if not manifest:
        raise ValueError("课件分镜为空")
    imported = paper.get("deck_import", {})
    use_import = bool(imported) and all(s.get("import_digest")==slide_digest(s) for s in slides) and imported.get("content_digest")==content_digest(paper,archive)
    if imported and not use_import:
        raise ValueError("手工课件或引用图表发生变化。请更新受影响的课件与帧后重新绑定，已有课件继续保留。")
    parts = out / "modules"
    parts.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="render-",dir=out) as name:
        temp = Path(name)
        if use_import:
            shutil.copyfile(local(archive, imported["pptx"]),out/"course.pptx")
            mm = {m["module"]:m["path"] for m in imported["modules"]}
            for k,mo in enumerate(modules,1):
                shutil.copyfile(local(archive,mm[mo]),parts/f"{k:02d}.pptx")
            raw_states = json.loads(local(archive,imported["manifest"]).read_text("utf-8-sig"))
            if [r["id"] for r in raw_states]!=[s["id"] for s in slides]:
                raise ValueError("归档画面页序与当前分镜不符")
            for row,wm in zip(raw_states,manifest):
                paths = [local(archive,f) for f in row["frames"]]
                if len(paths)!=1+len(wm["stops"]) or len(row["screen"])!=len(paths):
                    raise ValueError(f"导入第{wm['i']}页的推演状态不齐")
                wm.update(frames=[web_image(p) for p in paths],thumb=web_image(paths[-1],(240,135)),screen=row["screen"])
        else:
            for slide,row in zip(slides,manifest,strict=True):
                if not row['pages'] or any(k not in positions for k in row['source_ids']):
                    raise ValueError('课件缺少有效原文页码或来源')
                row.update(body=[display(v) for v in slide.get('body',[])],
                           formula=display(slide.get('equation')),figure=bool(slide.get('figure')))
            raw=temp/'stage.pptx'
            generate(paper, archive, raw,manifest)
            native=deckcheck.office_installed()
            if native:
                (temp/"slides.json").write_text(json.dumps(manifest,ensure_ascii=False),"utf-8")
                cmd=[shutil.which("pwsh") or "powershell","-NoProfile","-NonInteractive","-ExecutionPolicy","Bypass",
                     "-File",str(ROOT/"tools/export_slides.ps1"),"-Work",str(temp),"-Output",str(out)]
                r=subprocess.run(cmd,capture_output=True,timeout=max(180,20*len(slides)),
                                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                if r.returncode:
                    raise RuntimeError("PowerPoint放映或版式检查失败："+(r.stderr or r.stdout).decode("utf-8","replace")[-1500:])
            else:
                deckcheck.offline(raw,out,temp,manifest)
            checked=deckcheck.audit(out/'course.pptx',manifest,native=native)
            for number in range(1,len(modules)+1):
                subset=[row for row in manifest if row['mod']==number]
                deckcheck.audit(parts/f'{number:02d}.pptx',subset,native=native)
            report=dict(program='passed',native_playback='passed' if native else 'unavailable',
                        preview='PowerPoint' if native else '本地模板预览',slides=checked,modules=len(modules),
                        steps=sum(len(row['stops']) for row in manifest),
                        sha256=hashlib.sha256((out/'course.pptx').read_bytes()).hexdigest())
            (out/'course-check.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
            for s,wm in zip(slides,manifest):
                paths=[temp/f"{wm['i']:03d}-{j}.png" for j in range(len(wm["stops"])+1)]
                base=[s["lead"], *map(display,s.get("body",[]))]
                if s.get("equation"):base.extend([display(s["equation"]),display(s.get("symbols",""))])
                wm.update(frames=[web_image(p) for p in paths],thumb=web_image(paths[-1],(240,135)),
                          screen=[base+wm["stops"][:k] for k in range(len(paths))])
    if use_import:
        from .delivery import deck
        for f in [out/'course.pptx',*parts.glob('*.pptx')]:
            f.write_bytes(deck(f.read_bytes()))
    files={"full":deck_data(out/"course.pptx")}
    files.update({f"m{k}":deck_data(parts/f"{k:02d}.pptx") for k in range(1,len(modules)+1)})
    for k,mo in enumerate(modules,1): files[f"m{k}"]["name"]=f"{k:02d}_{mo}.pptx"
    files["full"]["name"] = f'{paper["id"]}_完整课件.pptx'
    return {"slides":manifest,"files":files}
