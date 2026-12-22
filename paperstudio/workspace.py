"""Local research records. A separate privacy ledger survives account-state restore."""
import json, sqlite3, functools, time, os, threading, hashlib, re, contextlib, shutil, uuid
from datetime import date,datetime
from pathlib import Path
from . import core,storage
from filelock import FileLock
HOME=core.DATA/'workspace'
GUARD=storage.GUARD
def stamp():return int(time.time()*1000)
def enc(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def ident(pid):
    if not isinstance(pid,str) or not core.ID.fullmatch(pid) or pid in core.RESERVED:raise ValueError('无效论文编号')
    return pid

def private(pid):
    ident(pid)
    return (HOME/'restricted'/pid).exists() or (core.LIB/pid/'.restricted').exists()

def permitted(pid):
    storage.ensure_current()
    if private(pid):raise PermissionError('当前工具无法读取该档案')
    return pid

def flags(pid,secret):
    ident(pid)
    if not (core.LIB/pid/'ingestion.json').is_file():raise ValueError('无此档案')
    with GUARD,FileLock(str(core.LIB/'.privacy.lock')):
        path=HOME/'restricted'/pid
        marker=core.LIB/pid/'.restricted'
        if secret:
            from .fastpath import invalidate as clear_preview
            from .optimize import detach
            detach(core.LIB/pid)
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch();marker.touch()
            clear_preview(pid)
            with db() as c:
                c.execute("UPDATE activity36 SET kind='private',pid='' WHERE pid=?",(pid,))
                c.execute("UPDATE changes36 SET version=version+1 WHERE id=1")
                c.execute('delete from topic_inputs where pid=?',(pid,))
                c.execute('delete from topic_cache')
                if c.execute("SELECT 1 FROM sqlite_master WHERE name='atomic_cache' AND type='table'").fetchone():c.execute('DELETE FROM atomic_cache WHERE pid=?',(pid,))
                c.execute('delete from vec where pid=?',(pid,))
                c.execute('delete from indexed where pid=?',(pid,))
                c.execute('delete from term_aliases where pid=?',(pid,))
                c.execute('delete from term_detail_cache where source_pid=?',(pid,))
            for stop in tuple(ACTIVE.get(pid,())):stop()
            from .jobs import restrict
            restrict(pid)
        else:
            path.unlink(missing_ok=True);marker.unlink(missing_ok=True)
        from .concept_index import forget, invalidate
        with db() as c:
            c.execute('delete from indexed where pid=?',(pid,))
            forget(c,pid)
        invalidate(pid)
        from . import organizer
        organizer.invalidate()
        from .shelf import rebuild
        rebuild()
        return dict(secret=private(pid))
ACTIVE={}

@contextlib.contextmanager
def db():
    with GUARD, _connection() as c:
        yield c

@contextlib.contextmanager
def _connection():
    HOME.mkdir(exist_ok=True,parents=True)
    core.LIB.mkdir(exist_ok=True,parents=True)
    c=sqlite3.connect(HOME/'studio.sqlite',timeout=15)
    c.row_factory=sqlite3.Row
    try:
        c.execute('pragma secure_delete=on')
        from .concept_index import SCHEMA as CONCEPT_SCHEMA
        from .organizer import SCHEMA as ORGANIZER_SCHEMA
        from .entries import SCHEMA as ENTRY_SCHEMA
        from . import reading_state,activity,fastpath
        c.executescript("""
        CREATE TABLE IF NOT EXISTS records(pid TEXT,k TEXT,rid TEXT,v INTEGER,payload TEXT,deleted INTEGER,updated INTEGER,PRIMARY KEY(pid,k,rid));
        CREATE TABLE IF NOT EXISTS versions(pid TEXT,k TEXT,rid TEXT,v INTEGER,payload TEXT,deleted INTEGER,updated INTEGER,PRIMARY KEY(pid,k,rid,v));
        CREATE TABLE IF NOT EXISTS indexed(pid TEXT PRIMARY KEY,rev TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(pid UNINDEXED,anchor UNINDEXED,kind UNINDEXED,code UNINDEXED,caption UNINDEXED,content UNINDEXED,txt,tokenize='trigram');
        CREATE TABLE IF NOT EXISTS term_aliases(alias_norm TEXT NOT NULL,alias TEXT NOT NULL,pid TEXT NOT NULL,sense_id TEXT NOT NULL,canonical_id TEXT NOT NULL,domain TEXT NOT NULL,language TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(alias_norm,pid,sense_id));
        CREATE INDEX IF NOT EXISTS term_aliases_norm ON term_aliases(alias_norm);
        CREATE INDEX IF NOT EXISTS term_aliases_canonical ON term_aliases(canonical_id);
        CREATE TABLE IF NOT EXISTS term_detail_cache(canonical_id TEXT PRIMARY KEY,source_pid TEXT NOT NULL,sense_id TEXT NOT NULL,payload TEXT NOT NULL,updated INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS term_detail_source ON term_detail_cache(source_pid);
        CREATE TABLE IF NOT EXISTS vec(pid TEXT,anchor TEXT,model TEXT,embedding BLOB,PRIMARY KEY(pid,anchor,model));
        """+CONCEPT_SCHEMA+ORGANIZER_SCHEMA+ENTRY_SCHEMA+reading_state.SCHEMA+activity.SCHEMA+fastpath.SCHEMA)
        yield c
        c.commit()
    except:
        c.rollback();raise
    finally:c.close()

def unpack(r):
    return dict(paper=r['pid'],kind=r['k'],id=r['rid'],rev=r['v'],value=json.loads(r['payload']),deleted=bool(r['deleted']),time=r['updated'])

def records(pid=None,history=False):
    table='versions' if history else 'records'
    with db() as c:
        return [unpack(r) for r in c.execute('select * from '+table+(' where pid=?' if pid else '')+' order by updated desc',(ident(pid),) if pid else ())]

KINDS={'note','term','draft','topic','prefs','last','bookmark','course','personal','highlight','settings','migration'}
def save_record(data):
    pid=ident(data['paper']);kind=data['kind'];rid=data['id']
    if kind not in KINDS or not isinstance(rid,str) or not 1<=len(rid)<=240:raise ValueError('无效记录')
    if not (core.LIB/pid/'ingestion.json').is_file():raise ValueError('无此论文')
    payload=enc(data['value'])
    if len(payload)>400000:raise ValueError('记录过长')
    deleted=bool(data.get('deleted'));conflict=False
    with GUARD,db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('select * from records where pid=? and k=? and rid=?',(pid,kind,rid)).fetchone()
        old=row['v'] if row else 0
        if row and row['payload']==payload and deleted==bool(row['deleted']):return unpack(row)
        if old!=data.get('rev',0):
            if deleted or kind not in ('note','draft','personal','highlight','term'):return dict(conflict=True,current=unpack(row) if row else None)
            conflict=True;old=0;rid=uuid.uuid4().hex
            v=json.loads(payload)
            if isinstance(v,dict):v.update(id=rid,conflictOf=data['id'])
            payload=enc(v)
        values=(pid,kind,rid,old+1,payload,int(deleted),stamp())
        c.execute("insert or replace into records values(?,?,?,?,?,?,?)",values)
        c.execute("insert into versions values(?,?,?,?,?,?,?)",values)
        c.commit()
        result=unpack(c.execute('select * from records where pid=? and k=? and rid=?',(pid,kind,rid)).fetchone())
        if conflict:result.update(conflict=True,kept=True,current=unpack(row) if row else None)
        from . import fastpath
        if fastpath.serving:fastpath.backup_async()
        else:
            try:backup(c)
            except (OSError,sqlite3.Error):result['backup_error']=True
        return result

def backup(c,manual=False):
    directory=HOME/'backups';directory.mkdir(exist_ok=True)
    today=date.today()
    kinds=[('manual',datetime.now().strftime('%Y%m%d-%H%M%S-')+uuid.uuid4().hex[:6],0)] if manual else [('daily',today.isoformat(),14),('weekly',today.strftime('%G-%V'),8)]
    for k,s,n in kinds:
        dest=directory/(k+'-'+s+'.sqlite')
        if dest.is_file():continue
        tmp=dest.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        try:
            with contextlib.closing(sqlite3.connect(tmp)) as copy:
                c.backup(copy)
                from .concept_index import TABLES
                for name in ('vec','indexed','passages','topic_inputs','topic_cache','auxiliary_text','atomic_cache',*TABLES):copy.execute('drop table if exists '+name)
                copy.commit();copy.execute('vacuum')
                if copy.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('备份检查失败')
            os.replace(tmp,dest)
        finally:tmp.unlink(missing_ok=True)
        if n:
            for old in sorted(directory.glob(k+'-*.sqlite'),reverse=True)[n:]:old.unlink()
    return dest.name

def backup_list():
    return [dict(name=f.name,bytes=f.stat().st_size) for f in sorted((HOME/'backups').glob('*.sqlite'),key=lambda p:p.stat().st_mtime,reverse=True)]
def restore(name,apply=False):
    if not any(name==v['name'] for v in backup_list()):raise ValueError('无效备份')
    p=HOME/'backups'/name
    with GUARD,db() as c,contextlib.closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as src:
        if src.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('备份已损坏')
        info=dict(counts=dict(src.execute('select k,count(*) from records group by k')),applied=False)
        if apply:
            from .docview import SQL as DOCVIEW_SCHEMA
            c.executescript(DOCVIEW_SCHEMA)
            info['rollback']=backup(c,True);c.execute('BEGIN IMMEDIATE')
            for t in ('records','versions'):
                c.execute('delete from '+t)
                c.executemany('insert into '+t+' values(?,?,?,?,?,?,?)',src.execute('select pid,k,rid,v,payload,deleted,updated from '+t))
            from . import reading_state,activity
            for t,columns in [*reading_state.RESTORE_TABLES,*activity.RESTORE_TABLES,('shelves',6),('ownership',2),('reading_marker',3),('paper_colors',4),('concept_links37',4),('entry_edits',4),('entry_links',9),('docview_state',4),('docview_notes',7),('docview_drafts',4)]:
                if src.execute("select 1 from sqlite_master where type='table' and name=?",(t,)).fetchone():
                    c.execute('delete from '+t);c.executemany('insert into '+t+' values('+','.join('?'*columns)+')',src.execute('select * from '+t))
            c.execute('UPDATE activity_policy36 SET epoch=lower(hex(randomblob(16)))')
            c.execute('UPDATE changes36 SET version=version+1 WHERE id=1')
            info['applied']=True
        return info
def _version(path):
    try:
        stat=path.stat()
        return stat.st_mtime_ns,stat.st_size
    except FileNotFoundError:return None

def catalog_info(folder,secret,info=None):
    """AI-supplied discovery data must belong to this exact public original."""
    path=folder/'catalog.json'
    if secret or not path.is_file():return {}
    try:
        item=core.read(path)
        origin=(info or core.read(folder/'ingestion.json')).get('sha256')
        if isinstance(item,dict) and origin and item.get('source')==origin:return item
    except (OSError,ValueError):pass
    return {}

@functools.lru_cache(maxsize=4096)
def _card(folder,secret,ready,deck,versions):
    # Cache small projections, not full published papers or private records.
    draft=folder/'paper.json';source=folder/'published/analysis.json' if ready else draft
    d=core.read(source);info=core.read(folder/'ingestion.json');meta=catalog_info(folder,secret,info)
    terms=d.get('terms',[]);replaced={name for t in terms for name in (t['name'],*t.get('replaces',[]))}
    count=len(terms)+sum(c['name'] not in replaced for c in d.get('concepts',[]))
    def field(key):
        if ready:return d.get(key) or meta.get(key) or ''
        return meta.get(key) or d.get(key) or ''
    completed=('study_deck' if deck else 'study') if ready else 'catalog' if (meta.get('complete') is True or secret) else ''
    lead=d.get('overview',{}).get('lead','')
    return dict(id=folder.name,source_type=d.get('source_type','pdf'),secret=secret,
                title=field('title_zh') or field('title') or folder.name,en=field('title'),
                zh=field('title_zh'),journal=field('journal') or field('publicationTitle'),
                original_name=info.get('original_name',''),_origin=info['sha256'],
                year=field('year'),authors=str(field('authors')),doi=field('doi'),code=code(d),
                lead=lead or meta.get('summary',''),keywords=meta.get('keywords') or [],
                pages=info['page_count'],published=ready,units=len(d.get('units',[])),
                slides=len(d.get('slides',[])) if deck else 0,terms=count,completed=completed,
                changed=ready and core.digest(draft)!=core.digest(source))

def catalog(human=False,*,only=None,entry=False):
    rows=[]
    manifests=sorted(core.LIB.glob('*/ingestion.json')) if only is None else [core.LIB/ident(p)/'ingestion.json' for p in sorted(only)]
    for manifest in manifests:
        if not manifest.is_file() or manifest.resolve()!=manifest:continue
        folder=manifest.parent;pid=folder.name
        if not core.ID.fullmatch(pid) or pid in core.RESERVED or (folder/'.standalone').exists():continue
        secret=private(pid)
        if secret and not human:continue
        published=folder/'published';analysis=_version(published/'analysis.json')
        ready=bool(analysis and (published/'reader.html').is_file())
        deck=ready and (published/'course.pptx').is_file()
        keys=(_version(manifest),_version(folder/'paper.json'),analysis,None if secret else _version(folder/'catalog.json'))
        row=_card(folder,secret,ready,deck,keys)
        item=dict(row,keywords=list(row['keywords']))
        if entry:item['has_pdf']=(folder/'source.pdf').is_file()
        else:
            for k in ('zh','journal','original_name','_origin'):item.pop(k,None)
        rows.append(item)
    return rows
def code(d):
    return d.get('short_code') or {'forty-2020':'FT26','nuth-2011':'NU11'}.get(d['id'],'P'+hashlib.sha256(d['id'].encode()).hexdigest()[:7].upper())

