"""Virtual directories, lightweight reading positions and a private, local topic index."""
from __future__ import annotations
import collections, contextlib, hashlib, json, os, re, subprocess, sys, threading, time, uuid
from pathlib import Path
from . import core, workspace as w, imports, storage

SCHEMA='''
CREATE TABLE IF NOT EXISTS shelves(id TEXT PRIMARY KEY,parent TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,seq INTEGER,shared INTEGER DEFAULT 0,UNIQUE(parent,kind,name));
CREATE TABLE IF NOT EXISTS ownership(folder TEXT NOT NULL,item TEXT NOT NULL,PRIMARY KEY(folder,item));
CREATE INDEX IF NOT EXISTS ownership_item ON ownership(item);
CREATE TABLE IF NOT EXISTS paper_colors(
    pid TEXT NOT NULL,slot INTEGER NOT NULL CHECK(slot BETWEEN 1 AND 9),
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),changed INTEGER NOT NULL,PRIMARY KEY(pid,slot)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS reading_marker(item TEXT PRIMARY KEY,payload TEXT NOT NULL,stamp INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS topic_inputs(pid TEXT PRIMARY KEY,rev TEXT NOT NULL,features TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS topic_cache(id INTEGER PRIMARY KEY,payload TEXT);
CREATE TABLE IF NOT EXISTS auxiliary_text(sha TEXT PRIMARY KEY,body TEXT NOT NULL);
'''
FOLDER_TABLES=('shelves','ownership','reading_marker','paper_colors')
TEXT=set('.md .markdown .txt .r .py .m .js .jsx .ts .tsx .cpp .cc .c .h .hpp .go .java .rs .cs .ps1 .sql .sh .json .jsonl .yaml .yml .ini .toml .vue .log .tex .css .csv .tsv .xml .bib .ris .ipynb'.split())

def kind(name):
    ext=Path(name).suffix.lower()
    if ext in {'.csv','.tsv','.xlsx','.xls','.json','.jsonl','.ods'}:return '数据'
    if ext in {'.md','.markdown','.txt','.docx','.doc','.pdf','.html','.htm','.rtf','.tex','.odt','.pptx','.ppt','.epub'}:return '文档'
    if ext in TEXT:return '代码'
    if ext in {'.jpg','.jpeg','.png','.gif','.webp','.avif','.bmp','.tif','.tiff','.heic'}:return '图片'
    return '其他'


def auxiliaries(q=''):
    seen=set();rows=[];q=q.casefold().strip()[:240]
    if not (imports._root()/'catalog.sqlite').exists():return []
    with imports._db() as c:
        hidden=imports._visibility(c)
        for r in c.execute("SELECT * FROM ingested WHERE paper='' AND sha!='' AND state IN ('saved','reused') ORDER BY seen DESC"):
            e=json.loads(r['payload']);sha=r['sha']
            if sha in seen or not imports._visible(r,e,hidden) or not re.fullmatch('[a-f0-9]{64}',sha):continue
            seen.add(sha);name=e.get('name') or e['title'];rows.append(dict(id=r['id'],key='d:'+sha,sha=sha,name=name,title=e['title'],source=r['source'],kind=kind(name),bytes=e.get('bytes'),time=r['seen']))
    if q:
        with w.db() as c:matched={x[0] for x in c.execute('SELECT sha FROM auxiliary_text WHERE instr(body,?)>0',(q,))}
        return [r for r in rows if q in (r['title']+' '+r['name']).casefold() or r['sha'] in matched]
    return rows


def index_aux(doc,name,sha):
    ext=Path(name).suffix.lower()
    try:
        if ext in TEXT:
            with core.bounded(imports._root(),'objects/'+sha).open('rb') as f:raw=f.read(750000)
            if raw.startswith((b'\xff\xfe',b'\xfe\xff')):body=raw.decode('utf16','ignore')
            else:
                try:body=raw.decode('utf-8-sig')
                except UnicodeError:body=raw.decode('gb18030','replace')
        elif ext in {'.docx','.pptx','.xlsx'}:body=imports.preview(doc)['text']
        else:return
        with w.db() as c:c.execute('INSERT OR IGNORE INTO auxiliary_text VALUES(?,?)',(sha,body.casefold()))
    except (OSError,ValueError,KeyError,PermissionError):return


def _item(key):
    if not isinstance(key,str):raise ValueError('无效资料')
    if key.startswith('d:'):
        if key not in {x['key'] for x in auxiliaries()}:raise ValueError('资料已不可用')
        return 'files'
    p=core.LIB/w.ident(key)
    if p.resolve()!=p or not (p/'ingestion.json').is_file() or (p/'.standalone').exists():raise PermissionError()
    return 'papers'


