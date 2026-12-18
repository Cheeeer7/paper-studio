from __future__ import annotations

import hashlib
import contextlib
import json
import os
import re
import shutil
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pymupdf as fitz
from filelock import FileLock
from . import storage

ROOT = Path(__file__).resolve().parents[1]
DATA = storage.DATA
LIB = DATA / "library"
COLLECTIONS = ("sections", "units", "references", "relations", "concepts", "assets", "slides", "claims")
HEADERS = {"title", "title_zh", "authors", "year", "doi", "license", "language", "overview", "short_code"}
OPTIONAL = ("guides","checks","bindings","terms","phrases","explanations")
ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,79}\Z")
RESERVED = {"con","prn","aux","nul",*(f"com{i}" for i in range(1,10)),*(f"lpt{i}" for i in range(1,10))}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text("utf-8-sig"))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + "-" + uuid.uuid4().hex)
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def archive(pid, exists=True):
    from .workspace import permitted
    permitted(pid)
    if not isinstance(pid,str) or not ID.fullmatch(pid) or pid in RESERVED:
        raise ValueError("Invalid paper ID; use lowercase ASCII letters, numbers, - or _")
    p = (LIB / pid).resolve()
    if p.parent != LIB.resolve() or (exists and not (p/"ingestion.json").is_file()):
        raise ValueError("Paper not found or paper directory is outside the library")
    return p


def bounded(base, rel):
    if not isinstance(rel,str) or not rel or Path(rel).is_absolute() or ":" in rel or ".." in Path(rel).parts:
        raise ValueError("Expected relative asset path")
    p=(base/rel).resolve()
    if not p.is_relative_to(base.resolve()):
        raise ValueError("Invalid asset path")
    return p


@contextlib.contextmanager
def lock(p):
    with storage.GUARD, FileLock(str(p/".draft.lock"), timeout=15):
        yield


