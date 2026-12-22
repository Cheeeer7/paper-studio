"""Source-bound local reading positions. Only the trusted, human-facing API calls this module."""
from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import uuid

from . import core, storage, workspace as w

SCHEMA='''
CREATE TABLE IF NOT EXISTS reading36(
 library TEXT NOT NULL,kind TEXT NOT NULL,item TEXT NOT NULL,source TEXT NOT NULL,format TEXT NOT NULL,
 payload TEXT NOT NULL,stamp INTEGER NOT NULL,PRIMARY KEY(library,kind,item,source,format)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reading36_prefs(
 library TEXT NOT NULL,name TEXT NOT NULL,payload TEXT NOT NULL,stamp INTEGER NOT NULL,
 PRIMARY KEY(library,name)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reading36_opened(
 library TEXT NOT NULL,kind TEXT NOT NULL,item TEXT NOT NULL,source TEXT NOT NULL,stamp INTEGER NOT NULL,
 PRIMARY KEY(library,kind,item,source)) WITHOUT ROWID;
'''
RESTORE_TABLES=[('reading36',7),('reading36_prefs',4),('reading36_opened',5)]
DOC_FORMAT={'pdf','line','page','block'}
PREF=re.compile(r'(?:compare|ps\.(?:layout|motion|fx36|defaultMode|story_map|spread)|paper-studio\.reading\.3|paperstudio\.appearance\.1|ps32\.split\.[a-z0-9._-]{1,72}|ps\.dir\.[a-f0-9]{32}|paperstudio\.deskmode\.[a-z0-9_-]{1,80})\Z')
SHA=re.compile('[a-f0-9]{64}\\Z')


def _origin(kind,item):
    if kind=='paper':
        base=core.LIB/w.ident(item)
        manifest=base/'ingestion.json'
        if (base/'.standalone').exists() or manifest.resolve()!=manifest:raise PermissionError()
        entry=core.read(manifest)
        if entry.get('id')!=item:raise ValueError('文献标识不符')
        source=entry['sha256']
    elif kind=='entry':
        from .entries import file_info
        source=file_info(item,False)[0].name
    elif kind=='file' and SHA.fullmatch(item):
        from . import imports
        with imports._db() as c:
            row=c.execute('SELECT * FROM ingested WHERE id=?',(item,)).fetchone()
            if not row or not imports._visible(row,json.loads(row['payload']),imports._visibility(c)):raise PermissionError()
            source=row['sha']
    else:raise ValueError('资料编号无效')
    if not isinstance(source,str) or not SHA.fullmatch(source):raise ValueError('原件指纹无效')
    return source


def _num(v,lo,hi):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('位置数值越界')
    return v


def _position(fmt,values):
    if not isinstance(values,dict):raise ValueError('无效阅读位置')
    anchor=values.get('anchor','')
    if fmt=='html':pattern=r'[a-zA-Z0-9][a-zA-Z0-9_.:\-]{0,159}'
    elif fmt=='course':pattern=r'slide-[1-9]\d{0,6}'
    elif fmt in DOC_FORMAT:pattern=('page' if fmt=='pdf' else fmt)+r'=[1-9]\d{0,9}'
    else:raise ValueError('无效阅读格式')
    if not isinstance(anchor,str) or not re.fullmatch(pattern,anchor):raise ValueError('无效阅读锚点')
    out=dict(anchor=anchor,offset=_num(values.get('offset',0),-100000,100000),percent=_num(values.get('percent',0),0,1),
             title=str(values.get('title',''))[:160],format=fmt)
    if fmt=='course':
        out.update(step=int(_num(values.get('step',0),0,10000)),expanded=bool(values.get('expanded',False)))
    if fmt in DOC_FORMAT:
        out.update(zoom=_num(values.get('zoom',1),.01,100),fit=values.get('fit','page-width') in ('page-width',True),
                   x=_num(values.get('x',0),0,100000),spread=bool(values.get('spread')),rotation=values.get('rotation') if values.get('rotation') in (90,180,270) else 0)
        if 'fraction' in values:out['fraction']=_num(values['fraction'],-10,10)
    return out


