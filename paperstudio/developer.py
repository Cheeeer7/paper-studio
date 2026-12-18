"""Local read-only extension API. Only a digest is stored, separate from the paper archive."""
import hashlib
import hmac
import os
from pathlib import Path
import secrets
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from . import core, workspace as w

VERSION="1.0.0"
def keyfile():
    instance=hashlib.sha256(os.path.normcase(str(core.ROOT)).encode()).hexdigest()[:16]
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local'/'state')/'PaperStudio'/'Developer'/instance/'access.json'

def settings(data):
    with w.GUARD:
        version=data.get('version','v1')
        if version not in ('v1','v2','control'):raise ValueError('无效授权类型')
        path=keyfile() if version=='v1' else keyfile().with_name(version+'.json')
        act=data.get('action','status')
        token=None
        if act=='rotate':
            token=('ps_' if version=='v1' else 'ps_'+version+'_')+secrets.token_urlsafe(32)
            core.save(path,dict(digest=hashlib.sha256(token.encode('ascii')).hexdigest(),issued=core.now()))
        elif act=='disable': path.unlink(missing_ok=True)
        elif act!='status': raise ValueError('开发者设置操作无效')
        v=core.read(path) if path.exists() else {}
        result=dict(enabled=bool(v.get('digest')),issued=v.get('issued'),version=VERSION,
                    cli=str(core.ROOT/'paperstudio-cli.exe'),docs=str(core.ROOT/'DEVELOPER.md'))
        if token:result['token']=token
        return result

def allowed(header,version='v1'):
    path=keyfile() if version=='v1' else keyfile().with_name(version+'.json')
    if not path.is_file() or not header.startswith('Bearer ') or len(header)>128:return False
    try:
        stored=core.read(path)['digest']
        return hmac.compare_digest(stored,hashlib.sha256(header[7:].encode('ascii')).hexdigest())
    except (KeyError,ValueError,OSError):return False

OPS={
    'papers':('列出非秘在架论文',[]),
    'papers/{id}':('论文状态、页数和当前修订号',[]),
    'papers/{id}/pages/{n}':('按物理页获取原文，包括长页续读位置',['offset']),
    'papers/{id}/analysis':('获取已出版分析，不含个人记录',[]),
    'papers/{id}/study':('读取已保存的逐页研读稿和摘要',[]),
    'search':('检索非秘出版论文',['q','paper','limit','kind']),
    'terms':('按中英文名或缩写查询词义',['q','paper','limit']),
    'jobs':('处理进度，不含个人设置',[])
}

def schema():
    paths={}
    for name,(summary,args) in OPS.items():
        params=[]
        for key in ['id','n',*args]:
            path=key in ('id','n')
            if path and '{'+key+'}' not in name:continue
            spec={'type':'string'}
            if key in ('n','offset','limit'):
                spec={'type':'integer','minimum':0 if key=='offset' else 1}
                if key=='limit':spec['maximum']=50
            params.append({'name':key,'in':'path' if path else 'query','required':path or key=='q','schema':spec})
        paths['/'+name]={'get':{'summary':summary,'parameters':params,'responses':{
            '200':{'description':'JSON','content':{'application/json':{'schema':{'type':'object'}}}},
            '400':{'description':'参数错误'},'401':{'description':'未启用或令牌无效'},'404':{'description':'资料不可用'}}}}
    return {'openapi':'3.1.0','info':{'title':'Paper Studio • 本地只读接口','version':VERSION},
            'servers':[{'url':'http://127.0.0.1:8765/api/v1'}],
            'components':{'securitySchemes':{'local':{'type':'http','scheme':'bearer'}}},
            'security':[{'local':[]}],'paths':paths}

def read_api(route,q):
    from . import jobs,lookup
    with w.GUARD:
        if route=='papers':return {'items':w.catalog()}
        if route=='jobs':return jobs.snapshot()
        parts=route.split('/')
        pid=parts[1] if len(parts)>1 and parts[0]=='papers' else q.get('paper') or None
        if pid:
            p=jobs.archive(pid)
            if parts[0]=='papers':
                if len(parts)==2:return core.status(pid)
                if parts[2:]==['analysis']:return core.read(core.bounded(p,'published/analysis.json'))
                if parts[2:]==['study']:return jobs.results(pid)
                if len(parts)==4 and parts[2]=='pages':
                    page=core.page(pid,int(parts[3]),int(q.get('offset',0)))
                    page.pop('image',None)
                    return page
        if route in ('search','terms'):
            limit=int(q.get('limit','20'))
            word=q.get('q','').strip()
            if not 1<=limit<=50 or not 1<=len(word)<=240:raise ValueError('q为1至240个字符，limit为1至50')
            if route=='terms':return lookup.lexicon_lookup(word,pid,limit=limit)
            return lookup.search(word,pid,human=False,semantic=False,limit=limit,kind=q.get('kind',''))
        raise FileNotFoundError()