def ingest(pdf, paper_id=None, restricted=False, standalone=False, *, known_hashes=None, local_private_upload=False):
    src=Path(pdf).expanduser().resolve(strict=True)
    if src.is_relative_to(LIB.resolve()):
        from .workspace import permitted
        parts=src.relative_to(LIB.resolve()).parts
        if len(parts)>1:permitted(parts[0])
    if not src.is_file() or src.suffix.lower()!=".pdf":
        raise ValueError("Select an existing PDF")
    storage.ensure_current()
    LIB.mkdir(parents=True, exist_ok=True)
    h=digest(src)
    pid=paper_id or "paper-"+h[:12]
    with storage.GUARD, FileLock(str(LIB/".ingest.lock"),timeout=240):
        # A caller-owned batch index. Its directory epoch changes when another
        # writer imports, removes, restores or renames an archive between files.
        index={} if known_hashes is None else known_hashes
        epoch=(str(LIB),LIB.stat().st_mtime_ns)
        if index.get('_epoch')!=epoch:
            index.clear()
            for manifest in LIB.glob("*/ingestion.json"):
                if manifest.parent.name.startswith("."):continue
                info=read(manifest)
                if manifest.parent.name!=info.get('id'):raise ValueError("Invalid archive identifier")
                index.setdefault(info["sha256"],[]).append(info["id"])
            index['_epoch']=epoch
        matches=[]
        for existing in index.get(h,[]):
            from .workspace import ident,private
            # Only a local, explicitly private upload may deduplicate an already private copy.
            # All tool/API imports still pass through archive() and its privacy ledger.
            reuse_private=local_private_upload and restricted and private(existing) and not standalone
            if reuse_private:
                folder=LIB/ident(existing)
                for f in (folder,folder/'ingestion.json',folder/'source.pdf'):
                    if not storage._plain(f) or f.resolve()!=f:raise PermissionError()
            else:folder=archive(existing)
            info=read(folder/'ingestion.json')
            if info.get('sha256')!=h or info.get('id')!=existing:
                index.clear()
                raise ValueError('资料库已变动，请重新扫描')
            if (folder/'.standalone').exists()!=bool(standalone):raise PermissionError('不同归档范围的原件不能直接复用')
            if digest(bounded(folder,'source.pdf'))!=info.get('stored_sha256',h):raise ValueError('已有原件校验失败，请恢复后重新迁移')
            matches.append((folder,info))
        if matches:
            folder,info=matches[0]
            if restricted and not private(info['id']):
                from .workspace import flags
                flags(info["id"],True)
            return {"id":info["id"],"pages":info["page_count"],"reused":True,"archive":str(folder)}
        dest=archive(pid,False)
        if dest.exists() and any(dest.iterdir()):
            raise ValueError("The chosen paper ID already exists")
        temp=Path(tempfile.mkdtemp(prefix=".import-",dir=LIB))
        try:
            (temp/"pages").mkdir(); (temp/"assets").mkdir()
            shutil.copyfile(src,temp/"source.pdf")
            if digest(temp/"source.pdf")!=h:raise ValueError("PDF changed during import")
            with fitz.open(temp/"source.pdf") as doc:
                if doc.needs_pass or not len(doc):raise ValueError("Cannot read an encrypted or empty PDF")
                meta=doc.metadata or {}; pages=[]
                pages=[dict(page=n,chars=None,flags=["unprocessed"]) for n in range(1,len(doc)+1)]
                base={"schema_version":1,"id":pid,"source_sha256":h,"title":meta.get("title") or src.stem,"title_zh":"","authors":meta.get("author") or "","year":"","language":"en","doi":"","license":"","overview":{"lead":"","limit":"","metrics":[]},"pages_reviewed":[],"page_notes":{},**{k:[] for k in COLLECTIONS}}
            save(temp/"paper.json",base)
            save(temp/"ingestion.json",{"id":pid,"sha256":h,"original_name":src.name,"page_count":len(pages),"pages":pages,"imported":now()})
            if dest.exists():dest.rmdir()
            if restricted:(temp/".restricted").touch()
            if standalone:(temp/'.standalone').touch()
            temp.rename(dest)
            index[h]=[pid]
            index['_epoch']=(str(LIB),LIB.stat().st_mtime_ns)
        finally:
            if temp.exists() and temp.parent==LIB and temp.name.startswith(".import-"):shutil.rmtree(temp)
    if not restricted and not standalone:
        from .optimize import enqueue
        with contextlib.suppress(ValueError,OSError):enqueue(dest)
    return {"id":pid,"pages":len(pages),"reused":False,"archive":str(dest)}


def list_papers():
    storage.ensure_current()
    from .workspace import private
    return [status(p.parent.name) for p in sorted(LIB.glob("*/ingestion.json")) if not p.parent.name.startswith(".") and not private(p.parent.name) and not (p.parent/".standalone").exists()]


def status(pid):
    p=archive(pid);d=read(p/"paper.json");info=read(p/"ingestion.json")
    return {"id":pid,"title":d.get("title_zh") or d.get("title"),"page_count":info["page_count"],"reviewed":len(set(d.get("pages_reviewed",[]))),"remaining_pages":sorted(set(range(1,info["page_count"]+1))-set(d.get("pages_reviewed",[]))),"counts":{k:len(d.get(k,[])) for k in COLLECTIONS},"revision":digest(p/"paper.json"),"published":(p/"published/reader.html").is_file()}


