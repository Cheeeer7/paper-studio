"""Single-user loopback application, served under the existing fixed address."""
import os,sys,io,json,asyncio,threading,time,tempfile,re,uuid,contextlib,hashlib
from pathlib import Path
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse,Response,FileResponse,HTMLResponse,StreamingResponse
from starlette.routing import Route
from starlette.concurrency import run_in_threadpool
from . import workspace as w,core,jobs,providers,storage,developer,extensions,imports
from . import docview,organizer,jackets,entries,reading_state,activity,fastpath
ROOT=core.ROOT
# FileResponse otherwise consults the Windows registry. With nosniff, a machine
# that associates .js with text/plain would display an inert desktop shell.
ASSET_MEDIA={'.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.svg':'image/svg+xml'}
def folder(pid):
    d=core.LIB/w.ident(pid)
    if d.resolve()!=d or (d/'.standalone').exists() or not (d/'ingestion.json').is_file():raise ValueError('找不到本机论文')
    return d
async def home(req):
    return FileResponse(ROOT/'templates/home.html',headers={'X-PaperStudio-Shelf-Instance':app.state.instance},media_type='text/html; charset=utf-8')
async def desk(req):
    text=(ROOT/'templates/desk.html').read_text('utf8')
    return HTMLResponse(text.replace('STUDIO_LOCAL_CAPABILITY',app.state.lab_key))

async def asset(req):
    fn=req.path_params['fn']
    if fn in ('LICENSE','THIRD-PARTY-NOTICES.txt'):
        path=ROOT/fn
        if not path.is_file() or path.resolve()!=path:
            return Response(status_code=404)
        return FileResponse(path,media_type='text/plain; charset=utf-8')
    if fn not in ('ask-media.js','ask-media.css','evidence37.js','evidence37.css','reading-state.js','flow36.js','learning.js','preferences36.js','studio36.css','entries.js','entries.css','home.css','home.js','desk.css','desk.js','pane.css','canopy.svg','glacier.svg',
                  'typeset.vendor.js','typeset.js','typeset.css','jobs.css','jobs.js','settings.css','settings.js','imports.css','imports.js','extras.js','extras.css','layout.js','recipe.js','controls.js','controls.css','lab.js','lab.css','manuscript.js','manuscript.css','organizer.js','organizer.css','docview.js','docview.css','teaching.js','teaching.css','atlas.js','atlas.css','atlas.vendor.js','atlas.worker.js','optimize.js','appearance.js','appearance.css','jackets.js','jackets.css','usage.js','usage.css'):return Response(status_code=404)
    return FileResponse(ROOT/'static'/fn,media_type=ASSET_MEDIA[Path(fn).suffix])
async def view(req):
    pid=req.path_params['pid'];p=folder(pid);f=req.path_params['fn'];secret=w.private(pid)
    if f=='reader.html':
        v=p/'published'/'online.html'
        if not v.exists():v=p/'published'/'reader.html'
        if not v.exists():return await raw(req)
        from .optimize import hosted_html
        from .teaching import enhance
        text=enhance(hosted_html(v),pid)
        if 'id="studio-session"' not in text:
            if secret:return await raw(req)
            return HTMLResponse(text)
        if secret:
            from .delivery import restrict
            text=restrict(text)
        elif (p/'source.pdf').is_file():
            from .evidence_store37 import hosted_html as evidence_html
            text=evidence_html(text,pid)
        text=text.replace('</head>','<script defer src="/static/appearance.js"></script></head>',1)
        session={'managed':True,'secret':secret,'records':w.records(pid),'pages':core.read(p/'ingestion.json')['page_count']}
        session.update(reading_state.reader_session(pid))
        session['extensions']=extensions.reader_access(pid)
        if not secret:
            session['memory']=jobs.memory(pid)
            with contextlib.suppress(ValueError):
                session['provider']=providers.current()
        text=text.replace('id="studio-session">{}</script>','id="studio-session">'+w.enc(session).replace('<',r'\u003c')+'</script>')
        return HTMLResponse(text)
    if f in ('analysis.json','course.pptx') and not secret:
        if not (p/'published'/f).is_file():return Response(status_code=404)
        return FileResponse(core.bounded(p,'published/'+f),filename=pid+'-'+f)
    if re.fullmatch(r'(?:media/[0-9a-f]{24}\.webp|modules/\d{2,4}\.pptx)',f):
        if secret and f.endswith('.pptx'):return Response(status_code=403)
        path=core.bounded(p,'published/'+f)
        if path.exists():return FileResponse(path)
    return Response(status_code=404)
