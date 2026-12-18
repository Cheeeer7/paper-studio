"""Portable, offline index of public readers. No network or active content."""
import base64
import hashlib
import html
import os
import uuid
from urllib.parse import quote

from . import core


def _readers():
    from .workspace import private

    for path in sorted(core.LIB.glob("*/published/analysis.json")):
        folder = path.parent
        archive = folder.parent
        pid = archive.name
        if not core.ID.fullmatch(pid) or pid in core.RESERVED:
            continue
        try:
            # Check each level separately to avoid following junctions into another archive.
            if not core.storage._plain(archive) or private(pid) or (archive / ".standalone").exists():
                continue
            reader = folder / "reader.html"
            if (not core.storage._plain(folder) or not core.storage._plain(path) or
                    not core.storage._plain(reader) or not reader.is_file()):
                continue
            paper = core.read(path)
        except (OSError, ValueError, RuntimeError):
            # One damaged or incomplete release must not hide the remaining readers.
            continue
        if isinstance(paper, dict) and paper.get("id", pid) == pid:
            yield paper, folder


def published():
    return list(_readers())


def rebuild():
    with core.storage.GUARD:
        core.LIB.mkdir(exist_ok=True, parents=True)
        return _rebuild()


_HEAD = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src data:;style-src 'unsafe-inline';base-uri 'none'">
<title>论文书架</title><style>
*{box-sizing:border-box}
:root{color-scheme:light dark;--paper:#f7f8f7;--ink:#1b292e;--quiet:#54646a;--accent:#11685c;--rule:#d9e1de}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:1250px;margin:auto;padding:clamp(24px,5vw,62px) clamp(18px,4vw,48px)}
h1{font:600 clamp(26px,3vw,34px)/1.3 "Songti SC","SimSun",serif;margin:0 0 24px}
section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,470px),1fr));column-gap:48px;align-items:start}
article{--w:108px;--pad:24px;--gap:22px;position:relative;display:flex;flex-direction:column;justify-content:center;
    min-height:calc(var(--w)*4/3 + var(--pad)*2);padding:var(--pad) 0 var(--pad) calc(var(--w) + var(--gap));
    border-top:1px solid var(--rule);overflow-wrap:anywhere}
.jacket{position:absolute;left:0;top:var(--pad);width:var(--w);aspect-ratio:3/4;overflow:hidden;
    border-radius:3px 7px 7px 3px;box-shadow:0 2px 4px #13272b1c,0 7px 16px #13272b0d;
    background:radial-gradient(ellipse 90% 70% at var(--x) 100%,#fff2 49%,#fff5 50%,transparent 51%),
    linear-gradient(var(--a),hsl(var(--h) 36% 84%),hsl(var(--h) 28% 38%))}
.jacket::after{content:"";position:absolute;inset:0;border-radius:inherit;box-shadow:inset 0 0 0 1px #0001}
.jacket img{display:block;width:100%;height:100%;object-fit:cover}
h2{margin:3px 0;font-size:20px;line-height:1.5;font-weight:600}
a{color:var(--accent);text-underline-offset:4px;text-decoration:none}
h2 a{color:inherit}
a:hover,a:focus-visible{color:var(--accent);text-decoration:underline}
a:focus-visible,h2 a:focus-visible .jacket{outline:2px solid var(--accent);outline-offset:3px}
small,p{color:var(--quiet);font-size:14px;margin:0}
footer{display:flex;flex-wrap:wrap;column-gap:20px;margin-top:6px}
footer a{display:inline-flex;align-items:center;min-height:36px;font-size:14px}
@media(max-width:520px){article{--w:78px;--pad:20px;--gap:15px}h2{font-size:17px}small{font-size:13px}
    footer{column-gap:14px;margin-top:2px}footer a{min-height:44px}}
@media(prefers-color-scheme:dark){:root{--paper:#182023;--ink:#ecf1ef;--quiet:#b0c0c4;--accent:#83d5c4;--rule:#384448}}
</style></head><body><main><h1>论文书架</h1><section aria-label="已出版论文">
"""


def _jacket(pid):
    # Keep the layout stable even if the thumbnail cache is temporarily unavailable.
    seed = hashlib.sha256(pid.encode()).digest()
    bounds = f"--h:{int.from_bytes(seed[:2], 'big') % 360};--x:{seed[2] % 101}%;--a:{90 + seed[3] % 181}deg"
    image = ""
    try:
        from .jackets import image_bytes
        raw = image_bytes(pid, wide=False, thumb=True)
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            src = base64.b64encode(raw).decode("ascii")
            image = (f'<img width="192" height="256" loading="lazy" decoding="async" '
                     f'alt="" src="data:image/webp;base64,{src}">')
    except Exception:
        # Covers are optional; a failed render cannot block publication of a reader.
        pass
    return f'<span class="jacket" aria-hidden="true" style="{bounds}">{image}</span>'


def _entry(paper, folder):
    pid = folder.parent.name
    prefix = quote(folder.relative_to(core.DATA).as_posix()) + "/"
    zh = str(paper.get("title_zh") or "").strip()
    original = str(paper.get("title") or "").strip()
    title = html.escape(zh or original or pid)
    subtitle = ""
    if zh and original and " ".join(zh.split()).casefold() != " ".join(original.split()).casefold():
        subtitle = f"<p>{html.escape(original)}</p>"
    meta = []
    year = str(paper.get("year") or "").strip()
    if year and year != "0":
        meta.append(html.escape(year))
    units = paper.get("units")
    if isinstance(units, list) and units:
        meta.append(f"{len(units)} 句段")
    deck = ""
    course = folder / "course.pptx"
    try:
        available = core.storage._plain(course) and course.is_file()
    except (OSError, ValueError):
        available = False
    if available:
        deck = f'<a href="{prefix}course.pptx">可编辑课件</a>'
        slides = paper.get("slides")
        if isinstance(slides, list) and slides:
            meta.append(f"{len(slides)} 页课件")
    description = f'<small>{" · ".join(meta)}</small>' if meta else ""
    return (f'<article>{description}<h2><a href="{prefix}reader.html">{_jacket(pid)}{title}</a></h2>'
            f'{subtitle}<footer>{deck}<a href="{prefix}analysis.json" download>分析源稿</a></footer></article>\n')


def _rebuild():
    with core.FileLock(str(core.LIB / ".shelf.lock"), timeout=10):
        path = core.DATA / "论文书架.html"
        tmp = path.with_name(uuid.uuid4().hex + ".tmp")
        try:
            with tmp.open("w", encoding="utf-8", newline="\n") as output:
                output.write(_HEAD)
                empty = True
                for paper, folder in _readers():
                    output.write(_entry(paper, folder))
                    empty = False
                if empty:
                    output.write("<p>还没有已出版的论文。完成精读发布后，论文会出现在这里。</p>")
                output.write("</section></main></body></html>")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
        return str(path)