def cache_page(p,n,*,image=True):
    """Materialize just the requested source page. Local human PDF viewing may include a private archive."""
    with lock(p):
        info=read(p/'ingestion.json')
        if type(n)!=int or not 1<=n<=info['page_count']:raise ValueError("Invalid page")
        txt=bounded(p,f'pages/{n:04}.txt')
        png=bounded(p,f'pages/{n:04}.png')
        from .optimize import touch_cache
        if info.get('source_type')=='abstract':return info
        if txt.exists() and (not image or png.exists()):
            if image:touch_cache(png)
            return info
        with fitz.open(bounded(p,'source.pdf')) as doc:
            pg=doc[n-1]
            if pg.rect.is_empty:raise ValueError(f'Empty page geometry: {n}')
            if not txt.exists():
                value=pg.get_text('text',sort=True)
                blocks=[b for b in pg.get_text('blocks') if b[6]==0]
                cols=any(b[0]>pg.rect.width*.45 and b[2]-b[0]>pg.rect.width*.22 for b in blocks) and any(b[2]<pg.rect.width*.57 for b in blocks)
                info['pages'][n-1]=dict(page=n,chars=len(value.strip()),flags=(['visual-reading-required'] if len(value.strip())<70 else [])+(['possible-columns'] if cols else []))
                tmp=txt.with_suffix('.txt.tmp')
                tmp.parent.mkdir(exist_ok=True)
                tmp.write_text(value,encoding='utf8')
                os.replace(tmp,txt)
                save(p/'ingestion.json',info)
            if image and not png.exists():
                scale=min(2,1550/max(pg.rect.width,pg.rect.height))
                tmp=png.with_suffix('.tmp.png')
                pg.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(tmp)
                os.replace(tmp,png)
                touch_cache(png,created=True)
        return info


def page(pid,n,offset=0):
    p=archive(pid);info=read(p/"ingestion.json")
    if type(n)!=int or not 1<=n<=info["page_count"] or type(offset)!=int or offset<0:raise ValueError("Invalid page or offset")
    info=cache_page(p,n)
    text=(p/f"pages/{n:04}.txt").read_text("utf-8")
    return {**info["pages"][n-1],"image":str(p/f"pages/{n:04}.png") if info.get("source_type")!="abstract" else None,"text":text[offset:offset+16000],"next_offset":offset+16000 if len(text)>offset+16000 else None}


def rowkey(kind,r):
    if kind=="explanations":return r.get("anchor")
    if kind=="guides":return r.get("start")
    if kind=="relations":return (r.get("from"),r.get("to"))
    if kind=="concepts":return r.get("name")
    if kind=="claims":return r.get("id") or r.get("text")
    return r.get("id")


def submit(pid,batch,revision):
    p=archive(pid)
    if not isinstance(batch,dict) or not batch or set(batch)-set(COLLECTIONS+OPTIONAL)-{"metadata","page_notes"}:raise ValueError("Unknown draft collection")
    from . import workspace as w
    with w.GUARD, lock(p):
        w.permitted(pid)
        if digest(p/"paper.json")!=revision:raise ValueError("Revision changed. Read status before retrying.")
        d=read(p/"paper.json")
        for k,content in batch.items():
            if k=="metadata":
                if not isinstance(content,dict) or set(content)-HEADERS:raise ValueError("Unknown metadata field")
                d.update(content);continue
            if k=="page_notes":
                if not isinstance(content,dict):raise ValueError("Expected map of page numbers to notes")
                n=read(p/"ingestion.json")["page_count"]
                for pn,v in content.items():
                    if not str(pn).isdigit() or not 1<=int(pn)<=n or not isinstance(v,str) or not v.strip():raise ValueError("Invalid page review")
                    d["page_notes"][str(int(pn))]=v
                d["pages_reviewed"]=sorted(map(int,d["page_notes"]));continue
            if not isinstance(content,list):raise ValueError(f"{k}: expected array")
            d.setdefault(k,[])
            slots={rowkey(k,r):i for i,r in enumerate(d[k])}
            for r in content:
                if not isinstance(r,dict):raise ValueError("Expected an object record")
                key=rowkey(k,r)
                if not key or isinstance(key,tuple) and not all(key):raise ValueError(f"{k}: missing record identity")
                if key in slots:d[k][slots[key]]=r
                else:slots[key]=len(d[k]);d[k].append(r)
        if 'terms' in batch:
            from .terms import check
            report=check(d)
            if report['errors']:raise ValueError(report['errors'][:8])
        if "explanations" in batch:
            from .lessons import check
            problems=check(d)
            if problems:raise ValueError(problems[:8])
        save(p/"paper.json",d)
        return {"id":pid,"revision":digest(p/"paper.json"),"updated":list(batch)}