async def raw(req):
    pid=req.path_params['pid'];p=folder(pid)
    if (p/'source.pdf').is_file():return FileResponse(p/'source.pdf',media_type='application/pdf')
    from html import escape
    return HTMLResponse('<meta charset=utf-8><main style="max-width:750px;margin:6vh auto;font:18px/1.8 Georgia,serif"><a href="/">← 书架</a><pre style="white-space:pre-wrap">'+escape((p/'pages/0001.txt').read_text('utf8'))+'</pre></main>')
async def page(req):
    p=folder(req.path_params['pid']);num=int(req.path_params['n'])
    if not 1<=num<=core.read(p/'ingestion.json')['page_count']:raise ValueError('无此原页')
    f=core.bounded(p,f'pages/{num:04d}.png')
    if not f.exists() and (p/'source.pdf').is_file():await run_in_threadpool(core.cache_page,p,num)
    if f.is_file():
        from .optimize import touch_cache
        touch_cache(f)
    return FileResponse(f) if f.exists() else await raw(req)
def source_map(pid):
    p=folder(pid)/'published/analysis.json'
    if not p.exists():return {}
    paper=core.read(p)
    return {r['id']:r.get('zh') or r.get('caption_zh') or r.get('title') or r.get('original','') for key in ('units','assets','references') for r in paper[key]}
def overview(desk=False):
    if app.state.offline or not storage.available():return fastpath.offline()
    papers=entries.catalog()
    if desk:
        with fastpath.read() as c:records=[w.unpack(r) for r in c.execute("SELECT * FROM records WHERE k='last' AND deleted=0 ORDER BY updated DESC")]
    else:records=w.records()
    for paper in papers:jackets.describe(paper)
    maps={}
    for r in records:
        if r['kind'] not in ('note','highlight','draft'):continue
        pid=r['paper']
        if pid not in maps:
            try:maps[pid]=source_map(pid)
            except ValueError:maps[pid]={}
        k=r['value'].get('anchor',r['id'])
        if k not in maps[pid]:r['orphan']=True
    if fastpath.serving:fastpath.enqueue_cards(papers)
    return dict(papers=papers,records=records,backups=[] if desk else w.backup_list(),model=(w.HOME/'model/model.onnx').is_file())

