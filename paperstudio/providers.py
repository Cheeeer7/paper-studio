"""User-selected text and image providers. The DPAPI vault never travels with a paper."""
import asyncio
import hashlib
import threading
from contextlib import contextmanager, asynccontextmanager
import base64
import io
import ipaddress
import json
import os
import re
import socket
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from filelock import FileLock, Timeout

from . import bridge

EFFORTS = ('auto','none','minimal','low','medium','high','xhigh')
MAX_BODY = 2 * 1024 * 1024
MAX_IMAGE = 12 * 1024 * 1024
MAX_IMAGE_BODY = 4 * ((MAX_IMAGE + 2) // 3) + 256 * 1024
PURPOSES = ('catalog','study','research','ask','cover')
PUBLIC = ('id','name','url','model','effort','revision')


def location():
    home = os.environ.get('LOCALAPPDATA')
    if not home:
        raise ValueError('无法定位当前 Windows 账户的本地设置')
    return Path(home)/'PaperStudio'/'providers.dpapi'


def _read():
    path = location()
    if not path.is_file():
        return {'active':'','items':[]}
    try:
        if not 0 < path.stat().st_size <= MAX_BODY:
            raise ValueError
        data = json.loads(bridge.dpapi(path.read_bytes(), protect=False))
        if not isinstance(data['items'],list) or not isinstance(data['active'], str):
            raise ValueError
        return data
    except (OSError, KeyError, ValueError, TypeError):
        raise ValueError('无法读取当前 Windows 账户的服务商设置；原文件未被覆盖。') from None


def _save(data):
    path = location()
    encrypted = bridge.dpapi(json.dumps(data,ensure_ascii=False).encode('utf8'), protect=True)
    if len(encrypted)>MAX_BODY:
        raise ValueError('服务商设置过大')
    tmp = tempfile.NamedTemporaryFile(dir=path.parent,delete=False)
    try:
        with tmp:
            tmp.write(encrypted)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name,path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def _find(data,ident):
    for row in data['items']:
        if row['id']==ident:
            return row
    raise ValueError('服务商配置已变更，请刷新后再试')


def _public(row):
    return {k:row[k] for k in PUBLIC} | {'configured':True}


def current():
    data = _read()
    return _public(_find(data,data['active'])) if data['active'] else None


def active_profile(ident, revision):
    data = _read()
    if not ident or data['active']!=ident:
        raise ValueError('问读服务商已切换，请确认后重新发送')
    row = _find(data,ident)
    if not revision or row['revision']!=revision:
        raise ValueError('问读配置已更新，请确认后重新发送')
    return row


def _clean(s,label,length):
    if not isinstance(s,str) or not s.strip() or len(s)>length or not s.isprintable():
        raise ValueError(label+'无效')
    return s.strip()


def _public_ip(address):
    ip=ipaddress.ip_address(address)
    if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback
        or ip.is_link_local or ip.is_unspecified
        or ip.version==6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or ip in ipaddress.ip_network('64:ff9b::/96'))):
        raise ValueError('服务地址指向本机、内网或保留地址，请检查服务域名和 DNS 配置。')
    return ip


def normalize(value):
    value=_clean(value,'服务地址',512)
    try:
        u=urlsplit(value)
        host=(u.hostname or '').encode('idna').decode('ascii').lower()
        port=u.port
    except (ValueError,UnicodeError):
        raise ValueError('请输入有效的 HTTPS 服务地址') from None
    if (u.scheme!='https' or not host or u.username is not None or u.password is not None
        or port==0 or any(x in value for x in ('?','#','%','\\')) or u.netloc.endswith(':')):
        raise ValueError('请使用不含登录信息、查询或片段的 HTTPS 服务地址')
    try:
        ip=ipaddress.ip_address(host)
    except ValueError:
        if (len(host)>253 or '.' not in host or host.endswith(('.local','.localhost','.internal','.lan','.home'))
            or not re.search('[a-z]',host.split('.')[-1])
            or any(not re.fullmatch('[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',x) for x in host.split('.'))):
            raise ValueError('请输入公共服务域名')
    else:
        _public_ip(ip)
        host=f'[{ip}]' if ip.version==6 else str(ip)
    path=u.path.rstrip('/')
    if (not re.fullmatch(r'(?:/[A-Za-z0-9_~.-]+)*',path) or any(x in ('.','..') for x in path.split('/'))
        or path.endswith(('/models','/responses','/chat/completions','/images/generations'))):
        raise ValueError('请填基础地址，例如 https://example.org/v1，不含具体接口')
    if not path.endswith('/v1'):
        path+='/v1'
    return 'https://'+host+(f':{port}' if port and port!=443 else '')+path


