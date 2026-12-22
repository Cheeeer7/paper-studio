"""Per-sentence teaching records, separate from the source text and editable translations."""
import re
from collections import Counter
from . import core

LEVELS=('brief','standard','complex','core')
def difficulty(text):
    s=text.casefold()
    checks={
        '长句':len(text.split())>=35,
        '从句':len(re.findall(r'\b(which|that|where|when|who|whose|whether|whereas|if)\b',s))>=2,
        '指代':bool(re.match(r'^(this|these|such|those|it)\b',s)),
        '限定':bool(re.search(r'\b(although|however|unless|rather than|in contrast|despite|only if|not necessarily)\b',s)),
        '推断':bool(re.search(r'\b(therefore|thus|consequently|implies|leads? to|resulting in|in order to|because)\b',s)),
        '统计':bool(re.search(r'\b(standard errors?|confidence intervals?|unbiased|stratified|variance|p.value|calibrated|correlation)\b',s)),
        '公式':bool(re.search(r'(?<![<>])=|∑|≈|±|\\frac',s))}
    return [k for k,v in checks.items() if v]

def check(d):
    units={u['id']:u for u in d['units']}
    targets=set(units)|{a['id'] for a in d['assets']+d['references']}
    concepts={t['id'] for t in d.get('terms',[]) if t.get('id')}
    seen=set();errors=[]
    for row in d.get('explanations',[]):
        k=row.get('anchor')
        if k not in units or k in seen:errors.append(f'无效或重复句段：{k}');continue
        seen.add(k)
        for key in ('gist','explanation','paragraph'):
            if not isinstance(row.get(key),str) or not row[key].strip():errors.append(f'{k} 缺少 {key}')
        if row.get('depth') not in LEVELS:errors.append(f'{k} 解释层次不明确')
        if row.get('explanation','').strip() in (units[k]['zh'].strip(),units[k]['en'].strip()):errors.append(f'{k} 不能用原译文代替释读')
        if not isinstance(row.get('syntax',''),str):errors.append(f'{k} 句法需要为文本')
        for field in ('reasoning_steps','assumptions','context_links','concept_ids','source_refs'):
            values=row.get(field,[])
            if not isinstance(values,list) or not all(isinstance(v,str) for v in values):
                errors.append(f'{k} {field} 须为字符串列表');continue
            if field in ('source_refs','context_links','concept_ids'):
                valid=concepts if field=='concept_ids' else targets
                for v in values:
                    if v not in valid:errors.append(f'{k} {field} 找不到 {v}')
    return errors

def report(d):
    rows={r['anchor']:r for r in d.get('explanations',[])}
    reasons={u['id']:difficulty(u['en']) for u in d['units']}
    counts=Counter(r['explanation'] for r in rows.values())
    return dict(total=len(reasons),explained=len(rows),errors=check(d),
                missing=[k for k in reasons if k not in rows],
                repeated=[k for k,r in rows.items() if counts[r['explanation']]>1],
                complex=[dict(anchor=k,why=v,missing=k not in rows,syntax=bool(rows.get(k,{}).get('syntax')))
                         for k,v in reasons.items() if v])

def publish_lessons(pid,items,revision):
    p=core.archive(pid)
    with core.storage.GUARD:
        d=core.read(p/'paper.json')
        if revision!=core.digest(p/'paper.json'):raise ValueError('源稿已变化')
        lookup={u['id']:u for u in d['units']}
        for row in items:
            k=row['anchor']
            if k not in lookup:raise ValueError('未知句段')
            row.setdefault('source_refs',[k])
            row.setdefault('context_links',[])
        return core.submit(pid,{'explanations':items},revision)

