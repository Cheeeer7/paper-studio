"""Edition-bound jackets: reading is local; only request() can start an AI draw."""
from __future__ import annotations
import contextlib
import hashlib
import io
import json
import os
import re
import threading
import uuid

from PIL import Image, ImageOps
from filelock import FileLock, Timeout
from . import core, jobs, pipeline, providers, storage, workspace as w, jacket_art, jacket_draw, jacket_svg, bridge

_SIZES = {'thumb':(192,256), 'cover':(480,640), 'wide':(1440,480)}
_SLOTS = threading.BoundedSemaphore(2)
_RUNS = {}
_INDEX_LOCK = threading.Lock()
_INDEX_TIMER = None
_KEY = re.compile(r'[0-9a-f]{32}\Z')
_LOCAL = {'kind':'local','key':'local','x':50,'y':50}


def _paper(pid):
    path = jobs.archive(pid)
    if path != core.LIB/pid: raise PermissionError
    root = path/'jackets'
    storage._plain(root)
    return path,root,core.read(path/'ingestion.json')['sha256']


def _file(root,name):
    path=root/name
    storage._plain(path)
    return path


def _read(root,name,source):
    file=_file(root,name)
    if file.is_file():
        if file.stat().st_size>65536: raise ValueError('封面记录过大。')
        d=core.read(file)
        if d.get('source')==source:return d
    return {}


def _album(root,source):
    d=_read(root,'album.json',source)
    for item in d.get('items',[]):
        if item==_LOCAL:continue
        if (item.get('kind') not in ('ai','figure','custom') or not _KEY.fullmatch(item.get('key',''))
            or any(type(item.get(k))!=int or not 0<=item[k]<=100 for k in ('x','y'))):
            raise ValueError('封面记录异常。')
    return d.get('items') or [_LOCAL]


def _write(path,raw):
    path.parent.mkdir(exist_ok=True)
    tmp=path.with_name('.'+uuid.uuid4().hex+'.tmp')
    try:
        with tmp.open('xb') as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def _webp(im,quality=87):
    buf=io.BytesIO();im.save(buf,format='WEBP',quality=quality,method=2)
    return buf.getvalue()


