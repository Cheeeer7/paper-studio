"""Human-only library projection. Publication, job checkpoints and user annotations stay independent."""
import json, os, re, shutil, tempfile
from pathlib import Path
from urllib.parse import urlsplit
from . import core, workspace as w, imports, storage

SCHEMA='''
CREATE TABLE IF NOT EXISTS entry_edits(pid TEXT, source TEXT, rev INTEGER, fields TEXT NOT NULL, PRIMARY KEY(pid,source));
CREATE TABLE IF NOT EXISTS entry_links(pid TEXT, source TEXT, id TEXT PRIMARY KEY, kind TEXT, name TEXT, target TEXT, digest TEXT, bytes INTEGER, added INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS entry_link_identity ON entry_links(pid,source,digest);
'''
LIMITS={'zh':1200,'en':1600,'authors':6000,'journal':600,'year':4,'doi':300,'lead':12000,'keywords':3000}
ARCHIVES={'.zip','.rar','.7z','.gz','.tar','.bz2','.xz','.tgz','.zst'}


def origin(pid):
    storage.ensure_current()
    folder=core.LIB/w.ident(pid)
    if folder.resolve()!=folder or (folder/'.standalone').exists():raise PermissionError()
    manifest=folder/'ingestion.json'
    if manifest.resolve()!=manifest or not manifest.is_file():raise ValueError('未找到文献条目')
    info=core.read(manifest)
    if info.get('id')!=pid:raise ValueError('文献与原件不对应')
    return info['sha256']


def _url(raw):
    if not isinstance(raw,str) or not raw or len(raw)>4096 or re.search(r'[\s\\\x00-\x1f\x7f]',raw):raise ValueError('请输入完整的网页地址')
    u=urlsplit(raw)
    if u.scheme not in ('https','http') or not u.hostname or u.username is not None or u.password is not None or u.port==0:
        raise ValueError('仅支持不含登录信息的HTTP或HTTPS网页')
    return raw


def _fields(values):
    if not isinstance(values,dict) or set(values)-LIMITS.keys():raise ValueError('未知题录字段')
    out={}
    for k,v in values.items():
        if not isinstance(v,str) or len(v)>LIMITS[k] or '\x00' in v:raise ValueError('请检查题录字段长度')
        v=v.strip()
        if k=='year' and v and not re.fullmatch('[0-9]{4}',v):raise ValueError('年份请填写四位数字')
        if k=='doi':v=re.sub(r'^https?://(?:dx\.)?doi\.org/','',v,flags=re.I)
        if k=='keywords':v=list(dict.fromkeys(x.strip() for x in re.split(r'[;,；，\n]',v) if x.strip()))
        out[k]=v
    return out


def _related(papers,detail=False):
    """Use actual Zotero parent IDs, not title resemblance or a DOI shared across versions."""
    if not (imports._root()/'catalog.sqlite').is_file():return
    with imports._db() as c:
        hidden=imports._visibility(c)
        ids=w.enc(list(papers))
        parents={}
        for r in c.execute('SELECT * FROM ingested WHERE paper IN (SELECT value FROM json_each(?)) ORDER BY seen DESC',(ids,)):
            p=papers[r['paper']];e=json.loads(r['payload'])
            if p['secret'] or r['sha']!=p['_origin'] or (r['scope'],e.get('parent',r['original'])) in hidden:continue
            meta=e.get('meta') or {}
            p['journal']=p['journal'] or meta.get('publicationTitle') or meta.get('proceedingsTitle') or ''
            for k in ('doi','year','authors'):
                if not p[k] and e.get(k):p[k]=str(e[k])
            if not p['lead'] and meta.get('abstractNote'):p['lead']=str(meta['abstractNote'])[:12000]
            if e.get('parent') and r['source']=='zotero':parents.setdefault((r['scope'],e['parent']),[]).append(p)
            if detail and e.get('url'):
                try:url=_url(e['url'])
                except ValueError:continue
                p['_related'][url]=dict(kind='url',name=_url_name(url),url=url,origin='来源网页')
        if not detail or not parents:return
        for r in c.execute("SELECT * FROM ingested WHERE paper='' AND source='zotero' AND scope IN (SELECT value FROM json_each(?)) ORDER BY seen DESC",(w.enc(list({k[0] for k in parents})),)):
            e=json.loads(r['payload']);targets=parents.get((r['scope'],e.get('parent')))
            if not targets or not imports._visible(r,e,hidden):continue
            name=e.get('name') or e['title']
            if r['sha'] and r['state'] in ('saved','reused'):
                for p in targets:p['_related'][r['sha']]=dict(kind='material',id=r['id'],name=name,bytes=e.get('bytes'),origin='Zotero')
            elif e.get('url'):
                try:url=_url(e['url'])
                except ValueError:continue
                for p in targets:p['_related'][url]=dict(kind='url',name=name,url=url,origin='Zotero')


