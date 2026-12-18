"""Local, evidence-linked concept views and four semantic levels of a research narrative.
No external service, embedding or executable content is accepted by this module.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import hashlib, json, re

from . import core, workspace as w, concept_index as ci
from .terms import RELATION_TYPES, aliases, normalize_alias


def _folder(pid,human=False):
    p=core.LIB/w.ident(pid)
    if p.resolve()!=p or not (p/'ingestion.json').is_file() or (p/'.standalone').exists():raise PermissionError()
    if not human:w.permitted(pid)
    return p


def _scope(c,pid,sid,human):
    p=_folder(pid,human)
    if not ci.published(p):raise ValueError('没有已出版的概念记录。')
    secret=w.private(pid);ci.ensure(c,p,secret)
    row=c.execute('SELECT identity FROM concept_keys WHERE pid=? AND sense_id=?',(pid,sid)).fetchone()
    if not row:raise ValueError('找不到这个词义，请刷新后重试。')
    # Index lookup is cheap; checking the live source marker keeps a change of
    # confidentiality authoritative even across independent local processes.
    candidates=c.execute('SELECT k.pid,k.sense_id FROM concept_keys k JOIN concept_sources s USING(pid) WHERE identity=? AND secret=? ORDER BY k.pid,k.sense_id',(row[0],int(secret))).fetchall()
    valid=[]
    for paper,term in candidates:
        folder=core.LIB/paper
        if (secret and pid!=paper) or not ci.published(folder) or w.private(paper)!=secret:continue
        ci.ensure(c,folder,secret)
        if c.execute('SELECT 1 FROM concept_keys WHERE pid=? AND sense_id=? AND identity=?',(paper,term,row[0])).fetchone():valid.append((paper,term))
    if (pid,sid) not in valid:raise ValueError('概念来源已更新，请重新打开。')
    return [(pid,sid),*(pair for pair in valid if pair!=(pid,sid))]


def _favorite(c,pairs):
    hits=[]
    for pid,sid in pairs:
        row=c.execute("SELECT v,deleted FROM records WHERE pid=? AND k='bookmark' AND rid=?",(pid,'concept:'+sid)).fetchone()
        if row and not row[1]:hits.append((pid,sid))
    return hits


def concept(d,human=False):
    """One exact sense, its verified sources, and the immediate incoming/outgoing neighbors."""
    pid=w.ident(d['paper']);sid=d.get('sense');action=d.get('action','get')
    if not isinstance(sid,str) or not 1<=len(sid)<=120:raise ValueError('请选择具体词义。')
    if action not in ('get','favorite','state'):raise ValueError('概念操作无效。')
    if action!='get' and not human:raise PermissionError()
    with w.GUARD:
        with w.db() as c:
            if not human:ci.ensure_available(c)
            pairs=_scope(c,pid,sid,human)
            stars=_favorite(c,pairs) if human else []
            if action=='state':return dict(favorite=bool(stars))
            if action=='favorite':
                value=d.get('value')
                if type(value)!=bool:raise ValueError('请明确收藏操作。')
                requests=[]
                for paper,key in ([] if value and stars else [(pid,sid)] if value else stars):
                    existing=c.execute("SELECT v FROM records WHERE pid=? AND k='bookmark' AND rid=?",(paper,'concept:'+key)).fetchone()
                    requests.append(dict(paper=paper,kind='bookmark',id='concept:'+key,rev=existing[0] if existing else 0,
                                         value=dict(sense=key),deleted=not value))
            else:return _detail(c,pairs,human,stars)
        for request in requests:
            if w.save_record(request).get('conflict'):raise ValueError('收藏状态在另一窗口变更，请重试。')
        return {'favorite':value,'updated':[r['paper'] for r in requests]}


def _detail(c,pairs,human,stars):
    result=dict(sources=[],relations=[],alternatives=[])
    first_pid=pairs[0][0];secret=w.private(first_pid);known=set();candidates={}
    for pid,sid in pairs:
        row=c.execute('''SELECT d.body,o.spans,p.title,p.code,k.identity FROM concept_details d JOIN concept_occurrences o USING(pid,sense_id)
              JOIN concept_keys k USING(pid,sense_id) JOIN concept_sources p USING(pid) WHERE pid=? AND sense_id=?''',(pid,sid)).fetchone()
        term,spans=json.loads(row[0]),json.loads(row[1]);refs=list(dict.fromkeys([*term.get('sources',[]),*spans.get('anchors',[])]))
        excerpts=[]
        for item in c.execute('SELECT anchor,body FROM concept_evidence WHERE pid=? AND anchor IN (SELECT value FROM json_each(?))',(pid,w.enc(refs[:12]))):
            excerpts.append(dict(anchor=item[0],**json.loads(item[1])))
        excerpts.sort(key=lambda i:refs.index(i['anchor']))
        src=dict(paper=pid,id=sid,title=row[2],code=term['code'],origin=term.get('origin',''),use=term.get('use',''),anchors=refs,
                 usage=spans.get('usage',{}),evidence=excerpts,primary=term.get('sources',[]))
        if human:
            note=c.execute("SELECT payload FROM records WHERE pid=? AND k='term' AND rid=? AND deleted=0",(pid,sid)).fetchone()
            if note:src['memo']=json.loads(note[0]).get('memo','')
        if not result.get('term'):
            result['term']=dict(term,**spans,paper=pid,secret=secret)
            if human:result['favorite']=bool(stars)
        result['sources'].append(src)
        rows=c.execute('''SELECT e.src,e.dst,e.kind,e.detail,s.info,k.identity FROM concept_edges e JOIN concept_summaries s ON e.pid=s.pid
              AND s.sense_id=CASE WHEN e.src=? THEN e.dst ELSE e.src END JOIN concept_keys k ON k.pid=s.pid AND k.sense_id=s.sense_id
              WHERE e.pid=? AND (e.src=? OR e.dst=?) ORDER BY e.kind,s.ordinal''',(sid,pid,sid,sid))
        for a,b,kind,detail,info,identity in rows:
            other=json.loads(info);reverse=a!=sid;key=(identity,kind,reverse)
            if key in known or identity==row[4] or kind not in RELATION_TYPES:continue
            known.add(key);proof=json.loads(detail)
            result['relations'].append(dict(kind=kind,label=RELATION_TYPES[kind][int(reverse)],reverse=reverse,
                paper=pid,id=other['id'],name=other['name'],brief=other.get('brief',''),why=proof.get('why',''),
                tradeoff=proof.get('tradeoff',''),sources=proof.get('sources',term.get('sources',[]))))
        if not secret:
            for name in aliases(term):
                key=normalize_alias(name)
                if len(key)<2:continue
                for paper,other,identity,body in c.execute('''SELECT a.pid,a.sense_id,k.identity,s.info FROM term_aliases a JOIN concept_keys k USING(pid,sense_id)
                      JOIN concept_summaries s USING(pid,sense_id) JOIN concept_sources p USING(pid)
                      WHERE a.alias_norm=? AND k.identity<>? AND p.secret=0 ORDER BY a.pid,a.sense_id LIMIT 20''',(key,row[4])):
                    if w.private(paper) or not ci.published(core.LIB/paper):continue
                    t=json.loads(body);candidates[identity]=dict(paper=paper,id=other,name=t['name'],brief=t.get('brief',''),domain=t.get('domain',''),code=t['code'])
    result['alternatives']=[v for k,v in candidates.items() if not any(t[0]==k for t in known)][:16]
    return result


def _role(text):
    for label,pat in [('局限',r'限制|局限|未能|limitation|cannot'),('结论',r'结论|总结|conclusion|conclude'),('问题',r'问题|挑战|不足|困难|challenge|problem|gap\b'),('方法',r'方法|算法|流程|训练|method|approach|algorithm'),('结果',r'结果|发现|result|finding'),('证据',r'检验|验证|评估|实验|evidence|validation|experiment'),('假设',r'假设|assum|hypothe'),('解释',r'讨论|原因|discussion|interpretation'),('背景',r'引言|动机|背景|introduction|background')]:
        if re.search(pat,text,re.I):return label
    return '其他'


def _brief(s,n=72):
    text=' '.join(str(s or '').split());return text if len(text)<=n else text[:n-1].rstrip()+'…'


def _merge(items,ident,title,role,purpose):
    return dict(id=ident,title=title,role=role,purpose=purpose,start=items[0]['start'],end=items[-1]['end'],
                anchor=items[0]['anchor'],last=items[-1].get('last',items[-1]['anchor']),count=sum(x['count'] for x in items),children=[x['id'] for x in items])


def overview(d):
    text=str(d.get('summary') or '').strip()
    if not text:raise ValueError('先完成快速收录，再从摘要生成总览。')
    parts=[s.strip() for s in re.split(r'(?<=[。！？；])|(?<=[.!?;])\s+',text) if s.strip()]
    nodes=[dict(id='o'+str(i),title=_brief(s,62),role=_role(s),purpose=s,anchor='page=1',start=i,end=i,count=1) for i,s in enumerate(parts)]
    return dict(scope='overview',title=d.get('title_zh') or d.get('title') or '摘要',summary=text,levels=[nodes],links=[],
                coverage='仅据收录摘要整理，未分析全文',count=0,keywords=d.get('keywords',[])[:12])


def narrative(d):
    """Build a stable containment tree distinct from citation, evidence and dependency edges."""
    units=d['units'];ids=[u['id'] for u in units];pos={k:i for i,k in enumerate(ids)}
    if not units or len(pos)!=len(units):raise ValueError('无法确定原句顺序。')
    lessons={x['anchor']:x for x in d.get('explanations',[])};sections={r['id']:r['title'] for r in d['sections']}
    groups={};claimed=set();parents={}
    for r in d.get('story_groups',[]):
        anchors=r.get('anchors',[]);nums=[pos[k] for k in anchors if k in pos]
        if not nums or len(nums)!=len(anchors) or nums!=list(range(nums[0],nums[-1]+1)) or claimed.intersection(nums):
            raise ValueError('脉络句群位置发生变化，请检查原稿。')
        groups[nums[0]]=r;claimed.update(nums)
    maps=defaultdict(list);assets={a['id']:a.get('after') for a in d.get('assets',[])}
    for aid,anchor in assets.items():maps[anchor].append(aid)
    for sl in d.get('slides',[]):
        for key in sl.get('anchors',[]):maps[assets.get(key,key)].append(sl['id'])
    leaf=[];deps=[];i=0
    while i<len(units):
        u=units[i];k=u['id'];lesson=lessons.get(k,{});block=groups.get(i);section=u['section'];heading=sections.get(section) or '正文'
        if block:
            keys=block['anchors'];title=block['title'];role=block['role'];purpose=block['purpose']
            deps.extend((ref,k,'论证依据') for ref in block.get('depends',[]))
        else:
            keys=[k];para=lesson.get('paragraph');title=lesson.get('gist') or u.get('heading') or _brief(u.get('zh') or u.get('en'))
            role=_role(title+' '+heading);purpose=lesson.get('explanation') or u.get('note','')
            for j in range(i+1,min(i+5,len(units))):
                if j in claimed or units[j]['section']!=section:break
                x=lessons.get(ids[j],{});other=_role(x.get('gist','')+' '+heading)
                if not para or x.get('paragraph')!=para or role!=other:break
                keys.append(ids[j])
        evidence=[];concepts=[]
        for key in keys:
            rec=lessons.get(key,{})
            evidence.extend(a for a in rec.get('source_refs',[]) if a not in keys);evidence.extend(maps[key]);concepts.extend(rec.get('concept_ids',[]))
            deps.extend((ref,key,'上下文') for ref in rec.get('context_links',[]))
            deps.extend((ref,key,'原文依据') for ref in rec.get('source_refs',[]) if ref not in keys)
        node=dict(id='g'+str(i),section=section,title=title,role=role,purpose=purpose,anchor=k,anchors=keys,start=i,end=i+len(keys)-1,
                  last=keys[-1],page=u.get('page'),count=len(keys),evidence=list(dict.fromkeys(evidence)),concepts=list(dict.fromkeys(concepts)),annotated=bool(block))
        leaf.append(node)
        for key in keys:parents[key]=node['id']
        i+=len(keys)
    if [a for g in leaf for a in g['anchors']]!=ids:raise ValueError('脉络句群覆盖不完整。')
    for r in d.get('relations',[]):deps.append((r.get('from'),r.get('to'),r.get('why') or '原文关联'))
    links=[];visited=set()
    for src,dst,reason in deps:
        a=parents.get(assets.get(src,src));b=parents.get(assets.get(dst,dst))
        if not a or not b or a==b or (a,b) in visited:continue
        visited.add((a,b));links.append(dict(source=a,target=b,why=reason))
    for claim in d.get('claims',[]):
        anchors=list(dict.fromkeys(parents.get(assets.get(k,k)) for k in claim.get('sources',[]) if k in parents or k in assets))
        # Shared attribution does not, by itself, prove a causal dependency.
        if len(anchors)<2 or len(anchors)>6:continue
        for a in anchors[1:]:
            if not a or not anchors[0] or (anchors[0],a) in visited:continue
            visited.add((anchors[0],a));links.append(dict(source=anchors[0],target=a,why='共同支撑：'+_brief(claim.get('text'),120),shared=True))
    arguments=[];regions=[];main=[]
    for g in leaf:
        if not arguments or arguments[-1][0]['section']!=g['section'] or arguments[-1][-1]['role']!=g['role'] or len(arguments[-1])>=4:arguments.append([])
        arguments[-1].append(g)
    arguments=[dict(_merge(rows,'a'+str(rows[0]['start']),rows[0]['title'],rows[0]['role'],rows[0]['purpose']),section=rows[0]['section']) for rows in arguments]
    for g in arguments:
        if not regions or regions[-1][0]['section']!=g['section']:regions.append([])
        regions[-1].append(g)
    regions=[_merge(rows,'r'+str(rows[0]['start']),sections.get(rows[0]['section']) or '正文',_role(sections.get(rows[0]['section'],'')),rows[0]['title']) for rows in regions]
    phases={'背景':'提出问题','问题':'提出问题','假设':'建立假设','方法':'选择方法','证据':'检验证据','结果':'报告发现','解释':'解释结果','局限':'限定结论','结论':'推导结论','延伸':'延伸研究'}
    for row in regions:
        phase=phases.get(row['role'],row['title'])
        if not main or main[-1][0]!=phase:main.append((phase,[]))
        main[-1][1].append(row)
    main=[_merge(rows,'o'+str(rows[0]['start']),rows[0]['purpose'] or title,title,' · '.join(x['title'] for x in rows)) for title,rows in main]
    return dict(scope='full',title=d.get('title_zh') or d['title'],summary=d.get('overview',{}).get('lead',''),levels=[main,regions,arguments,leaf],links=links,
                coverage='已标注叙述作用' if len(claimed)==len(units) else '按已有讲解和原文顺序整理'+(' · 含逐句群标注' if claimed else ''),count=len(units))


def _signature(d):
    fields=('id','source_sha256','sections','units','story_groups','explanations','slides','relations','claims','overview','assets','title','title_zh')
    return hashlib.sha256(w.enc({k:d[k] for k in fields if k in d}).encode()).hexdigest()


def snapshot(paper,archive):
    path=Path(archive)/'story-map.json'
    if not path.is_file() and not paper.get('story_groups'):return None
    if path.is_file() and path.resolve()==path:
        try:
            payload=core.read(path)
            if payload.get('revision')==_signature(paper):return payload['map']
        except (ValueError,KeyError,OSError):pass
    return narrative(paper) if paper.get('units') else None


def build(pid):
    return story(dict(paper=pid,action='build'),human=True)


def story(d,human=False):
    op=d.get('action','get');pid=w.ident(d['paper'])
    if op not in ('status','get','build'):raise ValueError('未知脉络操作')
    if op=='build' and not human:raise PermissionError()
    with w.GUARD:
        folder=_folder(pid,human);private=w.private(pid);path=core.bounded(folder,'story-map.json')
        if private and op=='build':raise PermissionError()
        if not path.is_file() and op!='build':return dict(available=False,scope=None)
        full=ci.published(folder);source=core.bounded(folder,'published/analysis.json' if full else 'catalog.json')
        if not source.is_file():raise ValueError('请先完成快速收录。')
        rev=core.digest(source)
        if path.is_file():
            try:
                saved=core.read(path)
                if saved.get('source_revision')==rev and saved.get('paper')==pid and saved.get('version')==1:
                    return {k:v for k,v in saved.items() if k!='map' or op!='status'}
            except (ValueError,OSError):pass
        if op=='status':return dict(available=False,scope=None,stale=True)
        data=core.read(source)
        if not full and (not data.get('complete') or data.get('source')!=core.read(folder/'ingestion.json')['sha256']):raise ValueError('请先完成快速收录。')
    content=narrative(data) if full else overview(data)
    result=dict(available=True,paper=pid,version=1,scope=content['scope'],revision=_signature(data) if full else rev,source_revision=rev,map=content)
    with w.GUARD:
        if private!=w.private(pid) or ci.published(folder)!=full or core.digest(source)!=rev:raise ValueError('文献已更新，请重新打开脉络。')
        if op=='build':core.save(path,result)
    return result


@lru_cache(maxsize=12)
def _asset(name,version):
    return (core.ROOT/'static'/name).read_text('utf-8-sig')


def enhance(text,pid=None):
    """Upgrade a managed reader in memory only. Do not edit the existing publication."""
    if 'id="paper-data"' not in text or 'id="studio-session"' not in text:return text
    def asset(name):return _asset(name,(core.ROOT/'static'/name).stat().st_mtime_ns)
    marker='const terms=PAPER.terms||[],index=new Map(terms.map(t=>[t.id,t]))'
    if marker not in text:return text
    start=text.rfind('<script>',0,text.find(marker));stop=text.find('</script>',text.find(marker))
    if start<0 or stop<start:return text
    if 'window.PaperAtlas=' not in text and 'data-ps-atlas' not in text:
        text=text[:start]+'<style>'+asset('atlas.css')+'</style><script>'+asset('atlas.vendor.js')+'</script><script>'+asset('atlas.js')+'</script><script>'+asset('reading.js')+text[stop:]
    if pid and (core.LIB/w.ident(pid)/'story-map.json').is_file() and not re.search(r'"story_map"\s*:\s*\{',text) and 'PAPER.story_map={' not in text:
        try:
            data=story({'paper':pid},human=True)
            if data.get('map'):
                payload=w.enc(data['map']).replace('<','\\u003c')
                idx=text.find('<script>',text.find('id="paper-data"'))
                end=text.find('</script>',idx)
                if idx>=0 and end>idx and 'const PAPER=' in text[idx:end]:text=text[:end]+'PAPER.story_map='+payload+';'+text[end:]
        except (OSError,ValueError,PermissionError):pass
    return text