async def endpoint(request):
    if request.method!='GET':return JSONResponse({'error':'仅允许GET'},405)
    path=request.path_params['resource']
    if path=='openapi.json':return JSONResponse(schema())
    if not allowed(request.headers.get('authorization','')):
        return JSONResponse({'error':'未开启本机API或令牌无效'},401,headers={'WWW-Authenticate':'Bearer'})
    try:
        data=await run_in_threadpool(read_api,path,request.query_params)
        return JSONResponse(data)
    except (PermissionError,FileNotFoundError):return JSONResponse({'error':'资料不存在或不可用'},404)
    except (TypeError,ValueError,KeyError):return JSONResponse({'error':'无效参数或不可用的页面'},400)

READ_V2={
    'folders':'获准共享的手动文件夹名称','topics':'非秘论文的本地智能主题及归类依据','concept-graph':'指定词义的出处与关联','story-map':'读取已有论文脉络',
    'experiments':'随文实验能力，不执行代码','storage-audit':'本机存储统计，不读取私密内容','teaching-rules':'规则版本，不读取规则正文',
    'models':'本机模型与用途（不含地址与密钥）','concepts':'分页检索公开概念及真实建库进度','processing':'可选处理目标','projects':'已授权公开项目及成果清单',
    'sources':'已导入来源与数量','imports':'迁移进度与分类计数','documents':'资料、附件与版本索引',
    'collections':'来源文件夹和分类','explanations':'精读讲解，必填paper，可选anchor',
    'extensions':'可用扩展与授权能力','sync':'副本协议能力及远端预留状态',
    'reading-state':'指定paper的阅读锚点，不含笔记或选区','jobs':'逐篇研读进度'}
CONTROL={
    'models':['discover'],
    'jobs':['start','pause','resume'],
    'extensions':['toggle'],
    'imports':['pause','resume','extension','start'],
    'sync':['preview','push','pull','cancel'],
    'reading-state':['position']
}

def schema_v2():
    doc=schema()
    doc['info']={'title':'Paper Studio 3 · 本机扩展','version':'2.0.0'}
    doc['servers']=[{'url':'http://127.0.0.1:8765/api/v2'}]
    doc['components']['securitySchemes']['control']={'type':'http','scheme':'bearer','description':'独立的v2操作令牌'}
    doc['paths']={}
    for k,v in READ_V2.items():
        args=['paper','sense'] if k=='concept-graph' else ['paper'] if k=='story-map' else ['paper','anchor'] if k=='explanations' else ['paper'] if k=='reading-state' else ['paper','q','offset','limit'] if k in ('documents','concepts') else []
        item={'get':{'summary':v,'parameters':[{'name':a,'in':'query','required':a in ('paper','sense') and k not in ('documents','concepts'),
                'schema':{'type':'integer' if a in ('limit','offset') else 'string'}} for a in args],
                'responses':{'200':{'description':'JSON'},'401':{'description':'未授权'},'404':{'description':'不可用'}}}}
        if k in CONTROL:
            item['post']={'summary':'操作 · '+k,'security':[{'control':[]}],
                'requestBody':{'required':True,'content':{'application/json':{'schema':{'type':'object','required':['action'],
                    'properties':{'action':{'type':'string','enum':CONTROL[k]}}}}}},
                'responses':{'200':{'description':'JSON'},'400':{'description':'操作参数无效'},'401':{'description':'需要独立操作授权'}}}
        if k=='jobs':
            spec=item['post']['requestBody']['content']['application/json']['schema']
            spec['properties'].update(story_map={'type':'boolean','default':False},mode={'type':'string','enum':['catalog','study','study_deck']},papers={'type':'array','items':{'type':'string'}})
            spec['required'].append('papers');spec['if']={'properties':{'action':{'const':'start'}}};spec['then']={'required':['mode']}
        doc['paths']['/'+k]=item
    return doc