def _extras(d,p,page,anchors):
    """Use local page pixels, not model-generated illustrations or external links."""
    import hashlib,io
    from PIL import Image
    n=page['n']
    for row in page.get('assets',[]):
        index=row['at']-1;anchor=anchors[index];unit=d['units'][int(anchor[1:])]
        key=('f' if row['kind']=='figure' else 't')+str(1+sum(a['kind']==row['kind'] for a in d['assets']))
        asset=dict(id=key,page=n,kind=row['kind'],title=row['title'],after=anchor,
                   caption=unit['en'],caption_zh=unit['zh'],refs=[])
        if row.get('rows'):asset['rows']=row['rows']
        if row.get('box'):
            with Image.open(core.bounded(p,f'pages/{n:04}.png')) as im:
                box=tuple(round(q*(im.width if i%2==0 else im.height)/1000) for i,q in enumerate(row['box']))
                cropped=im.crop(box);buf=io.BytesIO();cropped.save(buf,format='PNG');data=buf.getvalue()
            digest=hashlib.sha256(data).hexdigest()
            asset.update(path='assets/auto-'+digest[:24]+'.png',box=[v/1000 for v in row['box']])
            dest=core.bounded(p,asset['path'])
            if dest.exists():
                if core.digest(dest)!=digest:raise ValueError('已有原图裁片校验失败，请检查素材')
            else:
                with dest.open('xb') as f:f.write(data)
        d['assets'].append(asset)
        d['explanations'][int(anchor[1:])]['source_refs'].append(key)
    for phrase in page.get('phrases',[]):
        d['phrases'].append(dict(id='W'+str(len(d['phrases'])+1),anchors=[anchors[phrase['at']-1]],
                                 **{k:v for k,v in phrase.items() if k!='at'}))
    for number in dict.fromkeys(page.get('bibliography',[])):
        k=anchors[number-1];u=d['units'][int(k[1:])];ref='ref'+str(len(d['references'])+1)
        d['references'].append(dict(id=ref,page=n,original=u['en'],zh=u['zh'],depth='bibliography'))
        d['explanations'][int(k[1:])]['source_refs'].append(ref)


def build_release(pid,results,memory,*,guard=None):
    """First-time publication only. Do not mix in, or overwrite, any human draft."""
    p=core.archive(pid)
    with core.storage.GUARD:
        src=p/'paper.json'
        base=core.digest(src)
        d=core.read(src)
        if (p/'published').exists() or d['page_notes'] or any(d.get(k) for k in core.COLLECTIONS+core.OPTIONAL):
            raise ValueError('已有手工源稿，不能用自动精读覆盖')
    if not results:raise ValueError('没有已完成页面')
    first=results[0];meta=first['meta']
    d.update(title=meta['title'] or d['title'],title_zh=meta['title_zh'],authors=meta['authors'] or d['authors'] or '原件未列明作者',
             overview={'lead':memory,'limit':results[-1]['limit'],'metrics':[]},explanations=[])
    last=None
    d['terms']=[];d['phrases']=[];d['reading_memory']=memory
    d['keywords']=list(dict.fromkeys(meta.get('keywords',[])))
    if not d.get('year') and re.fullmatch(r'\d{4}',meta.get('year','')):d['year']=meta['year']
    if not d.get('doi') and re.fullmatch(r'10\.\d{4,9}/[^\s?#]+',meta.get('doi','')):d['doi']=meta['doi']
    by_name={};story=[];links=[]
    for page in results:
        n=page['n'];anchors=[]
        d['page_notes'][str(n)]=page['lesson']
        provenance=page.get('_evidence37')
        if provenance is not None and len(provenance)!=len(page['pairs']):raise ValueError('句段证据数量不符')
        for i,row in enumerate(page['pairs']):
            section=row['section'] or '原文'
            if section!=last:
                d['sections'].append(dict(id='s'+str(len(d['sections'])),title=section,en=''))
                last=section
            anchor='u'+str(len(d['units']));anchors.append(anchor)
            d['units'].append(dict(id=anchor,page=n,section=d['sections'][-1]['id'],en=row['en'],zh=row['zh'],refs=[],
                                   note=row['explanation'],heading=row['gist']))
            lesson=dict(anchor=anchor,paragraph=f"p{n}-{row['paragraph']}",source_refs=[anchor],context_links=[],
                        **{k:row[k] for k in ('gist','explanation','syntax','depth')})
            if provenance is not None:
                trace=provenance[i]
                d['units'][-1].update(pages=trace['pages'],source_spans=trace['spans'],source_kind=trace['kind'])
                lesson['paragraph']=row['paragraph']
            if row['relates_previous'] and len(d['units'])>1:lesson['context_links']=[d['units'][-2]['id']]
            d['explanations'].append(lesson)
            for term in row.get('concepts',[]):
                key=(term['name'],term['en'],term['brief'],term.get('formal',''),term.get('physical_model',''))
                if key not in by_name:
                    new=dict(id='T'+str(len(by_name)),name=term['name'],en=term['en'],brief=term['brief'],
                             use=term['use'],origin='编者解释',sources=[anchor],anchors=[],usage={})
                    for field in ('aliases','physical_model','formal'):
                        if term.get(field):new[field]=term[field]
                    by_name[key]=new;d['terms'].append(new)
                item=by_name[key]
                if anchor not in item['anchors']:item['anchors'].append(anchor)
                item['usage'][anchor]=term['use']
                lesson.setdefault('concept_ids',[]).append(item['id'])
            if row.get('proof'):
                proof=row['proof']
                term=dict(id='EQ'+str(len(d['units'])),name=row['gist'],brief=row['explanation'],use=row['gist'],
                          origin='编者解释',sources=[anchor],anchors=[anchor],
                          formula=dict(anchor=anchor,label='公式推导',start=proof['start'],expression=proof['steps'][-1]['equation'],
                                       variables=proof['variables']),derivation=[dict(x,sources=[anchor],origin='编者推导') for x in proof['steps']])
                if proof.get('lemmas'):
                    term['formula']['lemmas']={x['id']:dict(start=x['start'],expression=x['steps'][-1]['equation'],
                        steps=[dict(step,sources=[anchor],origin='编者推导') for step in x['steps']]) for x in proof['lemmas']}
                term['scope']=[anchor];lesson.setdefault('concept_ids',[]).append(term['id'])
                d['terms'].append(term)
        if anchors:
            _extras(d,p,page,anchors)
            for block in page.get('story',[]):
                story.append(dict(anchors=anchors[block['start']-1:block['end']],title=block['title'],
                                  role=block['role'],purpose=block['purpose'],
                                  depends=[anchors[i-1] for i in block['depends']]))
            for edge in page.get('connections',[]):
                links.append((edge,anchors[edge['at']-1]))
            d['claims'].append(dict(id='c'+str(n),text=page['summary'],sources=anchors))
    if story:d['story_groups']=story
    # A relationship has to match one exact local sense on both sides. Avoid
    # silently making a historical assertion on the basis of similar names.
    lookup={}
    for term in d['terms']:
        for name in (term['name'],term.get('en')):
            if name:lookup.setdefault(name.strip(),set()).add(term['id'])
    by_id={t['id']:t for t in d['terms']}
    for edge,anchor in links:
        subjects=lookup.get(edge['subject'].strip(),set());dst=lookup.get(edge['target'].strip(),set())
        if len(subjects)!=1 or len(dst)!=1 or subjects==dst:continue
        term=by_id[next(iter(subjects))];other=next(iter(dst))
        if any(row['target']==other and row['kind']==edge['kind'] for row in term.get('connections',[])):continue
        term.setdefault('connections',[]).append(dict(target=other,kind=edge['kind'],why=edge['why'],
                                                tradeoff=edge['tradeoff'],sources=[anchor]))
    # An ambiguous alias is never matched outside of the reviewed sentence(s).
    from .terms import aliases,normalize_alias
    occurrences=Counter(key for t in d['terms'] for key in set(map(normalize_alias,aliases(t))))
    for t in d['terms']:
        if any(occurrences[normalize_alias(a)]>1 for a in aliases(t)):t['scope']=list(t['anchors'])
    hero=next((a['id'] for a in d['assets'] if a['kind']=='figure' and a.get('path')),None)
    if hero:d['overview']['figure']=hero
    d['pages_reviewed']=sorted(map(int,d['page_notes']))
    result=core.first_release(pid,d,base,guard)
    if not result.get('published'):raise ValueError(str(result['errors'][:3]))
    return result

