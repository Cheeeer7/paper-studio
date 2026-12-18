"""Local retrieval, with read scopes decided before ranking."""
import re,unicodedata,time,math,collections,functools,json
from . import core,workspace as w
from .terms import inventory,normalize_alias
from . import concept_index as ci
def norm(t):return normalize_alias(t)
def passages(d,terms=None,metadata=None):
    code=w.code(d)
    yield 'fieldlab','导读',code,d.get('title_zh') or d['title'],' '.join(str(d.get(k,'')) for k in ['title','authors','year','doi'])+' '+d['overview'].get('lead','')+' '+d['overview'].get('limit','')
    if metadata:
        text=' '.join(str(metadata.get(k) or '') for k in ('title','title_zh','authors','year','doi','summary','keywords'))
        yield 'fieldlab','题录',code,metadata.get('title_zh') or metadata.get('title') or d['title'],text
    sections={s['id']:s['title'] for s in d['sections']}
    for u in d['units']:
        title=sections[u['section']]+' · '+str(u['page'])
        yield u['id'],'正文',code+'-S'+str(int(u['id'][1:])+1),title,u['zh']+' '+u['en']
        m=re.search(r'（(?:原文)?式(\d+)）',u['zh'])
        if m and len(u['zh'])<85 and ('=' in u['en'] or '＝' in u['zh'].replace('=','＝')):yield u['id'],'公式',code+'-E'+m[1],'式'+m[1],u['zh']+' '+u['en']
    for row in d.get('explanations',[]):
        yield row['anchor'],'讲解',code+'-S'+str(int(row['anchor'][1:])+1),row['gist'],row['explanation']+' '+row.get('syntax','')
    for a in d['assets']:
        k=a['id'];name=('表' if a['kind']=='table' else '图')+k[1:];c=code+'-'+k.upper()
        yield k,'图表',c,name+' · '+a['title'],a.get('caption_zh','')+' '+a.get('caption','')
        rows=a.get('rows',[])
        if not rows:continue
        hs=a.get('header_spans')
        if not hs and len(rows[0])==6 and len(rows)>1 and len(rows[1])==10:hs=[1,1,2,2,2,2]
        heads=[x for x,n in zip(rows[0],hs or [1]*len(rows[0])) for _ in range(n)]
        for i,row in enumerate(rows):
            if i<(2 if hs else 1):continue
            for j,v in enumerate(row):
                label=' · '.join(str(x).replace('\n',' ') for x in [row[0],heads[j],rows[1][j] if hs else ''] if x)
                yield f'{k}-r{i}-c{j}','表格数据',c+f'-R{i}C{j+1}',name+' · '+label,str(v)
    for i,s in enumerate(d['slides'],1):
        yield 'slide-'+str(i),'课件',code+'-P'+str(i),s['title'],' '.join(map(str,[s['notes'],s['lead'],*s.get('body',[]),*s.get('steps',[])]))
    for t in (inventory(d) if terms is None else terms):
        detail=json.dumps({k:t.get(k) for k in ('formal','physical_model','assumptions','misconceptions','formula','derivation','example','usage') if t.get(k)},ensure_ascii=False,separators=(',',':'))
        yield 'term-'+t['id'],'概念',t['code'],t['name'],' '.join(filter(None,[t.get('canonical_id'),t.get('domain'),t.get('en'),*t.get('aliases',[]),t['brief'],t.get('use'),detail]))
    for phrase in d.get('phrases',[]):
        anchors=phrase.get('anchors') or ([phrase['anchor']] if phrase.get('anchor') else [])
        if anchors:
            yield 'phrase-'+phrase['id'],'英文表达',code+'-W-'+phrase['id'],phrase.get('pattern') or phrase.get('function','可复用英文表达'),' '.join(str(v) for v in (phrase.get('quote',''),phrase.get('pattern',''),phrase.get('function',''),phrase.get('meaning',''),phrase.get('register',''),phrase.get('caution','')) if v)
    for r in d['references']:yield r['id'],'书目',code+'-R'+r['id'][3:],r.get('zh',''),r['original']+' '+r.get('summary','')
    for c in d['claims']:yield c['sources'][0],'主张',code+'-'+('S'+str(int(c['sources'][0][1:])+1) if re.fullmatch('u[0-9]+',c['sources'][0]) else c['sources'][0].upper()),'核心结论',c['text']