def _url_name(url):return urlsplit(url).hostname


def catalog(ids=None,detail=False):
    with w.GUARD,w.db() as c:
        rows=w.catalog(True,only=ids,entry=True);papers={p['id']:p for p in rows}
        for p in rows:
            p.update(rev=0,job=None,_related={},extra_count=0)
        if not rows:return rows
        params=(w.enc(list(papers)),)
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='study_jobs'").fetchone():
            # Only the successful, source-bound first page contributes bibliographic fields.
            for r in c.execute('''SELECT j.pid,j.source,j.run,j.state,j.mode,j.done,j.total,j.changed,
                EXISTS(SELECT 1 FROM study_pages WHERE pid=j.pid) AS report,
                CASE WHEN json_valid(s.data) THEN json_extract(s.data,'$.meta') END AS meta,
                CASE WHEN json_valid(s.data) THEN json_extract(s.data,'$.summary') END AS summary
                FROM study_jobs j LEFT JOIN study_pages s ON s.pid=j.pid AND s.n=1
                WHERE j.pid IN (SELECT value FROM json_each(?))''',params):
                p=papers[r['pid']]
                if p['secret'] or p['_origin']!=r['source']:continue
                p['job']={k:r[k] for k in ('pid','state','mode','done','total','changed','report')}
                if r['state']!='done':
                    from . import jobs
                    worker=jobs.ACTIVE.get(r['pid']) if r['state']=='running' else None
                    if worker and (worker.job['run']!=r['run'] or worker.job['source']!=r['source']):worker=None
                    p['job'].update(jobs.page_progress(c,r,worker,worker.activity if worker else None,p['completed']))
                if not isinstance(r['meta'],str) or not r['meta'].startswith('{') or (p['published'] and p['zh']):continue
                meta=json.loads(r['meta'])
                if not isinstance(meta,dict):continue
                for key,field in [('zh','title_zh'),('en','title'),('year','year'),('authors','authors'),('doi','doi'),('journal','journal')]:
                    if meta.get(field) and (not p['published'] or not p[key]):p[key]=str(meta[field]).strip()
                tags=meta.get('keywords')
                if isinstance(tags,list):p['keywords']=list(dict.fromkeys(t for t in [*tags,*p['keywords']] if isinstance(t,str)))
                if not p['lead'] and isinstance(r['summary'],str):p['lead']=r['summary'];p['lead_source']='第1页摘要'
        _related(papers,detail)
        for r in c.execute('SELECT * FROM entry_edits WHERE pid IN (SELECT value FROM json_each(?))',params):
            p=papers[r['pid']]
            if r['source']==p['_origin']:
                edits=json.loads(r['fields']);p.update(edits,rev=r['rev'])
                if 'lead' in edits:p['lead_source']='摘要'
        if detail:
            for r in c.execute('SELECT * FROM entry_links WHERE pid IN (SELECT value FROM json_each(?)) ORDER BY added',params):
                p=papers[r['pid']]
                if r['source']!=p['_origin']:continue
                a=dict(id=r['id'],kind=r['kind'],name=r['name'],bytes=r['bytes'],removable=True)
                if r['kind']=='url':a['url']=_url(r['target'])
                elif r['kind']=='material':
                    try:_material(r['target'],r['digest']);a['doc']=r['target']
                    except (OSError,ValueError,PermissionError):a.update(name='已失效或受保护的资料',unavailable=True)
                p['_related'][r['target'] if r['kind']=='url' else r['digest']]=a
        else:
            for r in c.execute('SELECT pid,source,count(*) AS n FROM entry_links WHERE pid IN (SELECT value FROM json_each(?)) GROUP BY pid,source',params):
                p=papers[r['pid']]
                if p['_origin']==r['source']:p['extra_count']=r['n']
        for p in rows:
            p['title']=p['zh'] or p['en'] or Path(p['original_name']).stem or p['id']
            p['preferred']='reader' if p['published'] else 'pdf' if p['has_pdf'] else 'text'
            linked=list(p.pop('_related').values());p['source_sha256']=p.pop('_origin')
            if detail:p.update(attachments=linked,extra_count=len(linked))
        return rows