def obj(**props):
    return {'type':'object','additionalProperties':False,'properties':props,'required':list(props)}

def array(schema):
    return {'type':'array','items':schema}

S={'type':'string'}
I={'type':'integer'}
step=obj(equation=S,reason=S)
lemma=obj(id=S,start=S,steps=array(step))
proof=obj(start=S,variables=array(obj(symbol=S,meaning=S,unit=S)),lemmas=array(lemma),
          steps=array(obj(equation=S,reason=S,between=array(step),uses=array(S))))
pair=obj(en=S,zh=S,section=S,paragraph=S,gist=S,explanation=S,syntax=S,
         depth={'type':'string','enum':list(LEVELS)},relates_previous={'type':'boolean'},
         concepts=array(obj(name=S,en=S,brief=S,use=S,aliases=array(S),formal=S,physical_model=S)),
         proof={'anyOf':[proof,{'type':'null'}]})
asset=obj(at=I,kind={'type':'string','enum':['figure','table']},title=S,box=array(I),rows=array(array(S)))
phrase=obj(at=I,quote=S,pattern=S,function=S,meaning=S,caution=S)
LEGACY_OUTPUT=obj(summary=S,lesson=S,terms=S,math=S,memory=S,limit=S,
           meta=obj(title=S,title_zh=S,authors=S,year=S,doi=S,keywords=array(S)),pairs=array(pair),
           assets=array(asset),phrases=array(phrase),bibliography=array(I))
from .terms import RELATION_TYPES
edge=obj(at=I,subject=S,target=S,kind={'type':'string','enum':list(RELATION_TYPES)},why=S,tradeoff=S)
OUTPUT=obj(**LEGACY_OUTPUT['properties'],connections=array(edge))
ROLES=('背景','问题','假设','方法','证据','结果','解释','局限','结论','延伸','其他')
block=obj(start=I,end=I,title=S,role={'type':'string','enum':list(ROLES)},purpose=S,depends=array(I))