_FAKE_POOLS=(ipaddress.ip_network('198.18.0.0/15'),ipaddress.ip_network('fc00::/18'))


def _tunnel_route(ip):
    """Ask the local Windows IP Helper for this destination's route; no network I/O."""
    if os.name!='nt':return False
    import ctypes as ct
    import struct
    try:
        api=ct.WinDLL('iphlpapi.dll',winmode=0x800)  # System32 only
        # sockaddr_in / sockaddr_in6, port 0. No DNS re-resolution or proxy probing.
        raw=(struct.pack('=HH4s8x',socket.AF_INET,0,ip.packed) if ip.version==4 else
             struct.pack('=HHI16sI',socket.AF_INET6,0,0,ip.packed,0))
        idx=ct.c_uint32()
        luid=ct.c_uint64()
        route=api.GetBestInterfaceEx
        route.argtypes=(ct.c_void_p,ct.POINTER(ct.c_uint32))
        convert=api.ConvertInterfaceIndexToLuid
        convert.argtypes=(ct.c_uint32,ct.POINTER(ct.c_uint64))
        if route(ct.create_string_buffer(raw),ct.byref(idx)) or not idx.value:return False
        if convert(idx,ct.byref(luid)):return False
        # NET_LUID.Info.IfType: IF_TYPE_PROP_VIRTUAL (Wintun) or IF_TYPE_TUNNEL.
        return luid.value >> 48 in (53,131)
    except (OSError,AttributeError,ct.ArgumentError):
        return False


def _endpoint(url, method):
    """Check every address then pin the connection to the validated IP, retaining TLS SNI."""
    u=urlsplit(normalize(url))
    try:
        addresses=socket.getaddrinfo(u.hostname,u.port or 443,type=socket.SOCK_STREAM)
    except OSError:
        raise ValueError('无法解析服务商域名，请检查网络与基础地址') from None
    if not addresses:
        raise ValueError('服务商域名没有可用地址')
    ips=[]
    # A configured HTTPS provider may use TUN fake DNS. Never grant this
    # exception to provider-supplied downloads, literal IPs or arbitrary LANs.
    try:ipaddress.ip_address(u.hostname)
    except ValueError:provider=method in ('models','responses','images/generations')
    else:provider=False
    for address in dict.fromkeys(a[4][0] for a in addresses):
        ip=ipaddress.ip_address(address)
        if provider and any(ip in pool for pool in _FAKE_POOLS):
            # normalize() already rejected non-public IP literals. An inactive
            # virtual family must not mask a valid, independently pinned answer.
            if _tunnel_route(ip):ips.append(ip)
        else:
            ips.append(_public_ip(ip))
    if not ips:
        raise ValueError('HTTPS 域名解析到了虚拟地址，但没有对应的 TUN 路由。请启用虚拟网卡或将该域名设为真实 DNS 解析。')
    ip=min(ips,key=lambda x:x.version)
    host=f'[{ip}]' if ip.version==6 else str(ip)
    target='https://'+host+(f':{u.port}' if u.port else '')+u.path+'/'+method
    return target,u.netloc,u.hostname


def prepare(profile, method, payload=None):
    if method not in ('models','responses','images/generations'):
        raise ValueError('不支持的服务商接口')
    target,host,sni=_endpoint(profile['url'],method)
    args={'url':target,'method':'GET' if method=='models' else 'POST',
          'headers':{'Host':host,'Authorization':'Bearer '+bridge.checked_key(profile['key']),
                     'Accept':'text/event-stream, application/json' if method=='responses' else 'application/json',
                     'Accept-Encoding':'identity'},
          'extensions':{'sni_hostname':sni}}
    if method=='responses':
        body={**payload,'model':profile['model'],'stream':True,'store':False}
        if profile['effort']=='auto' or _capability_key(profile) in _NO_EFFORT:
            body.pop('reasoning',None)
        else:
            body['reasoning']={'effort':profile['effort']}
        args['json']=body
    elif method=='images/generations':
        args['json']={'model':profile['model'],'prompt':payload['prompt'],'n':1,'size':'1024x1536'}
    return args


def _success(data):
    if not isinstance(data,dict) or data.get('status')!='completed' or data.get('error'):
        return False
    out=data.get('output')
    return isinstance(out,list) and any(
        isinstance(part,dict) and part.get('type')=='output_text'
        and isinstance(part.get('text'),str) and part['text'].strip()
        for msg in out if isinstance(msg,dict) and msg.get('type')=='message' and msg.get('phase')!='commentary'
        and isinstance(msg.get('content'),list) for part in msg['content'])