def v2read(path,q):
    from . import imports,jobs,extensions,replica
    if path in ('folders','topics','concept-graph','story-map','experiments','storage-audit','teaching-rules'):
        from . import organizer,atlas,teaching
        if path=='folders':return organizer.folders({},human=False)
        if path=='topics':return organizer.topics({'readonly':True})
        if path=='concept-graph':return atlas.concept({'paper':q['paper'],'sense':q['sense']},human=False)
        if path=='story-map':return atlas.story({'paper':q['paper']},human=False)
        if path=='experiments':return teaching.PUBLIC
        if path=='teaching-rules':return teaching.info()
        from .optimize import public_audit
        return public_audit()
    if path in ('sources','imports','documents','collections'):return imports.public(path,q)
    if path=='models':
        from .providers import handle
        value=handle({'action':'list'})
        return {'items':[{k:p[k] for k in ('id','name','model')} for p in value['items']], 'routes':dict(value['routes'],ask=value['active'])}
    if path=='processing':return {'modes':list(jobs.MODES)}
    if path=='projects':
        from .lab import published_projects
        return published_projects()
    if path=='concepts':
        from .concept_index import page
        return page(dict(q=q.get('q',''),paper=q.get('paper') or '',limit=int(q.get('limit',48)),offset=int(q.get('offset',0))),human=False)
    if path=='jobs':return jobs.snapshot()
    if path=='sync':return dict(protocol=1,providers=['local'],online=False,reserved=sorted(replica.RESERVED))
    if path=='extensions':
        return {'items':[{k:v for k,v in x.items() if k!='recipe'} for x in extensions.listing()['items']]}
    if path not in ('explanations','reading-state'):raise FileNotFoundError()
    with w.GUARD:
        pid=q.get('paper')
        p=jobs.archive(pid)
        if path=='explanations':
            data=core.read(p/'published/analysis.json')
            return {'items':[r for r in data.get('explanations',[]) if not q.get('anchor') or r['anchor']==q['anchor']]}
        with w.db() as c:
            row=c.execute('SELECT payload,stamp FROM reading_marker WHERE item=?',(pid,)).fetchone()
            point=dict(__import__('json').loads(row[0]),time=row[1]) if row else None
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='docview_state'").fetchone():
                raw=c.execute("SELECT position,updated FROM docview_state WHERE kind='paper' AND id=?",(pid,)).fetchone()
                if raw and (not row or raw[1]>row[1]):point=dict(__import__('json').loads(raw[0]),time=raw[1],format='pdf')
        return {'position':point,'items':[dict(id=r['id'],rev=r['rev'],time=r['time'],anchor=r['value'].get('anchor'),offset=r['value'].get('offset'))
             for r in w.records(pid) if r['kind']=='last' and not r['deleted'] and isinstance(r['value'],dict)]}

def v2write(path,data):
    from . import jobs,extensions,imports,replica
    if not isinstance(data,dict) or data.get('action') not in CONTROL.get(path,[]):raise ValueError('此操作不开放')
    if path=='models':
        from .providers import handle
        return handle({'action':'models','id':data['id']})
    if path=='jobs':
        if data['action']=='start' and data.get('mode') not in jobs.MODES:raise ValueError('请选择处理目标')
        return jobs.action(data)
    if path=='extensions':return extensions.handle(data)
    if path=='sync':return replica.handle(data)
    if path=='imports':
        if data['action']=='extension':return imports.handle(data)
        if data['action']=='start':
            with imports.LOCK:
                scan=imports.SCANS.get(data.get('id'))
                if not scan or scan.get('source')!='extension':raise PermissionError()
        return imports.handle(data)
    if path=='reading-state':
        with w.GUARD:
            pid=data['paper'];p=jobs.archive(pid)
            if data['anchor'] not in {r['id'] for r in core.read(p/'published/analysis.json')['units']}:raise ValueError('无效原文位置')
            if type(data.get('rev'))!=int:raise ValueError('需要rev')
            return w.save_record(dict(paper=pid,kind='last',id='reader.last',rev=data['rev'],value=dict(anchor=data['anchor'],offset=int(data.get('offset',0)))))
    raise FileNotFoundError()

async def endpoint_v2(req):
    path=req.path_params['resource']
    if req.method=='GET' and path=='openapi.json':return JSONResponse(schema_v2())
    version='control' if req.method=='POST' else 'v2'
    if not allowed(req.headers.get('authorization',''),version):return JSONResponse({'error':'需要独立的v2令牌'},401)
    try:
        if req.method=='GET':return JSONResponse(await run_in_threadpool(v2read,path,req.query_params))
        if req.method!='POST':return JSONResponse({'error':'方法不支持'},405)
        if req.headers.get('content-type','').partition(';')[0]!='application/json':return JSONResponse({'error':'需要JSON'},415)
        if not 0<int(req.headers.get('content-length','0'))<=2048*1024:return JSONResponse({'error':'请求过长或为空'},413)
        return JSONResponse(await run_in_threadpool(v2write,path,await req.json()))
    except (PermissionError,FileNotFoundError):return JSONResponse({'error':'资源不可用'},404)
    except (KeyError,TypeError,ValueError):return JSONResponse({'error':'操作参数或当前状态不匹配'},400)

