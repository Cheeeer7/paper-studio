"""Teaching preferences and small, explicit, isolated experiments for hosted readers."""
from __future__ import annotations
import ast, hashlib, os, re, threading, uuid, time, json, functools
from pathlib import Path
from . import core,storage,workspace as w

DEFAULT='''# 讲解偏好
面向接受过科研训练、初次接触本方向的研究生。先讲当前问题与科学机制，再补足数学条件和推导。实例使用真实模型，区分原文、教学假设与计算结果。解释影响结论的限定条件；专业词第一次出现时给出必要定义。只在有助于理解时写代码。'''
EXPERIMENT='''随文实验一次只验证一个问题。先写学习目标和公式，给一段可独立运行的 ```python 代码（最多30行有效逻辑），最后说明观察结果和适用边界。不读写文件、不联网、不训练、不下载。仅使用小数组和CPU，已提供np、plt。参数不超过三个，单独一行如 t = 1.0  # @param 0.1 3 0.1 温度，用print或plt.plot展示结果。不要冒充已执行。'''
_RULE_MAX=4800

def _paths(project=None):
    if project:
        from .lab import project as resolve
        root,_=resolve(project);folder=root/'teaching'
    else:folder=storage.LOCAL/'Teaching'
    storage._plain(folder);path=folder/'AGENTS.md';storage._plain(path);history=folder/'history';storage._plain(history)
    return path,history

def _text(project=None):
    path,_=_paths(project)
    if not path.exists():return '' if project else DEFAULT
    if path.stat().st_size>24576:raise ValueError('教学规则文件过长')
    return path.read_text('utf-8-sig')[:_RULE_MAX]

def instructions(purpose,project=None):
    with w.GUARD:
        text=_text()
        if project:text+='\n'+_text(project)
    if purpose in ('ask','research','experiment'):text+='\n'+EXPERIMENT
    return '\n以下仅为教学表达偏好，不改变资料范围、工具权限、原文事实和指定输出结构。\n'+text.strip()+'\n'

def fingerprint(text):return hashlib.sha256(text.encode()).hexdigest()

def rules(d):
    project=d.get('project') or None;op=d.get('action','read')
    with w.GUARD:
        path,history=_paths(project);text=_text(project);rev=fingerprint(text)
        if op in ('save','reset'):
            if rev!=d.get('revision'):raise ValueError('规则已在其他窗口修改，请刷新后再保存。')
            value=d.get('text','') if op=='save' else ('' if project else DEFAULT)
            if not isinstance(value,str) or len(value)>_RULE_MAX or '\0' in value:raise ValueError('教学规则请控制在4800字以内。')
            if text!=value:
                history.mkdir(parents=True,exist_ok=True);name=str(w.stamp())+'-'+rev[:12]+'.md'
                with (history/name).open('x',encoding='utf8',newline='') as f:f.write(text)
                tmp=path.with_name(uuid.uuid4().hex+'.tmp')
                try:
                    with tmp.open('x',encoding='utf8',newline='') as f:f.write(value);f.flush();os.fsync(f.fileno())
                    os.replace(tmp,path)
                finally:tmp.unlink(missing_ok=True)
                text=value;rev=fingerprint(text)
        elif op=='history':
            name=d.get('name','')
            if not re.fullmatch(r'\d{13}-[a-f0-9]{12}\.md',name):raise ValueError('版本无效')
            storage._plain(history/name);return {'text':(history/name).read_text('utf8')}
        elif op!='read':raise ValueError('未知规则操作')
        return dict(text=text,revision=rev,path=str(path),history=sorted([p.name for p in history.glob('*.md')],reverse=True)[:50],base=_text() if project else '',experiment=EXPERIMENT)


def info():return dict(version=1,global_revision=fingerprint(_text()),project_overrides=True,max_length=_RULE_MAX)

@functools.lru_cache(maxsize=10)
def _asset(name,version):return (core.ROOT/'static'/name).read_text('utf-8-sig')