def _title(name):
    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or not name.isprintable():raise ValueError('请输入1至100字的文件夹名称')
    return name.strip()


def add_path(paths,key):
    typ=_item(key)
    with w.db() as c:
        for path in paths:
            parent=''
            for name in path:
                name=_title(str(name)[:100]);new=uuid.uuid4().hex
                c.execute('INSERT OR IGNORE INTO shelves VALUES(?,?,?,?,?,0)',(new,parent,name,typ,w.stamp()))
                parent=c.execute('SELECT id FROM shelves WHERE parent=? AND kind=? AND name=?',(parent,typ,name)).fetchone()[0]
            if parent:c.execute('INSERT OR IGNORE INTO ownership VALUES(?,?)',(parent,key))


def _color_masks(c, keys=None):
    query='SELECT pid,SUM(1 << (slot-1)) FROM paper_colors WHERE enabled=1'
    if keys is not None:
        query+=' AND pid IN (SELECT value FROM json_each(?))'
    return dict(c.execute(query+' GROUP BY pid', (w.enc(keys),) if keys is not None else ()))


# Private per-library preference. Do not copy user-entered names to the public
# collections API or to the global appearance snapshot shared by different libraries.
_COLOR_NAMES='paperstudio.color-names.1'


def _color_names(c, change=None):
    library=storage.library_id()
    if change is not None:c.execute('BEGIN IMMEDIATE')
    row=c.execute('SELECT payload,stamp FROM reading36_prefs WHERE library=? AND name=?',
                  (library,_COLOR_NAMES)).fetchone()
    revision=row[1] if row else 0
    if change is None:
        names=json.loads(row[0]) if row else ['']*9
    else:
        if change.get('library')!=library or change.get('revision')!=revision:
            raise ValueError('标签已在其他窗口更改，请重新打开设置。')
        names=change.get('names')
        if not isinstance(names,list) or len(names)!=9 or not all(
                isinstance(s,str) and len(s)<=24 and s.isprintable() for s in names):
            raise ValueError('请输入九个标签名称，每个最多24个字符，可留空。')
        names=[s.strip() for s in names]
        revision=max(revision+1,w.stamp())
        c.execute('INSERT OR REPLACE INTO reading36_prefs VALUES(?,?,?,?)',
                  (library,_COLOR_NAMES,w.enc(names),revision))
    return dict(names=names,revision=revision,library=library)


def _paint(c,d):
    # Resolve toggles inside the write transaction, not against a possibly stale UI mask.
    raw=d.get('items');slot=d.get('slot')
    if not isinstance(raw,list) or not 1<=len(raw)<=5000 or any(not isinstance(i,str) for i in raw):
        raise ValueError('请选择需要标记的论文')
    if type(slot)!=int or not 1<=slot<=9:raise ValueError('请选择1至9号颜色')
    keys=list(dict.fromkeys(raw))
    for pid in keys:
        if pid.startswith('d:') or _item(pid)!='papers':raise ValueError('仅支持论文颜色标签')
    c.execute('BEGIN IMMEDIATE')
    before=_color_masks(c,keys);bit=1 << (slot-1)
    enabled=not all(before.get(k,0)&bit for k in keys)
    # A missing dot is a dated removal, so another device cannot silently restore it.
    c.executemany("""INSERT INTO paper_colors VALUES(?,?,?,?) ON CONFLICT(pid,slot)
        DO UPDATE SET enabled=excluded.enabled,changed=MAX(paper_colors.changed+1,excluded.changed)
        WHERE paper_colors.enabled<>excluded.enabled""",[(pid,slot,int(enabled),w.stamp()) for pid in keys])
    result=_color_masks(c,keys)
    return dict(colors={k:result.get(k,0) for k in keys},slot=slot,enabled=enabled)


