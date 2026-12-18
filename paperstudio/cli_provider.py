"""One-shot, process-scoped Responses transport for the bundled Codex CLI.

Codex gets only a fresh loopback capability. The user's actual key, address and
provider account remain in this process; only Paper Studio's explicit input,
optional instructions and JSON schema cross the upstream boundary.
"""
from __future__ import annotations

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import tempfile
import threading
import time

import httpx

from . import providers

_LIMIT = 20 * 1024**2
_CAP = 'PAPERSTUDIO_LOCAL_CAPABILITY'


def _payload(request, instructions):
    # Codex prepends developer instructions, environment paths, tools and
    # project metadata. The final user message is the explicit host request.
    items = request.get('input')
    if not isinstance(items, list) or not items or not isinstance(items[-1], dict) or items[-1].get('role') != 'user':
        raise ValueError('Codex 未提交有效的任务内容。')
    parts = items[-1].get('content')
    if isinstance(parts, str):
        parts = [{'type':'input_text','text':parts}]
    if not isinstance(parts, list):
        raise ValueError('Codex 请求格式不兼容。')
    content = []
    for part in parts:
        if not isinstance(part, dict): raise ValueError('任务输入格式无效。')
        kind = part.get('type')
        if kind == 'input_text' and isinstance(part.get('text'),str):
            content.append(dict(type=kind,text=part['text']))
        elif kind == 'input_image' and isinstance(part.get('image_url'),str) and part['image_url'].startswith(
                ('data:image/jpeg;base64,','data:image/png;base64,','data:image/webp;base64,')):
            content.append(dict(type=kind,image_url=part['image_url']))
        else:
            raise ValueError('只允许发送本次选择的文字与内嵌页图。')
    # The CLI wraps each attached page in <image path="C:\..."> text.
    # The host always submits exactly one explicit text prompt after all pages.
    # Discard every wrapper, local filename and preceding environment message.
    if not content or not content[-1].get('text','').strip():raise ValueError('任务缺少正文。')
    prompt=content[-1]
    if prompt['text'].strip().startswith(('<environment_context>', '<image ', '</image>')):
        raise ValueError('没有可发送的正文。')
    content=[prompt]+[p for p in content if p['type']=='input_image']
    body = {'input':[{'role':'user','content':content}], 'tools':[]}
    if instructions:body['instructions']=instructions
    text = request.get('text') or {}
    if isinstance(text,dict) and 'format' in text:
        fmt = text['format']
        if not isinstance(fmt,dict) or fmt.get('type') not in ('json_schema','text'):
            raise ValueError('不支持的 Codex 输出格式。')
        if fmt['type']=='json_schema':
            if not isinstance(fmt.get('schema'),dict):raise ValueError('任务缺少输出结构。')
            body['text']={'format':dict(type='json_schema',name='paper_result',schema=fmt['schema'],strict=True)}
    return body