def publish(pid,revision=None,*,reuse_deck=False):
    from .validation import inspect
    from .render import build
    p=archive(pid)
    from . import workspace as w
    with w.GUARD, lock(p):
        w.permitted(pid)
        rev=digest(p/"paper.json")
        if revision is not None and revision!=rev:raise ValueError("Revision changed")
        report=inspect(pid)
        if not report["ok"]:return {"published":False,**report}
        d=read(p/"paper.json");stage=Path(tempfile.mkdtemp(prefix=".publish-",dir=p));final=p/"published"
        if not d['slides'] and (final/'course.pptx').exists():
            shutil.rmtree(stage)
            raise ValueError('已有课件不可被空分镜替换，请保留既有课件或另建版本')
        previous=p/"history"/(time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:8])
        try:
            if reuse_deck and d["slides"]:
                from lxml import html
                old=read(final/'analysis.json')
                from .presentation import content_digest
                if content_digest(d,p)!=content_digest(old,p) or d['slides']!=old['slides'] or d.get('deck_import')!=old.get('deck_import'):
                    raise ValueError('课件或图表有变更，不能复用旧帧')
                from .optimize import full_html
                doc=html.fromstring(full_html(final).encode('utf-8'),parser=html.HTMLParser(encoding='utf-8',huge_tree=True))
                course=json.loads(doc.xpath('//*[@id="forty-course-data"]/text()')[0])
                for file in final.iterdir():
                    if file.name in ('reader.html','online.html','.online.zst','analysis.json','validation.json','media'):continue
                    if file.is_dir():shutil.copytree(file,stage/file.name)
                    else:shutil.copy2(file,stage/file.name)
                build(d,p,stage,course)
            else:build(d,p,stage)
            from .validation import inspect_outputs
            diagnostics=inspect_outputs(stage,d)
            if diagnostics:raise ValueError("; ".join(diagnostics[:12]))
            shutil.copyfile(p/"paper.json",stage/"analysis.json")
            save(stage/"validation.json",dict(report,revision=rev,published_at=now()))
            from .optimize import compact,rebase
            if not (p/'.standalone').exists():
                try:compact(stage)
                except (ValueError,ImportError,OSError,RuntimeError):report['warnings'].append('网页保留独立版本，未完成存储优化')
            if final.exists():
                previous.parent.mkdir(exist_ok=True);final.rename(previous)
            try:stage.rename(final)
            except BaseException:
                if previous.exists() and not final.exists():previous.rename(final)
                raise
            if previous.exists():
                try:rebase(previous)
                except (ValueError,ImportError,OSError,RuntimeError):report['warnings'].append('历史网页需通过工作台导出')
        finally:
            if stage.exists() and stage.parent==p and stage.name.startswith(".publish-"):shutil.rmtree(stage)
        (p/'.standalone').unlink(missing_ok=True)
        from .shelf import rebuild
        from .concept_index import invalidate
        invalidate(pid)
        return {"published":True,"revision":rev,"reader":str(final/"reader.html"),"deck":str(final/"course.pptx") if (final/"course.pptx").is_file() else None,"analysis":str(final/"analysis.json"),"shelf":rebuild(),"warnings":report["warnings"]}