class ResponseStream:
    """Decode only public Responses events. Some gateways omit blank SSE separators."""
    def __init__(self):
        self.lines=[]
        self.name=''

    def flush(self):
        lines,self.lines=self.lines,[]
        name,self.name=self.name,''
        raw='\n'.join(lines).strip()
        if not raw or raw=='[DONE]':return None
        try:msg=json.loads(raw)
        except (ValueError,RecursionError):
            raise ValueError('流式响应中的事件不是完整JSON，请检查服务商的Responses接口。') from None
        if not isinstance(msg,dict):raise ValueError('流式事件格式不兼容。')
        if 'type' not in msg and name:msg['type']=name
        if not isinstance(msg.get('type'),str):
            raise ValueError('需要Responses事件，请确认服务商支持 /v1/responses。')
        return msg

    def feed(self,line):
        line=line.lstrip('\ufeff')
        if not line.strip():return self.flush()
        field,_,value=line.partition(':')
        if field=='event':
            previous=self.flush()
            self.name=value.strip()
            return previous
        if field!='data':return None
        value=value.removeprefix(' ')
        previous=None
        # Adjacent complete objects may appear without either a blank line or event field.
        if self.lines and value.lstrip().startswith(('{','[DONE]')) and self.lines[-1].rstrip().endswith('}'):
            try:json.loads('\n'.join(self.lines))
            except json.JSONDecodeError:pass  # a legal multiline data field
            else:previous=self.flush()
        self.lines.append(value)
        return previous


def _stream_messages(lines):
    parser=ResponseStream()
    for line in lines:
        message=parser.feed(line)
        if message is not None:yield message
    message=parser.flush()
    if message is not None:yield message


def _completed_stream(body,stats=None):
    streamed=False
    for d in _stream_messages(body.decode('utf-8-sig').splitlines()):
        kind=d['type']
        if kind=='response.output_text.delta' and d.get('delta'):streamed=True
        if kind=='response.completed':
            if stats is not None and isinstance(d.get('response'),dict) and isinstance(d['response'].get('usage'),dict):stats.update(d['response']['usage'])
            return _success(d.get('response')),streamed
        if kind in ('response.failed','response.incomplete','error'):return False,False
    return False,False


def models(data,key):
    items=data.get('data') if isinstance(data,dict) else None
    if not isinstance(items,list):
        raise ValueError('服务商未返回兼容的模型列表')
    out=[]
    for item in items:
        model=item.get('id') if isinstance(item,dict) else None
        if isinstance(model,str) and model.strip() and model.isprintable() and len(model)<=180 and key not in model and model not in out:
            out.append(model)
        if len(out)>=500:
            break
    return {'models':out}


def _probe(profile,action):
    started=time.monotonic()
    args=prepare(profile,'models' if action=='models' else 'responses',
                 {'input':'Reply only with OK.','tools':[],'max_output_tokens':512})
    try:
        with httpx.Client(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(12 if action=='models' else 55,connect=8)) as client:
            with client.stream(**args) as resp:
                if resp.status_code!=200:
                    if 'reasoning' in args.get('json',{}) and _unsupported_effort(resp):raise _UnsupportedEffort
                    code=resp.status_code
                    msg={400:'请检查模型、推理强度和 Responses 接口',401:'密钥未通过验证',403:'无此操作权限',
                         404:'未找到该接口或模型',429:'已触发频率或用量限制'}.get(code,'请求未成功，不跟随重定向')
                    raise ValueError(f'HTTP {code} · {msg}')
                mime=resp.headers.get('content-type','').partition(';')[0].strip().lower()
                body=bytearray()
                for block in resp.iter_bytes():
                    if len(body)+len(block)>MAX_BODY or time.monotonic()-started>90:
                        raise ValueError('服务商响应过长或超时')
                    body.extend(block)
        if action=='models':
            return models(json.loads(body),profile['key'])
        stats={}
        if mime=='text/event-stream' or bytes(body).removeprefix(b'\xef\xbb\xbf').lstrip().startswith((b'data:',b'event:')):
            ok,streamed=_completed_stream(body,stats)
        else:
            if body.lstrip().startswith(b'<'):
                raise ValueError('服务返回了网页而非模型结果，请检查基础地址和访问权限。')
            data=json.loads(body)
            if isinstance(data,dict) and 'choices' in data:
                raise ValueError('服务返回了Chat Completions格式，请选择支持Responses的接口。')
            ok,streamed=_success(data),False
            if ok:stats=data.get('usage') or {}
        from . import usage
        usage.record('test',profile['model'],stats)
        if not ok:
            raise ValueError('模型未返回完整文字，请检查是否支持 Responses')
        return {'ok':True,'model':profile['model'],'tokens':usage.total(stats),'ms':round(1000*(time.monotonic()-started)),'streamed':streamed}
    except _UnsupportedEffort:
        _NO_EFFORT.add(_capability_key(profile));return _probe(dict(profile,effort='auto'),action)
    except (TypeError,AttributeError,UnicodeError,json.JSONDecodeError,RecursionError):
        raise ValueError('服务商返回的内容格式不兼容') from None
    except (OSError,httpx.HTTPError):
        raise ValueError('服务连接失败，请检查网络、基础地址和证书') from None