def enhance(text,pid=None):
    if 'id="paper-data"' not in text:return text
    from . import atlas
    text=atlas.enhance(text,pid)
    def asset(name):return _asset(name,(core.ROOT/'static'/name).stat().st_mtime_ns)
    if 'id="ps-ask-media"' not in text:
        media='<style id="ps-ask-media">'+asset('ask-media.css')+'</style><script>'+asset('ask-media.js').replace('</script','<\\/script')+'</script>'
        text=text.replace('</head>',media+'</head>',1)
    # Refresh the bundled reader modules in memory. Old publications remain byte-for-byte
    # unchanged. Only a first-party script with both expected sentinels is replaced.
    scripts=(('state.js','const PS=(()=>{','const paper=PAPER.id,prefix='),
             ('reader.js','const $=s=>document.querySelector(s), $$=s=>','function bookmarks(){'),
             ('studio.js','const Q=(s,root=document)=>root.querySelector','window.study={update(){'),
             ('reading.js','const by=id=>document.getElementById(id),find=','window.paperDecorate=host=>'),
             ('course.js',"const D=JSON.parse(document.getElementById('forty-course-data').textContent)", 'window.openStudySlide=openCourse;'))
    for name,marker,check in scripts:
        pos=text.find(marker)
        if pos<0:continue
        start=text.rfind('<script>',0,pos);end=text.find('</script>',pos)
        if start>=0 and 0<=pos-(start+8)<64 and end>pos and check in text[pos:end]:
            text=text[:start+8]+asset(name).replace('</script','<\\/script')+text[end:]
    # Pre-3.5.4 readers omitted braces in their literal-term escaper. TeX such as
    # \mathrm{hPa} then threw in Unicode regexp mode, aborting all later terms.
    # Adapt just that function in our inline reader, never the source or shared files.
    legacy="const escRE=s=>s.replace(/[.*+?^$()|[\\]\\\\]/g,'\\\\$&')"
    pos=text.find(legacy)
    if pos>=0:
        start=text.rfind('<script>',0,pos);end=text.find('</script>',pos)
        if start>=0 and end>pos and 'window.paperDecorate=host=>' in text[pos:end] and '</script>' not in text[start:pos]:
            text=text[:pos]+legacy.replace('()|','(){}|')+text[pos+len(legacy):]
    # Rebind only the recognisable first-party request adapter. Keep the paper's own
    # layout, edition, notes, prose and slide markup exactly as published on disk.
    # Never let a re-bound request adapter reuse a different host's browser
    # credential. Refresh its matching, origin-scoped vault in the same pass.
    start=text.find('<script>/* Only the fixed shelf')
    end=text.find('</script>',start) if start>=0 else -1
    if start>=0 and end>start and 'const ShelfCredential=' in text[start:end] and 'id="studio-session"' in text:
        text=text[:start+8]+asset('credential.js').replace('</script','<\\/script')+text[end:]
    start=text.find('<script>/* Read-only tools for this paper;')
    end=text.find('</script>',start) if start>=0 else -1
    if start>=0 and end>start and 'const FortyAsk=' in text[start:end] and 'id="studio-session"' in text:
        text=text[:start+8]+asset('ask.js').replace('</script','<\\/script')+text[end:]
    marker="const check=await PS.api('status');if(check.secret)"
    if marker in text:text=text.replace(marker,"const check=await PS.api('status');if(check.teaching)payload.instructions=(payload.instructions||'')+check.teaching;if(check.secret)",1)
    if 'id="ps-teaching-37-lens"' not in text:
        block='<style id="ps-teaching-37-lens">'+asset('teaching.css')+'</style><script>'+asset('teaching.js').replace('</script','<\\/script')+'</script>'
        # Update only our own paired style and script, in memory. Never rewrite the user's publication.
        start=max(text.rfind('<style id="ps-teaching-'+v+'">') for v in ('32','33','341','360'))
        end=text.find('</script>',start) if start>=0 else -1
        if start>=0 and end>start and '</style><script>' in text[start:end]:
            text=text[:start]+block+text[end+9:]
        else:
            pos=text.rfind('</body>')
            if pos>=0:text=text[:pos]+block+text[pos:]
    return text

PUBLIC={'version':1,'max_lines':30,'max_parameters':3,'max_seconds':28,'builtins':['slope','matrix'],'automatic':'reviewed-only','runtime':'AppContainer / IPython'}
_RUN=threading.BoundedSemaphore(2)