def decoded(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=jacket_draw.MAX_IMAGE:raise ValueError('请选择12 MB以内的图片。')
    try:
        with Image.open(io.BytesIO(raw),formats=['PNG','JPEG','WEBP']) as src:
            if src.width*src.height>16000000 or min(src.size)<48 or getattr(src,'is_animated',False):
                raise ValueError('请选择单帧图片，短边至少48像素，最多1600万像素。')
            src.thumbnail((2400,2400),Image.Resampling.LANCZOS)
            im=ImageOps.exif_transpose(src).convert('RGBA')
            result=Image.new('RGB',im.size,'white');result.paste(im,mask=im.getchannel('A'))
            return result
    except (Image.DecompressionBombError, OSError, SyntaxError, OverflowError) as exc:
        raise ValueError('无法读取图片，请使用PNG、JPEG或WebP。') from exc


def _subject(folder,source):
    card=pipeline.metadata(folder,source)
    if not card.get('title') and not card.get('title_zh'):
        f=core.bounded(folder,'published/analysis.json')
        card=core.read(f if f.is_file() else folder/'paper.json')
    return ' '.join(str(card.get(k) or '')[:650] for k in ('title','title_zh','keywords','summary'))


def _version(source,item):
    token=(source,item['key'],item['x'],item['y'])
    return hashlib.sha256(str(token).encode()).hexdigest()[:20]


def _status(pid,root,source):
    album=_album(root,source);current=album[0]
    progress=_read(root,'progress.json',source)
    state=progress.get('state','ready' if current['kind']!='local' else 'idle')
    message=progress.get('message','')
    if state in ('waiting','drawing') and pid not in _RUNS:
        try:
            with FileLock(str(root/'render.lock'), timeout=0):
                state='failed';message='上一次绘制中断。为避免重复计费，请手动重试。'
        except Timeout:pass
    if current['kind']!='local' and not _file(root,current['key']+'.webp').is_file():
        state='failed';message='封面文件已丢失，暂用本地插画。'
    vector=(current.get('medium')=='vector' and current.get('vector_sha') and _file(root,current['key']+'.svg').is_file())
    return dict(version=_version(source,current),kind=current['kind'],state=state,message=message,svg=bool(vector),
                medium=current.get('medium',''),history=len(album)>1,ai=any(i['kind']=='ai' for i in album),
                x=current['x'],y=current['y'])


def status(pid):
    _,root,source=_paper(pid)
    return _status(pid,root,source)


def describe(paper):
    if paper['secret']:return
    # No page scans, rendering or model requests on catalog reads.
    root=core.LIB/paper['id']/'jackets'
    if not (root/'album.json').is_file() and not (root/'progress.json').is_file():return
    try:paper['jacket']=status(paper['id'])
    except (OSError,ValueError,TypeError,PermissionError,KeyError,AttributeError):pass


def _crop(im,size,x,y):
    return ImageOps.fit(im,size,Image.Resampling.LANCZOS,centering=(x/100,y/100))


def image_bytes(pid,wide=False,thumb=False,*,variant='current'):
    folder,root,source=_paper(pid)
    items=_album(root,source)
    item=items[0] if variant=='current' else _LOCAL
    if variant=='ai':
        item=next((i for i in items if i['kind']=='ai'),None)
        if not item:raise ValueError('还没有保存的AI封面。')
    fmt='wide' if wide else 'thumb' if thumb else 'cover'
    name='derived-'+_version(source,item)+'-'+fmt+'.webp'
    path=_file(root,name)
    if path.is_file() and path.stat().st_size<=4*1024**2:
        raw=path.read_bytes()
        if raw[:4]==b'RIFF' and raw[8:12]==b'WEBP' and len(raw)==int.from_bytes(raw[4:8],'little')+8:return raw
    if item['kind']!='local':
        try:
            try:master=decoded(_file(root,item['key']+'.webp').read_bytes())
            except (OSError,ValueError):master=decoded(jacket_svg.render(_vector_source(root,item))[0])
            raw=_webp(_crop(master,_SIZES[fmt],item['x'],item['y']))
        except (OSError,ValueError):return image_bytes(pid,wide,thumb,variant='local')
    else:
        raw=jacket_art.render(source,_subject(folder,source),wide=wide)
        if thumb:raw=_webp(Image.open(io.BytesIO(raw)).resize(_SIZES[fmt],Image.Resampling.LANCZOS))
    with w.GUARD:
        w.permitted(pid)
        if _paper(pid)[2]!=source:raise ValueError('原件已更换。')
        _write(path,raw)
    return raw


def _vector_source(root,item):
    if item.get('kind')!='ai' or not item.get('vector_sha'):raise ValueError('没有可导出的SVG原稿。')
    file=_file(root,item['key']+'.svg')
    if not file.is_file() or file.stat().st_size>jacket_svg.MAX_SVG:raise ValueError('未找到SVG原稿。')
    raw=file.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=item['vector_sha']:raise ValueError('SVG原稿校验失败。')
    return jacket_svg.sanitize(raw.decode('utf8')).decode('utf8')


def _commit(pid,root,source,item,raw=None,svg=None):
    items=_album(root,source)
    if svg is not None:
        item=dict(item,vector_sha=hashlib.sha256(svg).hexdigest())
        _write(_file(root,item['key']+'.svg'),svg)
    if raw is not None:_write(_file(root,item['key']+'.webp'),raw)
    ordered=[item]+[i for i in items if i!=item]
    keep=ordered[:4]
    latest=next((i for i in ordered if i['kind']=='ai'),None)
    if latest and latest not in keep:keep.append(latest)
    core.save(root/'album.json',dict(source=source,items=keep))
    _file(root,'progress.json').unlink(missing_ok=True)
    # Remove only our own superseded rasters, never caller-supplied paths.
    keys={i['key'] for i in keep}
    for old in items:
        if old['key'] not in keys and _KEY.fullmatch(old['key']):
            for suffix in ('.webp','.svg'):
                with contextlib.suppress(OSError):_file(root,old['key']+suffix).unlink(missing_ok=True)
        if old!=item:
            for fmt in _SIZES:
                with contextlib.suppress(OSError):_file(root,'derived-'+_version(source,old)+'-'+fmt+'.webp').unlink(missing_ok=True)
    return _status(pid,root,source)


def _offline(pid):
    # Coalesce adjacent completions instead of blocking a manual change on the entire library.
    global _INDEX_TIMER
    if not (core.LIB/pid/'published/reader.html').is_file():return
    def rebuild():
        from . import shelf
        with contextlib.suppress(Exception):shelf.rebuild()
    with _INDEX_LOCK:
        if _INDEX_TIMER:_INDEX_TIMER.cancel()
        _INDEX_TIMER=threading.Timer(.35,rebuild)
        _INDEX_TIMER.daemon=True;_INDEX_TIMER.start()


def save(pid,d,upload=None):
    folder,root,source=_paper(pid)
    x,y=d.get('x',50),d.get('y',50)
    if any(type(n)!=int or not 0<=n<=100 for n in (x,y)):raise ValueError('无效的取景位置。')
    kind=d.get('action');raw=None
    if kind=='custom':raw=_webp(decoded(upload),93)
    if kind=='figure':
        from . import jacket_figures
        raw=_webp(jacket_figures.load(folder,d.get('key')),93)
    with w.GUARD:
        if _paper(pid)[2]!=source:raise ValueError('原件已更换。')
        if w.ACTIVE.get('_replica_'):raise ValueError('请等资料副本操作完成后再更换。')
        _check(pid,root,source,d)
        items=_album(root,source)
        if raw is not None:item=dict(kind=kind,key=hashlib.sha256(raw).hexdigest()[:32],x=x,y=y)
        elif kind=='local':item=_LOCAL
        elif kind=='undo' and len(items)>1:item=items[1]
        elif kind=='restore-ai':item=next((i for i in items if i['kind']=='ai'),None)
        elif kind=='crop' and items[0]['kind']!='local':item=dict(items[0],x=x,y=y)
        else:raise ValueError('请选择可用的封面。')
        if not item:raise ValueError('未找到保存的AI封面。')
        result=_commit(pid,root,source,item,raw)
    _offline(pid)
    return result


def _check(pid,root,source,d):
    state=_status(pid,root,source)
    if pid in _RUNS or state['state'] in ('waiting','drawing'):raise ValueError('本篇正在绘制，请先停止或等待完成。')
    if d.get('version')!=state['version']:raise ValueError('封面已在另一窗口更改，请重新打开。')


def _record(root,source,state,message=''):
    core.save(root/'progress.json',dict(source=source,state=state,message=message))


def request(pid,*,automatic=False,version=None):
    with w.GUARD:
        if w.ACTIVE.get('_replica_'):raise ValueError('请等资料副本操作完成后再绘制。')
        if jobs.CLOSING:raise ValueError('服务正在停止。')
        folder,root,source=_paper(pid)
        state=_status(pid,root,source)
        if pid in _RUNS or state['state'] in ('waiting','drawing'):return state
        if automatic:
            if (_read(root,'album.json',source) or _read(root,'progress.json',source)
                or not (folder/'published/reader.html').is_file()):return state
        else:_check(pid,root,source,{'version':version})
        try:profile=providers.route_profile('cover')
        except ValueError:
            _record(root,source,'failed','请在设置 → AI服务中重新选择绘图模型。')
            return _status(pid,root,source)
        if profile is False:
            if automatic:return state
            raise ValueError('AI绘图已关闭。可在设置 → AI服务中重新启用。')
        root.mkdir(exist_ok=True)
        gate=FileLock(str(_file(root,'render.lock')),thread_local=False,timeout=0)
        try:gate.acquire()
        except Timeout:raise ValueError('另一窗口正在绘制本篇。') from None
        stop=threading.Event()
        try:
            active={'stop':stop,'medium':'image','pid':pid,'source':source,'binding':jacket_draw.cover_binding(),
                    'text_profile':None if profile else providers.role_profile('helper')}
        except BaseException:
            gate.release();raise
        def cancel():
            stop.set();proc=active.get('process')
            if proc and proc.poll() is None:
                with contextlib.suppress(OSError):proc.terminate()
        def run():
            acquired=False
            try:
                while not stop.is_set():
                    acquired=_SLOTS.acquire(timeout=.25)
                    if acquired:break
                if not acquired:return
                try:
                    with w.GUARD:
                        if stop.is_set() or _paper(pid)[2]!=source:return
                        _record(root,source,'drawing')
                    prompt=jacket_draw.brief(pid,source)
                    image=jacket_draw.draw(profile,prompt,stop,active)
                    if stop.is_set():return
                    raw=_webp(decoded(image),94)
                    with w.GUARD:
                        if stop.is_set() or _paper(pid)[2]!=source:return
                        svg=active.get('svg')
                        item=dict(kind='ai',key=hashlib.sha256(svg or raw).hexdigest()[:32],x=50,y=50,medium=active['medium'])
                        _commit(pid,root,source,item,raw,svg)
                finally:_SLOTS.release()
                _offline(pid)
            except Exception as exc:
                with contextlib.suppress(Exception),w.GUARD:
                    if not stop.is_set() and _paper(pid)[2]==source:
                        message=str(exc)[:130] if type(exc)==ValueError else '未取得可用图像，请检查绘图服务后重试。'
                        _record(root,source,'failed',message)
            finally:
                try:
                    with w.GUARD:
                        if stop.is_set() and not w.private(pid) and _paper(pid)[2]==source:
                            if _read(root,'progress.json',source).get('state') in ('waiting','drawing'):
                                _record(root,source,'failed','已停止绘制，原封面保留。')
                        _RUNS.pop(pid,None);w.ACTIVE.get(pid,set()).discard(cancel)
                finally:gate.release()
        try:
            _record(root,source,'waiting')
            _RUNS[pid]=cancel;w.ACTIVE.setdefault(pid,set()).add(cancel)
            threading.Thread(target=run,name='jacket-'+pid,daemon=True).start()
        except BaseException:
            _RUNS.pop(pid,None);w.ACTIVE.get(pid,set()).discard(cancel);gate.release();raise
        return _status(pid,root,source)


def cancel(pid):
    with w.GUARD:
        if pid in _RUNS:_RUNS[pid]()


def shutdown():
    _RETIRE.set()
    for stop in list(_RUNS.values()):stop()
    with _INDEX_LOCK:
        if _INDEX_TIMER and _INDEX_TIMER.is_alive():
            _INDEX_TIMER.cancel()
            from . import shelf
            with contextlib.suppress(Exception):shelf.rebuild()


def handle(d):
    pid=d.get('paper');folder,root,source=_paper(pid);action=d.get('action','status')
    if action=='status':return _status(pid,root,source)
    if action=='svg':
        with w.GUARD:
            _check(pid,root,source,d)
            item=_album(root,source)[0]
            return dict(name=pid+'.svg',svg=_vector_source(root,item))
    if action=='draw':return request(pid,version=d.get('version'))
    if action=='stop':cancel(pid);return status(pid)
    if action=='figures':
        from . import jacket_figures
        items=jacket_figures.candidates(folder);w.permitted(pid)
        return dict(items=items)
    return save(pid,d)


def get(pid,fmt,key):
    folder,root,source=_paper(pid)
    if fmt in _SIZES:raw=image_bytes(pid,fmt=='wide',fmt=='thumb',variant=key or 'current')
    elif fmt=='figure':
        from . import jacket_figures
        im=jacket_figures.load(folder,key);im.thumbnail((920,920));raw=_webp(im)
    elif fmt=='master':
        item=_album(root,source)[0]
        if item['kind']=='local':return image_bytes(pid)
        im=decoded(_file(root,item['key']+'.webp').read_bytes());im.thumbnail((1200,1200));raw=_webp(im)
    else:raise ValueError('未知封面尺寸。')
    w.permitted(pid);return raw

# A paid retry of a prior edition is a migration action, never an implicit side
# effect of opening a paper. A file in a received data directory is not authority.
_RETIRE=threading.Event()
_RETRY_THREAD=None
_RETRY_LOCK=threading.Lock()


def _retry_path():
    return storage.LOCAL/'CoverMigrations'/('svg36-'+storage.library_id()+'.dpapi')


def _read_retry(path):
    if not path.is_file():return {}
    storage._plain(path)
    if path.stat().st_size>1_000_000:raise ValueError('补绘清单过大。')
    info=json.loads(bridge.dpapi(path.read_bytes(),protect=False))
    if info.get('version')!=36 or info.get('library')!=storage.library_id():raise ValueError('补绘任务不属于此资料库。')
    return info


def _write_retry(path,info):
    _write(path,bridge.dpapi(w.enc(info).encode('utf8'),protect=True))


def authorize_retry36(pids):
    """Local upgrade tool only. A second invocation cannot rearm claimed editions."""
    if not isinstance(pids,(list,tuple)) or not 1<=len(pids)<=22:raise ValueError('只接受本次已确认的精读批次。')
    with w.GUARD:
        storage.ensure_current();path=_retry_path();path.parent.mkdir(parents=True,exist_ok=True);storage._plain(path.parent)
        with FileLock(str(path)+'.lock',timeout=5):
            old=_read_retry(path)
            if old:return dict(registered=False,queued=len(old['queue']),claimed=old['claimed'])
            binding=jacket_draw.cover_binding()
            if binding=='off' or binding.startswith('images:'):return dict(registered=False,queued=0,claimed=0)
            queue=[]
            for pid in dict.fromkeys(pids):
                try:
                    folder,root,source=_paper(pid)
                    if (not (folder/'published/reader.html').is_file() or not (folder/'published/analysis.json').is_file()
                            or _read(root,'album.json',source) or _read(root,'progress.json',source).get('state')!='failed'):continue
                    queue.append([pid,source,core.digest(root/'progress.json')])
                except (ValueError,OSError,PermissionError):continue
            info=dict(version=36,library=storage.library_id(),binding=binding,queue=queue,claimed=0)
            _write_retry(path,info);return dict(registered=True,queued=len(queue),claimed=0)


def _claim_retry(path):
    # Claim durably just before spending. A crash may require a manual retry but
    # will never replay a previously accepted or potentially billable request.
    if jobs.CLOSING or _RETIRE.is_set():return False
    with w.GUARD:
        if jobs.CLOSING or _RETIRE.is_set():return False
        if len(_RUNS)>=2 or w.ACTIVE.get('_replica_'):return True
        with FileLock(str(path)+'.lock',timeout=5):
            info=_read_retry(path)
            if not info or not info.get('queue'):return False
            if jacket_draw.cover_binding()!=info['binding']:return False
            pid,sha,revision=info['queue'].pop(0)
            try:
                folder,root,source=_paper(pid)
                valid=(sha==source and (folder/'published/reader.html').is_file() and (folder/'published/analysis.json').is_file()
                       and not _read(root,'album.json',source) and _read(root,'progress.json',source).get('state')=='failed'
                       and revision==core.digest(root/'progress.json'))
            except (ValueError,OSError):valid=False
            if valid:info['claimed']+=1
            _write_retry(path,info)
            if valid:
                try:request(pid,version=_status(pid,root,source)['version'])
                except (ValueError,OSError):pass
            return bool(info['queue'])


def resume_failed():
    """Consume only a prior explicit approval, asynchronously and at most once per source."""
    global _RETRY_THREAD
    path=_retry_path()
    if not path.is_file():return False
    def run():
        try:
            while _claim_retry(path):
                if _RETIRE.wait(.75):break
        except (ValueError,TypeError,KeyError,OSError,Timeout):return
    with _RETRY_LOCK:
        if _RETRY_THREAD and _RETRY_THREAD.is_alive():return False
        _RETIRE.clear();_RETRY_THREAD=threading.Thread(target=run,name='cover-retry-36',daemon=True);_RETRY_THREAD.start()
        return True
