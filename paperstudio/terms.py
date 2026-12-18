"""Position-specific lexical units shared by offline rendering, search and MCP."""
import re, hashlib, collections, json, unicodedata
from .workspace import code
def normalize_alias(value):
    return re.sub(r"\s+","",unicodedata.normalize("NFKC",str(value or "")).casefold().replace("−","-").replace("–","-").replace("’","'"))
def aliases(t):
    return list(dict.fromkeys(str(x).strip() for x in [t.get("name"),t.get("en"),*t.get("aliases",[])] if isinstance(x,str) and x.strip()))
RELATION_TYPES={
    'prerequisite':('理论基础','依赖此概念'), 'part':('构成要素','所属整体'),
    'category':('所属类别','细分类别'), 'derived':('演变来源','演变分支'),
    'improves':('改进对象','改进变体'), 'alternative':('替代方案','替代方案'),
    'special':('一般形式','特例'), 'equivalent':('数学等价','数学等价'),
    'calculation':('计算依赖','用于计算'), 'application':('适用场景','使用方法'),
    'contrast':('概念辨析','概念辨析'),'related':('相关概念','相关概念')}


def identity_key(pid,t,secret=False):
    """Never infer common identity from a spelling, translation or abbreviation alone."""
    canonical=t.get('canonical_id') or t.get('concept_id')
    if secret:return 'restricted:'+pid+':'+t['id']
    if canonical and canonical!=pid+':'+t['id']:return 'canonical:'+str(canonical)
    if t.get('formal') and t.get('en') and t.get('name') and not t.get('formula'):
        fields=[str(t.get(k) or '').strip() for k in ('name','en','domain','formal')]
        if len(fields[3])>=18:return 'definition:'+hashlib.sha256(json.dumps(fields,ensure_ascii=False).encode()).hexdigest()
    return 'source:'+pid+':'+t['id']

def locations(d):
    for u in d.get('units',[]):yield u['id'],u.get('en','')+'\n'+u.get('zh','')
    for a in d.get('assets',[]):yield a['id'],' '.join([a.get('caption',''),a.get('caption_zh',''),a.get('title',''),str(a.get('rows',[]))])
    for s in d.get('slides',[]):yield s['id'],' '.join([s['title'],s.get('notes',''),str(s.get('body',[]))])

def word(s):
    return (r'(?<![A-Za-z0-9_])' if re.match('[a-zA-Z0-9]',s) else '')+re.escape(s)+(r'(?![A-Za-z0-9_])' if re.search('[a-zA-Z0-9]$',s) else '')
def inventory(d):
    loc=dict(locations(d)); out=[];seen=set()
    for r in d.get('terms',[]):
        t=dict(r);seen.update([t['name'],*t.get('replaces',[])])
        out.append(t)
    for c in d.get('concepts',[]):
        if c['name'] not in seen:
            ident='V'+hashlib.sha256(c['name'].encode()).hexdigest()[:7].upper()
            out.append(dict(id=ident,name=c['name'],brief=c['definition'],sources=c['anchors'][:1],anchors=c['anchors'],origin='编者解释'))
    for t in out:
        words=sorted(set(aliases(t)),key=len,reverse=True)
        pat=re.compile('|'.join(word(s) if s.isupper() or len(s)<2 else '(?i:'+word(s)+')' for s in words))
        scope=t.get('scope',[]);skip=set(t.get('exclude',[]))
        hits=[k for k,v in loc.items() if k not in skip and (not scope or k in scope) and pat.search(v)]
        t['mentions']=hits
        t['anchors']=list(dict.fromkeys([*hits,*(k for k in t.get('anchors',[]) if (not scope or k in scope) and k not in skip)]))
        t['code']=code(d)+'-C-'+t['id'];t.setdefault('origin','编者解释')
        # Canonical identity is explicit across papers; otherwise a sense is safely namespaced.
        t.setdefault('canonical_id',str(t.get('concept_id') or f"{d['id']}:{t['id']}"))
        t.setdefault('domain',d.get('domain',''))
    return out
DETAIL_FIELDS=('formal','physical_model','assumptions','misconceptions','formula','derivation','example','url','sources','scope','exclude','problem','history','components','connections')
def compact(t,*,details=False,anchor=''):
    result={k:t.get(k) for k in ('id','canonical_id','domain','name','en','aliases','code','brief','use','origin')}
    result['sources']=t.get('sources',[])
    result['anchor_count']=len(t.get('anchors',[]))
    result['mentions_preview']=t.get('mentions',[])[:6]
    if anchor and t.get('usage',{}).get(anchor):result['use_here']=t['usage'][anchor]
    if details:
        result['details']={k:t[k] for k in DETAIL_FIELDS if t.get(k)}
        usage=t.get('usage') if isinstance(t.get('usage'),dict) else {}
        result['usage']={k:v for k,v in usage.items() if not anchor or k==anchor}
    return result
def exact_lookup(d,query,anchor='',details=False):
    q=normalize_alias(query)
    if not q:return {'items':[],'ambiguous':False}
    hits=[]
    for t in inventory(d):
        keys={normalize_alias(v) for v in [t.get('id'),t.get('canonical_id'),t.get('code'),*aliases(t)] if v}
        if q not in keys:continue
        if anchor and anchor not in t.get('mentions',[]) and anchor not in t.get('anchors',[]) and anchor not in t.get('scope',[]):continue
        hits.append(compact(t,details=details,anchor=anchor))
    return {'items':hits,'ambiguous':len(hits)>1}