def folders(d,human=True):
    import sqlite3
    op=d.get('action','list');fid=d.get('id','');parent=d.get('parent','');kind_=d.get('kind','papers')
    if not human and op!='list':raise PermissionError()
    if kind_ not in ('files','papers'):raise ValueError('未知资料类别')
    with w.db() as c:
        if op=='color':return _paint(c,d)
        if op=='color-names':return _color_names(c)
        if op=='set-color-names':return _color_names(c,d)
        if op=='colors':return {'colors':_color_masks(c),'labels':_color_names(c)}
        existing={r['id']:dict(r) for r in c.execute('SELECT * FROM shelves ORDER BY seq,name')}
        if op=='list':
            items=[v for v in existing.values() if human or v['shared']]
            if not human:return dict(items=[dict(id=v['id'],name=v['name'],kind=v['kind']) for v in items])
            return dict(items=items,colors=_color_masks(c),labels=_color_names(c),links=[list(r) for r in c.execute('SELECT folder,item FROM ownership')],positions={r[0]:dict(json.loads(r[1]),time=r[2]) for r in c.execute('SELECT * FROM reading_marker')})
        if op=='position':
            key=d.get('paper');_item(key);anchor=str(d['anchor'])[:160];ratio=max(0,min(1,float(d['percent'])))
            payload=dict(anchor=anchor,percent=ratio,title=str(d.get('title',''))[:100],offset=float(d.get('offset',0)),format='html')
            c.execute('INSERT OR REPLACE INTO reading_marker VALUES(?,?,?)',(key,w.enc(payload),w.stamp()));return {'ok':True}
        if op!='create' and fid not in existing:raise ValueError('文件夹已不存在')
        if op!='create':kind_=existing[fid]['kind']
        if parent and (parent not in existing or existing[parent]['kind']!=kind_):raise ValueError('不能混放论文和其他资料')
        try:
            if op=='create':
                fid=uuid.uuid4().hex;c.execute('INSERT INTO shelves VALUES(?,?,?,?,?,0)',(fid,parent,_title(d['name']),kind_,w.stamp()))
            elif op=='rename':c.execute('UPDATE shelves SET name=? WHERE id=?',(_title(d['name']),fid))
            elif op=='share':c.execute('UPDATE shelves SET shared=? WHERE id=?',(int(d.get('enabled') is True),fid))
            elif op=='move':
                cursor=parent;visited={fid}
                while cursor:
                    if cursor in visited:raise ValueError('不能移至自身或子文件夹中')
                    visited.add(cursor);cursor=existing[cursor]['parent']
                seq=[v['id'] for v in existing.values() if v['kind']==kind_ and v['parent']==parent and v['id']!=fid];before=d.get('before')
                seq.insert(seq.index(before) if before in seq else len(seq),fid)
                c.executemany('UPDATE shelves SET parent=?,seq=? WHERE id=?',[(parent,i,key) for i,key in enumerate(seq)])
            elif op=='delete':
                c.execute('DELETE FROM ownership WHERE folder=?',(fid,));c.execute('DELETE FROM shelves WHERE id=?',(fid,))
                dest=existing[fid]['parent']
                for v in existing.values():
                    if v['parent']!=fid:continue
                    name=v['name'];i=1
                    while c.execute('SELECT 1 FROM shelves WHERE parent=? AND kind=? AND name=?',(dest,kind_,name)).fetchone():i+=1;name=v['name'][:92]+f' ({i})'
                    c.execute('UPDATE shelves SET parent=?,name=? WHERE id=?',(dest,name,v['id']))
            elif op in ('add','transfer','remove'):
                keys=d.get('items');src=d.get('from','')
                if not isinstance(keys,list) or not 1<=len(keys)<=5000:raise ValueError('请选择资料')
                available={x['key'] for x in auxiliaries()} if kind_=='files' else None
                for key in dict.fromkeys(keys):
                    if (key not in available if available is not None else _item(key)!=kind_):raise ValueError('分类范围不符')
                    if op=='remove':c.execute('DELETE FROM ownership WHERE folder=? AND item=?',(fid,key));continue
                    if op=='transfer':
                        if src:c.execute('DELETE FROM ownership WHERE item=? AND folder=?',(key,src))
                        else:c.execute('DELETE FROM ownership WHERE item=?',(key,))
                    c.execute('INSERT OR IGNORE INTO ownership VALUES(?,?)',(fid,key))
            else:raise ValueError('未知文件夹操作')
        except sqlite3.IntegrityError:raise ValueError('同一级已有同名文件夹') from None
        return {'id':fid}


_lock=threading.Lock();_dirty=True;_busy=False;_status='';_last=0;_child=None

def invalidate():
    global _dirty
    with _lock:_dirty=True


def schedule(force=False):
    global _busy,_dirty,_last
    with _lock:
        if force:_dirty=True
        if not _busy and (_dirty or time.monotonic()-_last>90):
            _busy=True;_dirty=False;_last=time.monotonic();threading.Thread(target=_build,daemon=True,name='paper-topics').start()


