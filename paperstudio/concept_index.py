"""Revisioned, local concept summaries. Never attach credentials or model calls.

Only humans see restricted entries. Public alias lookups never index them. Work
that scales with the length of a manuscript runs outside the UI database lease.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time

from . import core, workspace as w
from .terms import inventory, aliases, normalize_alias, identity_key

SCHEMA = """
CREATE TABLE IF NOT EXISTS concept_sources(
    pid TEXT PRIMARY KEY, rev TEXT NOT NULL, secret INTEGER NOT NULL,
    title TEXT NOT NULL, code TEXT NOT NULL, n INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS concept_summaries(
    pid TEXT NOT NULL,sense_id TEXT NOT NULL,ordinal INTEGER NOT NULL,
    info TEXT NOT NULL,txt TEXT NOT NULL,PRIMARY KEY(pid,sense_id));
CREATE INDEX IF NOT EXISTS concept_order ON concept_summaries(pid,ordinal);
CREATE TABLE IF NOT EXISTS concept_details(
    pid TEXT NOT NULL,sense_id TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(pid,sense_id));
CREATE TABLE IF NOT EXISTS concept_occurrences(
    pid TEXT NOT NULL,sense_id TEXT NOT NULL,spans TEXT NOT NULL,PRIMARY KEY(pid,sense_id));
CREATE TABLE IF NOT EXISTS concept_evidence(
    pid TEXT NOT NULL,anchor TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(pid,anchor));
CREATE TABLE IF NOT EXISTS concept_keys(
    pid TEXT NOT NULL,sense_id TEXT NOT NULL,identity TEXT NOT NULL,PRIMARY KEY(pid,sense_id));
CREATE INDEX IF NOT EXISTS concept_identity ON concept_keys(identity,pid,sense_id);
CREATE TABLE IF NOT EXISTS concept_edges(
    pid TEXT NOT NULL,src TEXT NOT NULL,dst TEXT NOT NULL,kind TEXT NOT NULL,detail TEXT NOT NULL,
    PRIMARY KEY(pid,src,dst,kind));
CREATE INDEX IF NOT EXISTS concept_incoming ON concept_edges(pid,dst);
-- Human-confirmed links are durable overlays, not rebuildable index tables.
CREATE TABLE IF NOT EXISTS concept_links37(
    link_id TEXT PRIMARY KEY, lhs TEXT NOT NULL, rhs TEXT NOT NULL, payload TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS concept_links37_lhs ON concept_links37(lhs);
CREATE INDEX IF NOT EXISTS concept_links37_rhs ON concept_links37(rhs);
CREATE INDEX IF NOT EXISTS concept_saved ON records(k,rid,deleted,pid);
CREATE INDEX IF NOT EXISTS term_aliases_pid ON term_aliases(pid,sense_id);
"""
TABLES = ('concept_sources','concept_summaries','concept_details','concept_occurrences','term_aliases','concept_edges','concept_keys','concept_evidence')


def revision(folder, secret):
    info=(folder/'published/analysis.json').stat()
    return f'4:{info.st_mtime_ns}:{info.st_size}:{int(secret)}'


def published(folder):
    pid=folder.name
    return (core.ID.fullmatch(pid) and pid not in core.RESERVED and
            (folder/'ingestion.json').is_file() and not (folder/'.standalone').exists()
            and (folder/'published/reader.html').is_file() and (folder/'published/analysis.json').is_file())


def forget(c,pid):
    for table in TABLES:
        c.execute('delete from '+table+' where pid=?',(pid,))


def materialize(d,secret,terms=None):
    """One text/figure/slide scan per published revision, not one per alias."""
    if terms is None:terms=inventory(d)
    pid=d['id']; rows=[]; details=[]; occurrences=[]; names=[]; keys=[];edges=[]
    for ordinal,t in enumerate(terms):
        sid=t['id']; identity=t['canonical_id']
        keys.append((pid,sid,identity_key(pid,t,secret)))
        for field,kind in [('requires','prerequisite'),('related','related')]:
            for other in t.get(field,[]):edges.append((pid,sid,other,kind,'{}'))
        for edge in t.get('connections',[]):
            if isinstance(edge,dict) and edge.get('target') and edge.get('kind'):
                edges.append((pid,sid,edge['target'],edge['kind'],w.enc({k:edge[k] for k in ('why','tradeoff','sources') if edge.get(k)})))
        summary={k:t[k] for k in ('id','canonical_id','code','name','en','brief','domain','origin') if k in t}
        span={k:t[k] for k in ('anchors','mentions','usage','scope','exclude') if k in t}
        body={k:v for k,v in t.items() if k not in span}
        detail=(pid,sid,w.enc(body));details.append(detail)
        occurrences.append((pid,sid,w.enc(span)))
        words=list(dict.fromkeys([sid,t['code'],*aliases(t)]))
        text=' '.join(str(v) for v in [*words,identity,t.get('domain',''),t['brief'],t.get('use','')])
        rows.append((pid,sid,ordinal,w.enc(summary),normalize_alias(text)))
        if secret:continue
        for name in words:
            key=normalize_alias(name)
            if key:names.append((key,name,pid,sid,identity,t.get('domain',''),'zh' if any('\u4e00'<=s<='\u9fff' for s in name) else 'en','{}'))
    evidence=[]
    wanted={k for t in terms for k in [*t.get('sources',[]),*t.get('anchors',[])[:12]]}
    for key in ('units','assets','references','slides'):
        for item in d.get(key,[]):
            aid=item['id']
            if aid not in wanted:continue
            original=item.get('en') or item.get('caption') or item.get('original') or ''
            zh=item.get('zh') or item.get('caption_zh') or item.get('title') or ''
            evidence.append((pid,aid,w.enc(dict(en=str(original)[:2500],zh=str(zh)[:2000],page=item.get('page')))))
    return rows,details,occurrences,names,keys,edges,evidence


def install(c,folder,rev,d,secret,prepared):
    pid=folder.name
    if pid!=d.get('id'):raise ValueError('概念来源与档案编号不符')
    rows,details,occurrences,names,keys,edges,evidence=prepared
    forget(c,pid)
    c.executemany('insert into concept_evidence values(?,?,?)',evidence)
    c.executemany('insert into concept_keys values(?,?,?)',keys)
    c.executemany('insert or replace into concept_edges values(?,?,?,?,?)',edges)
    c.executemany('insert into concept_summaries values(?,?,?,?,?)',rows)
    c.executemany('insert into concept_details values(?,?,?)',details)
    c.executemany('insert into concept_occurrences values(?,?,?)',occurrences)
    c.executemany('insert or replace into term_aliases values(?,?,?,?,?,?,?,?)',names)
    c.execute('insert into concept_sources values(?,?,?,?,?,?)',
              (pid,rev,int(secret),d.get('title_zh') or d.get('title') or pid,w.code(d),len(rows)))


def cached_terms(c,pid):
    return [dict(json.loads(row[0]),**json.loads(row[1])) for row in c.execute('''
        SELECT d.body,o.spans FROM concept_summaries s JOIN concept_details d USING(pid,sense_id)
        JOIN concept_occurrences o USING(pid,sense_id) WHERE s.pid=? ORDER BY s.ordinal''',(pid,))]


def ensure(c,folder,secret,source=None):
    """Synchronous path for exact lookups and full text indexing."""
    pid=folder.name;rev=revision(folder,secret)
    if c.execute('select 1 from concept_sources where pid=? and rev=?',(pid,rev)).fetchone():return
    d=source or core.read(folder/'published/analysis.json')
    install(c,folder,rev,d,secret,materialize(d,secret))


def accessible(c,human=False,pid=None):
    """Current permissions are authoritative, even if a different process published."""
    folders=[core.LIB/w.ident(pid)] if pid else sorted(core.LIB.glob('*/published/analysis.json'))
    valid={}
    for path in folders:
        folder=path if pid else path.parent.parent
        if not published(folder):continue
        secret=w.private(folder.name)
        if secret and not human:continue
        ensure(c,folder,secret)
        valid[folder.name]=secret
    return valid


def ensure_available(c,pid=None):
    # A cold CLI invocation builds missing rows synchronously. Within the server
    # do not enumerate thousands of archives on each successful alias lookup.
    if pid or _root!=core.LIB or _status['busy'] or time.monotonic()-_checked>30:
        accessible(c,pid=pid)


def legacy_terms():
    with w.db() as c:
        return [dict(t,paper=pid,secret=secret) for pid,secret in accessible(c,True).items() for t in cached_terms(c,pid)]


_lock=threading.Lock()
_status={'busy':False,'done':0,'total':0,'errors':0}
_rescan=False
_checked=0.0
_root=None


def _refresh():
    global _rescan,_checked
    while True:
        done=errors=0
        try:
            paths=sorted(core.LIB.glob('*/published/analysis.json'))
            targets={p.parent.parent.name:p.parent.parent for p in paths if published(p.parent.parent)}
            with _lock:_status.update(done=0,total=len(targets),errors=0)
            with w.db() as c:
                known=dict(c.execute('select pid,rev from concept_sources'))
                for stale in known.keys()-targets.keys():
                    if not published(core.LIB/stale):forget(c,stale)
            for pid,folder in targets.items():
                try:
                    secret=w.private(pid);rev=revision(folder,secret)
                    if rev!=known.get(pid):
                        d=core.read(folder/'published/analysis.json')
                        prepared=materialize(d,secret)
                        with w.db() as c:
                            # Never commit observations from before a publication or reclassification.
                            if published(folder) and revision(folder,w.private(pid))==rev:
                                install(c,folder,rev,d,secret,prepared)
                        time.sleep(.002)
                    done+=1
                except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):errors+=1
                with _lock:_status.update(done=done,errors=errors)
        except Exception:
            with _lock:_status['errors']+=1
        with _lock:
            if _rescan:
                _rescan=False
                continue
            _checked=time.monotonic();_status['busy']=False
            return


def prewarm(force=False):
    global _root,_rescan
    with _lock:
        if _status['busy']:
            if force:_rescan=True
        elif force or _root!=core.LIB or time.monotonic()-_checked>30:
            _root=core.LIB;_status.update(busy=True,done=0,total=0,errors=0)
            threading.Thread(target=_refresh,name='concept-index',daemon=True).start()
        return dict(_status)


def invalidate(pid):
    w.ident(pid)
    # No destructive action on publication: a failed replacement cannot invalidate the previous reader.
    return prewarm(True)


def personal_terms(c, *, pid='', sense='', privacy='', query='', favorites=False):
    """Local reader overlay only. Never copy user definitions into the public index."""
    where=["r.k='personal'", "r.deleted=0", "r.rid GLOB 'manual-*'"]
    args=[]
    if pid:where.append('r.pid=?');args.append(pid)
    if sense:where.append('r.rid=?');args.append(sense)
    if privacy:where.append('p.secret=?');args.append(int(privacy=='private'))
    sql="""SELECT r.pid,r.rid,r.payload,p.secret,p.title,p.code,b.rid,m.payload
           FROM records r JOIN concept_sources p ON p.pid=r.pid
           LEFT JOIN records b ON b.pid=r.pid AND b.k='bookmark' AND b.rid='concept:'||r.rid AND b.deleted=0
           LEFT JOIN records m ON m.pid=r.pid AND m.k='term' AND m.rid=r.rid AND m.deleted=0
           WHERE """+' AND '.join(where)+' ORDER BY r.updated DESC,r.pid,r.rid'
    allowed={}
    for paper,key,payload,secret,title,code,star,memo in c.execute(sql,args):
        if favorites and not star:continue
        if not re.fullmatch(r'manual-[a-f0-9-]{36}',key):continue
        info=json.loads(payload)
        if not isinstance(info,dict) or info.get('type')!='definition':continue
        name,brief,anchor=(info.get(k) for k in ('name','body','anchor'))
        if not all(isinstance(v,str) and v.strip() for v in (name,brief,anchor)):continue
        if len(name)>180 or len(brief)>4000 or not re.fullmatch(r'[\w.=-]{1,120}',anchor):continue
        if paper not in allowed:allowed[paper]=published(core.LIB/paper) and w.private(paper)==bool(secret)
        if not allowed[paper]:continue
        note=json.loads(memo) if memo else {}
        note=str(note.get('memo') or '') if isinstance(note,dict) else ''
        quote=str(info.get('quote') or '')[:180]
        loc=str(info.get('code') or code)[:150]
        if query and query not in normalize_alias(' '.join([name,quote,brief,note,loc])):continue
        yield dict(id=key,paper=paper,name=name,brief=brief,code=loc,origin='个人补充',domain='个人补充',
                   paper_title=title,paper_code=code,secret=bool(secret),memo=note,manual=True,
                   aliases=[quote] if quote and quote!=name else [],sources=[anchor],anchors=[anchor],
                   sources_count=1,favorite=bool(star))


def page(d,human=False):
    """A bounded list; private notes and bookmarks never enter developer/MCP responses."""
    limit=d.get('limit',48);offset=d.get('offset',0);pid=d.get('paper') or ''
    if type(limit)!=int or not 1<=limit<=100 or type(offset)!=int or not 0<=offset<=100000000:
        raise ValueError('无效的概念分页参数')
    privacy=d.get('privacy') or ''
    if privacy not in ('','public','private'):raise ValueError('无效密级')
    if not human:
        if privacy=='private':raise PermissionError()
        privacy='public'
    if pid:(w.ident if human else w.permitted)(pid)
    q=normalize_alias(str(d.get('q') or '')[:240])
    progress=prewarm(d.get('retry') is True) if human else None
    with w.db() as c:
        args=[];where=[]
        if not human and not d.get('sense'):
            allowed=accessible(c,pid=pid)
            progress=dict(done=len(allowed),total=len(allowed),errors=0,busy=False)
            where.append('s.pid in (select value from json_each(?))');args.append(w.enc(list(allowed)))
        if privacy:
            where.append('p.secret=?');args.append(int(privacy=='private'))
        if pid:where.append('s.pid=?');args.append(pid)
        if d.get('sense'):
            if not pid:raise ValueError('请选择论文')
            if not published(core.LIB/pid):raise ValueError('找不到概念来源')
            secret=w.private(pid)
            if (secret and (not human or privacy=='public')) or (privacy=='private' and not secret):raise PermissionError()
            ensure(c,core.LIB/pid,secret)
            if human and str(d['sense']).startswith('manual-'):
                item=next(personal_terms(c,pid=pid,sense=d['sense']),None)
                if item:return item
            row=c.execute('select body,spans from concept_details join concept_occurrences using(pid,sense_id) where pid=? and sense_id=?',(pid,d['sense'])).fetchone()
            if not row:raise ValueError('找不到该词义，请刷新列表')
            return dict(json.loads(row[0]),**json.loads(row[1]))
        sql=' FROM concept_summaries s JOIN concept_sources p ON p.pid=s.pid JOIN concept_keys k ON k.pid=s.pid AND k.sense_id=s.sense_id '
        personal='NULL';favorite='0'
        if human:
            with _lock:progress=dict(_status)
            sql+=" LEFT JOIN records r ON r.pid=s.pid AND r.k='term' AND r.rid=s.sense_id AND r.deleted=0 "
            personal='r.payload'
            favorite="EXISTS (SELECT 1 FROM concept_keys fk JOIN records fr ON fr.pid=fk.pid AND fr.k='bookmark' AND fr.rid='concept:'||fk.sense_id AND fr.deleted=0 WHERE fk.identity=k.identity)"
            if d.get('favorites') is True:where.append(favorite)
        if q:
            if human:
                c.create_function('term_normalize',1,normalize_alias)
                where.append("(instr(s.txt,?)>0 OR (r.payload is not null AND instr(term_normalize(coalesce(json_extract(r.payload,'$.memo'),'')),?)>0))")
                args.extend((q,q))
            else:where.append('instr(s.txt,?)>0');args.append(q)
        if where:sql+=' WHERE '+' AND '.join(where)
        group=human and d.get('grouped') is True
        if group:
            count="(select count(distinct ck.pid) from concept_keys ck where ck.identity=k.identity)"
            if not where:
                # On the default page, stream the first source for each identity in
                # index order. Avoid ranking the entire library and loading every memo.
                total=c.execute('SELECT count(*) FROM (SELECT DISTINCT identity FROM concept_keys)').fetchone()[0]
                first=" WHERE k.rowid=(SELECT first.rowid FROM concept_keys first WHERE first.identity=k.identity ORDER BY first.pid,first.sense_id LIMIT 1)"
                query='select s.pid,s.info,p.secret,p.title,p.code,'+personal+','+favorite+','+count+sql+first+' ORDER BY s.pid,s.ordinal LIMIT ? OFFSET ?'
            else:
                total=c.execute('select count(distinct k.identity)'+sql,args).fetchone()[0]
                # Restrict the window to matching sources; an alternative alias can
                # legitimately occur only on a second or third document.
                select='select s.pid,s.info,p.secret,p.title,p.code,'+personal+','+favorite+','+count+" as source_count,row_number() over(partition by k.identity order by s.pid,s.ordinal) as ix,s.ordinal"+sql
                query='select * from ('+select+') where ix=1 order by pid,ordinal limit ? offset ?'
        else:
            total=c.execute('select count(*)'+sql,args).fetchone()[0]
            query='select s.pid,s.info,p.secret,p.title,p.code,'+personal+','+favorite+',1'+sql+' order by s.pid,s.ordinal limit ? offset ?'
        items=[];checked={};personal_count=0
        if human:
            for item in personal_terms(c,pid=pid,privacy=privacy,query=q,favorites=d.get('favorites') is True):
                if offset<=personal_count<offset+limit:items.append(item)
                personal_count+=1
            total+=personal_count
        for row in c.execute(query,[*args,limit-len(items),max(0,offset-personal_count)]):
            paper=row[0]
            if paper not in checked:checked[paper]=published(core.LIB/paper) and bool(row[2])==w.private(paper)
            if not checked[paper]:continue
            item=dict(json.loads(row[1]),paper=paper,secret=bool(row[2]),paper_title=row[3],paper_code=row[4])
            if human:
                record=json.loads(row[5]) if row[5] else {}
                item.update(favorite=bool(row[6]),sources_count=row[7])
                if isinstance(record,dict):item['memo']=record.get('memo') or ''
            items.append(item)
        papers=[]
        if human and d.get('include_papers',True):
            # No identifying metadata from another privacy filter. Local 'all'
            # is explicitly a human-only mode, never available to agents.
            papers=[dict(id=r[0],title=r[1],code=r[2],secret=bool(r[3]),published=True)
                    for r in c.execute("""SELECT pid,title,code,secret FROM concept_sources p WHERE n>0 OR EXISTS
                                      (SELECT 1 FROM records r WHERE r.pid=p.pid AND r.k='personal'
                                       AND r.deleted=0 AND r.rid GLOB 'manual-*') ORDER BY pid""")
                    if not privacy or bool(r[3])==(privacy=='private')]
        return dict(items=items,total=total,limit=limit,offset=offset,progress=progress,papers=papers)