def check(d):
    ids=set();where={k for k,_ in locations(d)}|{r['id'] for r in d.get('references',[])}
    errors=[];warnings=[];graph={}
    for t in d.get('terms',[]):
        k=t.get('id','')
        if not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,35}',k) or k in ids:errors.append('无效或重复词义编号 '+k)
        ids.add(k)
        for field in ('name','brief','sources'):
            if not t.get(field):errors.append(k+' 缺少 '+field)
        for s in t.get('sources',[])+t.get('scope',[])+t.get('anchors',[])+list(t.get('usage',{})):
            if s not in where:errors.append(k+' 未找到出处 '+s)
        graph[k]=t.get('requires',[])
        if t.get('origin')=='领域定义' and not t.get('url') and not any(a.startswith('ref') for a in t.get('sources',[])):errors.append(k+' 需要领域定义来源')
        if not t.get('use'):warnings.append(k+' 缺本文用法')
    done=set()
    def visit(k,stack):
        if k in stack:errors.append('前置概念循环 '+k);return
        if k in done:return
        for j in graph.get(k,[]):
            if j not in ids:errors.append(k+' 未知前置词义 '+j)
            else:visit(j,stack|{k})
        done.add(k)
    for t in d.get('terms',[]):
        links=t.get('connections',[])
        if not isinstance(links,list):errors.append(t['id']+' 概念关系应为数组');links=[]
        for item in links:
            if not isinstance(item,dict) or not isinstance(item.get('kind'),str) or item['kind'] not in RELATION_TYPES:
                errors.append(t['id']+' 概念关系类型无效');continue
            if not isinstance(item.get('target'),str) or item['target'] not in ids or item['target']==t['id']:
                errors.append(t['id']+' 概念关系目标无效');continue
            if not str(item.get('why') or '').strip() or not isinstance(item.get('sources'),list) or not item['sources'] or any(not isinstance(a,str) or a not in where for a in item['sources']):
                errors.append(t['id']+' 概念关系须有解释和出处')
            if item['kind']=='prerequisite':graph[t['id']]=[*graph[t['id']],item['target']]
        for target in t.get('related',[]):
            if target not in ids:errors.append(t['id']+' 未知关联 '+target)
    for k in ids:visit(k,set())
    if not errors:
        terms=inventory(d);by=collections.defaultdict(list)
        for t in terms:
            if not t['anchors']:warnings.append(t['name']+' 未匹配正文')
            for alias in set(map(normalize_alias,aliases(t))):by[alias].append(t)
        for k,v in by.items():
            if len(v)>1 and set.intersection(*(set(t['mentions']) for t in v)):warnings.append(k+' 有多个候选义项')
    for t in d.get('terms',[]):
        k=t['id']
        if 'canonical_id' in t and (not isinstance(t['canonical_id'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,119}',t['canonical_id'])):
            errors.append(t.get('id','?')+' canonical_id格式无效')
        derivation=t.get('derivation',[])
        if derivation is not None and not isinstance(derivation,list):errors.append(t.get('id','?')+' derivation应为步骤数组')
        if not isinstance(derivation,list):continue
        for step in derivation:
            if not isinstance(step,dict):errors.append(t.get('id','?')+' derivation步骤应为对象');continue
            for source in step.get('sources',[]):
                if source not in where:errors.append(t.get('id','?')+' 推导步骤缺少来源 '+str(source))
        if t.get('importance')=='core':
            for field,label in (('formal','专业定义'),('physical_model','作用模型')):
                if not t.get(field):warnings.append(k+' 核心概念缺少'+label)
        if t.get('formula'):
            if not derivation:warnings.append(k+' 公式缺少可逐步展开的推导')
            formula=t.get('formula') if isinstance(t.get('formula'),dict) else {}
            if formula.get('anchor'):
                if formula['anchor'] not in {u['id'] for u in d.get('units',[])}:errors.append(k+' 公式位置无效')
                lemmas=formula.get('lemmas',{})
                if not isinstance(lemmas,dict):errors.append(k+' 辅助公式应为对象');continue
                visited=set()
                def check_chain(name,path):
                    if name in path:errors.append(k+' 辅助公式循环：'+name);return
                    if name in visited:return
                    g=lemmas.get(name) if name else formula
                    if not isinstance(g,dict):errors.append(k+' 未定义辅助公式 '+name);return
                    chain=g.get('steps') if name else derivation
                    if not g.get('start') or not g.get('expression') or not isinstance(chain,list) or not chain or not isinstance(chain[-1],dict) or chain[-1].get('equation')!=g.get('expression'):
                        errors.append(k+' 推导起点或目标不完整 '+name);return
                    for row in chain:
                        if not isinstance(row,dict) or not row.get('reason') or not row.get('equation') or not row.get('sources') or any(a not in where for a in row['sources']):
                            errors.append(k+' 推导缺等式、依据或来源 '+name);continue
                        for dep in row.get('uses',[]):check_chain(dep,path|{name})
                        for part in row.get('between',[]):
                            if not isinstance(part,dict) or not part.get('reason') or not part.get('equation'):errors.append(k+' 补充推导缺理由或等式')
                    visited.add(name)
                check_chain('',set())
                for name in lemmas:check_chain(name,set())
            variables=formula.get('variables',[]) or t.get('variables',[])
            if not variables:warnings.append(k+' 公式缺少逐符号说明')
            for variable in variables:
                if not isinstance(variable,dict) or not variable.get('symbol') or not variable.get('meaning'):
                    warnings.append(k+' 公式有符号缺少含义');break
            for i,step in enumerate(derivation or []):
                if isinstance(step,dict) and (not (step.get('equation') or step.get('expression')) or not (step.get('reason') or step.get('explanation') or step.get('rationale'))):
                    warnings.append(f'{k} 推导第{i+1}步需写明等式与理由')
    return dict(ok=not errors,errors=errors,warnings=warnings)