def sync(c,human,pid=None):
    allowed={}
    known=dict(c.execute('select pid,rev from indexed'))
    for folder in ([core.LIB/w.ident(pid)] if pid else sorted(core.LIB.iterdir())):
        p=folder.name
        if not core.ID.fullmatch(p) or p in core.RESERVED or (folder/'.standalone').exists() or not (folder/'ingestion.json').exists():continue
        secret=w.private(p)
        if secret and not human:continue
        allowed[p]=secret
        f=folder/'published/analysis.json';draft=not ci.published(folder)
        if draft:f=folder/'paper.json'
        meta_stamp=w._version(folder/'catalog.json') if not secret else None
        rev=f'{w._version(f)}-{draft}-{secret}-{meta_stamp}-{w._version(folder/"ingestion.json")}-8'
        if known.get(p)==rev:continue
        d=core.read(f)
        if draft:
            ci.forget(c,p)
            terms=inventory(d)
        else:
            ci.ensure(c,folder,secret,d)
            terms=ci.cached_terms(c,p)
        rows=list(passages(d,terms,w.catalog_info(folder,secret)))
        if draft or (folder/'pages/.indexed').exists():
            for source in sorted((folder/'pages').glob('*.txt')):
                rows.append(('page='+str(int(source.stem)),'原页',w.code(d)+'-D'+source.stem,'原件第'+str(int(source.stem))+'页',source.read_text('utf8')))
        c.execute('delete from passages where pid=?',(p,));c.execute('delete from vec where pid=?',(p,))
        c.executemany('insert into passages values(?,?,?,?,?,?,?)',[(p,a,k,co,cap,v,norm(' '.join([co,cap,v]))) for a,k,co,cap,v in rows])
        c.execute('insert or replace into indexed values(?,?)',(p,rev))
    return allowed

def _safe_detail(row):
    if not row or w.private(row['source_pid']):return False
    folder=core.LIB/row['source_pid']
    if not (folder/'ingestion.json').is_file() or (folder/'.standalone').exists():return False
    for item in json.loads(row['payload']).get('evidence',[]):
        if item.get('type')=='library':
            key=item.get('paper')
            if not isinstance(key,str) or w.private(key) or not ci.published(core.LIB/key):return False
    return True


def lexicon_lookup(query,paper_id=None,anchor='',details=False,limit=20):
    """Exact indexed alias lookup. Aliases remain attached to sense IDs; ambiguous senses are never merged."""
    q=str(query or '').strip()[:240];key=norm(q)
    if not key:return {'query':q,'items':[],'ambiguous':False}
    if type(limit) is not int or not 1<=limit<=50:raise ValueError('limit must be between 1 and 50')
    if paper_id:w.permitted(paper_id)
    start=time.perf_counter()
    with w.GUARD,w.db() as c:
        ci.ensure_available(c,paper_id)
        sql="""SELECT a.alias,a.pid,a.sense_id,a.canonical_id,a.domain,a.language,d.body,o.spans
            FROM term_aliases a JOIN concept_sources s USING(pid)
            JOIN concept_details d USING(pid,sense_id) JOIN concept_occurrences o USING(pid,sense_id)
            WHERE s.secret=0 AND a.alias_norm=?"""
        args=[key]
        if paper_id:sql+=' AND a.pid=?';args.append(paper_id)
        found=[]
        for row in c.execute(sql+' ORDER BY a.pid,a.sense_id',args):
            if w.private(row['pid']) or not ci.published(core.LIB/row['pid']):continue
            t=dict(json.loads(row['body']),**json.loads(row['spans']))
            usage=t.get('usage') if isinstance(t.get('usage'),dict) else {}
            if anchor and anchor not in (t.get('mentions') or []) and anchor not in (t.get('scope') or []) and anchor not in (t.get('anchors') or []):continue
            item={'query_alias':row['alias'],'paper_id':row['pid'],'sense_id':row['sense_id'],'canonical_id':row['canonical_id'],'domain':row['domain'],'language':row['language'],'name':t.get('name'),'en':t.get('en'),'aliases':t.get('aliases',[]),'brief':t.get('brief'),'use':usage.get(anchor,t.get('use')),'origin':t.get('origin'),'source_ids':t.get('sources',[]),'anchor_count':len(t.get('anchors') or []),'ambiguous':False}
            if details:
                for field in ('formal','physical_model','assumptions','misconceptions','formula','derivation','example','url'):
                    if t.get(field):item[field]=t[field]
                item['source_ids']=list(dict.fromkeys([*(t.get('sources') or []),*(t.get('anchors') or [])]))[:80]
                if anchor and usage.get(anchor):item['context_use']=usage[anchor]
                cached=c.execute('select source_pid,sense_id,payload,updated from term_detail_cache where canonical_id=?',(row['canonical_id'],)).fetchone()
                if _safe_detail(cached):
                    item['cached_detail']={**json.loads(cached['payload']),'source_paper':cached['source_pid'],'source_term':cached['sense_id'],'cached_at':cached['updated']}
            found.append(item)
            if len(found)>limit:break
        return {'query':q,'items':found[:limit],'ambiguous':len(found)>1,'ms':round((time.perf_counter()-start)*1000,1)}

