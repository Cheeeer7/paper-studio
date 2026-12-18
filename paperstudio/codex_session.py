"""Public Codex stdio protocol only. No direct reads of desktop chat storage."""
from __future__ import annotations
import subprocess, time, os, json, threading, queue, re, uuid
from . import jobs, storage, __version__
from pathlib import Path

class Client:
    def __init__(self,root,*,illustration=False,transport=None):
        root.mkdir(parents=True,exist_ok=True)
        # Inherit the installed login, but never grant access to shell, hooks, unrelated tool servers or project instructions.
        opts=jobs.command('',None,isolated=bool(transport and transport[0]));args=[str(jobs.CLI),'app-server','--stdio','--disable','shell_tool']
        for n,opt in enumerate(opts[:-1]):
            if opt=='-c' and not opts[n+1].startswith('history.persistence='):args.extend(['-c',opts[n+1]])
        args+=['-c','features.apply_patch_freeform=false','-c','features.shell_tool=false','-c','features.js_repl=false']
        if illustration:
            args+=['--disable','plugins','--disable','remote_plugin','--enable','image_generation','-c','history.persistence="none"']
        extra,env=transport or ([],None)
        self.proc=subprocess.Popen(args+extra,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=root,
            text=True,encoding='utf8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.q=queue.Queue(1024);self.lock=threading.Lock();self.n=0
        def read():
            try:
                for line in self.proc.stdout:
                    msg=json.loads(line)
                    if 'method' in msg and 'id' in msg:
                        self.write({'id':msg['id'],'error':{'code':-32601,'message':'External execution is not supported by this client.'}});continue
                    self.q.put(msg,timeout=5)
            except (ValueError,OSError,queue.Full):pass
            finally:
                try:self.q.put(None,timeout=1)
                except queue.Full:pass
        threading.Thread(target=read,daemon=True).start()
        try:
            self.call('initialize',{'clientInfo':{'name':'paper_studio','title':'Paper Studio','version':__version__}})
            self.write({'method':'initialized','params':{}})
        except Exception:self.close();raise

    def close(self):
        try:self.proc.stdin.close();self.proc.wait(2)
        except (OSError,ValueError,subprocess.TimeoutExpired):
            if self.proc.poll() is None:self.proc.terminate()
    def write(self,msg):
        with self.lock:
            self.proc.stdin.write(json.dumps(msg,ensure_ascii=False)+'\n');self.proc.stdin.flush()
    def get(self,end):
        if time.monotonic()>end:raise ValueError('Codex 响应超时，请稍后重试。')
        try:msg=self.q.get(timeout=max(.1,end-time.monotonic()))
        except queue.Empty:raise ValueError('Codex 响应超时，请检查登录。') from None
        if msg is None:raise ValueError('Codex 已断开，请检查本机登录或重试。')
        return msg
    def call(self,method,params):
        self.n+=1;self.write(dict(id=self.n,method=method,params=params));end=time.monotonic()+35
        while True:
            msg=self.get(end)
            if msg.get('id')!=self.n:continue
            if 'error' in msg:
                detail=str(msg['error'])
                if 'provider' in detail.lower():raise ValueError('模型服务不同，原会话只能回看；请切回原生服务或新建对话。')
                if re.search('login|auth|account',detail,re.I):raise ValueError('请先登录 Codex，再读取本机对话。')
                raise ValueError('Codex 暂不支持此会话操作：'+method)
            return msg.get('result',{})

    def listing(self,cursor=None,search=''):
        args=dict(currentAccountOnly=True,modelProviders=[],sourceKinds=['cli','vscode','appServer'],limit=50,sortKey='updated_at')
        if cursor:args['cursor']=cursor
        if search:args['searchTerm']=search[:100]
        res=self.call('thread/list',args)
        return dict(items=[dict(id=t['id'],title=(t.get('name') or t.get('preview') or '未命名会话')[:120],time=t.get('updatedAt',0)*1000,source='Codex',active=(t.get('status') or {}).get('type')=='active') for t in res.get('data',[]) if not t.get('ephemeral')],cursor=res.get('nextCursor'))

    def history(self,tid,cursor=None):
        args=dict(threadId=tid,limit=25,sortDirection='desc',itemsView='full')
        if cursor:args['cursor']=cursor
        page=self.call('thread/turns/list',args);rows=[]
        for turn in reversed(page.get('data',[])):
            for item in turn.get('items',[]):
                typ=item.get('type')
                if typ=='userMessage':
                    text='\n'.join(c.get('text','') for c in item.get('content',[]) if c.get('type')=='text')
                    if text:rows.append({'role':'user','text':text})
                if typ=='agentMessage':rows.append({'role':'assistant','text':item.get('text','')})
        return dict(items=rows,cursor=page.get('nextCursor'))

    def run(self,tid,prompt,context,cwd,task,ephemeral=False):
        params=dict(sandbox='read-only',approvalPolicy='never',cwd=str(cwd),developerInstructions=context)
        if tid:
            t=self.call('thread/read',dict(threadId=tid,includeTurns=False))['thread']
            if t['status']['type']=='active':raise ValueError('桌面版正在处理该会话，请等待当前任务结束。')
            before=self.call('thread/turns/list',dict(threadId=tid,limit=1,sortDirection='desc'))['data']
            if before and before[0].get('status')=='inProgress':raise ValueError('原会话仍在运行，请先在桌面端完成当前轮次。')
            result=self.call('thread/resume',dict(params,threadId=tid,excludeTurns=True))
            if result['thread']['id']!=tid:raise ValueError('未恢复到同一会话，已中止。')
        else:result=self.call('thread/start',dict(params,ephemeral=ephemeral))
        tid=result['thread']['id'];task['thread']=tid
        task['usage_model']=result.get('model') or 'Codex' 
        turn=self.call('turn/start',{'threadId':tid,'input':[{'type':'text','text':prompt}]})['turn']['id']
        def stop():
            if self.proc.poll() is None:
                try:self.write({'id':9999,'method':'turn/interrupt','params':dict(threadId=tid,turnId=turn)})
                except (OSError,ValueError):pass
        task['interrupt']=stop;end=time.monotonic()+900;last=''
        if task['cancel'].is_set():stop()
        while True:
            msg=self.get(end);method=msg.get('method');p=msg.get('params',{})
            if p.get('threadId')!=tid or p.get('turnId',turn)!=turn:continue
            if method=='item/agentMessage/delta':task['text']+=p.get('delta','')
            elif method=='item/completed' and p.get('item',{}).get('type')=='agentMessage':last=p['item']['text']
            elif method=='thread/tokenUsage/updated':
                task['usage']=(p.get('tokenUsage',{}).get('last') or {})
                task['tokens']=task['usage'].get('totalTokens',0)
            elif method=='turn/completed' and p['turn']['id']==turn:
                if p['turn']['status']!='completed':raise ValueError('已停止' if task['cancel'].is_set() else jobs.public_error(p['turn'].get('error')))
                return last or task['text']

_guard=threading.Lock();_history=None

def threads(action,**kwargs):
    global _history
    with _guard:
        if _history is None or _history.proc.poll() is not None:
            _history=Client(storage.LOCAL/'Runtime'/'research-history')
        try:return getattr(_history,action)(**kwargs)
        except Exception:_history.close();_history=None;raise

def close():
    global _history
    with _guard:
        if _history:_history.close();_history=None
