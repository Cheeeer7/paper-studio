"""Opt-in Responses gateway. Only retrieve allowed published material."""
import asyncio,re,json,httpx,uuid
from starlette.responses import JSONResponse, StreamingResponse
from contextlib import AsyncExitStack
from . import workspace as w, core,bridge,providers
from .lookup import search
def authorize(pid):
    w.permitted(pid)
    if not (core.archive(pid)/'published/analysis.json').exists():raise PermissionError()
def context(d):
    pid=d['paper'];authorize(pid)
    scope=d.get('scope','current')
    if scope=='current':return []
    ids={pid}
    if scope=='all':ids={p['id'] for p in w.catalog() if p['published']}
    elif scope.startswith('topic:'):
        topic=scope[6:]
        ids={r['paper'] for r in w.records() if r['kind']=='topic' and not r['deleted'] and not w.private(r['paper']) and r['value'].get('topic')==topic}
        if pid not in ids:raise PermissionError()
    elif scope!='paper':raise ValueError('未知范围')
    return search(d['query'],human=False,scope=ids,limit=6)['items']
async def answer(op,d):
    pid=d['paper'];authorize(pid)
    if not d.get('enabled'):raise PermissionError()
    payload=d.get('payload',{})
    scope={pid,*d.get('sources',[])}
    for p in scope:authorize(p)
    if op=='ask' and (not bridge.valid_payload(payload) or len(w.enc(payload).encode())>bridge.BODY_LIMIT):raise ValueError('请求范围或长度无效')
    if op=='ask':payload.update(store=False,stream=True)
    if d.get('provider'):
        if 'temporary' in d:raise ValueError('服务商配置不能与浏览器临时密钥混用')
        profile=providers.active_profile(d['provider'],d.get('revision'))
        if op=='ask':
            reasoning=payload.get('reasoning') or {}
            if not isinstance(reasoning,dict):raise ValueError('推理强度无效。')
            profile=providers.chat_profile(profile,payload.get('model'),reasoning.get('effort'))
        args=await asyncio.to_thread(providers.prepare,profile,'models' if op=='models' else 'responses',payload)
        # A selection can change while the DNS lookup is running. Never redirect a pending question.
        providers.active_profile(d['provider'],d.get('revision'))
        key=profile['key']
    else:
        if providers.current():raise ValueError('工作台已启用服务商，请刷新论文并确认连接设置')
        if d.get('temporary'):
            key=bridge.checked_key(d['temporary'])
        else:
            if not bridge.key_path().is_file():return JSONResponse({'error':'请先在连接设置填写Key，或配置Windows本机问读。'},401)
            key=bridge.load_key(bridge.key_path())
        path='/v1/models' if op=='models' else '/v1/responses'
        args={'method':'GET' if op=='models' else 'POST','url':'https://'+bridge.UPSTREAM+path,
              'headers':{'Authorization':'Bearer '+key,'Accept':'application/json' if op=='models' else 'text/event-stream, application/json'}}
        if op=='ask':args['json']=payload
    client=httpx.AsyncClient(trust_env=False,timeout=httpx.Timeout(100,connect=12),follow_redirects=False)
    req=client.build_request(**args)
    loop=asyncio.get_running_loop();task=asyncio.current_task()
    canceled=asyncio.Event()
    def stop():
        loop.call_soon_threadsafe(canceled.set)
        if task and not task.done():loop.call_soon_threadsafe(task.cancel)
    def clear():
        with w.GUARD:
            for p in scope:w.ACTIVE.get(p,set()).discard(stop)
    def register():
        with w.GUARD:
            for p in scope:authorize(p)
            if d.get('provider'):providers.active_profile(d['provider'],d.get('revision'))
            for p in scope:w.ACTIVE.setdefault(p,set()).add(stop)
    resources=AsyncExitStack()
    resources.push_async_callback(client.aclose)
    try:
        await resources.enter_async_context(providers.async_request_slot(canceled,purpose='ask'))
        await asyncio.to_thread(register)
        if canceled.is_set():raise asyncio.CancelledError()
        resp=await client.send(req,stream=True)
        resources.push_async_callback(resp.aclose)
        if (op=='ask' and d.get('provider') and 'reasoning' in args['json'] and
                await providers.retry_native_effort(profile,resp)):
            # No retry after any completion or metered response. The endpoint stays pinned.
            await resp.aclose();await asyncio.to_thread(register)
            if canceled.is_set():raise asyncio.CancelledError()
            args['json'].pop('reasoning',None)
            resp=await client.send(client.build_request(**args),stream=True)
            resources.push_async_callback(resp.aclose)
    except BaseException as e:
        await resources.__aexit__(type(e),e,e.__traceback__)
        await asyncio.to_thread(clear)
        if isinstance(e,(asyncio.CancelledError,PermissionError,ValueError)):raise
        return JSONResponse({'error':'上游连接未完成，请检查网络。'},502)
    async def cleanup():
        try:
            if resp.status_code in (429,503):
                exc=ValueError(str(resp.status_code));await resources.__aexit__(ValueError,exc,None)
            else:await resources.aclose()
        finally:await asyncio.to_thread(clear)
    if resp.status_code!=200:
        await cleanup()
        return JSONResponse({'error':'上游拒绝请求或暂时不可用'},resp.status_code if 400<=resp.status_code<600 else 502)
    if op=='models':
        try:
            buf=bytearray()
            async for part in resp.aiter_bytes():
                if len(buf)+len(part)>providers.MAX_BODY:raise ValueError('模型列表过长')
                buf.extend(part)
            return JSONResponse(providers.models(json.loads(buf),key))
        except (json.JSONDecodeError,UnicodeError,RecursionError):
            raise ValueError('模型列表格式不兼容') from None
        finally:await cleanup()
    mime=resp.headers.get('content-type','').split(';')[0].strip().lower()
    if mime not in ('text/event-stream','application/json'):
        await cleanup();return JSONResponse({'error':'返回格式异常'},502)
    event_id=uuid.uuid4().hex
    async def meter(event):
        if not isinstance(event,dict) or canceled.is_set() or any(w.private(p) for p in scope):return
        from . import usage
        await asyncio.to_thread(usage.record,'expand' if d.get('purpose')=='expand' else 'ask',payload.get('model'),
                                event.get('usage'),pid=pid,event_id=event_id)
    async def gen():
        nonlocal task
        task=asyncio.current_task()
        try:
            size=0
            if mime=='text/event-stream':
                # Canonical framing also fixes readers published before the client update.
                parser=providers.ResponseStream()
                async for line in resp.aiter_lines():
                    size+=len(line.encode('utf8'))+1
                    if size>bridge.OUTPUT_LIMIT or canceled.is_set() or any(w.private(p) for p in scope):return
                    event=parser.feed(line)
                    if event is None:continue
                    if event['type'] in ('response.completed','response.incomplete'):await meter(event.get('response'))
                    yield ('data: '+json.dumps(event,ensure_ascii=False,separators=(',',':'))+'\n\n').encode('utf8')
                    if event['type'] in ('response.completed','response.failed','response.incomplete','error'):return
                event=parser.flush()
                if event is not None and not canceled.is_set() and not any(w.private(p) for p in scope):
                    if event['type'] in ('response.completed','response.incomplete'):await meter(event.get('response'))
                    yield ('data: '+json.dumps(event,ensure_ascii=False,separators=(',',':'))+'\n\n').encode('utf8')
            else:
                data=bytearray()
                async for b in resp.aiter_bytes():
                    size+=len(b)
                    if size>bridge.OUTPUT_LIMIT or canceled.is_set() or any(w.private(p) for p in scope):return
                    data.extend(b)
                result=json.loads(data)
                await meter(result)
                if not canceled.is_set() and not any(w.private(p) for p in scope):yield bytes(data)
        except (ValueError,UnicodeError,RecursionError):
            if mime=='text/event-stream' and not canceled.is_set():
                yield b'data: {"type":"error","code":"invalid_response_event"}\n\n' 
        finally:await cleanup()
    return StreamingResponse(gen(),media_type=mime)

