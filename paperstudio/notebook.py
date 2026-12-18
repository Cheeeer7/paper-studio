"""One Windows AppContainer per live notebook; no network capabilities or host file broker."""
from __future__ import annotations
import ctypes as C, os, threading, json, queue, subprocess, uuid, time, hashlib
from ctypes import wintypes as W
from pathlib import Path
from . import core,storage

PTR=C.c_void_p
DWORD=W.DWORD
SIZE=C.c_size_t
class Startup(C.Structure):
    _fields_=[('cb',DWORD),('reserved',PTR),('desktop',PTR),('title',PTR),('sizes',DWORD*7),('flags',DWORD),('show',W.WORD),('padding',W.WORD),('reserved2',PTR),('stdin',PTR),('stdout',PTR),('stderr',PTR),('attrs',PTR)]
class Info(C.Structure):
    _fields_=[('process',PTR),('thread',PTR),('pid',DWORD),('tid',DWORD)]
class Caps(C.Structure):
    _fields_=[('sid',PTR),('caps',PTR),('count',DWORD),('reserved',DWORD)]


def runtime():
    installed=(core.ROOT/'.installed').is_file()
    pkgs=core.ROOT/'.science/pkgs' if installed else core.ROOT/'.qa/science/pkgs'
    py=core.ROOT/'.venv/Scripts/python.exe' if installed else core.ROOT/'.qa/installer-runtime/cpython-3.11.16-windows-x86_64-none/python.exe'
    if not pkgs.is_dir() or not py.is_file():raise ValueError('未安装完整科研运行环境。')
    return py,pkgs


def _fn(lib,name,types,ret=W.BOOL):
    f=getattr(lib,name);f.argtypes=types;f.restype=ret;return f


def _check(v):
    if not v:raise C.WinError(C.get_last_error())
    return v

def _isolated_roots(py,pkgs):
    """Grant the AppContainer access to packaged libraries only, never the app/data roots."""
    import win32api
    if py.resolve()!=py or not py.is_file() or not pkgs.is_dir():raise ValueError('科研环境缺失或已被替换。')
    for root in (py.parent,pkgs):
        if not root.is_absolute() or root==root.parent or root.drive.startswith('\\\\') or root.resolve()!=root:
            raise ValueError('科研环境目录必须是本机独立目录，不能使用链接。')
        if win32api.GetVolumeInformation(root.anchor)[4].upper()!='NTFS':
            raise ValueError('运行代码需要NTFS权限隔离。请将工作台安装在本机NTFS磁盘上；当前不会降级执行。')
        if any(data.resolve().is_relative_to(root) for data in (core.LIB,core.DATA,storage.LOCAL)):
            raise ValueError('科研环境不能包含资料库或账户设置。')


def _grant_runtime(sid,*roots):
    import win32security,ntsecuritycon
    user=win32security.ConvertStringSidToSid(sid)
    rights=ntsecuritycon.FILE_GENERIC_READ|ntsecuritycon.FILE_GENERIC_EXECUTE
    for root in roots:
        flags=win32security.DACL_SECURITY_INFORMATION
        sd=win32security.GetNamedSecurityInfo(str(root),win32security.SE_FILE_OBJECT,flags)
        acl=sd.GetSecurityDescriptorDacl()
        if acl is None:raise ValueError('运行环境缺少Windows访问控制列表，已停止。')
        entries=[acl.GetAce(i) for i in range(acl.GetAceCount())]
        if any(header[0]==0 and header[1]&3==3 and mask==rights and principal==user
               for header,mask,principal,*_ in entries):continue
        # Handle only the two dedicated package trees. Reject any junctions or
        # hard links rather than modifying ACLs on externally linked data.
        def inaccessible(error):raise error
        for directory,subdirs,files in os.walk(root,onerror=inaccessible):
            file_names=set(files)
            for name in subdirs+files:
                item=Path(directory)/name
                stat=storage._plain(item)
                if stat is None or (name in file_names and stat.st_nlink>1):raise ValueError('科研环境包含外部链接，请重新安装。')
        acl.AddAccessAllowedAceEx(win32security.ACL_REVISION_DS,3,rights,user)
        win32security.SetNamedSecurityInfo(str(root),win32security.SE_FILE_OBJECT,flags,None,None,acl,None)