def api(op,d):
    pid=d.get('paper')
    if op=='jackets':return jackets.handle(d)
    if op=='entries':
        result=entries.handle(d)
        for p in result.get('papers',[]):jackets.describe(p)
        return result
    if op=='folders':return organizer.folders(d)
    if op=='topics':return organizer.topics(d)
    if op=='materials':return {'items':organizer.auxiliaries(str(d.get('q','')))}
    if op=='docview':return docview.handle(d)
    if op=='evidence37':
        from .evidence_store37 import reader
        return reader(pid,d.get('kind','paper'),d.get('raw',False))
    if op=='concept-graph':
        from .atlas import concept
        return concept(d,human=True)
    if op=='story-map':
        from .atlas import story
        return story(d,human=True)
    if op=='teaching-rules':
        from .teaching import rules
        return rules(d)
    if op=='guide':
        from . import __version__
        path=storage.LOCAL/'Guide'/(__version__+'.seen')
        if d.get('dismiss') is True:
            path.parent.mkdir(parents=True,exist_ok=True);path.touch()
        return {'version':__version__,'seen':path.exists(),'update':path.parent.exists() and any(path.parent.glob('*.seen'))}
    if op=='concepts':
        from .concept_index import page
        return page(d,human=True)
    if op=='catalog':return overview(d.get('desk') is True)
    if op=='notes':return fastpath.notes(d)
    if op=='reading-state':return reading_state.handle(d)
    if op=='activity':return activity.handle(d)
    if op=='cache':return fastpath.cache(d)
    if op=='model-routing':return providers.model_routing(d)
    if op=='processing-settings':return jobs.settings36(d)
    if op=='diagnostics':return dict(jobs.diagnostics36(d),performance=fastpath.metrics(''))
    if op=='job-events':return fastpath.job_events(d)
    if op=='imports':return imports.handle(d)
    if op=='index-source':
        from .lookup import index_source
        return index_source(pid)
    if op=='make-deck':
        from .lessons import make_deck
        folder(pid)
        result=make_deck(pid)
        return {'published':result.get('published',False)}
    if op=='extensions':return extensions.handle(d)
    if op=='replica':
        from . import replica
        return replica.handle(d)
    if op=='reader-tools':
        folder(pid)
        return extensions.reader_access(pid)
    if op=='usage':
        from . import usage
        return usage.summary()
    if op=='providers':return providers.handle(d)
    if op=='storage':return storage.handle(d)
    if op=='conversation':return storage.record_chat(d)
    if op=='developer':return developer.settings(d)
    if op=='jobs':return jobs.snapshot(preview=d.get('preview') is True)
    if op=='job-action':return jobs.action(d,preview=d.get('preview') is True)
    if op=='job-results':return jobs.results(pid)
    if op=='term-cache-get':
        if not pid:raise ValueError('缺少论文编号')
        from .lookup import term_detail_lookup
        return term_detail_lookup(d.get('canonical_id',''),pid)
    if op=='term-cache-save':
        if not pid:raise ValueError('缺少论文编号')
        from .lookup import term_detail_store
        return term_detail_store(pid,d.get('term_id',''),d.get('text',''),d.get('evidence',[]),d.get('model',''))
    if op=='term-lookup':
        if not pid:raise ValueError('缺少论文编号')
        w.permitted(pid)
        from .lookup import lexicon_lookup
        return lexicon_lookup(d.get('query',''),None,'',True,d.get('limit',12))
    if op=='locate':return dict(text=source_map(pid)[d['anchor']])
    if op=='state':return dict(secret=w.private(pid),records=w.records(pid))
    if op=='save':return w.save_record(d)
    if op=='history':return w.records(pid,True)
    if op=='privacy':
        if type(d.get('secret')) is not bool:raise ValueError('密级无效')
        return w.flags(pid,d['secret'])
    if op=='backup':
        with w.GUARD,w.db() as c:return dict(name=w.backup(c,True))
    if op=='restore':return w.restore(d['name'],d.get('apply') is True)
    if op=='search':
        from .lookup import search
        scope=[p['id'] for p in w.catalog(True) if p['secret']==(d['privacy']=='private')] if d.get('privacy') else None
        return search(d['q'],pid,human=True,semantic=d.get('semantic',True),kind=d.get('kind',''),scope=scope)
    if op=='index':
        from .vectors import build
        build();return {'ok':True}
    if op=='terms':
        from .concept_index import legacy_terms
        return legacy_terms()
    if op=='doi':
        if d.get('secret'):raise PermissionError()
        from .sources import import_text
        if d.get('mode') not in jobs.MODES:raise ValueError('请先选择处理方式')
        result=import_text(d.get('doi',''),d.get('text',''),d.get('title',''))
        jobs.enqueue(result['id'],d['mode'],d.get('story_map',False));return result
    if op=='context':
        from .gateway import context
        return context(d)
    if op=='status':
        from .bridge import key_path
        secret=w.private(pid)
        profile=None if secret else providers.current()
        from .teaching import instructions
        return {'teaching':'' if secret else instructions('ask'),'configured':bool(profile) or key_path().is_file(),'secret':secret,'memory':jobs.memory(pid),'provider':profile}
    raise ValueError('未知操作')