def _stamp(value):
    return int(_num(value,1,w.stamp()+60_000))


def _from_legacy(c,kind,item,source,fmt):
    if kind=='paper' and fmt=='html':
        yield from c.execute('SELECT payload,stamp FROM reading_marker WHERE item=?',(item,))
        yield from c.execute("SELECT payload,updated FROM records WHERE pid=? AND k='last' AND deleted=0",(item,))
    elif kind=='paper' and fmt=='course':
        for raw,stamp in c.execute("SELECT payload,updated FROM records WHERE pid=? AND k='course' AND deleted=0",(item,)):
            try:value=json.loads(raw)
            except (TypeError,ValueError):continue
            if isinstance(value,dict) and type(value.get('page'))==int:
                yield w.enc(dict(anchor='slide-'+str(value['page']),step=value.get('step',0),expanded=value.get('expanded',False))),stamp
    elif fmt in DOC_FORMAT and c.execute("SELECT 1 FROM sqlite_master WHERE name='docview_state'").fetchone():
        yield from c.execute('SELECT position,updated FROM docview_state WHERE kind=? AND id=?',(kind,item))


def _resolve(c,kind,item,source,fmt):
    lib=storage.library_id()
    entry=c.execute('SELECT payload,stamp FROM reading36 WHERE library=? AND kind=? AND item=? AND source=? AND format=?',
                    (lib,kind,item,source,fmt)).fetchone()
    best=entry
    # Never rebind an old cursor to a different PDF merely because an external ID was reused.
    if not c.execute('SELECT 1 FROM reading36 WHERE library=? AND kind=? AND item=? AND source!=? AND format=? LIMIT 1',
                     (lib,kind,item,source,fmt)).fetchone():
        for raw,stamp in _from_legacy(c,kind,item,source,fmt):
            if best and best[1]>=stamp:continue
            try:
                val=_position(fmt,json.loads(raw));_stamp(stamp)
            except (ValueError,TypeError):continue
            best=(w.enc(val),stamp)
    if not best:return None
    if not entry or best[1]>entry[1]:
        c.execute('INSERT OR REPLACE INTO reading36 VALUES(?,?,?,?,?,?,?)',(lib,kind,item,source,fmt,*best))
    return dict(json.loads(best[0]),time=best[1],source=source)


def _put(c,kind,item,source,fmt,val,stamp):
    body=_position(fmt,val);payload=w.enc(body);lib=storage.library_id()
    if kind=='paper' and fmt not in ('html','course','pdf'):raise ValueError('该原件不支持此定位格式')
    if kind!='paper' and fmt not in DOC_FORMAT:raise ValueError('资料定位格式不符')
    current=_resolve(c,kind,item,source,fmt)
    if current and current['time']>=stamp:return current
    c.execute('INSERT OR REPLACE INTO reading36 VALUES(?,?,?,?,?,?,?)',(lib,kind,item,source,fmt,payload,stamp))
    # Compatibility projections for read-only APIs and replica protocol v1.
    if fmt=='html':
        c.execute('INSERT OR REPLACE INTO reading_marker VALUES(?,?,?)',(item,payload,stamp))
    elif fmt in DOC_FORMAT:
        c.execute('INSERT OR REPLACE INTO docview_state VALUES(?,?,?,?)',(kind,item,payload,stamp))
    return dict(body,time=stamp,source=source)


def viewer_state(c,kind,item,source=None):
    source=source or _origin(kind,item)
    row=c.execute('SELECT position FROM docview_state WHERE kind=? AND id=?',(kind,item)).fetchone()
    if not row:return None
    try:data=json.loads(row[0])
    except (ValueError,TypeError):return None
    if not isinstance(data,dict):return None
    fmt='pdf' if kind=='paper' else str(data.get('anchor','')).partition('=')[0]
    return _resolve(c,kind,item,source,fmt) if fmt in DOC_FORMAT else None