def story_output():
    return obj(**OUTPUT['properties'],story=array(block))

STORY_GUIDE="""\n生成脉络：story按作者顺序完整划分本页pairs，start/end为从1起首尾均含的连续句号。每个句群只做一件事，可跨段或拆段；不得缺漏或重叠。role为科学或叙述作用；title简述该判断，purpose具体解释作者为何在此引入它、它如何连接上下文，不复述标题。depends只列本页明确支撑此判断的其他句群中的原句号，不把先后关系当证据，没有则[]。无句对时story为空数组。"""
GUIDE="""另生成精读稿：以原图校正双栏阅读顺序，pairs从上至下逐句覆盖实际正文，抄录完整英文en和准确中文zh，绝不把摘要当全文，不拼接推测缺失的跨页文字。section为章节名，paragraph为本页自然段号；meta按真实题头，第一页给出中文标题、作者、可检索关键词、明确的出版年及本篇DOI；其他页未提供则留空。limit写截至目前可确认的适用条件，后续书目页保留前文限制。
每句gist用短标题说出科学要点，explanation先讲科学逻辑再交代对后文的影响，不重复译文。简单事实brief，一般方法standard，复杂推理complex用约120–220字恢复省略的因果、条件和指代，关键统计core点明分母、单位、误差与边界。凡depth=complex或英文原句达到35词，syntax必须另写原文主干、修饰对象、指代及限定范围；其余可空。relates_previous只在确实依赖前句时为true。concepts写关键术语的定义、真实别名及本句用法；核心方法补充formal专业定义与physical_model实际作用机制，简单缩写留空。proof为正文公式写起点、变量含义与单位（无量纲标明）、每步等式、依据、可展开的中间步；用到辅助公式则在lemmas中给出其id和从头到尾的推导，并在主步骤uses列出对应id；非公式留null。已有结构化概念及推导时，页级terms、math只作简短索引。
以下引用均为本页pairs的1起始序号。图注、表题也作为句段，图内经纬度、刻度、色标不逐个抄成句子，讲清图轴、比较或关键数值。assets按原图逐项填写：at对应图注或表题，title为含原编号的中文标题，box为相对整页左上角的[左,上,右,下]千分坐标，精准包含图表和图例；表格另抄矩形rows含表头，难以准确转写则留原图和空数组。phrases只选具有复用价值的学术表达，at指向原句，quote逐字照抄原句片段，pattern给出可替换句式，function、meaning及caution说明用途含义与适用边界。书目逐条处理，bibliography列出本页书目条目所在句号，不虚构被引研究结果。无证据时返回空数组，不为填字段编造。
connections仅记录原句明确说明的关键概念关系，没有则[]，每页至多8项。at为依据句序号，subject和target用本文概念的精确名称。kind从主体指向其：理论基础prerequisite、组成part、所属类别category、演变来源derived、改进对象improves、替代方案alternative、一般形式special、等价equivalent、计算依赖calculation、应用场景application、辨析contrast、其他related。why说明依据，tradeoff指出变体收益与代价（未提及则空串）。不把共同出现当成关联。"""

def validate_asset(a,page):
    box=a['box'];rows=a['rows']
    if not a['title'].strip():raise ValueError('图表缺标题')
    if a['kind']=='figure' and (not box or rows):raise ValueError('插图缺少原始位置或混入表格')
    if box and (not page.get('image') or len(box)!=4 or not (0<=box[0]<box[2]<=1000 and 0<=box[1]<box[3]<=1000)
                or min(box[2]-box[0],box[3]-box[1])<4):raise ValueError('图表原页位置无效')
    if not box and not rows:raise ValueError('图表没有可核对内容')
    if rows and (not rows[0] or any(len(r)!=len(rows[0]) for r in rows)):raise ValueError('数据表列数不一致')

def _constant_count(proof):
    # Literal additions/subtractions have no symbolic variables. Accept only if
    # every equation is an exact integer identity. Do not invent placeholders.
    if proof['lemmas'] or not proof['steps']:return False
    for step in proof['steps']:
        for row in (step,*step['between']):
            eq=re.sub(r'\s+','',row['equation'].replace('−','-'))
            if not re.fullmatch(r'[+-]?\d{1,15}(?:[+-]\d{1,15})+=[+-]?\d{1,15}',eq):return False
            lhs,rhs=eq.split('=')
            if sum(int(n) for n in re.findall(r'[+-]?\d+',lhs))!=int(rhs):return False
    return True