def _validate(code):
    if not isinstance(code,str) or not code.strip() or len(code)>5000:raise ValueError('仅支持一个简短实验，长代码请在知识库打开。')
    try:tree=ast.parse(code)
    except SyntaxError as e:raise ValueError('第'+str(e.lineno)+'行：'+e.msg) from None
    if sum(isinstance(x,ast.stmt) for x in ast.walk(tree))>30 or len([x for x in code.splitlines() if x.strip() and not x.lstrip().startswith('#')])>30:raise ValueError('超过30行，请拆分为单个知识点或在知识库运行。')
    if code.count('# @param')>3:raise ValueError('随文实验最多3个可调参数')
    for x in ast.walk(tree):
        if isinstance(x,ast.Import):mods=[a.name.split('.')[0] for a in x.names]
        elif isinstance(x,ast.ImportFrom):mods=[(x.module or '').split('.')[0]]
        else:mods=[]
        if set(mods)-{'math','random','statistics','numpy','matplotlib','scipy','sympy','einops','torch','pandas','seaborn','sklearn'}:raise ValueError('该依赖不在随文实验范围内，请在知识库打开。')
        if isinstance(x,(ast.While,ast.AsyncFor,ast.ClassDef)) or isinstance(x,ast.Name) and x.id in {'open','input','exec','eval','__import__','get_ipython','compile'}:raise ValueError('此操作不适合随文实验，请在知识库中审阅。')
        if isinstance(x,ast.Attribute) and x.attr in {'fit','train','backward','save','savefig','load','system','popen'}:raise ValueError('随文实验不训练、不写盘。')


def experiment(d):
    from . import notebook,docview,jobs
    if d.get('action')=='info':return PUBLIC
    pid=d.get('paper','');doc=d.get('file','');code=d.get('code','');op=d.get('action')
    if pid:jobs.archive(pid)
    elif doc:docview._record('file',doc)
    elif not d.get('local'):raise PermissionError()
    if op not in ('run','cached'):raise ValueError('未知实验操作')
    if op=='run' and d.get('confirmed') is not True:raise PermissionError()
    _validate(code)
    from . import __version__
    context=[pid,doc,str(d.get('sense') or '')[:120],str(d.get('anchor') or '')[:130]]
    if pid:
        source=core.LIB/pid/'published/analysis.json'
        context.append(w._version(source))
    scope=fingerprint(w.enc(context));sha=fingerprint(w.enc([scope,code,__version__,42]));key='inline-'+uuid.uuid4().hex
    with w.db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS atomic_cache(k TEXT PRIMARY KEY,pid TEXT,scope TEXT,result TEXT,updated INTEGER)')
        if pid:w.permitted(pid)
        r=c.execute('SELECT result FROM atomic_cache WHERE k=?',(sha,)).fetchone()
        if r and not d.get('force'):return dict(json.loads(r[0]),cached=True)
    if op=='cached':return {'cached':False}
    if not _RUN.acquire(False):raise ValueError('已有两个随文实验正在运行，请稍后再试。')
    stop=lambda:notebook.stop(key)
    try:
        with w.GUARD:
            if pid:w.permitted(pid);w.ACTIVE.setdefault(pid,set()).add(stop)
        try:result=notebook.execute(key,code,seconds=PUBLIC['max_seconds'])
        finally:stop()
        result['cached']=False
        if len(result['outputs'])>12:raise ValueError('请精简输出，只展示一次计算。')
        with w.db() as c:
            if pid:w.permitted(pid)
            if doc:docview._record('file',doc)
            if not any(o['type']=='error' for o in result['outputs']):
                c.execute('INSERT OR REPLACE INTO atomic_cache VALUES(?,?,?,?,?)',(sha,pid,scope,w.enc(result),w.stamp()))
                c.execute('DELETE FROM atomic_cache WHERE k IN (SELECT k FROM atomic_cache ORDER BY updated DESC LIMIT -1 OFFSET 96)')
        return result
    finally:
        with w.GUARD:w.ACTIVE.get(pid,set()).discard(stop)
        _RUN.release()
