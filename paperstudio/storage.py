"""Data roots, verified copy/switch and opt-in transcripts. Never move account secrets."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
import threading
import uuid

from filelock import FileLock, Timeout


APP = Path(__file__).resolve().parents[1]
LOCAL = Path(os.environ.get("LOCALAPPDATA") or Path.home()/".local"/"share")/"PaperStudio"
OVERRIDE = os.environ.get("PAPERSTUDIO_DATA_DIR", "")


def _key(path):
    return hashlib.sha256(os.path.normcase(str(path)).encode("utf8")).hexdigest()[:20]


INSTALL = _key(str(APP)+"|"+OVERRIDE)
INSTALLED = (APP/".installed").is_file()
SHARED = INSTALLED and not OVERRIDE
REGISTRY = LOCAL/"Storage"/"libraries-v1.json"
LEGACY = LOCAL/"Storage"/(INSTALL+".json")
CONFIG = REGISTRY if SHARED else LEGACY
RUNTIME = (LOCAL/"Runtime"/INSTALL if INSTALLED else APP/"workspace")/"embedding-runtime"
DEFAULT = (Path(OVERRIDE).expanduser().resolve() if OVERRIDE else
           LOCAL/"Data"/INSTALL if INSTALLED else APP)


def _load_registry(path):
    try:
        d=json.loads(path.read_text('utf-8-sig'))
        root=Path(d['root'])
        if (not root.is_absolute() or root==root.parent or '..' in root.parts or root.drive.startswith('\\\\') or
            not isinstance(d['generation'],str) or 'library_id' in d and not re.fullmatch('[a-f0-9]{32}',d['library_id'])):
            raise ValueError()
        return d
    except (KeyError,ValueError,TypeError,OSError) as exc:
        raise ValueError('资料目录配置无法读取，请先恢复本机路径设置。') from exc


def _discover():
    # One Windows user can reinstall to another drive. Never let a newly generated
    # install hash take priority over an explicitly selected, possibly offline, root.
    if LEGACY.is_file():return _load_registry(LEGACY)
    if SHARED:
        candidates={}
        for path in (LOCAL/'Storage').glob('*.json'):
            if not re.fullmatch('[0-9a-f]{20}',path.stem):continue
            row=_load_registry(path);candidates[os.path.normcase(row['root'])]=row
        if len(candidates)==1:return next(iter(candidates.values()))
        if len(candidates)>1:raise ValueError('发现多个旧资料库。请先从原安装目录打开一次工作台以确定所用资料库。')
        folders=[d for d in (LOCAL/'Data').glob('*') if re.fullmatch('[a-f0-9]{20}',d.name) and
                 (d/'library').is_dir() and (d/'workspace/studio.sqlite').is_file()]
        if DEFAULT in folders:return dict(root=str(DEFAULT),generation=INSTALL,save_chat=False)
        if len(folders)>1:raise ValueError('发现多个旧资料库，请从原安装目录打开一次工作台。')
        if folders:return dict(root=str(folders[0]),generation=folders[0].name,save_chat=False)
    return dict(root=str(DEFAULT),generation='',save_chat=False)


def _settings():
    if CONFIG.is_file():return _load_registry(CONFIG)
    # Avoid walking disks or enumerating old installations on every lock acquisition.
    return dict(_BOOT) if '_BOOT' in globals() and not _REGISTERED else _discover()


_REGISTERED=CONFIG.is_file()
_BOOT=_settings()
DATA=Path(_BOOT['root'])
_LOCAL_LOCK=threading.RLock()
_FILE_LOCK=FileLock(str(LOCAL/'Storage'/('data-'+_key(DATA)+'.lock')),timeout=20)
_RESTART='资料目录已更改，请重启本机服务及使用旧目录的Codex会话。'


def _read_id(root):
    path=root/'workspace'/'.library-id'
    if not path.is_file():return ''
    if path.resolve()!=path or path.stat().st_size>64:raise ValueError('资料库标识异常。')
    tag=path.read_text('ascii').strip()
    if not re.fullmatch('[a-f0-9]{32}',tag):raise ValueError('资料库标识损坏。')
    return tag


def library_id():
    # Old, unregistered trees get a deterministic provisional key; initialize()
    # persists that key alongside the data and will never invent an offline root.
    return _BOOT.get('library_id') or _read_id(DATA) or hashlib.sha256(os.path.normcase(str(DATA)).encode()).hexdigest()[:32]


def _register(root,previous,*,switched=False):
    from . import core
    prior=previous.get('library_id','') if not switched else ''
    tag=_read_id(root)
    if prior and prior!=tag:raise ValueError('当前磁盘上的资料库与上次打开的资料库不同。')
    if not tag:
        tag=uuid.uuid4().hex if switched else library_id()
        marker=root/'workspace'/'.library-id';marker.parent.mkdir(parents=True,exist_ok=True)
        _plain(marker.parent);_plain(marker)
        tmp=marker.with_name('.library-id.'+uuid.uuid4().hex+'.tmp')
        try:
            with tmp.open('x',encoding='ascii') as f:f.write(tag);f.flush();os.fsync(f.fileno())
            os.replace(tmp,marker)
        finally:tmp.unlink(missing_ok=True)
    known=dict(previous.get('libraries',{}));known[tag]=str(root)
    data={**previous,'root':str(root),'generation':uuid.uuid4().hex if switched else previous['generation'],
          'version':1,'library_id':tag,'libraries':known}
    core.save(CONFIG,data);return data


def initialize():
    """Called by the owning service before creating a database or launching workers."""
    global _REGISTERED
    with _LOCAL_LOCK:
        CONFIG.parent.mkdir(parents=True,exist_ok=True)
        with _FILE_LOCK, FileLock(str(CONFIG)+'.lock',timeout=10):
            if stale() or not available():return False
            if SHARED and not _BOOT.get('library_id'):
                (DATA/'library').mkdir(parents=True,exist_ok=True)
                _BOOT.update(_register(DATA,_BOOT));_REGISTERED=True
            return True


def stale():
    """A stale local service, MCP server or command must not update the old copy."""
    try:
        if _REGISTERED and not CONFIG.is_file():return True
        current=_settings()
        return (current['generation']!=_BOOT['generation'] or Path(current['root'])!=DATA or
                _BOOT.get('library_id',current.get('library_id'))!=current.get('library_id'))
    except (ValueError,OSError):return True


def available():
    try:
        if _BOOT.get('library_id'):
            return (DATA/'library').is_dir() and _read_id(DATA)==_BOOT['library_id']
        if _BOOT['generation'] or DATA!=DEFAULT:
            return (DATA/'library').is_dir() and (DATA/'workspace/studio.sqlite').is_file()
        return True
    except (OSError,ValueError):return False


def ensure_current():
    if stale():raise ValueError(_RESTART)
    if not available():raise ValueError('资料库不可用或磁盘标识不符。请连接原资料盘后重启。')


class _Lease:
    """Serialise short writes across the local service, CLI and MCP processes."""
    def __enter__(self):
        _LOCAL_LOCK.acquire()
        try:
            CONFIG.parent.mkdir(parents=True,exist_ok=True)
            _FILE_LOCK.acquire()
            try:
                ensure_current()
            except BaseException:
                _FILE_LOCK.release()
                raise
        except BaseException:
            _LOCAL_LOCK.release()
            raise
        return self

    def __exit__(self,*exc):
        try:
            _FILE_LOCK.release()
        finally:
            _LOCAL_LOCK.release()


GUARD = _Lease()


def status():
    d=_settings()
    return dict(root=str(DATA),library=str(DATA/"library"),workspace=str(DATA/"workspace"),library_id=library_id(),offline=not available(),
                exports=str(DATA/"exports"),conversations=str(DATA/"workspace"/"conversations"),
                database=str(DATA/"workspace"/"studio.sqlite"),save_chat=d.get("save_chat") is True,
                pending=d["root"] if stale() else "",restart=stale(),default=str(DEFAULT))


def _plain(path):
    """Reject directory junctions, symlinks, and other reparse points, including broken ones."""
    try:
        info=path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("资料目录不能包含符号链接或目录联接。")
    if not stat.S_ISREG(info.st_mode) and not stat.S_ISDIR(info.st_mode):
        raise ValueError("请使用普通目录和文件。")
    return info


def _target(value):
    if not isinstance(value,str) or not value.strip() or '\0' in value:
        raise ValueError("请选择绝对路径。")
    raw=Path(value.strip())
    if (not raw.is_absolute() or raw==raw.parent or '..' in raw.parts
        or raw.drive.startswith('\\\\') or any(':' in part or part.endswith((' ','.')) or
        re.fullmatch(r'(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?',part)
        for part in raw.parts[1:])):
        raise ValueError("请选择本地磁盘上的普通文件夹，不要使用根目录或网络路径。")
    if os.name=='nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(raw.anchor)) not in (2,3,6):
            raise ValueError("请使用可写的本地磁盘。")
    for p in [*reversed(raw.parents),raw]:
        _plain(p)
    target=raw.resolve()
    if (target==DATA or target.is_relative_to(DATA) or DATA.is_relative_to(target) or
        (target.is_relative_to(APP) and target!=DEFAULT) or APP.is_relative_to(target) and target!=DEFAULT
        or target.is_relative_to(LOCAL/"Storage") or target.is_relative_to(LOCAL/"Desktop")
        or target.is_relative_to(LOCAL/"Runtime")):
        raise ValueError("新资料库须与当前资料库及程序目录分开。")
    if target.exists() and not target.is_dir():
        raise ValueError("目标不是文件夹。")
    return target


@contextlib.contextmanager
def _database(path):
    with contextlib.closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":
            raise ValueError("源数据库完整性检查失败，路径未更改。")
        for table in ('records','versions'):
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                raise ValueError("目标不是完整的Paper Studio研究数据库。")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_jobs'").fetchone():
            if db.execute("SELECT 1 FROM study_jobs WHERE state IN ('running','waiting') LIMIT 1").fetchone():
                raise ValueError("请先暂停所有研读任务。")
        yield db


def _files(root):
    # Keep executables, model credentials, local app settings and CLI history outside the data copy.
    for top in ('library','workspace','exports','论文书架.html'):
        start=root/top
        if _plain(start) is None:
            continue
        if top=='论文书架.html':
            if not start.is_file(): raise ValueError("离线书架文件无效。")
            yield Path(top)
            continue
        if not start.is_dir(): raise ValueError("资料库目录格式无效。")
        stack=[start]
        while stack:
            base=stack.pop()
            for x in sorted(base.iterdir()):
                rel=x.relative_to(root)
                if top=='workspace' and base==start and x.name not in (
                    'studio.sqlite','.library-id','model','backups','restricted','conversations','research'):
                    continue
                if x.name.endswith('.lock') or x.name in ('.DS_Store','Thumbs.db'):
                    continue
                if x.name.startswith(('.publish-','.abstract-','.import-')):
                    raise ValueError("存在未结束的导入或出版临时目录，请完成处理后再迁移。")
                _plain(x)
                if x.is_dir(): stack.append(x)
                else: yield rel


def _validate(root,verify=False):
    from . import core
    if not (root/'library').is_dir() or not (root/'workspace/studio.sqlite').is_file():
        raise ValueError("非空目标须是完整的Paper Studio资料库，不会合并或覆盖普通文件夹。")
    count=0
    for folder in (root/'library').iterdir():
        if folder.name.startswith('.'): continue
        if not folder.is_dir(): continue
        if not core.ID.fullmatch(folder.name) or not (folder/'paper.json').is_file() or not (folder/'ingestion.json').is_file():
            raise ValueError("检测到缺失档案文件的论文目录。")
        entry=core.read(folder/'ingestion.json')
        paper=core.read(folder/'paper.json')
        if not isinstance(entry,dict) or not isinstance(paper,dict):
            raise ValueError("论文档案必须是有效的JSON对象。")
        original=folder/('source.txt' if entry.get('source_type')=='abstract' else 'source.pdf')
        if (entry.get('id')!=folder.name or paper.get('id')!=folder.name or
                entry.get('sha256')!=paper.get('source_sha256') or not original.is_file()
                or verify and core.digest(original)!=entry.get('stored_sha256',entry['sha256'])):
            raise ValueError("论文原件或档案标识校验失败。")
        if verify:
            from .optimize import full_html
            retained=folder/'.original/source.pdf'
            if retained.is_file() and core.digest(retained)!=entry['sha256']:raise ValueError('保留原件校验未通过')
            if (folder/'published/reader.html').is_file():full_html(folder/'published')
        count+=1
    with _database(root/'workspace/studio.sqlite'):
        pass
    return count


def _plan(target):
    from . import jobs,workspace as w
    if jobs.ACTIVE or any(w.ACTIVE.values()):
        raise ValueError("请先暂停研读任务并等待当前问读结束。")
    mode='switch' if target.exists() and any(target.iterdir()) else 'copy'
    if mode=='switch':
        with _database(DATA/'workspace/studio.sqlite'):
            pass
    root=target if mode=='switch' else DATA
    digest=hashlib.sha256()
    digest.update(json.dumps([str(DATA),_BOOT['generation'],str(target),mode]).encode())
    paths=sorted(_files(root))
    total=0
    for rel in paths:
        info=(root/rel).stat()
        total+=info.st_size
        digest.update(json.dumps([str(rel),info.st_mtime_ns,info.st_size]).encode())
    papers=_validate(root)
    if mode=='copy':
        ancestor=next(x for x in (target,*target.parents) if x.exists())
        if not ancestor.is_dir() or shutil.disk_usage(ancestor).free < total+8*1024**2:
            raise ValueError("目标磁盘空间不足，或父目录不可写。")
    return dict(target=str(target),mode=mode,bytes=total,files=len(paths),papers=papers,token=digest.hexdigest()),paths


def _copy(target,paths):
    from . import core
    target.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(dir=target.parent,prefix=".paperstudio-copy-"))
    try:
        (stage/'library').mkdir()
        (stage/'workspace').mkdir()
        for rel in paths:
            src=DATA/rel
            out=stage/rel
            _plain(src)
            out.parent.mkdir(exist_ok=True,parents=True)
            if rel==Path('workspace/studio.sqlite'):
                with _database(src) as source,contextlib.closing(sqlite3.connect(out)) as destination:
                    source.backup(destination)
                continue
            shutil.copy2(src,out)
            if core.digest(src)!=core.digest(out):
                raise ValueError("文件复制后校验失败，路径未更改。")
        _validate(stage,verify=True)
        if sorted(_files(DATA))!=paths:
            raise ValueError("复制期间资料库有变化，请重新预览。")
        # Publish only a verified, complete tree. Never remove a non-empty user folder.
        existed=target.exists()
        if existed:
            _plain(target)
            target.rmdir()
        try: stage.rename(target)
        except BaseException:
            if existed and not target.exists(): target.mkdir()
            raise
    finally:
        if stage.exists() and stage.parent==target.parent and stage.name.startswith(".paperstudio-copy-"):
            shutil.rmtree(stage)


def record_chat(d):
    """Save only what a reader could see. No HTTP headers, tool events or hidden model output."""
    from . import core,workspace as w
    with GUARD:
        if _settings().get('save_chat') is not True: return {"saved":False}
        pid=w.ident(d.get('paper'))
        folder=core.archive(pid)
        if (folder/'.standalone').exists(): raise PermissionError()
        if not (folder/'published/analysis.json').is_file(): raise ValueError("论文尚未出版。")
        record={"paper":pid,"at":core.now()}
        for key,limit in (("anchor",150),("question",25000),("answer",500000),("model",200)):
            val=d.get(key,'')
            if not isinstance(val,str) or len(val)>limit or (key in ('question','answer') and not val.strip()):
                raise ValueError("对话内容为空或超过长度限制。")
            record[key]=re.sub(r"(?i)\b(?:sk-[a-z0-9_-]{12,}|bearer\s+[a-z0-9._~-]{12,})","[已隐藏]",val)
        target=DATA/'workspace'/'conversations'/pid
        for p in (DATA/'workspace',target.parent,target): _plain(p)
        dest=target/(str(w.stamp())+'-'+uuid.uuid4().hex+'.json')
        core.save(dest,record)
        return {"saved":True}


def handle(d):
    from . import core,workspace as w
    if not isinstance(d,dict): raise ValueError("参数格式无效。")
    action=d.get("action","status")
    if action=="status": return status()
    if action=="conversation": return record_chat(d)
    if action=="optimize":
        from . import optimize
        return optimize.handle(d)
    try:
        with GUARD:
            if action=="preferences":
                if type(d.get("save_chat")) is not bool: raise ValueError("请选择是否保留对话。")
                core.save(CONFIG,{**_settings(),"save_chat":d["save_chat"]})
                return status()
            if action not in ("preview","apply"): raise ValueError("未知存储操作。")
            target=_target(d.get("target"))
            with FileLock(str(LOCAL/"Storage"/("data-"+_key(target)+".lock")),timeout=0):
                core.LIB.mkdir(exist_ok=True,parents=True)
                with w.db(): pass
                plan,paths=_plan(target)
                if action=="preview": return {**status(),**plan}
                if not isinstance(d.get('token'),str) or d['token']!=plan["token"]:
                    raise ValueError("目录或文件已有变化，请重新预览并确认。")
                if plan["mode"]=="copy": _copy(target,paths)
                else:
                    _validate(target,verify=True)
                    with tempfile.TemporaryFile(dir=target/'workspace'): pass
                with FileLock(str(CONFIG)+'.lock',timeout=10):
                    ensure_current();_register(target,_settings(),switched=True)
                return status()
    except Timeout as exc:
        raise ValueError("另一窗口正在使用此资料库，请稍后重试。") from exc
    except (OSError,sqlite3.Error) as exc:
        raise ValueError("目录不可写或数据校验失败，未切换资料库。") from exc