class _Relay(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False

    def handle_error(self, request, client_address):
        # Never print exception contexts, request bodies or headers to a GUI log.
        pass

    def is_set(self):
        return self.closed.is_set() or bool(self.stop and self.stop.is_set())


class _Handler(BaseHTTPRequestHandler):
    timeout=15
    server_version='PaperStudio'
    sys_version=''

    def log_message(self,*args):pass

    def _reject(self,status):
        self.send_response(status)
        self.send_header('Content-Length','0');self.send_header('Connection','close');self.end_headers()

    def _event(self,kind,**data):
        msg=dict(type=kind,sequence_number=self.sequence,**data);self.sequence+=1
        self.wfile.write(('data: '+json.dumps(msg,ensure_ascii=False,separators=(',',':'))+'\n\n').encode('utf8'))
        self.wfile.flush()

    def do_POST(self):
        server=self.server
        if (self.path!='/v1/responses' or self.client_address[0]!='127.0.0.1'
            or self.headers.get_all('Host')!=[server.authority] or self.headers.get('Origin') is not None
            or not secrets.compare_digest(self.headers.get('Authorization','').encode('latin1'),server.auth)):
            return self._reject(403)
        lengths=self.headers.get_all('Content-Length') or []
        if (self.headers.get('Transfer-Encoding') or self.headers.get('Content-Encoding','identity')!='identity'
            or len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit()
            or len(lengths[0])>9 or not 0<int(lengths[0])<=_LIMIT):
            return self._reject(413)
        if server.is_set() or not server.claim.acquire(False):return self._reject(409)
        begun=False
        try:
            request=json.loads(self.rfile.read(int(lengths[0])))
            if not isinstance(request,dict):raise ValueError('请求格式无效。')
            payload=_payload(request,server.state.get('instructions'))
            if server.is_set():return self._reject(409)
            self.send_response(200);self.send_header('Content-Type','text/event-stream')
            self.send_header('Cache-Control','no-store');self.send_header('Connection','close');self.end_headers()
            begun=True;self.sequence=0
            self._stream(payload)
        except Exception as exc:
            if server.is_set():return
            if isinstance(exc,(httpx.HTTPError,TimeoutError)):
                msg='模型连接中断，请检查服务商网络。'
            elif type(exc) is ValueError:
                msg=str(exc)[:160]
            else:msg='Codex 未能读取服务商响应，请检查服务配置。'
            if server.profile['key'] in msg:msg='服务商响应异常。'
            server.state['error']=msg
            if not begun:return self._reject(400)
            self._event('error',code='paperstudio_provider_error',message=msg)

    def _stream(self, payload):
        server=self.server;profile=server.profile
        ident='ps_'+secrets.token_hex(12)
        response=dict(id='resp_'+ident,object='response',model=profile['model'],created_at=int(time.time()))
        message=dict(type='message',id='msg_'+ident,role='assistant')
        coords=dict(item_id=message['id'],output_index=0,content_index=0)
        self._event('response.created',response=dict(response,status='in_progress',output=[]))
        self._event('response.output_item.added',output_index=0,item=dict(message,status='in_progress',content=[]))
        self._event('response.content_part.added',**coords,part=dict(type='output_text',text='',annotations=[]))
        commentary=set();sent=False
        # providers.events applies DNS pinning, TLS checks, body limits, no
        # redirects and the same nonstandard SSE decoder as the text probe.
        for event in providers.events(profile,payload,server,purpose=None):
            if server.is_set():return
            server.state['last_event']=time.monotonic()
            kind=event.get('type')
            if kind=='response.output_item.added':
                item=event.get('item') or {}
                if item.get('phase')=='commentary':commentary.add(event.get('output_index'))
            if kind=='response.output_text.delta' and event.get('output_index') not in commentary:
                delta=event.get('delta')
                if isinstance(delta,str) and delta:
                    sent=True
                    if server.on_text:server.on_text(delta)
                    self._event('response.output_text.delta',**coords,delta=delta)
            if kind!='response.completed':continue
            result=event.get('response')
            if isinstance(result,dict) and isinstance(result.get('id'),str) and result['id']:
                server.state['response_id']=result['id']
            if isinstance(result,dict) and isinstance(result.get('usage'),dict):server.state['usage']=result['usage']
            if not providers._success(result):raise ValueError('服务商没有返回完整的最终文本。')
            text=''.join(part['text'] for msg in result['output'] if isinstance(msg,dict) and msg.get('type')=='message'
                        and msg.get('phase')!='commentary' for part in msg.get('content') or [] if isinstance(part,dict)
                        and part.get('type')=='output_text' and isinstance(part.get('text'),str))
            if server.state.get('capture_completed') and 0<len(text.encode('utf8'))<=1500000:
                server.state['completed_text']=text
            if not sent:
                if server.on_text:server.on_text(text)
                self._event('response.output_text.delta',**coords,delta=text)
            part=dict(type='output_text',text=text,annotations=[])
            item=dict(message,status='completed',content=[part]);response.update(status='completed',output=[item])
            if 'usage' in server.state:response['usage']=server.state['usage']
            self._event('response.output_text.done',**coords,text=text)
            self._event('response.content_part.done',**coords,part=part)
            self._event('response.output_item.done',output_index=0,item=item)
            self._event('response.completed',response=response)
            return
        raise ValueError('服务商响应中断，未自动重发。')


@contextmanager
def launch(profile, *, stop=None, on_text=None, state=None, instructions=None):
    """Keep this context open until the exec/app-server subprocess exits.

    Append overrides *after* the usual flags but before exec's trailing `-`.
    A fresh launch is required for every turn. No implicit fallback or replay.
    """
    if profile is None:
        yield [],None
        return
    if not isinstance(profile,dict) or profile.get('effort') not in providers.EFFORTS:
        raise ValueError('请重新选择有效的全局模型。')
    providers.normalize(profile['url']);providers.bridge.checked_key(profile['key'])
    model=providers._clean(profile['model'],'模型',180)
    if len(profile['key'])>=8 and profile['key'] in model:raise ValueError('模型名称无效。')
    if stop and stop.is_set():raise InterruptedError()
    with tempfile.TemporaryDirectory(prefix='PS-Codex-',ignore_cleanup_errors=True) as home, _Relay(('127.0.0.1',0),_Handler) as server:
        server.authority='127.0.0.1:'+str(server.server_port)
        token=secrets.token_urlsafe(32);server.auth=('Bearer '+token).encode('ascii')
        server.profile=dict(profile);server.stop=stop;server.closed=threading.Event();server.claim=threading.Lock()
        server.state={} if state is None else state;server.state.pop('error',None);server.state.pop('usage',None);server.state.pop('completed_text',None)
        if instructions is not None:server.state['instructions']=instructions
        server.on_text=on_text
        allowed={'WINDIR','SYSTEMROOT','PROGRAMDATA','USERPROFILE','LOCALAPPDATA','TEMP','TMP','SYSTEMDRIVE','COMSPEC','APPDATA','PATH'}
        env={k:v for k,v in os.environ.items() if k.upper() in allowed}
        env.update(CODEX_HOME=home,NO_PROXY='127.0.0.1,localhost');env[_CAP]=token
        settings={'model_provider':'paperstudio','model':model,'history.persistence':'none',
                  'check_for_update_on_startup':False,'features.remote_plugin':False,'features.plugins':False,
                  'features.apps':False,'features.hooks':False,'features.shell_tool':False,
                  'features.apply_patch_freeform':False,'features.js_repl':False,'features.image_generation':False,
                  'features.multi_agent':False,'web_search':'disabled','project_doc_max_bytes':0,'analytics.enabled':False}
        source={'name':'Paper Studio','base_url':'http://'+server.authority+'/v1','env_key':_CAP,'wire_api':'responses',
                'requires_openai_auth':False,'supports_websockets':False,'request_max_retries':0,'stream_max_retries':0}
        if server.state.get('capture_completed'):source['stream_idle_timeout_ms']=1050000
        settings.update({'model_providers.paperstudio.'+k:v for k,v in source.items()})
        if profile['effort']!='auto':settings['model_reasoning_effort']=profile['effort']
        extra=[arg for key,value in settings.items() for arg in ('-c',key+'='+json.dumps(value,ensure_ascii=False))]
        worker=threading.Thread(target=server.serve_forever,args=(.05,),daemon=True,name='PS-Codex-relay')
        worker.start()
        try:yield extra,env
        finally:
            server.closed.set();server.shutdown();worker.join(2);env.pop(_CAP,None)