async def jacket_image(req):
    pid=req.path_params['pid'];fmt=req.path_params['fmt'];key=req.query_params.get('key','')
    if fmt=='thumb' and key in ('','current'):data=await run_in_threadpool(fastpath.thumb,pid,lambda:jackets.get(pid,fmt,key))
    else:data=await run_in_threadpool(jackets.get,pid,fmt,key)
    # Never let an earlier response be reused after a visibility change.
    w.permitted(pid)
    tag='"'+hashlib.sha256(data).hexdigest()+'"'
    if req.headers.get('if-none-match')==tag:return Response(status_code=304,headers={'ETag':tag})
    return Response(data,media_type='image/webp',headers={'ETag':tag})

async def post(req):
    op=req.path_params['op']
    if op in ('jackets','jacket-upload'):
        if storage.stale():return JSONResponse({'error':'资料目录已更改，请重启本机服务。'},409)
        import secrets
        if not secrets.compare_digest(req.headers.get('x-studio-lab',''),app.state.lab_key):raise PermissionError()
        if op=='jacket-upload':
            if not 0<int(req.headers.get('content-length','0'))<=12*1024**2:raise ValueError('请选择12 MB以内的图片。')
            pid=req.headers.get('x-paper','');w.permitted(pid)
            d=dict(action='custom',version=req.headers.get('x-version'),x=int(req.headers.get('x-x','50')),y=int(req.headers.get('x-y','50')))
            return JSONResponse(await run_in_threadpool(jackets.save,pid,d,await req.body()))
    if op in ('upload-file','entry-upload'):
        from urllib.parse import unquote
        name=unquote(req.headers.get('x-filename',''));ext=Path(name).suffix.lower()
        if ext not in (imports.ALLOWED|entries.ARCHIVES if op=='entry-upload' else imports.ALLOWED):raise ValueError('不支持此文件类型')
        if not 0<int(req.headers.get('content-length','0'))<=250*1024**2:raise ValueError('请选择250MB以内的文件')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/('data'+ext)
            with path.open('xb') as f:
                async for b in req.stream():
                    if f.tell()+len(b)>250*1024**2:raise ValueError('文件过大')
                    f.write(b)
            if op=='entry-upload':return JSONResponse(await run_in_threadpool(entries.upload,req.headers.get('x-paper'),path,name))
            return JSONResponse(await run_in_threadpool(imports.accept_upload,path,name))
    if op=='upload':
        mode=req.headers.get('x-paper-mode','')
        secret=req.headers.get('x-private')=='1'
        if mode not in jobs.MODES or (secret and mode!='catalog'):raise ValueError('请先选择处理方式，秘文仅可本地收录')
        with tempfile.TemporaryDirectory() as tmp:
            from urllib.parse import unquote
            name=imports._name(unquote(req.headers.get('x-filename','paper.pdf')))
            if not name.lower().endswith('.pdf') or Path(name).is_reserved():name='paper.pdf'
            path=Path(tmp)/name
            with path.open('wb') as out:
                async for block in req.stream():
                    if out.tell()+len(block)>250*1024**2:raise ValueError('文件超过250MB')
                    out.write(block)
            with path.open('rb') as handle:signature=handle.read(5)
            if not signature==b'%PDF-':raise ValueError('请选择PDF')
            result=await run_in_threadpool(core.ingest,path,None,secret,local_private_upload=secret)
            if not secret and not w.private(result['id']):await run_in_threadpool(jobs.enqueue,result['id'],mode,req.headers.get('x-story-map')=='1')
            return JSONResponse(result)
    if op in ('lab','manuscript','experiments'):
        import secrets
        if not secrets.compare_digest(req.headers.get('x-studio-lab',''),app.state.lab_key):raise PermissionError()
        size=int(req.headers.get('content-length','0'))
        if not 0<size<=(46 if op=='manuscript' else 24)*1024**2:raise ValueError('文件过大或缺少长度')
        from . import lab
        payload=await req.json()
        if not isinstance(payload,dict):raise ValueError('无效工作区请求')
        if op=='lab':return JSONResponse(await run_in_threadpool(lab.handle,payload))
        if op=='experiments':
            from .teaching import experiment
            return JSONResponse(await run_in_threadpool(experiment,payload))
        from . import manuscript
        root,_=lab.project(payload['project'])
        return JSONResponse(await run_in_threadpool(manuscript.handle,root,payload))
    if int(req.headers.get('content-length','0'))>4*1024**2:raise ValueError('内容过长')
    data=await req.json()
    if not isinstance(data,dict):raise ValueError('参数应为JSON对象')
    if storage.stale() and not (op=='storage' and data.get('action','status')=='status'):
        return JSONResponse({'error':'资料目录已更改，请重启本机服务。'},409)
    settings_only=op in ('processing-settings','diagnostics','model-routing','cache','usage','providers','developer','storage','replica','extensions','teaching-rules') or (op=='folders' and data.get('action')=='set-color-names')
    if settings_only and req.headers.get('x-paperstudio-settings')!='desk':
        return JSONResponse({'error':'请从工作台设置中操作'},403)
    if op=='export':
        folder(data['paper'])
        from .delivery import export_bytes
        blob,typ=await run_in_threadpool(export_bytes,data['paper'],data['format'],data.get('confirm') is True)
        return Response(blob,media_type=typ)
    if op in ('ask','models'):
        from .gateway import answer
        return await answer(op,data)
    start=time.monotonic()
    result=await run_in_threadpool(api,op,data)
    if op in ('notes','catalog','job-events','state','concepts','reading-state'):fastpath.metrics(op,(time.monotonic()-start)*1000)
    return JSONResponse(result)