# First publication from the processor. Existing hand-edited releases still use
# publish(), including all course preservation and rollback behavior.
def recover_first_release(pid):
    p=archive(pid);marker=p/'.study-commit.json'
    if not marker.is_file():return False
    with lock(p):
        if not marker.is_file():return False
        if marker.resolve()!=marker:raise PermissionError()
        rec=read(marker);src=p/'paper.json';final=p/'published'
        if rec['source']!=read(p/'ingestion.json')['sha256']:raise ValueError('原件已更换')
        if not final.exists():
            # Directory switch did not commit. The old draft is authoritative.
            if digest(src)!=rec['base']:raise ValueError('已有手工源稿，请确认后继续')
            marker.unlink();return False
        analysis=bounded(p,'published/analysis.json')
        if digest(analysis)!=rec['revision'] or digest(final/'reader.html')!=rec['reader']:
            raise ValueError('出版结果已变更，未覆盖原稿')
        current=digest(src)
        if current==rec['base']:
            temp=src.with_name('.'+uuid.uuid4().hex+'.tmp')
            try:
                shutil.copyfile(analysis,temp)
                if digest(temp)!=rec['revision']:raise ValueError('发布结果不对应')
                os.replace(temp,src)
            finally:temp.unlink(missing_ok=True)
        elif current!=rec['revision']:raise ValueError('已有手工源稿，请确认后继续')
        marker.unlink();return True


def first_release(pid,candidate,base,guard=None):
    """Render, validate and compress outside the shared lock. Commit against the original revision."""
    from .validation import inspect,inspect_outputs
    from .render import build
    from .optimize import compact
    from .workspace import permitted
    from .shelf import rebuild
    from .concept_index import invalidate
    p=archive(pid);src=p/'paper.json';final=p/'published'
    if candidate.get('slides') or (p/'.standalone').exists():raise PermissionError()
    if final.exists() or digest(src)!=base:raise ValueError('已有手工源稿或出版物，不能覆盖')
    info=read(p/'ingestion.json');original=bounded(p,'source.txt' if info.get('source_type')=='abstract' else 'source.pdf')
    before=original.stat();source=info['sha256']
    report=inspect(pid,candidate=candidate)
    if not report['ok']:return {'published':False,**report}
    with tempfile.TemporaryDirectory(prefix='.publish-',dir=p,ignore_cleanup_errors=True) as tmp:
        stage=Path(tmp);build(candidate,p,stage)
        errors=inspect_outputs(stage,candidate)
        if errors:raise ValueError('; '.join(errors[:10]))
        save(stage/'analysis.json',candidate);revision=digest(stage/'analysis.json')
        try:compact(stage)
        except (ValueError,ImportError,OSError,RuntimeError):report['warnings'].append('已保留自包含网页')
        save(stage/'validation.json',dict(report,revision=revision,published_at=now()))
        # A tiny write-ahead record covers loss of power between the two renames.
        marker=p/'.study-commit.json';reader_hash=digest(stage/'reader.html')
        with lock(p):
            permitted(pid)
            if guard:guard()
            if p!=archive(pid) or final.exists() or (p/'.standalone').exists() or digest(src)!=base:
                raise ValueError('已有手工源稿或出版物，不能覆盖')
            after=original.stat();current=read(p/'ingestion.json')
            if (source!=current['sha256'] or current.get('stored_sha256')!=info.get('stored_sha256') or
                    (before.st_mtime_ns,before.st_size,before.st_ino)!=(after.st_mtime_ns,after.st_size,after.st_ino)):
                raise ValueError('原件已更换，请确认后继续')
            save(marker,dict(base=base,revision=revision,source=source,reader=reader_hash))
            stage.rename(final)
            # We already hold the archive lock (FileLock objects must not nest).
            temp=src.with_name('.'+uuid.uuid4().hex+'.tmp')
            try:
                shutil.copyfile(final/'analysis.json',temp)
                if digest(temp)!=revision:raise ValueError('发布结果不对应')
                os.replace(temp,src);marker.unlink()
            finally:temp.unlink(missing_ok=True)
    invalidate(pid)
    try:shelf=rebuild()
    except (OSError,ValueError,RuntimeError):
        shelf='';report['warnings'].append('离线书架索引待重建')
    return {'published':True,'revision':revision,'reader':str(final/'reader.html'),'deck':None,
            'analysis':str(final/'analysis.json'),'shelf':shelf,'warnings':report['warnings']}