def validate_proof(f,*,notice=None):
    if not f['steps'] or not f['start'].strip():raise ValueError('缺推导起点、步骤或变量')
    if not f['variables'] and not _constant_count(f):
        if notice is None:raise ValueError('缺推导起点、步骤或变量')
        notice('proof_variables','缺推导起点、步骤或变量')
    if any(not all(v[k].strip() for k in ('meaning','symbol','unit')) for v in f['variables']):raise ValueError('变量缺少含义或单位')
    names={x['id'] for x in f['lemmas']}
    if len(names)!=len(f['lemmas']) or any(not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,40}',name) for name in names):raise ValueError('辅助公式编号无效')
    for x in f['lemmas']:
        if not x['start'].strip() or not x['steps']:raise ValueError('辅助公式缺推导')
    if any(set(x['uses'])-names for x in f['steps']):raise ValueError('主公式引用了不存在的辅助公式')
    steps=[*f['steps'],*(v for x in f['steps'] for v in x['between']),*(v for x in f['lemmas'] for v in x['steps'])]
    if any(not x['reason'].strip() or not x['equation'].strip() for x in steps):raise ValueError('推导缺少等式或理由')

def numeric_conflict(row):
    # Compare like with like only: a percentage in both languages cannot
    # silently change its magnitude. Do not equate different converted units.
    pattern=r'(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(?:\\?[%％])'
    left,right=(re.findall(pattern,row[k]) for k in ('en','zh'))
    if len(left)==len(right)==1 and float(left[0])!=float(right[0]):return True
    return False


def table_conflict(asset,page):
    if asset['kind']!='table' or not asset['rows'] or not page.get('_blocks'):return False
    from .page_repair import words
    source=words(' '.join(t for _,_,t in page['_blocks']))
    cells=words(' '.join(t for row in asset['rows'] for t in row))
    # Only use a sufficiently text-backed PDF table as a hard check. Scans
    # and plots with rasterised data must continue to be checked by image.
    if sum(cells.values())<8 or sum((cells & source).values())<.85*sum(cells.values()):return False
    return any(re.fullmatch(r'\d{2,}|\d+\.\d+',v) and not source[v] for v in cells)


def missing_proof(row):
    return row['depth']=='core' and not row['proof'] and bool(re.search(r'\\begin\{(?:align|equation|array)|\$\$[^$]{1,140}?=',row['en']))


def validate_page(value,page,*,findings=None):
    import json
    from jsonschema import Draft202012Validator
    data=json.loads(value)
    def heuristic(code,detail,index):
        if findings is None:raise ValueError(detail)
        findings.append((code+':'+str(index),detail))
    schema=story_output() if 'story' in data else OUTPUT if 'connections' in data else LEGACY_OUTPUT
    if not Draft202012Validator(schema).is_valid(data): raise ValueError('精读稿格式不完整')
    if not data['memory'].strip() or not data['lesson'].strip() or not data['summary'].strip():raise ValueError('缺少主线或页解')
    if page['page']==1 and not (page.get('_chunk37') and page.get('part',1)>1) and not data['meta']['title_zh'].strip():raise ValueError('缺中文题名')
    if page.get('_chunk37') and [(r['en'],r['paragraph'],r['section']) for r in data['pairs']]!=page['_source37']:
        raise ValueError('原始句段、所属章节或段落已改变')
    if not data['pairs'] and len(page['text'].strip())>50:raise ValueError('本页未返回双语句段')
    if not data['limit'].strip():raise ValueError('缺少适用范围')
    if len(data['memory'])>1400:raise ValueError('上下文摘要超长')
    def at(i):
        if type(i)!=int or not 1<=i<=len(data['pairs']):raise ValueError('图表、书目或表达关联的句号无效')
        return data['pairs'][i-1]
    if 'story' in data:
        start=1
        for block in data['story']:
            if block['start']!=start or not start<=block['end']<=len(data['pairs']):raise ValueError('脉络句群不连续或重叠')
            if not block['title'].strip() or not block['purpose'].strip():raise ValueError('脉络节点缺少判断或叙述作用')
            for dep in block['depends']:
                at(dep)
                if start<=dep<=block['end']:raise ValueError('脉络句群不能引用自己')
            start=block['end']+1
        if start!=len(data['pairs'])+1:raise ValueError('脉络句群没有覆盖全部句子')
    if len(data.get('connections',[]))>8:raise ValueError('单页概念关系过多，请只选有依据的关键关系')
    for link in data.get('connections',[]):
        at(link['at'])
        if not all(link[k].strip() for k in ('subject','target','why')) or link['subject']==link['target']:
            raise ValueError('概念关系缺少依据或指向自身')
    for i in data['bibliography']:at(i)
    for ai,a in enumerate(data['assets'],1):
        at(a['at']);validate_asset(a,page)
        if table_conflict(a,page):heuristic('table_value','数据表数值与原页不一致',ai)
    for x in data['phrases']:
        if not all(x[k].strip() for k in ('quote','pattern','function')) or x['quote'] not in at(x['at'])['en']:
            raise ValueError('写作表达缺少原句依据')
    for pi,r in enumerate(data['pairs'],1):
        if any(not r[k].strip() for k in ('en','zh','gist','paragraph','explanation')):raise ValueError('精读句段缺内容')
        if r['explanation'].strip() in (r['zh'].strip(),r['en'].strip()):raise ValueError('讲解重复原文或译文')
        if (len(r['en'].split())>=35 or r['depth']=='complex') and not r['syntax'].strip():heuristic('complex_syntax','复杂句缺句法',pi)
        for c in r['concepts']:
            if not all(c[k].strip() for k in ('name','brief','use')):raise ValueError('概念缺少定义或本句用法')
        if re.fullmatch(r'@\d+(?:[ ,+]+@?\d+)*',r['en'].strip()):raise ValueError('精读句段原文编号未还原')
        if numeric_conflict(r):heuristic('percent_match','数值与原句百分比不一致',pi)
        if missing_proof(r):heuristic('proof_required','核心公式缺少推导',pi)
        f=r['proof']
        if f:
            validate_proof(f,notice=lambda code,detail:heuristic(code,detail,pi))
    from .page_repair import check_coverage
    try:check_coverage(data,page)
    except ValueError as exc:
        if not str(exc).startswith('原文覆盖或一致性不足：'):raise
        heuristic('pdf_coverage',str(exc),0)
    return data

