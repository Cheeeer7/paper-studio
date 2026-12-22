"""Source-bound evidence cache for Paper Studio 3.7.

The cache contains only deterministic PDF evidence. It never sends a document
to a model and refuses restricted or standalone archives at the boundary.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

from . import core, storage

ENGINE = "37.1"


def _key(source, revision="", ocr=False, tessdata=None):
    td = ""
    if tessdata:
        p = Path(tessdata)
        if p.is_dir():
            h = hashlib.sha256()
            for f in sorted(p.glob("*.traineddata")):
                if f.is_file():
                    h.update(f.name.encode())
                    h.update(hashlib.file_digest(f, "sha256").digest())
            td = h.hexdigest()
    return hashlib.sha256(json.dumps([source, revision or "", ENGINE, bool(ocr), td],
                                     separators=(",", ":")).encode()).hexdigest()


def _folder(pid):
    pid = core.archive(pid)
    if (pid / ".standalone").exists() or (pid / ".restricted").exists():
        raise PermissionError("该资料不允许生成图文证据")
    return pid


def _cache_file(pid, key):
    folder = storage.LOCAL / "Evidence37" / storage.library_id()
    storage._plain(folder)
    return folder / (pid.name + "-" + key[:32] + ".json")


def _get(folder, pid, *, raw=True, ocr=False, tessdata=None):
    """Return cached source evidence, creating it deterministically if needed."""
    info = core.read(folder / "ingestion.json") if (folder / "ingestion.json").is_file() else {}
    source = info.get("stored_sha256") or info.get("sha256") or core.digest(folder / "source.pdf")
    analysis_path=folder / "published" / "analysis.json"
    revision = core.digest(analysis_path) if analysis_path.is_file() else ""
    key = _key(source, revision, ocr, tessdata)
    cache = _cache_file(Path(pid), key)
    if cache.is_file():
        try:
            value = core.read(cache)
            if value.get("source_sha256") == source and value.get("engine") == ENGINE:
                data=value["data"]
                return _without_images(data) if raw else data
        except (OSError, ValueError, TypeError):
            cache.unlink(missing_ok=True)
    from . import evidence37
    data = evidence37.build(folder, core.read(analysis_path) if revision else None,
                            ocr=ocr, tessdata=tessdata,
                            analysis_revision=revision, source_sha256=source)
    # Check the source/permission epoch again after CPU work. Never cache
    # material read before a concurrent privacy change or replacement.
    if folder.is_relative_to(core.LIB.resolve()):
        current=_folder(str(pid))
        if core.digest(current / "source.pdf")!=source:raise ValueError("论文原件已更新，证据未缓存")
        if revision and core.digest(analysis_path)!=revision:raise ValueError("精读稿已更新，证据未缓存")
    wrapper = {"engine": ENGINE, "source_sha256": source, "revision": revision, "data": data}
    core.save(cache, wrapper)
    return _without_images(data) if raw else data


def _without_images(data):
    value=json.loads(json.dumps(data,ensure_ascii=False))
    for target in value.get("targets",{}).values():
        if isinstance(target,dict):target.pop("image",None)
    return value


def _reader_payload(data,pid):
    value=json.loads(json.dumps(data,ensure_ascii=False))
    for ident,target in value.get("targets",{}).items():
        if (isinstance(target,dict) and target.get("kind") in ("figure","table")
                and isinstance(target.get("image"),str)
                and target["image"].startswith("data:image/webp;base64,")):
            target["image"]=f"/api/evidence37/image/{pid}/{ident}"
    return value


def get(pid, *, raw=True, ocr=False, tessdata=None):
    data=_get(_folder(pid),pid,raw=raw,ocr=ocr,tessdata=tessdata)
    return _reader_payload(data,pid) if raw else data


def get_entry(kind, ident, *, raw=True, ocr=False, tessdata=None):
    if kind == "paper":
        return get(ident, raw=raw, ocr=ocr, tessdata=tessdata)
    if kind=="entry":
        from .entries import file_info
        path,name,pid=file_info(ident)
        if pid:
            _folder(pid)
        from . import evidence37
        data=evidence37.build_path(path,ocr=ocr,tessdata=tessdata,source_sha256=core.digest(path))
        return _without_images(data) if raw else data
    if kind=="file":
        from .imports import attachment
        path,_=attachment(ident)
        from . import evidence37
        data=evidence37.build_path(path,ocr=ocr,tessdata=tessdata,source_sha256=core.digest(path))
        return _without_images(data) if raw else data
    raise ValueError("当前仅支持论文原件证据")


def image(pid,target_id):
    data=get(pid,raw=False)
    value=data.get("targets",{}).get(target_id)
    if not isinstance(value,dict):raise FileNotFoundError("找不到该论文图表")
    uri=value.get("image","")
    if not isinstance(uri,str) or not uri.startswith("data:image/webp;base64,"):
        raise FileNotFoundError("此图表没有本地裁片")
    import base64
    try:return base64.b64decode(uri.partition(",")[2],validate=True)
    except ValueError:raise ValueError("图表裁片缓存损坏") from None


def reader(pid,kind="paper",raw=True):
    if kind not in ("paper","entry","file"):
        raise ValueError("不支持此图文来源")
    data=get_entry(kind,pid,raw=False)
    return _reader_payload(data,pid) if kind=="paper" else data


def hosted_html(text,pid,kind="paper",*,pdf=False):
    """Add only first-party UI assets and a same-origin evidence endpoint."""
    if not isinstance(text,str) or 'id="paper-evidence-37"' in text:
        return text
    if '</head>' not in text.lower():
        return text
    low=text.lower()
    head=low.find('</head>')
    assets='<link rel="stylesheet" href="/static/evidence37.css"><script defer src="/static/evidence37.js"></script>'
    if '/static/evidence37.js' not in text:
        text=text[:head]+assets+text[head:]
        low=text.lower()
    marker='<script id="paper-evidence-37" type="application/json">'
    config={"endpoint":"/api/evidence37","paper":pid,"kind":kind,"raw":True,
            "pdf":bool(pdf),"version":1}
    block=marker+json.dumps(config,ensure_ascii=False).replace("<",r"\u003c")+"</script>"
    body=low.find("</body>")
    return text[:body]+block+text[body:] if body>=0 else text+block


def offline_html(text, pid=None, *, folder=None):
    """Embed a validated, source-local evidence graph in a standalone reader."""
    if not isinstance(text, str) or 'id="paper-data"' not in text:
        return text
    if 'id="paper-evidence-37"' in text:
        return text
    if pid and not folder:
        value=get(pid,raw=False)
    elif folder:
        root=Path(folder).resolve()
        archive=_folder(pid) if pid else (root.parent if root.name=="published" else root)
        source=archive/'source.pdf'
        analysis_path=(root/'analysis.json') if (root/'analysis.json').is_file() else archive/'published'/'analysis.json'
        analysis=core.read(analysis_path) if analysis_path.is_file() else None
        from . import evidence37
        digest=core.digest(source)
        revision=core.digest(analysis_path) if analysis_path.is_file() else ""
        key=_key(digest,revision)
        cache=_cache_file(Path(pid) if pid else Path(digest[:16]),key)
        if cache.is_file():
            try:
                saved=core.read(cache)
                if saved.get("source_sha256")==digest and saved.get("revision")==revision:
                    value=saved["data"]
                else: value=None
            except (OSError,ValueError,TypeError):value=None
        else:value=None
        if value is None:
            value=evidence37.build_path(source,analysis,analysis_revision=revision,source_sha256=digest,images=True)
            core.save(cache,{"engine":ENGINE,"source_sha256":digest,"revision":revision,"data":value})
    else:return text
    # All crops originate from the same PDF and pass through the builder's
    # strict data-image validation; no remote resources are added.
    payload={"version":1,"kind":"paper","paper":pid or "","raw":True,**value}
    marker = '<script id="paper-evidence-37" type="application/json">' + \
             json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c") + "</script>"
    style=(core.ROOT/"static"/"evidence37.css").read_text("utf8")
    script=(core.ROOT/"static"/"evidence37.js").read_text("utf8").replace("</script","<\\/script")
    assets='<style>'+style+'</style><script>'+script+'</script>'
    pos = text.lower().find("</head>")
    if pos >= 0:
        return text[:pos] + assets + '</head>' + marker + text[pos+7:]
    pos=text.lower().find("</body>")
    return text[:pos]+marker+text[pos:] if pos>=0 else text+marker
