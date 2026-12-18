"""Versioned, capability-limited extensions. No Python or JavaScript is loaded from a package."""
import os,re,json,zipfile,io,base64,hashlib
from . import core,storage,workspace as w
from filelock import FileLock

BUILTINS={
    'zotero':{'name':'Zotero 本地文献库','kind':'source','permissions':['source.zotero']},
    'ima':{'name':'腾讯 ima 知识库','kind':'source','permissions':['source.ima']},
    'syntax':{'name':'英语句法与逻辑关系','kind':'reader','permissions':['selection.read','lesson.syntax','sidebar.show']}}
ROOT=storage.LOCAL/'Extensions'/storage.INSTALL
def _state():
    f=ROOT/'registry.json'
    return core.read(f) if f.is_file() else {'disabled':[],'plugins':{},'safe':False,'developer':False}

def enabled(key):
    d=_state()
    return not d['safe'] and key not in d['disabled'] and (key in BUILTINS or key in d['plugins'])

def listing():
    s=_state()
    return dict(safe=s['safe'],developer=s['developer'],items=[
        dict(**v,id=k,builtin=k in BUILTINS,active=not s['safe'] and k not in s['disabled'])
        for k,v in {**BUILTINS,**s['plugins']}.items()])

def inspect_package(encoded):
    if not isinstance(encoded,str) or len(encoded)>360000:raise ValueError('扩展包最大256KB')
    try:
        raw=base64.b64decode(encoded,validate=True)
        if zipfile.is_zipfile(io.BytesIO(raw)):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if z.namelist()!=['manifest.json'] or z.infolist()[0].file_size>65536:raise ValueError('只允许包含manifest.json')
                raw=z.read('manifest.json')
        if len(raw)>65536:raise ValueError()
        m=json.loads(raw.decode('utf-8-sig'))
    except Exception:raise ValueError('请使用有效的Paper Studio声明式扩展包') from None
    if not isinstance(m,dict) or set(m)!=set(('id','name','version','api','kind','permissions','recipe')):
        raise ValueError('扩展字段缺失或含有不支持的内容')
    if m['api']!=1 or not re.fullmatch('[a-z][a-z0-9._-]{2,62}',str(m['id'])) or m['id'] in BUILTINS:
        raise ValueError('扩展ID或API版本无效')
    if not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}',str(m['version'])) or not isinstance(m['name'],str) or not 1<=len(m['name'])<=60:raise ValueError('版本或名称无效')
    rule=m['recipe']
    if not isinstance(rule,dict) or not isinstance(m['permissions'],list):raise ValueError('无效的扩展声明')
    if m['kind']=='reader':
        allowed={'selection.read','sidebar.show','lesson.syntax','sentence.read'}
        required={'selection.read','sidebar.show'}
        if set(rule)!={'lines'} or not isinstance(rule['lines'],list) or not 1<=len(rule['lines'])<=12:raise ValueError('阅读扩展需要1–12条输出')
        for line in rule['lines']:
            if not isinstance(line,str) or len(line)>500:raise ValueError('显示模板过长')
            for name in re.findall(r'\{([^}]+)\}',line):
                if name not in ('selection','words','sentence','syntax','translation'):raise ValueError('未知占位符')
                if name in ('sentence','translation'):required.add('sentence.read')
                if name=='syntax':required.add('lesson.syntax')
    elif m['kind']=='importer':
        required=allowed={'file.selected','import.preview'}
        if set(rule)!={'format','fields'} or rule['format'] not in ('json','csv') or not isinstance(rule['fields'],dict):raise ValueError('只接受用户选择的JSON或CSV记录')
        if not 'title' in rule['fields'] or set(rule['fields'])-{'title','authors','doi','year'} or any(not isinstance(v,str) or len(v)>96 for v in rule['fields'].values()):
            raise ValueError('导入字段映射无效')
    else:raise ValueError('暂不支持此扩展类型')
    if not all(isinstance(v,str) for v in m['permissions']) or not required<=set(m['permissions'])<=allowed:raise PermissionError()
    return m,hashlib.sha256(raw).hexdigest()

def handle(d):
    act=d.get('action','list')
    if act=='list':return listing()
    if act=='preview':
        m,fingerprint=inspect_package(d.get('package'))
        return dict(manifest=m,fingerprint=fingerprint)
    ROOT.mkdir(exist_ok=True,parents=True)
    with FileLock(str(ROOT/'registry.lock'),timeout=10):
        s=_state()
        if act in ('safe','developer'):
            if type(d.get('value')) is not bool:raise ValueError('无效的开关')
            s[act]=d['value']
        elif act=='install':
            if s['safe']:raise ValueError('安全模式下不能安装插件')
            m,fingerprint=inspect_package(d.get('package'))
            if d.get('confirm')!=fingerprint:raise ValueError('请重新确认权限')
            key=m.pop('id')
            old=s['plugins'].get(key)
            if old and tuple(map(int,m['version'].split('.')))<=tuple(map(int,old['version'].split('.'))):raise ValueError('只能升级到更高版本')
            s['plugins'][key]=m
        elif act in ('remove','toggle'):
            key=d.get('id')
            if key not in BUILTINS and key not in s['plugins']:raise ValueError('没有这个插件')
            if act=='remove':
                if key in BUILTINS:raise ValueError('内置插件只能停用')
                del s['plugins'][key]
            elif type(d.get('value')) is not bool:raise ValueError('无效开关')
            s['disabled']=[k for k in s['disabled'] if k!=key]
            if act=='toggle' and not d['value']:s['disabled'].append(key)
        else:raise ValueError('不支持的扩展操作')
        core.save(ROOT/'registry.json',s)
    return listing()

def reader_access(pid):
    if w.private(pid):return dict(syntax=False,plugins=[])
    d=listing()
    return dict(syntax=enabled('syntax'),plugins=[x for x in d['items'] if x['kind']=='reader' and not x['builtin'] and x['active']])