def term_detail_lookup(canonical_id,paper_id=None):
    """Read a previously generated, source-attributed explanation for one exact sense."""
    if paper_id:w.permitted(paper_id)
    key=str(canonical_id or '')[:120]
    if not key:return {'cached':False}
    with w.GUARD,w.db() as c:
        row=c.execute('select source_pid,sense_id,payload,updated from term_detail_cache where canonical_id=?',(key,)).fetchone()
        if not _safe_detail(row):return {'cached':False}
        value=json.loads(row['payload'])
        return {'cached':True,'canonical_id':key,'source_paper':row['source_pid'],'source_term':row['sense_id'],'cached_at':row['updated'],'detail':value}

def term_detail_store(paper_id,term_id,text,evidence=None,model=''):
    """Cache a completed explanation under a paper-authored canonical sense ID.

    Aliases are intentionally not enough to merge meanings: only the explicit
    canonical_id assigned to the concept can reuse a detailed explanation.
    """
    pid=w.permitted(paper_id)
    folder=core.LIB/pid
    if (folder/'.standalone').exists():raise PermissionError('独立论文不进入跨论文词典')
    if not isinstance(text,str) or not text.strip() or len(text)>24000:raise ValueError('解释内容为空或过长')
    if not isinstance(term_id,str) or len(term_id)>80:raise ValueError('词义编号无效')
    source=folder/'published/analysis.json'
    if not source.is_file():source=folder/'paper.json'
    d=core.read(source)
    if ci.published(folder):
        t=ci.page({'paper':pid,'sense':term_id})
    else:
        t=next((x for x in inventory(d) if x['id']==term_id),None)
    if not t:raise ValueError('找不到对应词义')
    canonical=str(t.get('canonical_id') or '')
    if not canonical or len(canonical)>120:raise ValueError('词义缺少有效的跨论文编号')
    allowed=set()
    for group in ('units','assets','references','slides'):
        allowed.update(x.get('id','') for x in d.get(group,[]))
    allowed.add('fieldlab')
    clean=[]
    for e in (evidence or [])[:20]:
        if not isinstance(e,dict):continue
        kind=e.get('type')
        if kind=='paper' and e.get('id') in allowed:
            clean.append({'type':'paper','id':e['id']})
        elif kind=='library' and isinstance(e.get('paper'),str) and core.ID.fullmatch(e['paper']) and not w.private(e['paper']):
            target=core.LIB/e['paper']/'published'/'analysis.json'
            if ci.published(target.parent.parent):
                td=core.read(target)
                anchors={x.get('id','') for group in ('units','assets','references','slides') for x in td.get(group,[])}|{'fieldlab'}
                if e.get('anchor') in anchors:
                    clean.append({'type':'library','paper':e['paper'],'anchor':e['anchor'],'code':str(e.get('code',''))[:100]})
        elif kind=='web' and isinstance(e.get('url'),str):
            from urllib.parse import urlsplit
            u=urlsplit(e['url'])
            if u.scheme=='https' and u.hostname and not u.username and not u.password:
                clean.append({'type':'web','url':e['url'][:2000],'title':str(e.get('title',''))[:350]})
    value={'text':text.strip(),'evidence':clean,'model':str(model or '')[:120],
           'origin':'AI补充','source_title':str(d.get('title_zh') or d.get('title') or '')[:500],
           'doi':str(d.get('doi') or '')[:200]}
    now=int(time.time()*1000)
    with w.GUARD,w.db() as c:
        w.permitted(pid)
        c.execute('insert or replace into term_detail_cache values(?,?,?,?,?)',
                  (canonical,pid,term_id,json.dumps(value,ensure_ascii=False,separators=(',',':')),now))
    return {'cached':True,'canonical_id':canonical,'source_paper':pid,'source_term':term_id,'cached_at':now,'detail':value}