def append_deck(pid,revision,slides):
    p=core.archive(pid)
    with core.storage.GUARD:
        if not (p/'published/reader.html').exists() or core.digest(p/'published/analysis.json')!=revision:raise ValueError('请先出版当前版本的精读稿')
        if (p/'published/course.pptx').exists() or core.read(p/'paper.json')['slides']:raise ValueError('此文已有课件，请使用版本编辑流程')
        if not isinstance(slides,list) or not slides:raise ValueError('须提供实际课件分镜')
        old=(p/'paper.json').read_bytes()
        new=core.submit(pid,{'slides':slides},revision)
        try:
            r=core.publish(pid,new['revision'])
            if not r['published']:raise ValueError(str(r['errors'][:3]))
            return r
        except BaseException:
            if not (p/'published/course.pptx').exists():
                temp=p/'.deck-draft.rollback';temp.write_bytes(old);temp.replace(p/'paper.json')
            raise

def make_deck(pid):
    """First course from a published reader, offline; commit only against the same revision."""
    from unicodedata import east_asian_width
    from .presentation import display
    with core.storage.GUARD:
        p=core.archive(pid);release=p/'published'
        if (p/'.standalone').exists():raise ValueError('独立稿不自动上架。')
        if not (release/'reader.html').exists() or not (release/'analysis.json').exists():
            raise ValueError('请先出版双语精读稿。')
        rev=core.digest(release/'analysis.json')
        if core.digest(p/'paper.json')!=rev:raise ValueError('源稿已变化，请先确认并出版。')
        d=core.read(release/'analysis.json')
        if d['slides'] or d.get('deck_import') or (release/'course.pptx').exists():
            raise ValueError('已存在课件或手工分镜，不会覆盖。')

    def plain(v):
        return re.sub(r'\s+',' ',display(v).replace('**','').replace(chr(96),'')).strip()
    def width(v):
        return sum(1 if east_asian_width(c) in ('W','F','A') else .64 for c in v)
    def select(seq,cap,n=1,omit=()):
        # Use whole, non-repeated sentences only. Never trim a number or qualification.
        out=[]
        for s in seq:
            s=plain(s)
            if s and s not in out and s not in omit and width(s)<=cap and not re.search(r'\\[a-zA-Z]+|\$\$',s):
                out.append(s)
                if len(out)>=n:break
        return out
    def first(seq,cap,omit=()):
        return next(iter(select(seq,cap,omit=omit)),'')
    def sentences(*seq):
        return [plain(v) for s in seq for v in re.split(r'(?<=[。！？；])|(?<=[.!?;])\s+|\n+',display(s)) if v.strip()]
    def linear(value):
        # Office Math here accepts Unicode linear notation, not arbitrary TeX macros.
        s=plain(value).strip('$').replace(r'\(','').replace(r'\)','').replace(r'\[','').replace(r'\]','')
        symbols={'alpha':'α','beta':'β','theta':'θ','Psi':'Ψ','sigma':'σ','epsilon':'ε','kappa':'κ',
                 'Delta':'Δ','tau':'τ','mu':'μ','phi':'φ','rho':'ρ','pi':'π','omega':'ω','sin':'sin',
                 'cos':'cos','tan':'tan','cdot':'·','times':'×','pm':'±','approx':'≈','sum':'∑',
                 'leq':'≤','geq':'≥','infty':'∞','left':'','right':''}
        s=re.sub(r'\\([A-Za-z]+)',lambda m:symbols.get(m[1],m[0]),s)
        for _ in range(3):
            s=re.sub(r'\\(?:d?frac)\{([^{}]+)\}\{([^{}]+)\}',r'(\1)/(\2)',s)
            s=re.sub(r'\\sqrt\{([^{}]+)\}',r'√(\1)',s)
            s=re.sub(r'\\(?:mathrm|text|operatorname)\{([^{}]+)\}',r'\1',s)
        s=re.sub(r'([_^])\{([^{}]+)\}',r'\1(\2)',s)
        return s if not re.search(r'[\\{}$]',s) and width(s)<=36 else ''

    units={u['id']:u for u in d['units']}
    sections={s['id']:s['title'] for s in d['sections']}
    xs={x['anchor']:x for x in d.get('explanations',[])}
    assets={a['id']:a for a in d['assets']}
    equations={t['formula']['anchor']:t for t in d.get('terms',[])
               if isinstance(t.get('formula'),dict) and t['formula'].get('anchor') in units}
    claims=[x for x in d['claims'] if x.get('text') and x.get('sources')]
    claimed={k for c in claims for k in c['sources'] if len(c['sources'])<=5}
    ov=d['overview'];slides=[]

    def add(module,title,lead,notes,anchors,body,figure=None,equation='',symbols=''):
        ids=[k for k in dict.fromkeys(anchors) if k in units or k in assets]
        if not ids or not title or not lead or not (body or figure or equation):return
        if not any(k in units for k in ids):ids.insert(0,assets[ids[0]]['after'])
        slide=dict(id='p'+str(len(slides)+1),module=module,title=title,lead=lead,notes=notes,
                   anchors=ids,body=body[:1],steps=body[1:])
        if figure:slide['figure']=figure
        if equation:slide.update(equation=equation,symbols=symbols)
        slides.append(slide)

    start=d['units'][0]['id']
    title=first([ov.get('title'),d['title_zh'],xs.get(start,{}).get('gist')],28) or first([d['title_zh']],59)
    lead=first(sentences(ov['lead'],*(c['text'] for c in claims)),74,[title])
    points=[];sources=[start]
    for m in ov.get('metrics',[]):
        value=plain(m.get('label'))+'：'+plain(m.get('value'))
        if m.get('sources') and width(value)<=56 and len(points)<3:
            points.append(value);sources.extend(m['sources'][:2])
    if not points:
        for c in claims:
            value=first(sentences(c['text']),65,[lead,title,*points])
            if value:
                points.append(value);sources.extend(c['sources'][:1])
            if len(points)>=3:break
    if not points:points=select(sentences(ov['lead'],ov['limit']),70,3,[lead,title])
    add('全文导读',title,lead,'\n\n'.join([d['title'],ov['lead'],ov['limit']]),sources,points)

    referenced=Counter(k for x in xs.values() for k in x.get('context_links',[]))
    ranked=[]
    for i,u in enumerate(d['units']):
        k=u['id'];x=xs.get(k,{});section=sections[u['section']]
        if re.search(r'致谢|贡献与编辑|利益声明|参考文献|著作权|acknowledg|bibliograph|references$',section,re.I):continue
        lesson=x.get('explanation') or u.get('detail') or u.get('note')
        if not lesson or plain(lesson)==plain(u['zh']):continue
        mapped=[a for a in assets.values() if a.get('after')==k or a['id'] in x.get('source_refs',[])]
        fig=next((a for a in mapped if a.get('path') and a['kind']=='figure' and width(a['title'])<=58),None)
        table=next((a for a in mapped if a['kind']=='table' and a.get('rows')),None)
        term=equations.get(k);expr=linear(term['formula'].get('expression')) if term else ''
        numeric=bool(re.search(r'\d+(?:[.,]\d+)?\s*(?:%|％|米|千米|公里|年|倍|个|m\b|km\b|±)',u['zh']))
        score={'core':8,'complex':5,'standard':3,'brief':1}.get(x.get('depth'),2)
        score+=5*(k in claimed)+4*bool(expr)+3*bool(fig)+3*bool(table)+2*numeric+2*bool(x.get('reasoning_steps'))
        score+=min(9,referenced[k]) if expr else min(3,referenced[k])
        title=first([x.get('gist'),u.get('heading'),term and term.get('name'),(fig or table or {}).get('title'),section],28)
        if not title:continue
        module=first([section],38) or title
        kind='公式' if expr else '读图' if fig else '数据' if numeric or table else '解释'
        ranked.append((score,i,kind,k,title,module,lesson,x,term,expr,fig,table))

    ranked.sort(key=lambda a:(-a[0],a[1]))
    quota=min(14,max(3,round(len(units)**.5)))
    selected={};sections_used=Counter();paragraphs=set();titles=set();figures=set()
    def pick(candidate,cap):
        score,i,kind,k,title,module,lesson,x,term,expr,fig,table=candidate
        sid=units[k]['section'];para=x.get('paragraph',k)
        if len(selected)>=quota or k in selected or title in titles or para in paragraphs or sections_used[sid]>=cap:return
        if fig and not expr and fig['id'] in figures:return
        if fig and not expr:figures.add(fig['id'])
        selected[k]=candidate;sections_used[sid]+=1;paragraphs.add(para);titles.add(title)
    for kind in ('公式','读图','数据','解释'):
        if candidate:=next((c for c in ranked if c[2]==kind),None):pick(candidate,2)
    for cap in (1,2,3):
        for candidate in ranked:pick(candidate,cap)
    for _,i,kind,k,title,module,lesson,x,term,expr,fig,table in sorted(selected.values(),key=lambda a:a[1]):
        u=units[k];anchors=[k];notes=[lesson,'原文：'+u['en'],'译文：'+u['zh']]
        prose=sentences(lesson,*x.get('reasoning_steps',[]),*x.get('assumptions',[]))
        lead=first(sentences(u['zh'])+prose,74,[title])
        if not lead:continue
        picture=None;symbols='';extra=[]
        if term:
            f=term['formula'];tokens=[]
            for v in f.get('variables',[]):
                token=plain(v.get('symbol'))+'：'+plain(v.get('meaning'))
                if v.get('unit'):token+='（'+plain(v['unit'])+'）'
                tokens.append(token)
            symbols='；'.join(tokens)
            notes.append('原式：'+display(f.get('expression'))+'\n'+symbols)
            if width(symbols)>98 and expr:
                # Intermediates in the proof belong in notes; keep the axes of the target equation.
                symbols='；'.join(token for token in tokens if any(s.strip() in expr for s in token.partition('：')[0].split('、')))
            if width(symbols)>98 or not symbols or '\\' in symbols:expr=''
            for step in term.get('derivation',[]):
                eq=linear(step.get('equation'))
                notes.append(display(step.get('equation'))+'　'+display(step.get('reason')))
                if eq and eq!=expr and step.get('reason'):extra.append(eq+'　'+plain(step['reason']))
        if not expr and fig:
            picture=fig['id'];anchors.append(picture)
            notes.extend([fig.get('caption_zh',''),fig.get('caption','')])
            extra.extend(sentences(fig.get('caption_zh','')))
        elif table:
            anchors.append(table['id'])
            notes.append('原表：'+table['title']+'\n'+'\n'.join(' | '.join(map(str,row)) for row in table['rows']))
            if not table.get('header_spans') and len(table['rows'][0])<=5:
                for row in table['rows'][1:]:
                    if len(row)==len(table['rows'][0]) and any(re.search(r'\d',str(v)) for v in row):
                        extra.append('；'.join(f'{h}：{val}' for h,val in zip(table['rows'][0],row)))
        body=select([*prose[:1],*extra,*prose[1:],*sentences(u['zh'])],39 if picture else 55 if expr else 73,
                    2 if picture or expr else 3,[title,lead])
        if not body and not picture and not expr:body=select(prose,204,1,[title,lead])
        add(module,title,lead,'\n\n'.join(filter(None,notes)),anchors,body,picture,expr,symbols)

    boundary=sentences(ov['limit'])
    end_title=first(boundary,28) or first([ov.get('title')],28)
    end_lead=first(boundary,74,[end_title])
    supporting=[c for c in claims if c.get('kind') in ('limit','limitation','inferred')] or claims[-2:]
    final_points=select(boundary+sentences(*(c['text'] for c in supporting)),73,3,[end_title,end_lead])
    if end_title and end_lead and final_points:
        add('结论与边界',end_title,end_lead,ov['limit'],[k for c in supporting for k in c['sources'][:1]],final_points)
    if not slides or slides[0]['module']!='全文导读' or len(slides)<2:
        raise ValueError('现有主线或释读不足以制作精选课件，请先补全内容或手工提交分镜。')
    from .deckcheck import paginate
    return append_deck(pid,rev,paginate(slides))