def _material(doc,digest=None):
    with imports._db() as c:
        r=c.execute("SELECT * FROM ingested WHERE id=? AND paper='' AND sha!='' AND state IN ('saved','reused')",(doc,)).fetchone()
        if not r or (digest and digest!=r['sha']):raise ValueError('资料不可用')
        e=json.loads(r['payload'])
        if not imports._visible(r,e,imports._visibility(c)):raise PermissionError()
        return r['sha'],e.get('name') or e['title'],e.get('bytes')


def _insert(c,pid,source,kind,name,target,digest,size=None):
    if digest==source:raise ValueError('这份文件已经是该文献的原件')
    aid=imports._finger('entry',pid,source,digest)
    c.execute('INSERT OR IGNORE INTO entry_links VALUES(?,?,?,?,?,?,?,?,?)',(pid,source,aid,kind,name,target,digest,size,w.stamp()))
    return dict(id=aid,reused=not c.execute('SELECT changes()').fetchone()[0])


def upload(pid,path,name):
    name=imports._name(name)
    if Path(name).suffix.lower() not in imports.ALLOWED|ARCHIVES:raise ValueError('不支持此附件类型')
    digest=core.digest(path)
    with w.GUARD,w.db() as c:
        source=origin(pid)
        if digest==source:raise ValueError('这份文件已经是该文献的原件')
        if imports._protected(imports._paper_map().get(digest)):raise PermissionError()
        # No ingested row: a private attachment is never a top-level import, AI input or sync candidate.
        root=imports._root()/'objects';root.mkdir(parents=True,exist_ok=True);storage._plain(root)
        dest=root/digest
        if dest.exists():
            if dest.resolve()!=dest or core.digest(dest)!=digest:raise ValueError('已存附件校验失败')
        else:
            fd,tmp=tempfile.mkstemp(dir=root,prefix='.attachment-');os.close(fd)
            try:
                shutil.copyfile(path,tmp)
                if core.digest(tmp)!=digest:raise ValueError('附件复制校验失败')
                os.replace(tmp,dest)
            finally:Path(tmp).unlink(missing_ok=True)
        return _insert(c,pid,source,'file',name,'',digest,dest.stat().st_size)


def file_info(aid,verify=True):
    if not isinstance(aid,str) or not re.fullmatch('[a-f0-9]{64}',aid):raise ValueError('无效附件')
    with w.GUARD,w.db() as c:
        row=c.execute("SELECT * FROM entry_links WHERE id=? AND kind='file'",(aid,)).fetchone()
        if not row or origin(row['pid'])!=row['source']:raise FileNotFoundError('关联已解除或原件已更换')
        digest=row['digest']
        if not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('无效附件指纹')
        path=imports._root()/'objects'/digest
        if path.resolve()!=path or not path.is_file() or verify and core.digest(path)!=digest:raise ValueError('附件校验失败，请重新添加')
        return path,imports._name(row['name']),row['pid']


def handle(d):
    action=d.get('action','get')
    if action=='cards':
        ids=d.get('ids')
        if not isinstance(ids,list) or not 1<=len(ids)<=500:raise ValueError('请选择文献')
        return dict(papers=catalog(set(map(w.ident,ids))))
    pid=w.ident(d.get('paper'))
    with w.GUARD:
        source=origin(pid)
        if action=='get':return catalog({pid},True)[0]
        with w.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if action=='edit':
                row=c.execute('SELECT rev,fields FROM entry_edits WHERE pid=? AND source=?',(pid,source)).fetchone()
                rev=row[0] if row else 0
                if d.get('rev')!=rev:raise ValueError('题录已在其他窗口更新，请重新打开条目后编辑')
                changes=_fields(d.get('fields'));fields=json.loads(row[1]) if row else {}
                fields.update(changes)
                if 'zh' in fields and 'en' in fields and not fields['zh'] and not fields['en']:raise ValueError('请至少保留一个题名')
                c.execute('INSERT OR REPLACE INTO entry_edits VALUES(?,?,?,?)',(pid,source,rev+1,w.enc(fields)))
                return dict(rev=rev+1)
            if action=='link':
                url=_url(d.get('url'));name=str(d.get('name') or '').strip()[:300] or _url_name(url)
                return _insert(c,pid,source,'url',name,url,imports._finger('url',url))
            if action=='associate':
                if w.private(pid):raise PermissionError()
                doc=d.get('doc');digest,name,size=_material(doc)
                return _insert(c,pid,source,'material',name,doc,digest,size)
            if action=='unlink':
                if not c.execute('DELETE FROM entry_links WHERE pid=? AND source=? AND id=?',(pid,source,d.get('id'))).rowcount:
                    raise ValueError('关联已不存在')
                return dict(ok=True)
        raise ValueError('未知条目操作')