def _features():
    from .terms import identity_key
    with w.db() as c:
        old={r[0]:(r[1],r[2]) for r in c.execute('SELECT * FROM topic_inputs')}
    current={};changed=[];corpus={}
    for f in core.LIB.glob('*/ingestion.json'):
        pid=f.parent.name
        if not core.ID.fullmatch(pid) or pid in core.RESERVED or w.private(pid) or (f.parent/'.standalone').exists():continue
        file=f.parent/'published/analysis.json'
        if not file.is_file():file=f.parent/'paper.json'
        rev=str(('sense-2',w._version(file),w._version(f.parent/'catalog.json'),w._version(f)))
        if old.get(pid,(None,))[0]==rev:feat=json.loads(old[pid][1])
        else:
            d=core.read(file);meta=w.catalog_info(f.parent,False);terms=d.get('terms',[])
            concepts={};methods=[]
            for t in terms:
                key=identity_key(pid,t) if t.get('id') else ''
                nm=t.get('name','').strip();en=t.get('en','').strip().casefold()
                if key and not key.startswith('source:'):concepts[key]=nm or en
                if t.get('formula') or t.get('importance')=='core':methods.append(nm)
            titles=[meta.get('title_zh'),meta.get('title'),d.get('title_zh'),d.get('title')]
            labels=[*meta.get('keywords',[]),*d.get('keywords',[]),*[t.get('name') for t in terms]]
            feat=[concepts,' '.join(str(t) for t in [*titles,*titles,*labels,meta.get('summary'),d.get('overview',{}).get('lead')] if t)[:4600],list(dict.fromkeys([v for v in [*methods,*d.get('methods',[]),*d.get('datasets',[])] if isinstance(v,str) and v])),[str(r.get('doi') or r.get('original') or '')[:220].casefold() for r in d.get('references',[]) if r.get('doi') or r.get('original')],labels[:120]]
            changed.append((pid,rev,w.enc(feat)))
        current[pid]=rev;corpus[pid]=feat
    with w.db() as c:
        for pid in old.keys()-current.keys():c.execute('DELETE FROM topic_inputs WHERE pid=?',(pid,))
        c.executemany('INSERT OR REPLACE INTO topic_inputs VALUES(?,?,?)',[r for r in changed if not w.private(r[0])])
    return corpus, bool(changed or old.keys()!=current.keys())


def _build():
    global _busy,_status,_child
    try:
        corpus,changed=_features()
        with w.db() as c:old=c.execute('SELECT payload FROM topic_cache WHERE id=1').fetchone()
        if old and not changed and json.loads(old[0]).get('method')==2 and set(json.loads(old[0]).get('indexed',[]))==set(corpus):return
        result=dict(method=2,items=[],related={},indexed=list(corpus))
        if len(corpus)>=2:
            from .notebook import runtime
            py,pkgs=runtime();args=[str(py),'-I','-B','-X','utf8','-c',(core.ROOT/'paperstudio/topic_worker.py').read_text('utf8'),str(pkgs)]
            env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','TEMP','TMP','SYSTEMDRIVE','COMSPEC')}
            env.update(OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
            _child=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))
            try:out,_=_child.communicate(w.enc([corpus,json.loads(old[0]) if old else {}]).encode(),timeout=300)
            except subprocess.TimeoutExpired:_child.kill();_child.wait();raise ValueError('计算超时')
            if _child.returncode:raise ValueError('主题索引未完成')
            result=json.loads(out)
        with w.db() as c:
            if any(w.private(key) or (core.LIB/key/'.standalone').exists() for key in corpus):return
            c.execute('INSERT OR REPLACE INTO topic_cache VALUES(1,?)',(w.enc(result),));_status=''
    except Exception as exc:_status='主题索引暂不可用，可重新整理。'+type(exc).__name__
    finally:
        _child=None
        with _lock:_busy=False


def topics(d=None):
    if not (d or {}).get('readonly'):schedule((d or {}).get('refresh') is True)
    with w.db() as c:row=c.execute('SELECT payload FROM topic_cache WHERE id=1').fetchone()
    result=json.loads(row[0]) if row else dict(items=[],related={})
    if any(w.private(p) or (core.LIB/p/'.standalone').exists() or not (core.LIB/p/'ingestion.json').is_file() for p in result.pop('indexed',[])):result=dict(items=[],related={})
    return dict(items=result['items'],related=result['related'],busy=_busy,message=_status)


def shutdown():
    if _child and _child.poll() is None:_child.terminate()
