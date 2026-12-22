"""Read models used by the local desktop only. No model calls, no communication outside loopback."""
from __future__ import annotations
import contextlib, collections, hashlib, json, os, re, sqlite3, threading, time, uuid
from pathlib import Path
from . import core, workspace as w, storage

serving=False
SCHEMA='''CREATE INDEX IF NOT EXISTS notes36_kind ON records(k,updated DESC,pid,rid);
CREATE TABLE IF NOT EXISTS changes36(id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER NOT NULL);
INSERT OR IGNORE INTO changes36 VALUES(1,0);
''' + ''.join('''CREATE TRIGGER IF NOT EXISTS refresh36_%s AFTER %s ON records WHEN %s.k IN ('note','draft','personal','term','highlight') BEGIN UPDATE changes36 SET version=version+1 WHERE id=1; END;
'''%(op,op,'old' if op=='delete' else 'new') for op in ('insert','update','delete'))

@contextlib.contextmanager
def read():
    storage.ensure_current()
    db=w.HOME/'studio.sqlite'
    with contextlib.closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=1.5)) as c:
        c.row_factory=sqlite3.Row;c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
        yield c


def _hash(v):return hashlib.sha256(w.enc(v).encode()).hexdigest()[:20]


def notes(d):
    offset=max(0,int(d.get('offset',0)));limit=min(100,max(1,int(d.get('limit',40))))
    needle=str(d.get('query') or '').strip().casefold()[:240];privacy=d.get('privacy','');pid=d.get('paper')
    if pid:w.ident(pid)
    with read() as c:
        version=_hash([storage.library_id(),c.execute('SELECT version FROM changes36 WHERE id=1').fetchone()[0],needle,privacy,pid,offset,limit])
        if d.get('version')==version:return dict(version=version,unchanged=True)
        cond="k IN ('note','draft','personal','term','highlight') AND NOT(k='personal' AND substr(rid,1,7)='detail-') AND (k!='term' OR coalesce(json_extract(payload,'$.memo'),'')!='') AND NOT(k='draft' AND deleted=1)"
        args=[]
        if pid:cond+=' AND pid=?';args.append(pid)
        if needle:
            c.create_function('note_text',1,lambda s:' '.join(str(v) for v in json.loads(s).values()).casefold())
            cond+=' AND instr(note_text(payload),?)>0';args.append(needle)
        if privacy:
            c.create_function('ps_private',1,lambda p:int(w.private(p)),deterministic=True)
            cond+=' AND ps_private(pid)=?';args.append(int(privacy=='private'))
        rows=c.execute('SELECT * FROM records WHERE '+cond+' ORDER BY deleted,updated DESC,pid,k,rid LIMIT ? OFFSET ?',(*args,limit+1,offset)).fetchall()
    notes=[];refs={}
    for r in rows[:limit]:
        k=r['pid'];f=core.LIB/w.ident(k)
        if not (f/'ingestion.json').is_file() or (f/'.standalone').exists():continue
        v=w.unpack(r);notes.append(v)
        if k not in refs:
            if not d.get('known'):refs[k]=w.catalog(True,only={k})[0]
            else:refs[k]={'id':k,'secret':w.private(k)}
    return dict(records=notes,papers=list(refs.values()),version=version,next=offset+limit if len(rows)>limit else None)