async def evidence_image(req):
    from .evidence_store37 import image
    try:data=await run_in_threadpool(image,req.path_params['pid'],req.path_params['target'])
    except FileNotFoundError:return Response(status_code=404)
    return Response(data,media_type='image/webp',headers={'Cache-Control':'private, max-age=86400'})

async def entry_file(req):
    path,name,_=await run_in_threadpool(entries.file_info,req.path_params['blob'])
    return FileResponse(path,filename=name,media_type='application/octet-stream')
async def attachment(req):
    with w.GUARD:path,name=imports.attachment(req.path_params['blob'])
    return FileResponse(path,filename=name,media_type='application/octet-stream')
app=Starlette(routes=[*docview.routes(),Route('/api/evidence37/image/{pid}/{target}',evidence_image),Route('/entry-file/{blob}',entry_file),Route('/jacket/{pid}/{fmt}',jacket_image),Route('/api/imports/files/{blob}',attachment),Route('/',home),Route('/desk',desk),Route('/static/{fn}',asset),Route('/library/{pid}/published/{fn:path}',view),Route('/source/{pid}',raw),Route('/page/{pid}/{n:int}',page),Route('/api/v2/{resource:path}',developer.endpoint_v2,methods=['GET','POST']),Route('/api/v1/{resource:path}',developer.endpoint,methods=['GET']),Route('/api/{op}',post,methods=['POST'])])
app.state.lab_key=uuid.uuid4().hex+uuid.uuid4().hex
app.state.offline=False
app.state.instance='test'
app.state.host='127.0.0.1:8765'
from starlette.middleware.base import BaseHTTPMiddleware
async def guard(req,nextfn):
    if req.headers.get('host')!=app.state.host or req.headers.get('sec-fetch-site')=='cross-site':return Response(status_code=403)
    if req.url.path.startswith('/api/v2/') and req.headers.get('origin') not in (None,'http://'+app.state.host):return Response(status_code=403)
    if req.method=='POST' and not req.url.path.startswith('/api/v2/') and (req.headers.get('origin')!='http://'+app.state.host or req.headers.get('x-studio')!='2'):return Response(status_code=403)
    if req.url.path not in ('/','/desk','/api/storage') and not req.url.path.startswith('/static/') and storage.stale():
        return JSONResponse({'error':'资料目录已更改，请重启本机服务。'},409)
    if app.state.offline and req.url.path not in ('/','/desk','/api/catalog','/api/cache','/api/guide','/api/reading-state','/api/storage') and not req.url.path.startswith('/static/'):
        return JSONResponse({'error':'资料库离线，已保留本机题录。请接回资料盘后重启。'},503)
    try:r=await nextfn(req)
    except PermissionError:return JSONResponse({'error':'此资料不可供问读或工具访问'},403)
    except (KeyError,TypeError,ValueError,FileNotFoundError) as e:return JSONResponse({'error':str(e)[:180]},400)
    except Exception as e:return JSONResponse({'error':'操作失败，请检查本地文件、网络或模型配置。'+type(e).__name__},500)
    r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Cross-Origin-Resource-Policy':'same-origin','Content-Security-Policy':"frame-ancestors 'self'; base-uri 'none'; object-src 'none'; form-action 'none'"})
    if req.url.path.startswith('/jacket/') and 'etag' in r.headers:r.headers['Cache-Control']='private, no-cache, must-revalidate'
    if req.url.path.startswith('/viewer/'):r.headers['Content-Security-Policy']=docview.CSP
    if req.url.path.startswith('/static/'):r.headers['Cache-Control']='private, no-cache'
    if req.url.path.startswith('/dv/'):r.headers['Cache-Control']='private, max-age=3600'
    if req.url.path=='/desk':
        r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'"
    if req.url.path.startswith('/library/') and req.path_params.get('pid') and w.private(req.path_params['pid']):
        r.headers['Content-Security-Policy']+="; connect-src 'self'; img-src 'self' data: blob:"
    return r