def _update(data,d,action,ident):
    if action=='save':
        old=_find(data,ident) if ident else None
        if old and d.get('revision') and d['revision']!=old['revision']:
            raise ValueError('该配置已在另一窗口更新，请刷新')
        url=normalize(d.get('url'))
        key=d.get('key')
        if not key and not old and d.get('clone'):
            previous=_find(data,d['clone'])
            if url!=previous['url'] or d.get('revision')!=previous['revision']:raise ValueError('源服务已更改，请重新选择。')
            key=previous['key']
        if not key and old:
            if old['url']!=url:
                raise ValueError('服务地址已更改，请重新输入对应的 API Key')
            key=old['key']
        if not isinstance(key,str) or not key:
            raise ValueError('请填写 API Key')
        name=_clean(d.get('name'),'名称',80)
        model=_clean(d.get('model'),'模型',180)
        if len(key)>=8 and any(key in x for x in (name,url,model)):
            raise ValueError('请勿在名称、模型或地址中填写 API Key')
        effort=d.get('effort','high')
        if effort not in EFFORTS:
            raise ValueError('推理强度不受支持')
        if not old:
            if len(data['items'])>=100:
                raise ValueError('请先整理已有服务商配置')
            ident=uuid.uuid4().hex
            old={}
            data['items'].append(old)
        old.update(id=ident,name=name,url=url,model=model,effort=effort,
                   key=bridge.checked_key(key),revision=uuid.uuid4().hex)
        if d.get('use_for_cover') is True:
            data.setdefault('routes',{})['cover']=ident
        elif d.get('activate') is True:
            data['active']=ident
    elif action=='route':
        purpose=d.get('purpose')
        if purpose not in PURPOSES:raise ValueError('未知模型用途')
        if ident and not (purpose=='cover' and ident=='off'):_find(data,ident)
        if purpose=='cover':data.setdefault('routes',{})['cover']=ident
        else:data['active']=ident
    elif action=='select':
        if ident:
            _find(data,ident)
        data['active']=ident
    elif action=='delete':
        data['items'].remove(_find(data,ident))
        if ident==data['active']:
            data['active']=''
        for k,v in data.get('routes',{}).items():
            if v==ident:data['routes'][k]=None
    else:
        raise ValueError('未知服务商操作')
    _save(data)


def handle(d):
    if not isinstance(d,dict):
        raise ValueError('请求格式无效')
    action=d.get('action','list')
    ident=d.get('id') or ''
    if not isinstance(ident,str):
        raise ValueError('无效配置编号')
    if action=='discover':
        url=normalize(d.get('url'))
        key=d.get('key')
        if not key and ident:
            row=_find(_read(),ident)
            if row['url']!=url or row['revision']!=d.get('revision'):raise ValueError('地址或配置已更改，请重新输入密钥')
            key=row['key']
        return _probe(dict(url=url,key=bridge.checked_key(key or '')),'models')
    if action in ('models','test'):
        with request_slot(purpose=action):return _probe(_find(_read(),ident),action)
    path=location()
    try:
        if action=='list':
            data=_read()
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            with FileLock(str(path)+'.lock',timeout=5):
                data=_read()
                _update(data,d,action,ident)
    except (Timeout,OSError):
        raise ValueError('服务商设置不可写，请检查当前账户的本地应用目录') from None
    return {'active':data['active'],'routes':{k:v for k,v in data.get('routes',{}).items() if k=='cover'},'items':[_public(row) for row in data['items']]}


def route_profile(purpose):
    """Return the selected profile, None for built-in, or False for disabled cover art."""
    if purpose not in PURPOSES:raise ValueError('未知模型用途')
    data=_read()
    ident=data.get('routes',{}).get('cover','') if purpose=='cover' else data['active']
    if ident is None:raise ValueError('原服务配置已删除，请先在设置中重新选择模型。')
    if purpose=='cover' and ident=='off':return False
    return _find(data,ident) if ident else None