def job_events(d):
    from . import jobs
    prev=d.get('versions') or {};preview=d.get('preview') is True
    if not isinstance(prev,dict):raise ValueError('无效任务版本')
    keys={};updated=[]
    with read() as c:
        rows=c.execute('SELECT pid,run,changed,mode,state,done,total,tokens FROM study_jobs ORDER BY changed DESC').fetchall()
    for r in rows:
        pid=r['pid'];f=core.LIB/w.ident(pid)
        if w.private(pid) or (f/'.standalone').exists():continue
        worker=jobs.ACTIVE.get(pid);live=jobs.LIVE.get(pid,'');j=f/'jackets'
        sig=[*tuple(r),live,w._version(j/'progress.json'),w._version(j/'album.json'),w._version(f/'published/reader.html'),w._version(f/'published/course.pptx')]
        if worker and preview:sig += [int(time.monotonic()),getattr(worker,'received',0)]
        if r['state']=='waiting' and preview:sig.append(int(time.monotonic()))
        ver=_hash(sig+[preview]);keys[pid]=ver
        if prev.get(pid)!=ver:updated.append(pid)
    if not prev or len(updated)>5:
        x=jobs.snapshot(preview=preview);return dict(x,versions=keys,reset=True)
    items=[]
    for pid in updated:items.extend(jobs.snapshot(pid,preview=preview)['items'])
    return dict(items=items,versions=keys,removed=[pid for pid in prev if pid not in keys],limit=jobs.LIMIT,available=jobs.CLI.is_file())


_lock=threading.RLock();_memory=collections.OrderedDict();_stats=collections.defaultdict(lambda:collections.deque(maxlen=200));_mem_cards=None
_cached_id=None
_cache_epoch=0