class Kernel:
    def __init__(self):
        if os.name!='nt':raise ValueError('当前平台无法隔离代码，工作台不会降级运行。')
        self.closed=False;self.cleanup=threading.Lock();self.io=threading.Lock();self.slot=None;self.name=None
        self.profile=False;self.job=None;self.proc=None;self.lines=queue.Queue(maxsize=4);self.last=time.monotonic()
        self.fs=[];self.sid=None
        try:self.launch()
        except BaseException:self.close();raise

    def launch(self):
        import msvcrt,win32job,win32api,win32security,win32con
        py,pkgs=runtime();k=C.WinDLL('kernel32',use_last_error=True);u=C.WinDLL('userenv',use_last_error=True)
        _isolated_roots(py,pkgs)
        sid=PTR();wide=W.LPCWSTR
        self.userenv=u
        # Reuse at most three ACL entries per installation and account. Each
        # running notebook still has its own isolated package, profile and job.
        account=win32security.GetTokenInformation(win32security.OpenProcessToken(
            win32api.GetCurrentProcess(),win32con.TOKEN_QUERY),win32security.TokenUser)[0]
        identity=win32security.ConvertSidToStringSid(account)+'|'+str(py).casefold()
        prefix='PaperStudio.Notebook.'+hashlib.sha256(identity.encode()).hexdigest()[:24]
        mutex=_fn(k,'CreateMutexW',[PTR,W.BOOL,wide],PTR)
        close=_fn(k,'CloseHandle',[PTR]);self.closehandle=close
        for number in range(3):
            name=prefix+'.'+str(number)
            C.set_last_error(0)
            handle=_check(mutex(None,False,'Local\\'+name+'.Reserved'))
            if C.get_last_error()==183:close(handle);continue
            self.slot=handle;self.name=name;break
        if not self.slot:raise ValueError('科研内核正在使用中，请关闭一个实验后再试。')
        create=_fn(u,'CreateAppContainerProfile',[wide,wide,wide,PTR,DWORD,PTR],C.c_long)
        result=create(self.name,self.name,'Paper Studio isolated computation',None,0,C.byref(sid))
        if result&0xffffffff==0x800700b7:
            # No other instance holds this slot. A crash may have left its
            # disposable profile behind. Never reuse a previous user's files.
            if not _fn(u,'DeleteAppContainerProfile',[wide],C.c_long)(self.name):
                result=create(self.name,self.name,'Paper Studio isolated computation',None,0,C.byref(sid))
        if result:raise ValueError('Windows 无法创建隔离环境，已阻止运行。'+hex(result&0xffffffff))
        self.profile=True;self.sid=sid
        # Windows resolves package storage from the account, not a caller-supplied LOCALAPPDATA.
        s=C.c_wchar_p();_check(_fn(C.WinDLL('advapi32'),'ConvertSidToStringSidW',[PTR,PTR])(sid,C.byref(s)))
        try:
            self.package_sid=s.value
            _grant_runtime(self.package_sid,py.parent,pkgs)
            loc=C.c_wchar_p()
            if _fn(u,'GetAppContainerFolderPath',[wide,PTR],C.c_long)(s.value,C.byref(loc)) or not loc.value:
                raise ValueError('无法确定隔离账户的临时目录，已停止运行。')
            folder=Path(loc.value)/'LocalState';_fn(C.windll.ole32,'CoTaskMemFree',[PTR],None)(loc)
            if self.name.lower() not in (part.lower() for part in folder.parts[-3:-1]) or folder.resolve()!=folder:
                raise ValueError('隔离环境目录不符合预期，已停止运行。')
        finally:_fn(k,'LocalFree',[PTR],PTR)(s)
        folder.mkdir(parents=True,exist_ok=True)
        # Never inherit the host's tokens, user configuration, Jupyter credentials or user site.
        env={x:os.environ[x] for x in ('SystemRoot','WINDIR','SystemDrive','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE') if x in os.environ}
        env.update({x:str(folder) for x in ('USERPROFILE','HOME','TEMP','TMP','LOCALAPPDATA','APPDATA','MPLCONFIGDIR','IPYTHONDIR','JUPYTER_RUNTIME_DIR','HF_HOME')})
        env.update(PATH=str(py.parent)+';'+os.path.join(os.environ['SystemRoot'],'System32'),HF_HUB_OFFLINE='1',MPLBACKEND='Agg',OPENBLAS_NUM_THREADS='2',OMP_NUM_THREADS='2',MKL_NUM_THREADS='2',TOKENIZERS_PARALLELISM='false',PROJ_NETWORK='OFF',PYDEVD_DISABLE_FILE_VALIDATION='1')
        block=C.create_unicode_buffer('\0'.join(key+'='+v for key,v in sorted(env.items()))+'\0\0')
        self.job=win32job.CreateJobObject(None,self.name+"."+uuid.uuid4().hex)
        limits=win32job.QueryInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation)
        limits['BasicLimitInformation'].update(LimitFlags=0x2000|0x100|8,ActiveProcessLimit=1)
        limits['ProcessMemoryLimit']=3*1024**3
        win32job.SetInformationJobObject(self.job,win32job.JobObjectExtendedLimitInformation,limits)
        inp,write=os.pipe();read,out=os.pipe();error,err=os.pipe()
        self.writer=os.fdopen(write,'wb',buffering=0);self.reader=os.fdopen(read,'rb',buffering=65536);self.errors=os.fdopen(error,'rb',buffering=0);self.fs=[self.writer,self.reader,self.errors]
        info=Info();size=SIZE();st=Startup();st.cb=C.sizeof(st);st.flags=0x100
        init=_fn(k,'InitializeProcThreadAttributeList',[PTR,DWORD,DWORD,PTR]);init(None,2,0,C.byref(size));buf=C.create_string_buffer(size.value)
        _check(init(buf,2,0,C.byref(size)));st.attrs=C.addressof(buf)
        attr=_fn(k,'UpdateProcThreadAttribute',[PTR,DWORD,SIZE,PTR,SIZE,PTR,PTR]);caps=Caps(sid,None,0,0)
        close=_fn(k,'CloseHandle',[PTR]);self.closehandle=close
        try:
            handles=(PTR*3)(*[msvcrt.get_osfhandle(n) for n in (inp,out,err)])
            for handle in handles:os.set_handle_inheritable(handle,True)
            st.stdin,st.stdout,st.stderr=handles
            _check(attr(buf,0,0x20002,C.byref(handles),C.sizeof(handles),None,None))
            _check(attr(buf,0,0x20009,C.byref(caps),C.sizeof(caps),None,None))
            runner=(core.ROOT/'paperstudio/cell.py').read_text('utf8')
            cmd=C.create_unicode_buffer(subprocess.list2cmdline([str(py),'-I','-B','-X','utf8','-u','-c',runner,str(pkgs)]))
            launch=_fn(k,'CreateProcessW',[wide,PTR,PTR,PTR,W.BOOL,DWORD,PTR,wide,PTR,PTR])
            _check(launch(str(py),cmd,None,None,True,0x08080404,block,str(folder),C.byref(st),C.byref(info)))
            self.proc=info.process;self.k=k
            try:
                win32job.AssignProcessToJobObject(self.job,int(info.process))
                token=win32security.OpenProcessToken(int(info.process),win32con.TOKEN_QUERY)
                marker=DWORD();written=DWORD()
                get_info=_fn(C.WinDLL('advapi32',use_last_error=True),'GetTokenInformation',[PTR,DWORD,PTR,DWORD,PTR])
                _check(get_info(int(token),29,C.byref(marker),C.sizeof(marker),C.byref(written)))
                token.Close()
                if marker.value!=1:raise ValueError('Windows未启用AppContainer，拒绝执行代码。')
                if _fn(k,'ResumeThread',[PTR],DWORD)(info.thread)==0xffffffff:raise C.WinError()
            finally:close(info.thread)
        finally:
            for n in (inp,out,err):os.close(n)
            _fn(k,'DeleteProcThreadAttributeList',[PTR],None)(buf);_fn(C.windll.advapi32,'FreeSid',[PTR],PTR)(sid);self.sid=None
        self.err=''
        def drain():
            try:
                while not self.closed:
                    b=self.errors.read(4096)
                    if not b:break
                    self.err=(self.err+b.decode('utf8','replace'))[-1400:]
            except (OSError,ValueError):pass
        def listen():
            try:
                while not self.closed:
                    b=self.reader.readline(6_000_001)
                    if not b or len(b)>6_000_000:break
                    self.lines.put(json.loads(b),timeout=1)
            except (OSError,ValueError,queue.Full,RecursionError):pass
            finally:
                try:self.lines.put(None,timeout=1)
                except queue.Full:pass
        for func in (drain,listen):threading.Thread(target=func,daemon=True).start()

    def run(self,code,seconds=90):
        if not self.io.acquire(False):raise ValueError('当前内核正在运行')
        expired=threading.Event()
        def timeout():
            expired.set();self.close()
        timer=threading.Timer(seconds,timeout);timer.daemon=True;timer.start()
        try:
            self.last=time.monotonic();raw=(json.dumps({'code':code})+'\n').encode()
            view=memoryview(raw)
            while view:
                count=self.writer.write(view)
                if not count:raise BrokenPipeError()
                view=view[count:]
            result=self.lines.get(timeout=seconds+1)
            if not isinstance(result,dict) or not isinstance(result.get('outputs'),list):
                raise ValueError('隔离内核已停止或输出超限。'+self.err[-320:])
            # User code owns the child process. Treat even the framed response
            # as untrusted and never pass HTML, links, commands or paths through.
            outputs=[];total=0
            for obj in result['outputs']:
                if not isinstance(obj,dict) or len(outputs)>=128:raise ValueError('单元格输出超限')
                kind=obj.get('type')
                if kind in ('error','text') and isinstance(obj.get('text'),str):
                    total+=len(obj['text'])
                    if total>34000:raise ValueError('单元格文本过长')
                    outputs.append({'type':kind,'text':obj['text']})
                elif kind=='image' and isinstance(obj.get('data'),str):
                    from base64 import b64decode
                    blob=b64decode(obj['data'],validate=True)
                    if not blob.startswith(b'\x89PNG\r\n\x1a\n') or len(blob)>2600000:raise ValueError('图像格式或尺寸无效')
                    outputs.append({'type':'image','data':obj['data']})
                else:raise ValueError('未知输出格式')
            def summary(name):
                values=result.get(name,{})
                if not isinstance(values,dict) or len(values)>100:raise ValueError('内核摘要超限')
                return {k[:120]:v[:120] for k,v in values.items() if isinstance(v,str)}
            count=result.get('count')
            return dict(outputs=outputs,count=count if type(count)==int else None,variables=summary('variables'),
                        versions=summary('versions'),seed=42,sha256=hashlib.sha256(code.encode()).hexdigest())
        except BaseException as exc:
            self.close()
            if expired.is_set() or isinstance(exc,queue.Empty):raise ValueError(f'已超过{seconds}秒，内核已停止。请缩小样本。') from None
            if isinstance(exc,OSError):raise ValueError('隔离内核已停止，请重新运行。') from None
            raise
        finally:
            timer.cancel();self.last=time.monotonic();self.io.release()

    def close(self):
        with self.cleanup:
            if self.closed:return
            self.closed=True
            if self.proc:
                _fn(self.k,'TerminateProcess',[PTR,DWORD])(self.proc,0)
                _fn(self.k,'WaitForSingleObject',[PTR,DWORD],DWORD)(self.proc,3000);self.closehandle(self.proc)
            if self.job:self.job.Close()
            for f in self.fs:f.close()
            if self.sid:_fn(C.windll.advapi32,'FreeSid',[PTR],PTR)(self.sid)
            if self.profile:_fn(self.userenv,'DeleteAppContainerProfile',[W.LPCWSTR],C.c_long)(self.name)
            if self.slot:self.closehandle(self.slot);self.slot=None

_workers={};_lock=threading.RLock()
def execute(key,code,seconds=90):
    if not isinstance(code,str) or not code.strip() or len(code)>60000:raise ValueError('代码为空或超过60000字符')
    with _lock:
        for ident,k in list(_workers.items()):
            if k.closed or time.monotonic()-k.last>1200:k.close();_workers.pop(ident,None)
        if key not in _workers:
            if len(_workers)>=3:raise ValueError('请先关闭其他实验内核（最多3个）。')
            _workers[key]=Kernel()
        kernel=_workers[key]
    return kernel.run(code,seconds)

def stop(key=None):
    with _lock:
        for ident in list(_workers):
            if ident==key or key is None:_workers.pop(ident).close()