def viewer_write(c,kind,item,d):
    source=_origin(kind,item)
    if d.get('source') and d['source']!=source:raise ValueError('原件已更换，未覆盖阅读位置')
    if d.get('library') and d['library']!=storage.library_id():raise ValueError('资料库已切换')
    fmt='pdf' if kind=='paper' else str(d.get('anchor','')).partition('=')[0]
    return _put(c,kind,item,source,fmt,d,_stamp(d.get('time',w.stamp())))


def reader_session(pid):
    with w.db() as c:
        source=_origin('paper',pid)
        return {'library':storage.library_id(),'fingerprint':source,
                'reading':{fmt:_resolve(c,'paper',pid,source,fmt) for fmt in ('html','course')}}


def _prefs(c):
    return {r[0]:json.loads(r[1]) for r in c.execute('SELECT name,payload FROM reading36_prefs WHERE library=?',(storage.library_id(),)) if PREF.fullmatch(r[0])}


def _list(c):
    lib=storage.library_id();out={};opened=[]
    # Opening is not a cursor write: delayed scroll/close callbacks must never
    # move an older document above the one the reader deliberately opened.
    recent={(k,p,s):stamp for k,p,s,stamp in c.execute(
        'SELECT kind,item,source,stamp FROM reading36_opened WHERE library=?',(lib,))}
    items={r[0] for r in c.execute("SELECT item FROM reading36 WHERE library=? AND kind='paper' UNION SELECT item FROM reading_marker UNION SELECT pid FROM records WHERE k IN ('last','course') AND deleted=0 UNION SELECT id FROM docview_state WHERE kind='paper'",(lib,))}
    for kind,pid,src in recent:
        if kind=='paper':items.add(pid)
    for item in items:
        try:source=_origin('paper',item)
        except (ValueError,OSError,KeyError,TypeError):continue
        stamp=recent.get(('paper',item,source))
        if stamp:opened.append(dict(kind='paper',paper=item,source=source,time=stamp))
        values={}
        for fmt in ('html','pdf','course'):
            r=_resolve(c,'paper',item,source,fmt)
            if r:values[fmt]=r
        if values:out[item]=values
    if any(k=='file' for k,_,_ in recent):
        from .organizer import auxiliaries
        for doc in auxiliaries():
            stamp=recent.get(('file',doc['id'],doc['sha']))
            if stamp:opened.append(dict(kind='file',paper=doc['id'],source=doc['sha'],time=stamp))
    return dict(library=lib,positions=out,opened=opened,prefs=_prefs(c),offline=False)


def _validate(d):
    mode=d.get('action')
    lib=storage.library_id()
    if lib!=d.get('library'):raise ValueError('资料库已切换，请重新打开')
    if mode=='pref':
        k=d.get('name','');v=d.get('value')
        if not isinstance(k,str) or not PREF.fullmatch(k):raise ValueError('不支持此阅读偏好')
        if k=='compare':_num(v,.25,.75)
        elif not isinstance(v,str) or len(v)>4096:raise ValueError('偏好值过长或格式不符')
        return dict(action='pref',library=lib,name=k,value=v,time=_stamp(d.get('time',w.stamp())))
    if mode not in ('save','open'):raise ValueError('未知进度操作')
    item=d.get('paper');kind=d.get('kind','paper');source=d.get('source','');fmt=d.get('format')
    if kind=='paper':w.ident(item)
    elif kind not in ('file','entry') or not isinstance(item,str) or not SHA.fullmatch(item):raise ValueError('资料无效')
    if not isinstance(source,str) or not SHA.fullmatch(source):raise ValueError('原件指纹无效')
    if mode=='open':
        if kind not in ('paper','file'):raise ValueError('无效书架条目')
        return dict(action='open',library=lib,paper=item,source=source,kind=kind,time=_stamp(d.get('time',w.stamp())))
    return dict(action='save',library=lib,paper=item,source=source,kind=kind,format=fmt,position=_position(fmt,d['position']),time=_stamp(d.get('time',w.stamp())))