def metrics(name,ms=None):
    with _lock:
        if ms is not None:
            _stats[name].append(int(ms));return
        return {k:{'count':len(v),'p95':sorted(v)[max(0,(len(v)*95+99)//100-1)],'max':max(v)} for k,v in _stats.items() if v}


def root():
    global _cached_id
    if not _cached_id:_cached_id=storage.library_id()
    # Keep the rebuildable cache next to the desktop install on the internal volume when possible.
    base=storage.LOCAL/'Cache36'
    if storage.SHARED and os.name=='nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(core.ROOT.anchor))==3 and core.ROOT.parent!=core.ROOT:
            candidate=core.ROOT.parent/('.studio-cache-'+storage._key(storage.LOCAL))
            if candidate.resolve()==candidate and os.access(core.ROOT.parent,os.W_OK):base=candidate
    p=base/_cached_id
    if p.resolve()!=p:raise ValueError('缓存目录异常')
    return p


def _limit():
    try:return max(0,min(4096,int((root()/'limit').read_text('ascii'))))
    except (OSError,ValueError):return 1024


def _files():return [p for p in root().glob('*') if p.is_file() and p.resolve()==p and re.fullmatch(r'cards.json|[a-z0-9_-]+\.[0-9a-f]{20}\.webp',p.name)]


def _trim(limit):
    paths=sorted(_files(),key=lambda f:(f.name=='cards.json',f.stat().st_mtime));used=sum(p.stat().st_size for p in paths)
    for p in paths:
        if used<=limit:break
        used-=p.stat().st_size;p.unlink(missing_ok=True)
    return used


def cache(d):
    global _mem_cards,_cache_epoch
    with _lock:
        folder=root();op=d.get('action','status');limit=_limit()
        if op=='set':
            limit=d['mb']
            if type(limit)!=int or not 0<=limit<=4096:raise ValueError('缓存上限为0至4096MB')
            folder.mkdir(exist_ok=True,parents=True);storage._plain(folder/'limit');(folder/'limit').write_text(str(limit),'ascii')
        if op=='clear' or limit==0:_memory.clear();_mem_cards=None;_cache_epoch+=1
        return dict(mb=limit,bytes=_trim(0 if op=='clear' else limit*1024**2),online=storage.available())


def _put(p,blob):
    p.parent.mkdir(parents=True,exist_ok=True);storage._plain(p)
    tmp=p.with_name('.'+uuid.uuid4().hex+'.tmp')
    try:
        with tmp.open('xb') as out:out.write(blob)
        os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)


def invalidate(pid=None):
    global _mem_cards,_cache_epoch
    with _lock:
        _cache_epoch+=1
        _mem_cards=None;f=root();(f/'cards.json').unlink(missing_ok=True)
        for k in list(_memory):
            if not pid or k.startswith(pid+'.'):_memory.pop(k,None)
        if pid:
            for path in f.glob(w.ident(pid)+'.*.webp'):
                if path.resolve()==path:path.unlink(missing_ok=True)


def save_cards(rows,epoch=None):
    global _mem_cards
    # No user overrides, summaries, positions, paths, or private status records in the offline cache.
    with _lock:
        limit=_limit()
        if not limit or epoch is not None and epoch!=_cache_epoch:return
        public=[]
        for p in rows:
            pid=p['id']
            if p['secret'] or w.private(pid) or (core.LIB/pid/'.standalone').exists():continue
            card={k:p[k] for k in ('id','title','en','year','authors','doi','code','journal','pages','published','completed','source_type','terms','slides') if k in p}
            if p.get('rev'):
                raw=w.catalog(False,only={pid})
                if not raw:continue
                card.update({k:raw[0].get(k,'') for k in ('title','en','year','authors','doi','journal')})
            card['offline']=True;public.append(card)
        if _mem_cards==public:return
        _put(root()/'cards.json',w.enc(public).encode());_mem_cards=public;_trim(limit*1024**2)


def offline():
    with _lock:
        rows=_mem_cards
        if rows is None:
            try:
                path=root()/'cards.json';storage._plain(path);rows=core.read(path)
                if not isinstance(rows,list):rows=[]
            except (OSError,ValueError):rows=[]
        return dict(papers=rows,offline=True,records=[],backups=[],model=False)


def thumb(pid,loader):
    w.permitted(pid);folder=core.LIB/pid
    if (folder/'.standalone').exists():raise PermissionError()
    key=pid+'.'+_hash([w._version(folder/'ingestion.json'),w._version(folder/'jackets/album.json')])+'.webp'
    with _lock:
        if key in _memory:return _memory[key]
        path=root()/key
        if path.is_file() and path.resolve()==path and path.stat().st_size<=4*1024**2:
            data=path.read_bytes()
            if data.startswith(b'RIFF') and data[8:12]==b'WEBP':return _remember(key,data)
    data=loader()
    with _lock:
        w.permitted(pid);limit=_limit()
        if limit:
            with contextlib.suppress(OSError,ValueError):_put(path,data);_trim(limit*1024**2)
            return _remember(key,data)
        return data


def _remember(key,raw):
    _memory[key]=raw
    while len(_memory)>160:_memory.popitem(last=False)
    return raw


_backup_lock=threading.Lock();_last_backup='';_backup_thread=None

def backup_async():
    global _last_backup,_backup_thread
    today=time.strftime('%Y-%m-%d')
    if _last_backup==today or not _backup_lock.acquire(False):return
    def run():
        global _last_backup
        try:
            with contextlib.closing(sqlite3.connect((w.HOME/'studio.sqlite').as_uri()+'?mode=ro',uri=True)) as c:
                storage.ensure_current();w.backup(c);_last_backup=today
        except (ValueError,sqlite3.Error,OSError):metrics('backup-error',1)
        finally:_backup_lock.release()
    _backup_thread=threading.Thread(target=run,name='studio-backup',daemon=True);_backup_thread.start()

# Coalesce bursts from repeated shelf refreshes. This work never delays keyboard navigation.
_cache_pending=None
_cache_thread=None
_queue_lock=threading.Lock()

def enqueue_cards(rows):
    global _cache_pending,_cache_thread
    def run():
        global _cache_pending,_cache_thread
        while True:
            with _queue_lock:
                current=_cache_pending;_cache_pending=None
                if current is None:_cache_thread=None;return
            try:
                storage.ensure_current();save_cards(*current)
            except (ValueError,OSError,KeyError):pass
    with _queue_lock:
        _cache_pending=(rows,_cache_epoch)
        if _cache_thread is None:
            _cache_thread=threading.Thread(target=run,name='studio-cache',daemon=True);_cache_thread.start()