app.add_middleware(BaseHTTPMiddleware, dispatch=guard)
def serve(root,state,port):
    state.mkdir(exist_ok=True,parents=True);instance=uuid.uuid4().hex
    app.state.instance=instance;app.state.host='127.0.0.1:'+str(port)
    rec=state/'instance';stop=state/('stop-'+instance)
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=port,access_log=False,log_level='error',proxy_headers=False,timeout_keep_alive=4))
    app.state.offline=not storage.initialize()
    fastpath.serving=True
    if not app.state.offline:
        core.LIB.mkdir(parents=True,exist_ok=True)
        jobs.startup(recover=True)
        from .optimize import startup
        startup()
        from .concept_index import prewarm
        prewarm()
    def watch():
        while not server.started and not server.should_exit:time.sleep(.05)
        rec.write_text(instance,encoding='ascii')
        if server.started and not server.should_exit and not app.state.offline:
            jobs.schedule()
            with contextlib.suppress(Exception):jackets.resume_failed()
        while not server.should_exit and not stop.exists():time.sleep(.15)
        server.should_exit=True
    threading.Thread(target=watch,daemon=True).start()
    try:server.run()
    finally:
        organizer.shutdown()
        if 'paperstudio.optimize' in sys.modules:sys.modules['paperstudio.optimize'].shutdown()
        jackets.shutdown()
        fastpath.serving=False
        if not app.state.offline and storage.available():jobs.shutdown(recover=True)
        if fastpath._backup_thread:fastpath._backup_thread.join(2)
        if 'paperstudio.lab' in sys.modules:sys.modules['paperstudio.lab'].shutdown()
        if rec.exists() and rec.read_text()==instance:rec.unlink()
        stop.unlink(missing_ok=True)