def _apply(c,d):
    if d['action']=='pref':
        c.execute('''INSERT INTO reading36_prefs VALUES(?,?,?,?) ON CONFLICT(library,name) DO UPDATE SET
          payload=excluded.payload,stamp=excluded.stamp WHERE excluded.stamp>reading36_prefs.stamp''',
                  (d['library'],d['name'],w.enc(d['value']),d['time']))
        return {'saved':True}
    pid=d['paper'];src=_origin(d['kind'],pid)
    if d['source']!=src:raise ValueError('原件已更换，未覆盖阅读位置')
    if d['action']=='open':
        change=c.execute('''INSERT INTO reading36_opened VALUES(?,?,?,?,?)
            ON CONFLICT(library,kind,item,source) DO UPDATE SET stamp=excluded.stamp
            WHERE excluded.stamp>reading36_opened.stamp''',(d['library'],d['kind'],pid,src,d['time']))
        return dict(saved=bool(change.rowcount))
    loc=_put(c,d['kind'],pid,src,d['format'],d['position'],d['time'])
    return dict(position=loc,saved=loc['time']==d['time'])


def _pending():return storage.LOCAL/'Pending'/storage.library_id()


def _queue(d):
    # When a removable library is disconnected, retain only the last position in
    # the user's OS vault. Do not copy document content, notes, API keys or paths.
    from .bridge import dpapi
    from hashlib import sha256
    folder=_pending();folder.mkdir(parents=True,exist_ok=True);storage._plain(folder)
    key=sha256(w.enc([d.get(k) for k in ('action','kind','paper','source','format','name')]).encode()).hexdigest()
    path=folder/(key+'.pending');storage._plain(path)
    with storage.FileLock(str(folder)+'.lock',timeout=4):
        if path.is_file():
            older=json.loads(dpapi(path.read_bytes(),protect=False))
            if older['time']>d['time']:return {'queued':True}
        stage=path.with_name(uuid.uuid4().hex+'.tmp')
        try:
            if 'position' in d:d['position']['title']=''
            with stage.open('xb') as f:f.write(dpapi(w.enc(d).encode('utf8'),protect=True));f.flush();os.fsync(f.fileno())
            os.replace(stage,path)
        finally:stage.unlink(missing_ok=True)
    return {'queued':True}


def replay():
    from .bridge import dpapi
    folder=_pending();count=0
    if not folder.is_dir() or not storage.available():return 0
    storage._plain(folder)
    with storage.FileLock(str(folder)+'.lock',timeout=4):
        for path in folder.glob('*.pending'):
            if not re.fullmatch('[a-f0-9]{64}\\.pending',path.name):continue
            try:
                storage._plain(path)
                if path.stat().st_size>64000:continue
                d=_validate(json.loads(dpapi(path.read_bytes(),protect=False)))
                with w.db() as c:_apply(c,d)
                path.unlink();count+=1
            except (ValueError,KeyError,TypeError,OSError,sqlite3.Error):continue
    return count


def handle(d):
    if not isinstance(d,dict):raise ValueError('无效阅读请求')
    action=d.get('action','list')
    if action=='list':
        if not storage.available():return dict(library=storage.library_id(),positions={},prefs={},offline=True)
        replay()
        with w.db() as c:
            from .docview import SQL
            c.executescript(SQL)
            return _list(c)
    if action=='replay':return dict(replayed=replay(),pending=any(_pending().glob('*.pending')))
    item=_validate(d)
    if storage.stale():raise ValueError('资料库已更改，未向新库写入')
    if not storage.available():return _queue(item)
    try:
        with w.db() as c:
            if item['action']=='save' and item['format'] in DOC_FORMAT:
                from .docview import SQL
                c.executescript(SQL)
            return _apply(c,item)
    except (sqlite3.OperationalError,storage.Timeout,OSError) as exc:
        if isinstance(exc,PermissionError):raise
        return _queue(item)