def expand(q):
    # Word-level and phrase equivalents only. No paper IDs or routing rules.
    pairs=[('卫星振动','卫星姿态抖动'),('条带误差','传感器姿态偏差'),('条带','沿轨误差'),('振动','姿态抖动'),('高程','海拔'),('海拔','高程相关偏差'),('误差','偏差'),('接缝','重叠推理'),('拼接','相邻分块'),('图块','分块'),('地形朝向','坡向'),('朝向','方位'),('陡峭','坡度'),('平地','坡度角接近零'),('风险','放大噪声'),('六百','600'),('激光点','激光足印'),('测高点','ICESat'),('真实概率','概率校准'),('成概率','概率校准'),('校准','分值'),('粒度','部分标签'),('标注','训练标签'),('集成','集成模型'),('三级','三个阶段'),('公平比较','固定验证集'),('产品之间','比较产品'),('统计像元','地图面积'),('数点','抽样比例'),('漏报','漏检'),('可靠性','用户精度'),('没对齐','错位'),('地区','区域'),('树冠','树木覆盖'),('多大','大小')]
    return list(dict.fromkeys(b for a,b in pairs if a in q and b not in q))
def search(q,pid=None,human=False,semantic=True,kind='',limit=60,scope=None):
    start=time.perf_counter(); q=str(q).strip()[:240];n=norm(q)
    if not n:return dict(items=[],mode='关键词',ms=0)
    if pid and not human:w.permitted(pid)
    ranked={};mode='本地关键词'
    with w.GUARD,w.db() as c:
        allowed=sync(c,human,pid)
        if scope is not None:allowed={p:s for p,s in allowed.items() if p in scope}
        if not allowed:return dict(items=[],mode=mode,ms=0)
        filt='pid in ('+','.join('?' for _ in allowed)+')'
        params=list(allowed)
        if kind:filt+=' and kind=?';params.append(kind)
        def add(row,score,reason):
            pid,a,k,co,cap,v,txt=row[:7];key=(pid,a)
            if pid not in allowed or (key in ranked and ranked[key][0]>=score):return
            at=norm(v).find(n);offset=max(0,at-45)
            ranked[key]=(score,dict(paper=pid,anchor=a,kind=k,code=co,caption=cap,content=('…' if offset else '')+v[offset:offset+340],secret=allowed[pid],reason=reason))
        match='txt match ?' if len(n)>=3 else 'instr(txt,?)>0'
        token='"'+n.replace('"','""')+'"' if len(n)>=3 else n
        for row in c.execute('select * from passages where '+filt+' and '+match,params+[token]):
            _,a,k,co,cap,v,txt=row
            if re.fullmatch(r'\d+(?:\.\d+)?%?',n) and not re.search(r'(?<![\d.])'+re.escape(n)+r'(?![\d.])',norm(cap)+' '+norm(v)):continue
            if re.fullmatch('[A-Za-z]{1,4}',q) and not re.search(r'(?<![a-z0-9])'+re.escape(q)+r'(?![a-z0-9])',cap+' '+v,re.I):continue
            score=200 if norm(co)==n else 160 if norm(v)==n or norm(cap)==n or norm(cap).startswith(n+'·') else 135 if n in norm(v) and k=='表格数据' else 124 if n in norm(cap) else 100
            add(row,score+{'概念':6,'图表':5,'公式':5,'主张':3,'课件':2}.get(k,0)-min(len(v)/800,1),'精确定位' if score>=160 else '关键词')
        if human and (not kind or kind=='笔记'):
            for r in c.execute("select * from records where deleted=0 and k in ('note','topic','term','personal','highlight')"):
                if r['pid'] not in allowed:continue
                import json
                v=json.loads(r['payload']);s=' '.join(str(v.get(x,'')) for x in ('memo','body','tags','topic','text','name','code'))
                if n in norm(s):add((r['pid'],v.get('anchor','fieldlab'),'笔记',v.get('code',''),'个人记录',s,norm(s)),141,'个人记录')
        public=[p for p in allowed if not allowed[p]]
        if semantic and public and not re.fullmatch(r'(?:[a-z0-9]+-[a-z0-9-]+|[0-9.%\-]+)',n) and len(n)>=3:
            # Local lexical expansion also works without model weights.
            grams=list(dict.fromkeys(re.findall(r'(?=([\u4e00-\u9fff]{2}))',n)+re.findall('[a-z]{3,}',n)))[:40]
            if grams:
                mode='本地关键词与短语'
                sql='select * from passages where '+filt+' and pid in ('+','.join('?' for _ in public)+') and ('+' or '.join('instr(txt,?)' for _ in grams)+')'
                for row in c.execute(sql,params+public+grams):
                    words=[g for g in grams if g in row['txt']]
                    if len(words)<min(2,len(grams)):continue
                    score=60*len(words)/len(grams)+sum(3 for z in words if z in row['caption'])+({'课件':5,'概念':4,'主张':3}.get(row['kind'],0))
                    add(row,score,'相关短语 · '+'、'.join(words[:4]))
            if (w.HOME/'model/model.onnx').is_file() and kind!='笔记':
                from .vectors import rerank
                try:
                    expanded=expand(n)
                    query=q+(' '+ ' '.join(expanded) if expanded else '')
                    for row,sim in rerank(c,query,public,kind):
                        txt=row['txt'];caption=norm(row['caption'])
                        overlap=sum(x in txt for x in grams)
                        bonus=min(6, sum(1 for x in expanded if x in txt)*1.4+sum(g in caption for g in grams)*.8)
                        bonus+=min(3,overlap*.4)
                        if row['kind'] in ('概念','课件','图表'):bonus+=1.8
                        add(row,100*sim+bonus,'本机语义'+(' · '+expanded[0] if expanded else ''))
                    mode+=' + E5' if c.execute('select 1 from vec limit 1').fetchone() else ' · 未建向量索引'
                except (RuntimeError,ImportError,OSError,ValueError):mode+=' · 模型不可用'
        items=[v for score,v in sorted(ranked.values(),key=lambda x:-x[0]) if human or not w.private(v['paper'])]
        return dict(items=items[:limit],total=len(items),mode=mode,ms=round((time.perf_counter()-start)*1000,1))
def index_source(pid):
    """Index original text only. Page images and remote embeddings are never requested."""
    from .jobs import archive
    folder=archive(pid)
    info=core.read(folder/'ingestion.json')
    for i in range(1,info['page_count']+1):
        w.permitted(pid)
        core.cache_page(folder,i,image=False)
    with w.GUARD,w.db() as c:
        w.permitted(pid)
        (folder/'pages/.indexed').touch()
        c.execute('delete from indexed where pid=?',(pid,))
        sync(c,False,pid)
        count=c.execute("select count(*) from passages where pid=? and kind='原页' and length(trim(content))>0",(pid,)).fetchone()[0]
    return dict(indexed=count,pages=info['page_count'])