def chat_profile(profile, model=None, effort=None):
    """A request may override only the text model and effort, never its destination or credentials."""
    if model is None:model=profile['model']
    model=_clean(model,'模型',180)
    if re.search(r'[\\<>]|://',model) or (len(profile['key'])>=8 and profile['key'] in model):
        raise ValueError('模型标识无效。')
    if effort is None:effort=profile['effort']
    if effort not in EFFORTS:raise ValueError('推理强度不受支持。')
    return dict(profile,model=model,effort=effort)


def _cover_bytes(body):
    """Accept inline still images only; never fetch provider-supplied URLs."""
    from PIL import Image
    try:
        items=json.loads(body)['data']
        if not isinstance(items,list) or len(items)!=1:
            raise ValueError
        text=items[0]['b64_json']
        if not isinstance(text,str) or len(text)>4*((MAX_IMAGE+2)//3):
            raise ValueError
        raw=base64.b64decode(text,validate=True)
        if not 0<len(raw)<=MAX_IMAGE:
            raise ValueError
        with Image.open(io.BytesIO(raw),formats=('PNG','JPEG','WEBP')) as image:
            if image.width*image.height>16_000_000 or getattr(image,'is_animated',False):
                raise ValueError
            image.load()
        return raw
    except (KeyError,TypeError,ValueError,OSError,RecursionError,OverflowError,
            SyntaxError,Image.DecompressionBombError):
        raise ValueError('绘图服务须直接返回一张有效的PNG、JPEG或WebP图片（b64_json），不读取外部链接。') from None


def _draw_cover(profile,prompt,stop=None,*,pid=None):
    """One billable Images request. Do not retry, follow redirects or surface upstream content."""
    def check():
        if stop is not None and stop.is_set():
            raise ValueError('任务已停止')
    check()
    args=prepare(profile,'images/generations',{'prompt':prompt})
    check()
    try:
        started=time.monotonic()
        with httpx.Client(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(240,connect=12)) as client:
            with client.stream(**args) as r:
                check()
                if r.status_code!=200:
                    raise ValueError(f'绘图服务 HTTP {r.status_code}，请检查账户和图像模型。')
                if (r.headers.get('content-type','').partition(';')[0].strip().lower()!='application/json'
                    or r.headers.get('content-encoding','identity').lower()!='identity'):
                    raise ValueError('绘图服务未返回兼容的JSON数据。')
                body=bytearray()
                for block in r.iter_raw():
                    check()
                    if len(body)+len(block)>MAX_IMAGE_BODY or time.monotonic()-started>300:
                        raise ValueError('绘图响应过大或超时。')
                    body.extend(block)
        check()
        raw=_cover_bytes(body)
        check()
        from . import usage
        usage.record('cover',profile['model'],json.loads(body).get('usage'),pid=pid)
        return raw
    except (OSError,httpx.HTTPError):
        raise ValueError('绘图服务连接失败，请检查网络、基础地址和证书。') from None


def _events_once(profile,payload,stop=None,*,purpose='ask',pid=None):
    """Responses SSE with bounded output, no replay of failed/billable calls."""
    args=prepare(profile,'responses',payload)
    # Cover SVG is generated as text; use an idle timeout, not a wall-clock budget.
    idle=600 if purpose=='cover' else 1000 if getattr(stop,'state',{}).get('capture_completed') else 240
    with httpx.Client(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(idle,connect=12)) as client:
        with client.stream(**args) as r:
            if r.status_code!=200:
                if 'reasoning' in args['json'] and _unsupported_effort(r):raise _UnsupportedEffort
                if r.status_code in (429,503) and hasattr(stop,'state'):
                    after=r.headers.get('retry-after','')
                    if after.isascii() and after.isdigit() and len(after)<=6:stop.state['retry_after']=min(86400,int(after))
                raise ValueError(f'模型服务 HTTP {r.status_code}，请检查账户和模型能力。')
            if r.headers.get('content-type','').split(';')[0].strip().lower()=='application/json':
                b=bytearray()
                for part in r.iter_bytes():
                    if len(b)+len(part)>16*1024**2:raise ValueError('响应过长')
                    b.extend(part)
                try:result=json.loads(b)
                except (ValueError,RecursionError):raise ValueError('服务商未返回有效JSON。') from None
                if not isinstance(result,dict) or result.get('status')!='completed' or result.get('error'):
                    raise ValueError('上游响应未完成，未写入结果。')
                from . import usage
                if purpose:usage.record(purpose,profile['model'],result.get('usage'),pid=pid,event_id=result.get('id'))
                yield {'type':'response.completed','response':result}
                return
            def lines():
                total=0
                for line in r.iter_lines():
                    if stop and stop.is_set():raise ValueError('任务已停止')
                    total+=len(line.encode('utf8'))+1
                    if total>32*1024**2:raise ValueError('响应过长')
                    yield line
            for msg in _stream_messages(lines()):
                typ=msg['type']
                if typ in ('error','response.failed','response.incomplete'):
                    res=msg.get('response') if isinstance(msg.get('response'),dict) else {}
                    if hasattr(stop,'state') and isinstance(res.get('usage'),dict):
                        stop.state['usage']=res['usage']
                        if isinstance(res.get('id'),str) and res['id']:stop.state['response_id']=res['id']
                    err=res.get('error') or msg.get('error') or {}
                    detail=res.get('incomplete_details') or {}
                    code=err.get('code') if isinstance(err,dict) else None
                    code=code or msg.get('code') or (detail.get('reason') if isinstance(detail,dict) else None)
                    if code in ('insufficient_quota','billing_hard_limit_reached'):
                        raise ValueError('服务商额度不足，处理进度已保存。')
                    if code=='rate_limit_exceeded':raise ValueError('服务商限流，稍后自动继续。')
                    if code in ('content_filter','invalid_api_key','invalid_request_error','model_not_found','unsupported_parameter'):
                        raise ValueError('服务商拒绝请求，请检查模型、权限或内容限制。')
                    if code=='max_output_tokens':raise ValueError('已达到上游单次输出上限。')
                    if typ=='response.incomplete' or code in ('server_error','timeout','overloaded','stream_disconnected'):
                        raise ValueError('上游未完成本次输出。')
                    raise ValueError('上游报告请求失败，请检查服务状态。')
                if typ=='response.completed':
                    if not isinstance(msg.get('response'),dict) or msg['response'].get('status')!='completed' or msg['response'].get('error'):raise ValueError('服务商没有返回完整的结果。')
                    from . import usage
                    if purpose:usage.record(purpose,profile['model'],msg['response'].get('usage'),pid=pid,event_id=msg['response'].get('id'))
                yield msg
                if typ=='response.completed':return
    raise ValueError('上游响应中断，未写入结果。')


def generate(profile,prompt,schema,image=None,cancel=None,on_text=None):
    stop=cancel
    if stop and stop.is_set():raise ValueError('任务已停止')
    content=[{'type':'input_text','text':prompt}]
    if image:
        b=Path(image).read_bytes() if isinstance(image,(str,Path)) else bytes(image)
        content.append({'type':'input_image','image_url':'data:image/png;base64,'+base64.b64encode(b).decode('ascii')})
    payload={'input':[{'role':'user','content':content}],'text':{'format':{'type':'json_schema','name':'paper_result','schema':schema,'strict':True}}}
    for event in events(profile,payload,stop,purpose='study'):
        if on_text and event.get('type')=='response.output_text.delta' and isinstance(event.get('delta'),str):
            on_text(len(event['delta']))
        if event.get('type')!='response.completed':continue
        res=event['response']
        if not _success(res):raise ValueError('未取得完整的结构化内容')
        text=''.join(c['text'] for item in res['output'] if item.get('type')=='message' and item.get('phase')!='commentary' for c in item.get('content',[]) if c.get('type')=='output_text')
        value=json.loads(text)
        from jsonschema import Draft202012Validator
        if not Draft202012Validator(schema).is_valid(value):raise ValueError('返回内容不符合讲解结构')
        return value,int((res.get('usage') or {}).get('total_tokens',0))
    raise ValueError('未收到模型结果')


# Processing roles are independent of the interactive chat selector. Provider IDs
# (never keys) are the only links; all writes use the same atomic DPAPI vault.
_ROLE_DEFAULTS={'lead':'xhigh','helper':'medium','review':'xhigh'}


def _roles(data):
    cfg=data.get('model_routing') or {}
    mode=cfg.get('mode','single')
    roles={}
    for key,effort in _ROLE_DEFAULTS.items():
        item=cfg.get('roles',{}).get(key,{})
        roles[key]={'id':item.get('id',''),'effort':item.get('effort',effort)}
    if mode=='single':
        for item in roles.values():item['id']=''
    elif mode=='dual':roles['review']=dict(roles['lead'])
    return mode,roles


def _routing_view(data):
    mode,roles=_roles(data)
    items=[{k:row[k] for k in ('id','name','model','effort','revision')} for row in data['items']]
    configured={row['id'] for row in items}
    missing=[k for k,item in roles.items() if item['id'] and item['id'] not in configured]
    revision=hashlib.sha256(json.dumps([mode,roles,data['active'],[(p['id'],p['revision']) for p in items]],sort_keys=True).encode()).hexdigest()
    return dict(mode=mode,roles=roles,active=data['active'],revision=revision,items=items,
                efforts=list(EFFORTS),missing=missing)


def model_routing(d):
    if not isinstance(d,dict):raise ValueError('无效的模型组合。')
    action=d.get('action','get')
    if action=='get':return _routing_view(_read())
    if action not in ('set','reset'):raise ValueError('未知模型组合操作。')
    path=location();path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with FileLock(str(path)+'.lock',timeout=5):
            data=_read();previous=_routing_view(data)
            if 'revision' in d and previous['revision']!=d['revision']:raise ValueError('服务或模型组合已更新，请重新打开设置。')
            if action=='reset':data.pop('model_routing',None)
            else:
                mode=d.get('mode');roles=d.get('roles',{})
                if mode not in ('single','dual','custom') or not isinstance(roles,dict) or set(roles)-set(_ROLE_DEFAULTS):
                    raise ValueError('请选择同源、双模型或自由组合。')
                config={}
                for name,default in _ROLE_DEFAULTS.items():
                    item=roles.get(name,{})
                    if not isinstance(item,dict) or set(item)-{'id','effort'}:raise ValueError('无效的模型职责。')
                    ident=item.get('id','');effort=item.get('effort',default)
                    if not isinstance(ident,str) or effort not in EFFORTS:raise ValueError('请选择有效的模型和推理强度。')
                    if mode=='single':ident=''
                    if mode=='dual' and name=='review':config[name]=dict(config['lead']);continue
                    if ident:_find(data,ident)
                    config[name]=dict(id=ident,effort=effort)
                data['model_routing']=dict(mode=mode,roles=config)
            _save(data);return _routing_view(data)
    except (Timeout,OSError):raise ValueError('无法保存模型组合，请稍后重试。') from None


def role_effort(role):
    if role not in _ROLE_DEFAULTS:raise ValueError('未知模型职责。')
    return _roles(_read())[1][role]['effort']


def role_binding():
    """An in-progress job may not silently change its selected provider(s)."""
    data=_read();mode,roles=_roles(data)
    if mode=='single':return ''  # Legacy jobs already pin the active provider and revision.
    targets=[]
    for role,choice in roles.items():
        ident=choice['id'] or data['active']
        targets.append((role,ident,_find(data,ident)['revision'] if ident else ''))
    return hashlib.sha256(json.dumps(targets).encode()).hexdigest()


def role_profile(role):
    if role not in _ROLE_DEFAULTS:raise ValueError('未知模型职责。')
    data=_read();choice=_roles(data)[1][role];ident=choice['id'] or data['active']
    if not ident:return None
    profile=dict(_find(data,ident),effort=choice['effort'])
    if _capability_key(profile) in _NO_EFFORT:profile['effort']='auto'
    return profile


def _capability_key(profile):
    return (profile.get('id'),profile.get('revision'),profile.get('model'))


_NO_EFFORT=set()


def _unsupported_effort(response):
    """Retry only an explicit pre-generation parameter rejection, never a partial or timed-out call."""
    if response.status_code not in (400,422):return False
    try:
        buf=bytearray()
        for block in response.iter_bytes():
            if len(buf)+len(block)>32768:return False
            buf.extend(block)
        return _effort_rejected(buf)
    except (ValueError,TypeError,httpx.HTTPError,OSError):return False


async def retry_native_effort(profile,response):
    if response.status_code not in (400,422):return False
    try:
        buf=bytearray()
        async for part in response.aiter_bytes():
            if len(buf)+len(part)>32768:return False
            buf.extend(part)
        if not _effort_rejected(buf):return False
        _NO_EFFORT.add(_capability_key(profile));return True
    except (ValueError,TypeError,httpx.HTTPError,OSError):return False


def _effort_rejected(buf):
    try:
        content=json.loads(buf)
        if not isinstance(content,dict) or content.get('usage') is not None or content.get('output'):return False
        error=content.get('error',{})
        if not isinstance(error,dict):return False
        param=str(error.get('param','')).lower();msg=str(error.get('message','')).lower()
        explicit=bool(re.search(r'\breasoning([._ ]effort)?\b',param+' '+msg))
        unsupported=error.get('code') in ('unsupported_parameter','unsupported_value','unknown_parameter') or re.search(
            r'unsupported|not support|not available|not allowed|does not accept|unknown parameter|unrecognized|不支持',msg)
        return bool(explicit and unsupported)
    except (ValueError,TypeError,httpx.HTTPError,OSError):return False


# Shared across the local web gateway, Codex relay, workers and cover renderer.
# No allocation waits while holding a workspace or database lock. Waiting readers
# take the next free slot; already-running generations are never interrupted.
class _RequestPool:
    def __init__(self):
        self.lock=threading.Condition();self.limit=self.capacity=4
        self.active=0;self.queue=[];self.ticket=0;self.successes=0;self.slow=0;self.cooldown=0.

    def limit_to(self,count):
        if type(count)!=int or not 1<=count<=32:raise ValueError('请求并发数应为1至32。')
        with self.lock:
            if self.limit!=count:
                self.capacity=count if self.capacity==self.limit else min(count,self.capacity)
                self.limit=count;self.lock.notify_all()

    def join(self,purpose):
        priority=0 if purpose in ('ask','expand','research','test','models') else 2 if purpose=='cover' else 1
        with self.lock:
            self.ticket+=1;entry=(priority,self.ticket,time.monotonic());self.queue.append(entry)
            return entry

    def acquire(self,entry):
        if self.active>=self.capacity:return False
        # Keep user-initiated work first. Age low-priority artwork into normal
        # batch priority to avoid starvation when a very large library is queued.
        now=time.monotonic()
        first=min(self.queue,key=lambda e:(min(e[0],1) if e[2]<now-120 else e[0],e[1]))
        if first!=entry:return False
        self.queue.remove(entry);self.active+=1;self.lock.notify_all();return True

    def finish(self,entry,start,failed):
        with self.lock:
            if start is None:
                if entry in self.queue:self.queue.remove(entry)
            else:
                self.active-=1;now=time.monotonic()
                if failed or now-start>300:
                    self.slow+=1;self.successes=0
                    if failed=='rate' or self.slow>=2:
                        if now>=self.cooldown:self.capacity=max(1,self.capacity-1)
                        self.cooldown=now+20;self.slow=0
                elif failed is None:
                    self.slow=0;self.successes+=1
                    if self.successes>=4 and now>=self.cooldown:
                        self.capacity=min(self.capacity+1,self.limit);self.successes=0
            self.lock.notify_all()


_POOL=_RequestPool()


def set_request_limit(count):_POOL.limit_to(count)


def request_status():
    with _POOL.lock:return dict(limit=_POOL.limit,capacity=_POOL.capacity,active=_POOL.active,queued=len(_POOL.queue))


def _penalty(exc):
    if re.search(r'\b429\b|\b503\b|限流|rate.limit',str(exc),re.I):return 'rate'
    if isinstance(exc,(OSError,httpx.HTTPError)) or re.search('中断|超时|未完成|连接失败',str(exc)):return 'slow'
    return False


@contextmanager
def request_slot(stop=None,*,purpose='study',profile=None):
    entry=_POOL.join(purpose);start=failed=None
    try:
        with _POOL.lock:
            while True:
                if stop is not None and stop.is_set():raise InterruptedError('任务已停止')
                if _POOL.acquire(entry):start=time.monotonic();break
                _POOL.lock.wait(.2)
        yield
    except BaseException as exc:
        failed=_penalty(exc);raise
    finally:_POOL.finish(entry,start,failed)


@asynccontextmanager
async def async_request_slot(stop=None,*,purpose='ask'):
    entry=_POOL.join(purpose);start=failed=None
    try:
        while True:
            if stop is not None and stop.is_set():raise asyncio.CancelledError()
            with _POOL.lock:
                if _POOL.acquire(entry):start=time.monotonic();break
            await asyncio.sleep(.035)
        yield
    except BaseException as exc:
        failed=_penalty(exc);raise
    finally:_POOL.finish(entry,start,failed)


def _before_send(profile,stop,pid):
    if stop is not None and stop.is_set():raise InterruptedError('任务已停止')
    if pid:
        from . import jobs
        jobs.archive(pid)
    if profile.get('id') and profile.get('revision'):
        record=_find(_read(),profile['id'])
        if record['revision']!=profile['revision']:raise ValueError('服务配置已变更，请确认后重试。')


class _UnsupportedEffort(Exception):pass


def events(profile,payload,stop=None,*,purpose='ask',pid=None):
    # The local Codex relay meters usage separately (purpose=None).
    lane=purpose or ('study' if 'text' in payload else 'research')
    with request_slot(stop,purpose=lane,profile=profile):
        _before_send(profile,stop,pid)
        key=_capability_key(profile)
        if key in _NO_EFFORT:profile=dict(profile,effort='auto')
        try:yield from _events_once(profile,payload,stop,purpose=purpose,pid=pid)
        except _UnsupportedEffort:
            _NO_EFFORT.add(key)
            _before_send(profile,stop,pid)
            yield from _events_once(dict(profile,effort='auto'),payload,stop,purpose=purpose,pid=pid)


def draw_cover(profile,prompt,stop=None,*,pid=None):
    with request_slot(stop,purpose='cover',profile=profile):
        _before_send(profile,stop,pid)
        return _draw_cover(profile,prompt,stop,pid=pid)
