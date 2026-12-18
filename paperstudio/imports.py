"""Read-only source connectors and resumable, explicit imports.

A scan only holds an inventory in memory. Confirmed work is checkpointed per
attachment. No credential, signed URL or source path appears in the public API.
"""
from __future__ import annotations

import collections
import contextlib
import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import url2pathname

import httpx
from . import core, workspace as w, storage, providers, pipeline

KINDS = {'local':'本地','zotero':'Zotero','ima':'腾讯ima','extension':'扩展'}
ALLOWED = frozenset('.py .r .m .js .jsx .ts .tsx .c .cc .cpp .h .hpp .sql .sh .yaml .yml .ipynb .toml .css .java .rs .go .cs .ps1 .log .markdown .jsonl .ini .vue .pdf .djvu .epub .mobi .md .txt .docx .doc .odt .xlsx .xls .xlsm .pptx .ppt .ods .odp .html .htm .csv .tsv .rtf .tex .bib .ris .json .xml .xmind .png .jpeg .jpg .webp .avif .gif .tif .tiff .heic .bmp .wav .mp3 .m4a .aac .mp4 .mov .webm .mkv .zip .7z .gz .tar'.split())
LABELS = {'saved':'已保存','reused':'重复复用','metadata':'仅题录','missing':'缺少附件','denied':'权限受限','failed':'迁移失败','ready':'可迁移','remote':'待取原件'}
BAD = {'missing','denied','failed'}
ZO = 'http://127.0.0.1:23119/api'
IMA = 'https://ima.qq.com/openapi'
LOCK = threading.RLock()
SCANS = {}
ACTIVE = {}
SCHEMA = """
CREATE TABLE IF NOT EXISTS ingested(
 id TEXT PRIMARY KEY, source TEXT, scope TEXT, original TEXT, family TEXT, paper TEXT,
 sha TEXT, payload TEXT NOT NULL, state TEXT NOT NULL, seen INTEGER, removed INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS by_origin ON ingested(source,scope,original);
CREATE INDEX IF NOT EXISTS by_family ON ingested(family);
CREATE INDEX IF NOT EXISTS by_paper ON ingested(paper);
CREATE INDEX IF NOT EXISTS by_sha ON ingested(sha);
CREATE TABLE IF NOT EXISTS transfers(
 id TEXT PRIMARY KEY,source TEXT,state TEXT,total INTEGER,created INTEGER,task BLOB);
CREATE TABLE IF NOT EXISTS outcomes(
 run TEXT,idx INTEGER,status TEXT,doc TEXT,info TEXT,PRIMARY KEY(run,idx));
"""


def _root():
    root=core.LIB/'.imports'
    if root.resolve()!=root:raise ValueError('资料库路径异常')
    return root


@contextlib.contextmanager
def _db():
    with w.GUARD:
        root=_root();root.mkdir(parents=True,exist_ok=True)
        path=root/'catalog.sqlite'
        if path.resolve()!=path:raise ValueError('来源索引路径异常')
        with contextlib.closing(sqlite3.connect(path,timeout=12)) as c,c:
            c.row_factory=sqlite3.Row
            c.executescript('PRAGMA trusted_schema=OFF; PRAGMA secure_delete=ON;'+SCHEMA)
            yield c


def _finger(*args):
    return hashlib.sha256(w.enc(args).encode()).hexdigest()


def _supported(source):
    if source not in KINDS:raise ValueError('未选择资料来源')
    if source in ('ima','zotero'):
        from .extensions import enabled
        if not enabled(source):raise ValueError(KINDS[source]+'连接器已停用，请检查扩展或安全模式。')


def _safeurl(url):
    try:
        p=urlsplit(str(url))
        if p.scheme in ('https','http') and p.hostname and not p.username and not p.password:
            return urlunsplit((p.scheme,p.netloc,p.path,'',''))[:1500]
    except ValueError:pass
    return ''


def _name(value):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',str(value or '未命名')).strip().strip('.')[:165] or '未命名'


def _entry(source,scope,original,title,**kwargs):
    return dict(source=source,scope=scope,original=str(original),title=str(title or '未命名')[:1000],
                **({'folders':[],'shared':False,'bytes':None,'state':'metadata','tags':[]}|kwargs))


def _paper_map():
    files={}
    for manifest in core.LIB.glob('*/ingestion.json'):
        pid=manifest.parent.name
        if not core.ID.fullmatch(pid):continue
        row=core.read(manifest)
        files[row['sha256']]=pid
    return files


def _protected(pid):
    return bool(pid and (w.private(pid) or (core.LIB/pid/'.standalone').exists()))


def _local_path(path):
    if not isinstance(path,(str,Path)) or not str(path).strip():raise ValueError('请选择本机文件或目录')
    raw=Path(str(path).strip().strip('"'))
    if (not raw.is_absolute() or raw.drive.startswith('\\\\') or raw==raw.parent or
        '..' in raw.parts or any(':' in n for n in raw.parts[1:])):
        raise ValueError('请选择本机绝对路径，不支持网络路径和磁盘根目录')
    if os.name=='nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(raw.anchor)) not in (2,3,6):
            raise ValueError('请选择本机磁盘')
    for item in [*reversed(raw.parents),raw]:storage._plain(item)
    p=raw.resolve()
    # Do not recursively copy ourselves, credentials, active databases or previous private copies.
    for protected in (core.LIB,w.HOME,core.ROOT,storage.LOCAL,Path.home()/'.codex',Path.home()/'.ssh'):
        if p.is_relative_to(protected.resolve()) or protected.resolve().is_relative_to(p):
            raise ValueError('不能将当前资料库、程序或账户目录作为导入来源')
    return p


def _file(entry,path,seen):
    try:
        p=_local_path(path)
        if p.suffix.lower() not in ALLOWED:
            return dict(entry,state='denied',info='暂不支持此文件格式')
        if not p.is_file():return dict(entry,state='missing',path=str(p),info='文件不在本机，请先恢复原附件')
        stat=p.stat()
        if stat.st_nlink!=1:raise PermissionError()
        digest=core.digest(p)
        if _protected(seen.get(digest)):
            return dict(entry,state='denied',info='受保护的档案',blocked=True)
        status='reused' if digest in seen else 'ready'
        seen.setdefault(digest,'')
        return dict(entry,state=status,bytes=stat.st_size,sha=digest,path=str(p),name=p.name)
    except FileNotFoundError:return dict(entry,state='missing',info='本机附件缺失')
    except (ValueError,PermissionError):return dict(entry,state='denied',info='文件不可读或路径不受支持')
    except OSError:return dict(entry,state='failed',info='读取文件失败，可重试')


def _local(paths,seen):
    if not isinstance(paths,list) or not 1<=len(paths)<=5000:raise ValueError('请选择本机文件或文件夹')
    scopes=set();out=[];unique=set()
    for path in paths:
        base=_local_path(path);full=base.is_dir()
        scope=_finger('local',os.path.normcase(str(base)))
        if full:scopes.add(scope)
        def walk(place):
            for x in sorted(place.iterdir(),key=lambda x:x.name.casefold()):
                try:storage._plain(x)
                except (ValueError,OSError):continue
                if x.name.startswith('.') or x.name.startswith('~$'):continue
                if x.is_dir():yield from walk(x)
                elif x.suffix.lower() in ALLOWED:yield x
        for p in (walk(base) if full else [base]):
            if p in unique:continue
            unique.add(p)
            rel=str(p.relative_to(base)) if full else p.name
            folders=[[base.name,*p.relative_to(base).parts[:-1]]] if full else [[base.parent.name]]
            e=_entry('local',scope,rel,p.stem,folders=folders)
            out.append(_file(e,p,seen))
    return out,scopes


def _zo(client,path,params=None):
    _supported('zotero')
    try:
        result=client.get(ZO+path,params=params)
    except httpx.HTTPError:raise ValueError('无法连接Zotero。请打开本机客户端，再启用本地API。') from None
    if result.status_code==403:
        raise ValueError('在Zotero「设置 → 高级」允许本机其他应用与Zotero通信。')
    if result.status_code!=200:raise ValueError('Zotero未返回资料，请检查本机API版本与访问权限。')
    server=result.headers.get('Zotero-Server-ID')
    if server:
        if client.headers.get('Zotero-Server-ID',server)!=server:raise ValueError('Zotero实例已切换，请重新扫描')
        client.headers['Zotero-Server-ID']=server
    return result


def _pages(client,path):
    start=0;last=None
    while True:
        response=_zo(client,path,dict(start=start,limit=100,format='json'))
        batch=response.json()
        if not isinstance(batch,list):raise ValueError('无法解析Zotero列表')
        first=batch[0].get('key') or batch[0].get('id') if batch else None
        if first and first==last:raise ValueError('Zotero分页未更新，请稍后重新扫描。')
        last=first
        yield from batch
        start+=len(batch)
        if not batch or start>=int(response.headers.get('Total-Results',start if len(batch)<100 else start+1)):
            return


def _zlibs(client):
    rows=[dict(id='users/0',name='我的文献库',shared=False)]
    for item in _pages(client,'/users/0/groups'):
        gid=str(item.get('id') or item.get('data',{}).get('id') or '')
        if gid.isdigit():rows.append(dict(id='groups/'+gid,name=str(item.get('data',{}).get('name') or '共享群组'),shared=True))
    return rows


def _zotero(ids,seen):
    if not isinstance(ids,list) or not ids:raise ValueError('请选择要读取的Zotero库')
    out=[];scopes=set()
    with httpx.Client(timeout=30,trust_env=False,follow_redirects=False) as client:
        for lib in _zlibs(client):
            suffix=lib['id']
            if suffix not in ids:continue
            root='/'+suffix
            cols={x['key']:x['data'] for x in _pages(client,root+'/collections')}
            rows={x['key']:x for x in _pages(client,root+'/items')}
            local=next((str(row.get('library',{}).get('id')) for row in rows.values() if row.get('library',{}).get('id')),suffix)
            scope=_finger('zotero',suffix,client.headers.get('Zotero-Server-ID') or local)
            scopes.add(scope)
            def paths(ids):
                folders=[]
                for cid in ids or ():
                    keys=set();names=[]
                    while cid and cid in cols and cid not in keys:
                        keys.add(cid);names.insert(0,str(cols[cid]['name']));cid=cols[cid].get('parentCollection')
                    if names:folders.append([lib['name'],*names])
                return folders or [[lib['name']]]
            children=collections.defaultdict(list)
            for k,row in rows.items():
                parent=row['data'].get('parentItem')
                if parent in rows:children[parent].append(k)
            for k,row in rows.items():
                m=row['data']
                if m.get('parentItem') in rows:continue
                if m.get('deleted'):continue
                tags=[x.get('tag','') for x in m.get('tags',[])]
                # Retain exact positioning and colours, not just text extracted from a PDF.
                queue=collections.deque([k]);keys=[]
                while queue:
                    child=queue.popleft()
                    if child not in keys:
                        keys.append(child);queue.extend(children[child])
                assets=[];notes=[]
                for child in keys:
                    rec=rows[child]['data']
                    if rec.get('deleted'):continue
                    kind=rec.get('itemType')
                    if kind=='attachment':assets.append(child)
                    if kind in ('note','annotation') or rec.get('note'):
                        notes.append({key:rec[key] for key in ('key','itemType','parentItem','note','annotationText','annotationComment','annotationColor','annotationPageLabel','annotationPosition','annotationType','tags') if key in rec})
                authors=', '.join(x.get('name') or ' '.join(v for v in [x.get('firstName'),x.get('lastName')] if v) for x in m.get('creators',[]))
                meta={key:m[key] for key in ('itemType','date','publicationTitle','abstractNote','language','volume','issue','pages','creators','ISSN','ISBN','edition','publisher','proceedingsTitle','extra','rights','dateAdded','dateModified','collections') if key in m}
                title=m.get('title') or html.unescape(re.sub('<[^>]+>','',m.get('note','')))[:140] or m.get('filename') or '未命名条目'
                for child in assets or [k]:
                    relevant=[n for n in notes if n.get('itemType')!='annotation' or n.get('parentItem')==child]
                    entry=_entry('zotero',scope,child,title,parent=k,folders=paths(m.get('collections')),shared=lib['shared'],tags=tags,notes=relevant,
                                 authors=authors,year=next(iter(re.findall(r'\b\d{4}\b',str(m.get('date','')))),''),doi=m.get('DOI',''),meta=meta,
                                 url=_safeurl(m.get('url')),version=rows[child].get('version',0))
                    if not assets:
                        out.append(entry);continue
                    rec=rows[child]['data']
                    entry['tags']=list(dict.fromkeys(tags+[t.get('tag','') for t in rec.get('tags',[])]))
                    entry.update(name=rec.get('filename') or rec.get('title') or title,
                        url=_safeurl(rec.get('url')) or entry['url'])
                    if rec.get('linkMode')=='linked_url':
                        out.append(entry);continue
                    if not re.fullmatch('[a-zA-Z0-9]+',child):raise ValueError('Zotero附件标识无效')
                    try:
                        _supported('zotero')
                        url=client.get(ZO+root+'/items/'+child+'/file/view/url')
                        if url.status_code in (400,404,501):
                            url=client.get(ZO+root+'/items/'+child+'/file')
                        raw=url.headers.get('location') if url.status_code==302 else url.text.strip() if url.is_success else ''
                        parsed=urlsplit(raw or '')
                        if parsed.scheme=='file' and not parsed.netloc:
                            entry=_file(entry,url2pathname(parsed.path),seen)
                        else:
                            entry.update(state='denied' if url.status_code==403 else 'missing',info='请在Zotero中下载或重新关联附件')
                    except (httpx.HTTPError,ValueError):
                        entry.update(state='failed',info='Zotero附件位置不可用')
                    out.append(entry)
    return out,scopes

def _headers(d):
    client=d.get('client','');key=d.get('key','')
    if not all(isinstance(x,str) and x.isascii() and x.isprintable() and x.strip() and len(x)<=4096 for x in (client,key)):
        raise ValueError('请填写ima授权页的Client ID和API Key，仅在本次连接期间使用。')
    return {'ima-openapi-clientid':client.strip(),'ima-openapi-apikey':key.strip()}


def _ima_api(auth,method,args):
    _supported('ima')
    if method not in ('search_knowledge_base','get_knowledge_list','get_media_info','list_note','get_doc_content'):
        raise ValueError('不支持的ima只读操作')
    segment='note' if method in ('list_note','get_doc_content') else 'wiki'
    try:
        r=httpx.post(f'{IMA}/{segment}/v1/{method}',headers=auth,json=args,follow_redirects=False,timeout=27,trust_env=False)
        if r.status_code in (401,403):raise PermissionError()
        r.raise_for_status()
        value=r.json()
    except PermissionError:raise
    except (ValueError,httpx.HTTPError):
        raise ValueError('ima暂未返回数据，请检查网络、授权或稍后重试。') from None
    if not isinstance(value,dict):raise ValueError('ima响应格式无效')
    if str(value.get('code'))!='0':
        if str(value.get('code')) in ('210011','401','403') or re.search('无权|权限|认证|授权',value.get('msg','')):raise PermissionError()
        raise ValueError('ima请求未完成。请检查授权与库的可见范围。')
    data=value.get('data')
    if not isinstance(data,dict):raise ValueError('ima未返回可用内容')
    return data


def _cursor(auth,method,key,**args):
    cursors=set();cursor=''
    while True:
        if cursor in cursors:raise ValueError('ima未提供下一页游标，未把不完整列表视为完整结果')
        cursors.add(cursor)
        data=_ima_api(auth,method,dict(args,cursor=cursor,limit=50 if method=='get_knowledge_list' else 20))
        yield from data.get(key,[])
        if data.get('is_end') is True:return
        cursor=str(data.get('next_cursor') or '')
        if not cursor and data.get('is_end') is not False:return


def _ilibs(auth):
    result=[]
    for row in _cursor(auth,'search_knowledge_base','info_list',query=''):
        if not row.get('id'):continue
        # The official library list may lack ownership. Do not silently include shared libraries.
        result.append(dict(id=str(row['id']),name=row.get('name') or 'ima知识库',shared=row.get('is_owner') is not True))
    result.append(dict(id='@notes',name='我创建的ima笔记',shared=False))
    return result


def _ima(auth,ids):
    if not isinstance(ids,list) or not ids:raise ValueError('请勾选有权迁移的ima资料库')
    entries=[];scopes=set()
    for lib in _ilibs(auth):
        if lib['id'] not in ids:continue
        scope=_finger('ima',lib['id'],auth['ima-openapi-clientid']);scopes.add(scope)
        if lib['id']=='@notes':
            for n in _cursor(auth,'list_note','note_book_list'):
                if not n.get('note_id'):continue
                folder=n.get('note_ext_info',{}).get('folder_name') or '未分类'
                entries.append(_entry('ima',scope,n['note_id'],n.get('title'),folders=[[lib['name'],folder]],state='remote',
                    note_item=True,version=n.get('modify_time')))
            continue
        queue=collections.deque([('',[lib['name']])]);visited=set()
        while queue:
            folder,trail=queue.popleft()
            if folder in visited:continue
            visited.add(folder)
            args=dict(knowledge_base_id=lib['id'])
            if folder:args['folder_id']=folder
            for row in _cursor(auth,'get_knowledge_list','knowledge_list',**args):
                mid=str(row.get('media_id') or row.get('folder_id') or '')
                if not mid:continue
                title=str(row.get('title') or row.get('name') or '未命名')
                if str(row.get('media_type'))=='99' or mid.startswith('folder_') or row.get('folder_id') and not row.get('media_id'):
                    queue.append((mid,[*trail,title]));continue
                size=row.get('size') or row.get('file_size')
                entries.append(_entry('ima',scope,mid,title,folders=[trail],shared=lib['shared'],state='remote',
                    media=row.get('media_type'),version=row.get('modify_time'),tags=row.get('tags',[]),
                    bytes=int(size) if str(size).isdigit() else None))
    return entries,scopes


def _download(url,headers,target,stop):
    # Only public HTTPS; pin the validated destination while keeping the original TLS SNI.
    u=urlsplit(str(url))
    if u.scheme!='https' or u.username or u.password or not u.hostname or u.port not in (443,None):
        raise PermissionError()
    host=u.hostname.encode('idna').decode()
    base,_,sni=providers._endpoint('https://'+host,'download')
    dest=urlunsplit(('https',urlsplit(base).netloc,u.path,u.query,''))
    allowed={'accept','authorization','referer','user-agent','x-cos-security-token'}
    h={k:v for k,v in headers.items() if isinstance(k,str) and k.lower() in allowed and isinstance(v,str) and v.isascii() and v.isprintable()}
    if headers and not (host.endswith(('.qq.com','.myqcloud.com','.tencent.com','.qcloud.com','.tencent-cloud.com')) or host=='qq.com'):
        h={}
    h.update({'Host':host,'Accept-Encoding':'identity'})
    with httpx.Client(timeout=httpx.Timeout(50,connect=12),trust_env=False,follow_redirects=False) as client:
        with client.stream('GET',dest,headers=h,extensions={'sni_hostname':sni}) as r:
            if r.status_code in (401,403):raise PermissionError()
            if r.status_code!=200:raise ValueError('ima原件不可访问')
            declared=r.headers.get('content-length')
            if declared and int(declared)>shutil.disk_usage(target.parent).free-16777216:raise OSError()
            with target.open('xb') as f:
                for block in r.iter_bytes(256*1024):
                    if stop.is_set():raise InterruptedError()
                    if f.tell()>8*1024**3:raise OSError('下载超过单文件限制')
                    f.write(block)
                if not f.tell():raise ValueError('文件为空')
                if declared and not r.headers.get('content-encoding') and f.tell()!=int(declared):raise OSError()
            return r.headers.get('content-type','').split(';')[0]


def _fetch(entry,auth,folder,stop):
    suffix={1:'.pdf',2:'.html',3:'.docx',4:'.pptx',5:'.xlsx',6:'.html',7:'.md',9:'.jpg',
            11:'.txt',13:'.txt',14:'.xmind',15:'.mp3',16:'.mp4',20:'.html',21:'.epub'}
    raw=entry['original']
    data={'media_type':11,'notebook_ext_info':{'notebook_id':raw}} if entry.get('note_item') else _ima_api(auth,'get_media_info',{'media_id':raw})
    typ=int(data.get('media_type') or entry.get('media') or 0)
    if typ==11:
        noteid=(data.get('notebook_ext_info') or {}).get('notebook_id')
        if not noteid:raise PermissionError()
        response=_ima_api(auth,'get_doc_content',dict(note_id=noteid,target_content_format=0))
        body=response.get('content')
        if not isinstance(body,str):raise PermissionError()
        path=folder/'note.txt';path.write_text(body,encoding='utf8')
        entry['notes']=[dict(itemType='note',note=body)]
    else:
        info=data.get('url_info') or {}
        if typ==12 or not info.get('url'):
            entry.update(state='denied',info='ima未授予原件访问权限，请在客户端查看。')
            return None
        if typ in (2,6):entry['url']=_safeurl(info['url'])
        path=folder/'data.part';mime=_download(info['url'],info.get('headers') or {},path,stop)
        with path.open('rb') as f:header=f.read(1024)
        ext=Path(entry['title']).suffix.lower()
        if b'%PDF-' in header:ext='.pdf'
        elif ext=='.pdf' or typ==1 or mime=='application/pdf':raise ValueError('返回内容不是PDF')
        elif ext not in ALLOWED:
            ext=mimetypes.guess_extension(mime) or suffix.get(typ,'.bin')
            if ext not in ALLOWED:ext=suffix.get(typ,'.bin')
        path=path.rename(path.with_suffix(ext))
    entry.update(bytes=path.stat().st_size,sha=core.digest(path),media=typ)
    entry['name']=entry['title']+('' if entry['title'].lower().endswith(path.suffix) else path.suffix)
    return path


def _scan(d):
    source=d.get('source')
    _supported(source)
    with _db() as c:
        seen=_paper_map()
        seen.update({row[0]:'' for row in c.execute("SELECT sha FROM ingested WHERE sha!='' AND paper=''")})
    if source=='local':rows,scopes=_local(d.get('paths'),seen)
    elif source=='zotero':rows,scopes=_zotero(d.get('libraries'),seen)
    elif source=='ima':rows,scopes=_ima(_headers(d),d.get('libraries'))
    else:
        items=d.get('items');name=str(d.get('name') or '本机扩展')[:100]
        if not isinstance(items,list) or not 1<=len(items)<=5000:raise ValueError('扩展每批只能提交1至5000条题录')
        rows=[];scopes=set()
        for item in items:
            if not isinstance(item,dict) or not isinstance(item.get('title'),str) or not item['title'].strip():
                raise ValueError('每条题录须有题名')
            meta={k:str(item.get(k,'')).strip()[:1000] for k in ('doi','year','authors')}
            rows.append(_entry('extension',_finger(name),_finger(item['title'],meta),item['title'],folders=[[name]],**meta))
    if not rows and not scopes:raise ValueError('未找到可读的资料或所选知识库已不可用')
    with _db() as c:
        matches={(v['scope'],v['original']):v for v in c.execute('SELECT * FROM ingested WHERE source=? ORDER BY seen',(source,))}
    for e in rows:
        prior=matches.get((e['scope'],e['original']))
        if prior and not _protected(prior['paper']):
            before=json.loads(prior['payload'])
            fields=('title','folders','version','tags','doi','year','authors','meta')
            if source!='ima':fields+=('notes',)
            e['change']='changed' if any(e.get(k)!=before.get(k) for k in fields) or e.get('sha') and e['sha']!=prior['sha'] or prior['removed'] or prior['state'] in BAD else 'known'
            if source=='ima' and not e.get('version'):
                # Some knowledge bases omit a version. Rechecking is safer than declaring a file unchanged.
                e['change']='changed'
        else:e['change']='new'
    return dict(source=source,entries=rows,scopes=sorted(scopes),created=w.stamp(),account=_finger(d.get('client','').strip()))


def _pdf_candidate(entry):
    if entry.get('blocked') or entry.get('state')=='metadata':return False
    if str(entry.get('name') or entry.get('path') or entry.get('title') or '').lower().endswith('.pdf'):return True
    if entry.get('source')=='ima' and not entry.get('note_item'):
        return str(entry.get('media') or '1')=='1'
    return False


def _modes(entries,indices,request):
    mode=request.get('mode');overrides=request.get('overrides',{})
    docids=request.get('documents',[]);story=request.get('story_map',False);maps=request.get('story_overrides',{})
    pdfs={i for i in indices if _pdf_candidate(entries[i])}
    if not isinstance(docids,list) or any(type(i)!=int or i not in pdfs for i in docids):raise ValueError('普通资料选择无效')
    eligible={str(i) for i in pdfs if i not in docids}
    if type(story)!=bool or not isinstance(maps,dict) or any(k not in eligible or type(v)!=bool for k,v in maps.items()):raise ValueError('脉络图选择无效')
    if eligible and mode not in pipeline.MODES:raise ValueError('请为本批PDF选择处理方式')
    if not isinstance(overrides,dict) or any(k not in eligible or v not in pipeline.MODES for k,v in overrides.items()):
        raise ValueError('单篇处理方式或选择范围无效')
    return [dict(entries[i],processing=overrides.get(str(i),mode) if str(i) in eligible else None,
                 document=i in docids,story_map=maps.get(str(i),story) if str(i) in eligible else False,
                 use_folders=request.get('use_folders') is True) for i in indices]


def _plan_view(identity,plan):
    rows=[dict(idx=i,is_pdf=_pdf_candidate(e),**{k:v for k,v in e.items() if k in ('title','name','folders','state','info','bytes','change','shared')}) for i,e in enumerate(plan['entries'])]
    return dict(id=identity,source=plan['source'],state='preview',items=rows,total=len(rows),free=shutil.disk_usage(core.LIB).free)


def _family(entry,sha):
    doi=re.sub(r'^https?://(?:dx\.)?doi\.org/','',str(entry.get('doi') or '').strip(),flags=re.I).lower()
    norm=lambda s:re.sub(r'[\W_]+','',str(s).casefold())
    if doi:return _finger('doi',doi)
    if entry.get('authors') and entry.get('year'):return _finger('metadata',norm(entry['title']),norm(entry['authors']),entry['year'])
    return _finger('origin',entry['scope'],entry.get('parent',entry['original']))


def _visibility(c):
    hidden=set()
    for row in c.execute("SELECT DISTINCT scope,original,paper,json_extract(payload,'$.parent') AS parent FROM ingested WHERE paper!=''"):
        if _protected(row['paper']):hidden.add((row['scope'],row['parent'] or row['original']))
    return hidden


def _visible(row,entry,hidden):
    return not _protected(row['paper']) and (row['scope'],entry.get('parent',row['original'])) not in hidden


def is_shared(pid):
    if not (_root()/'catalog.sqlite').exists():return False
    with _db() as c:
        return bool(c.execute("SELECT 1 FROM ingested WHERE paper=? AND json_extract(payload,'$.shared')=1 LIMIT 1",(pid,)).fetchone())


def exports_for_sync(pid,include_shared=False):
    """Portable provenance only. No local paths, private files, credentials or scan checkpoints."""
    w.permitted(pid)
    if not (_root()/'catalog.sqlite').exists():return []
    with _db() as c:
        hidden=_visibility(c)
        result=[]
        for r in c.execute('SELECT * FROM ingested WHERE paper=?',(pid,)):
            entry=json.loads(r['payload'])
            if (include_shared or not entry.get('shared')) and _visible(r,entry,hidden):
                record={k:entry[k] for k in ('source','title','doi','year','authors','folders','tags','name','sha','notes','meta','shared') if k in entry}
                result.append(record|{'provenance':r['id'],'family':r['family']})
        return result


def import_sync_metadata(pid,rows,include_shared=False):
    p=core.archive(pid)
    if _protected(pid) or not isinstance(rows,list):raise PermissionError()
    digest=core.read(p/'ingestion.json')['sha256']
    if not (p/'source.pdf').is_file():return 0
    done=0
    with _db() as c:
        for data in rows:
            if not isinstance(data,dict) or data.get('source') not in KINDS or data.get('shared') and not include_shared:continue
            doc=data.get('provenance');family=data.get('family')
            if data.get('sha')!=digest or not all(isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s) for s in (doc,family)):continue
            if not isinstance(data.get('folders',[]),list) or any(not isinstance(f,list) or not f or not all(isinstance(s,str) for s in f) for f in data.get('folders',[])):continue
            payload={k:data[k] for k in ('doi','year','authors','folders','tags','name','sha','notes','meta','shared') if k in data}
            entry=_entry(data['source'],_finger('sync',doc),doc,data.get('title'),**payload)
            entry.update(state='saved',bytes=(p/'source.pdf').stat().st_size)
            done+=c.execute('INSERT OR IGNORE INTO ingested VALUES(?,?,?,?,?,?,?,?,?,?,0)',(
                doc,entry['source'],entry['scope'],doc,family,pid,digest,w.enc(entry),'saved',w.stamp())).rowcount
    return done


def attachment(blob):
    if not isinstance(blob,str) or not re.fullmatch('[a-f0-9]{64}',blob):raise FileNotFoundError()
    with _db() as c:
        row=c.execute('SELECT * FROM ingested WHERE id=?',(blob,)).fetchone()
        if not row:raise FileNotFoundError()
        entry=json.loads(row['payload'])
        if not _visible(row,entry,_visibility(c)):raise PermissionError()
        digest=row['sha']
        if not re.fullmatch('[a-f0-9]{64}',digest):raise FileNotFoundError()
        path=core.archive(row['paper'])/'source.pdf' if row['paper'] else core.bounded(_root(),'objects/'+digest)
        if row['paper']:digest=core.read(path.parent/'ingestion.json').get('stored_sha256') or digest
        if path.resolve()!=path or not path.is_file() or core.digest(path)!=digest:raise ValueError('原件校验失败，请重新迁移。')
        return path,_name(entry.get('name') or entry['title'])


def auxiliary_snapshot(include_shared=False):
    """Return a credential-free inventory of explicitly imported, non-PDF materials."""
    out={};blocked=set()
    if not (_root()/'catalog.sqlite').exists():return out,blocked
    with _db() as c:
        hidden=_visibility(c)
        protected_families=set()
        shared_families=set()
        for row in c.execute("SELECT family,paper,json_extract(payload,'$.shared') AS shared FROM ingested"):
            if _protected(row['paper']):protected_families.add(row['family'])
            if row['shared'] is None or row['shared']:shared_families.add(row['family'])
        for row in c.execute("SELECT * FROM ingested WHERE paper=''"):
            e=json.loads(row['payload'])
            if (row['family'] in protected_families or not _visible(row,e,hidden) or
                row['state'] not in ('metadata','saved','reused') or e.get('media') in (12,'12')):
                blocked.add(row['id']);continue
            shared=row['family'] in shared_families
            if shared and not include_shared:continue
            printable={k:e[k] for k in ('title','name','authors','year','doi','meta','notes','folders','tags','version','media','document') if k in e}
            out[row['id']]=dict(family=row['family'],state=row['state'],sha=row['sha'],source=row['source'],metadata=printable,shared=shared)
    return out,blocked


def restore_auxiliary(identifier,item,temp,include_shared=False):
    """Restore an already authenticated record, never trust paths or overwrite an existing attachment."""
    if item.get('shared') is not False and not include_shared:return False
    if item.get('source') not in KINDS or item.get('state') not in ('metadata','saved','reused'):raise ValueError('来源标识无效')
    family=item.get('family','');digest=item.get('sha','')
    if not all(re.fullmatch('[a-f0-9]{64}',s) for s in (identifier,family)):raise ValueError('来源编号异常')
    with _db() as c:
        if c.execute('SELECT 1 FROM ingested WHERE id=?',(identifier,)).fetchone():return False
        for row in c.execute('SELECT paper,payload FROM ingested WHERE family=?',(family,)):
            if _protected(row['paper']) or (not include_shared and json.loads(row['payload']).get('shared') is not False):
                return False
        meta=item['metadata']
        if not isinstance(meta.get('title'),str) or not isinstance(meta.get('folders'),list) or any(
            not isinstance(f,list) or not f or not all(isinstance(n,str) for n in f) for f in meta['folders']):
            raise ValueError('附件目录数据异常')
        details={k:meta[k] for k in ('name','authors','year','doi','meta','notes','folders','tags','version','media','document') if k in meta}
        entry=_entry(item['source'],_finger('sync-material',identifier),identifier,meta['title'],**details)
        entry.update(shared=bool(item.get('shared')),state=item['state'])
        if digest:
            if (not re.fullmatch('[a-f0-9]{64}',digest) or not temp or core.digest(temp)!=digest or
                Path(entry.get('name','')).suffix.lower() not in (ALLOWED|{'.bin'})-(set() if meta.get('document') is True else {'.pdf'})):
                raise ValueError('附件校验失败')
            objects=_root()/'objects';objects.mkdir(exist_ok=True);storage._plain(objects)
            dest=core.bounded(_root(),'objects/'+digest)
            if dest.exists():
                storage._plain(dest)
                if core.digest(dest)!=digest:raise ValueError('已有附件校验失败')
            else:temp.rename(dest)
            entry.update(bytes=dest.stat().st_size,sha=digest)
        c.execute('INSERT INTO ingested VALUES(?,?,?,?,?,?,?,?,?,?,0)',(
                    identifier,entry['source'],entry['scope'],identifier,family,'',digest,w.enc(entry),entry['state'],w.stamp()))
    return True


def _label_error(exc):
    if isinstance(exc,PermissionError):return 'denied','原件不可访问或不允许导入'
    if isinstance(exc,FileNotFoundError):return 'missing','未找到原件，请检查来源'
    if isinstance(exc,OSError):return 'failed','复制失败，请检查空间和权限'
    if isinstance(exc,httpx.HTTPError):return 'failed','传输中断，可重试'
    return 'failed','无法校验或读取原件，请核对后重试'


def _persist(entry,path,stop,known_hashes=None):
    digest=entry.get('sha','') if path else ''
    pid=''
    if path:
        if path.suffix.lower()=='.pdf' and not entry.get('document'):
            core.LIB.mkdir(parents=True,exist_ok=True)
            result=core.ingest(path,known_hashes=known_hashes)
            pid=result['id']
            if _protected(pid):raise PermissionError()
            archive=core.archive(pid)
            if core.read(archive/'ingestion.json')['sha256']!=digest:raise ValueError('原件在扫描后改变')
            if not result['reused']:
                # Only enrich fresh sources. Never modify a user's published or edited records.
                with core.lock(archive):
                    subject=core.read(archive/'paper.json')
                    if not subject['units'] and not (archive/'published').exists():
                        for key in ('authors','doi','year'):
                            if entry.get(key):subject[key]=entry[key]
                        if entry['source']!='local' or not subject.get('title'):subject['title']=entry['title']
                        core.save(archive/'paper.json',subject)
                        manifest=core.read(archive/'ingestion.json')
                        manifest['original_name']=entry.get('name') or path.name
                        core.save(archive/'ingestion.json',manifest)
                        pipeline.local_metadata(archive,digest,entry)
            entry['state']='reused' if result['reused'] else 'saved'
        else:
            folder=_root()/'objects';folder.mkdir(parents=True,exist_ok=True);storage._plain(folder)
            dest=core.bounded(_root(),'objects/'+digest)
            if dest.exists():
                if core.digest(dest)!=digest:raise ValueError('本地副本校验失败')
                entry['state']='reused'
            else:
                fd,tmp=tempfile.mkstemp(dir=folder,prefix='.import-')
                try:
                    with os.fdopen(fd,'wb') as out,path.open('rb') as src:
                        while block:=src.read(1024**2):
                            if stop.is_set():raise InterruptedError()
                            out.write(block)
                    if core.digest(tmp)!=digest:raise ValueError('原件在扫描后改变')
                    os.replace(tmp,dest);entry['state']='saved'
                finally:Path(tmp).unlink(missing_ok=True)
    family=_family(entry,digest)
    doc=_finger(entry['source'],entry['scope'],entry['original'],digest)
    payload={k:v for k,v in entry.items() if k not in ('path','change','blocked')}
    with _db() as c:
        if digest:
            group=c.execute("SELECT family FROM ingested WHERE sha=? ORDER BY seen DESC LIMIT 1",(digest,)).fetchone()
            if group:
                if entry.get('doi') and group[0]!=family:
                    c.execute("UPDATE ingested SET family=? WHERE family=?",(family,group[0]))
                else:family=group[0]
        if not digest and c.execute('SELECT 1 FROM ingested WHERE id=?',(doc,)).fetchone() and entry['state']=='metadata':
            entry['state']='reused'
        c.execute('INSERT OR REPLACE INTO ingested VALUES(?,?,?,?,?,?,?,?,?,?,0)',(
            doc,entry['source'],entry['scope'],entry['original'],family,pid,digest,w.enc(payload),entry['state'],w.stamp()))
    if pid and entry.get('notes'):
        # Preserve structured annotations separately and a human-readable private note for the notebook.
        for note in entry['notes']:
            body='\n'.join(filter(None,[str(note.get('annotationText') or ''),str(note.get('annotationComment') or ''),
                    html.unescape(re.sub(r'<[^>]+>',' ',str(note.get('note') or ''))).strip()]))
            if not body:continue
            label=note.get('annotationPageLabel','')
            page='page='+str(label) if str(label).isdigit() else 'page=1'
            value=dict(source=KINDS[entry['source']]+' · '+('批注' if note.get('itemType')=='annotation' else '笔记'),
                       body=body[:150000],anchor=page,location=label,color=note.get('annotationColor',''),source_doc=doc)
            rid='import-'+_finger(entry['scope'],note.get('key'),body,label,value['color'])
            with w.db() as c:
                prior=c.execute("SELECT 1 FROM records WHERE pid=? AND k='personal' AND rid=?",(pid,rid)).fetchone()
            if not prior:w.save_record(dict(paper=pid,kind='personal',id=rid,value=value))
    from . import organizer
    if pid:organizer.invalidate()
    if not pid and digest:organizer.index_aux(doc,entry.get('name',''),digest)
    if entry.get('use_folders') and (pid or digest):
        organizer.add_path(entry.get('folders',[]),pid or 'd:'+digest)
    return doc


def accept_upload(path,name):
    name=_name(name);ext=Path(name).suffix.lower()
    if ext not in ALLOWED or path.suffix.lower()!=ext:raise ValueError('不支持此文件格式')
    sha=core.digest(path)
    with w.GUARD:
        if _protected(_paper_map().get(sha)):raise PermissionError()
        entry=_entry('local',_finger('desk-upload'),name,Path(name).stem,name=name,sha=sha,document=True,bytes=path.stat().st_size)
        doc=_persist(entry,path,threading.Event())
    return dict(id=doc,name=name,title=entry['title'],key='d:'+sha)


def _transfer(entry,auth,stop,known_hashes):
    e=entry.copy()
    if e.get('blocked'):raise PermissionError()
    _supported(e['source'])
    with tempfile.TemporaryDirectory(prefix='ps-source-') as tmp:
        path=None
        if e['source']=='ima':
            path=_fetch(e,auth,Path(tmp),stop)
        elif e.get('path'):
            path=_local_path(e['path'])
            if path.stat().st_nlink!=1:raise PermissionError()
            actual=core.digest(path)
            if not e.get('sha') and e['state']=='missing':
                e.update(sha=actual,bytes=path.stat().st_size,name=path.name)
                e.pop('info',None)
            elif actual!=e.get('sha'):raise ValueError('文件已改变，请重新扫描')
        if stop.is_set():raise InterruptedError()
        with w.GUARD:
            _supported(e['source'])
            # A server may return a PDF despite declaring another media type. Do
            # not send it to a model on the strength of an unrelated batch choice.
            if path and path.suffix.lower()=='.pdf' and 'processing' in entry and not entry.get('processing') and not entry.get('document'):
                raise ValueError('此条目实际为PDF，请重新选择处理方式')
            doc=_persist(e,path,stop,known_hashes=known_hashes)
            if path and path.suffix.lower()=='.pdf' and entry.get('processing'):
                from . import jobs
                with _db() as c:
                    paper=c.execute('SELECT paper FROM ingested WHERE id=?',(doc,)).fetchone()[0]
                jobs.enqueue(paper,entry['processing'],entry.get('story_map',False))
    return e['state'],doc,e.get('info','')


def _task_codec(blob,read=False):
    from .bridge import dpapi
    if read:return json.loads(dpapi(blob,protect=False))
    return dpapi(w.enc(blob).encode(),protect=True)


def _complete_sources(plan):
    # Only a complete, explicitly accepted snapshot may flag absent records. Never delete originals.
    if not plan['scopes']:return
    with _db() as c:
        keep={(e['scope'],e['original']) for e in plan['entries']}
        for scope in plan['scopes']:
            for row in c.execute('SELECT id,original FROM ingested WHERE scope=?',(scope,)).fetchall():
                if (scope,row['original']) not in keep:
                    c.execute('UPDATE ingested SET removed=1 WHERE id=?',(row['id'],))


def _worker(run,plan,auth,stop):
    try:
        known_hashes={}
        with _db() as c:
            finished={r[0] for r in c.execute("SELECT idx FROM outcomes WHERE run=?",(run,))}
        for idx,e in enumerate(plan['entries']):
            if stop.is_set():break
            if idx in finished:continue
            if e['source'] in ('ima','zotero') and not _on(e['source']):break
            try:
                status,doc,reason=_transfer(e,auth,stop,known_hashes)
            except InterruptedError:break
            except Exception as exc:
                status,reason=_label_error(exc);doc=''
            with _db() as c:
                c.execute('INSERT OR REPLACE INTO outcomes VALUES(?,?,?,?,?)',(run,idx,status,doc,reason))
        with _db() as c:
            count=c.execute('SELECT count(*) FROM outcomes WHERE run=?',(run,)).fetchone()[0]
            failed=c.execute("SELECT count(*) FROM outcomes WHERE run=? AND status IN ('failed','denied','missing')",(run,)).fetchone()[0]
            complete=count==len(plan['entries'])
            if complete and not failed:_complete_sources(plan)
            c.execute('UPDATE transfers SET state=?,task=CASE WHEN ? THEN NULL ELSE task END WHERE id=?',
                      ('done' if complete else 'paused',int(complete and not failed),run))
    finally:
        auth.clear()
        with LOCK,w.GUARD:
            ACTIVE.pop(run,None)
            w.ACTIVE.get('_imports_',set()).discard(stop.set)


def _schedule(d,action):
    run=d.get('id')
    if not isinstance(run,str) or not re.fullmatch('[a-f0-9]{32}',run):raise ValueError('迁移编号无效')
    with LOCK,w.GUARD:
        if action=='pause':
            if run in ACTIVE:ACTIVE[run].set()
            return dict(id=run,state='pausing')
        if ACTIVE or w.ACTIVE.get('_replica_'):raise ValueError('另一个批次或副本操作正在处理，请等待结束或暂停后再继续')
        with _db() as c:
            if action=='start':
                orig=SCANS.get(run)
                if not orig or w.stamp()-orig['created']>1800000:raise ValueError('预览已失效，请重新扫描')
                indices=d.get('selected',[])
                if not isinstance(indices,list) or any(type(i)!=int or i<0 or i>=len(orig['entries']) for i in indices):
                    raise ValueError('所选范围无效')
                indices=sorted(set(indices))
                if not indices and orig['entries']:raise ValueError('请选择需要迁移的资料')
                plan={**orig,'entries':_modes(orig['entries'],indices,d)}
                if len(indices)!=len(orig['entries']):plan['scopes']=[]
                need=sum(e['bytes'] or 0 for e in plan['entries'] if e['state'] in ('ready','remote'))
                if need+16777216>shutil.disk_usage(core.LIB).free:raise ValueError('资料目录的磁盘空间不足')
                c.execute('INSERT INTO transfers VALUES(?,?,?,?,?,?)',(run,plan['source'],'running',len(indices),w.stamp(),_task_codec(plan)))
            else:
                task=c.execute('SELECT * FROM transfers WHERE id=?',(run,)).fetchone()
                if not task or not task['task']:raise ValueError('批次已结束或不存在')
                try:plan=_task_codec(task['task'],True)
                except (ValueError,OSError):raise ValueError('该断点属于其他账户，请重新扫描来源') from None
                if action=='retry':
                    c.execute("DELETE FROM outcomes WHERE run=? AND status IN ('failed','missing','denied')",(run,))
                c.execute("UPDATE transfers SET state='running' WHERE id=?",(run,))
            _supported(plan['source'])
            auth=_headers(d) if plan['source']=='ima' else {}
            if auth and plan['account']!=_finger(auth['ima-openapi-clientid']):
                raise ValueError('请重新提供原ima账户的授权信息')
        SCANS.pop(run,None)
        stop=threading.Event()
        ACTIVE[run]=stop;w.ACTIVE.setdefault('_imports_',set()).add(stop.set)
        threading.Thread(target=_worker,daemon=True,args=(run,plan,auth,stop),name='import-'+run[:10]).start()
        return dict(id=run,state='running')


def _history(run=None,report=False):
    with _db() as c:
        result=[]
        for t in c.execute('SELECT id,state,source,total,created FROM transfers '+('WHERE id=?' if run else '')+
                           ' ORDER BY created DESC LIMIT 60',(run,) if run else ()):
            rows=[dict(r) for r in c.execute('SELECT idx,status,doc,info FROM outcomes WHERE run=? ORDER BY idx',(t['id'],))]
            by=collections.Counter(r['status'] for r in rows)
            state=t['state']
            if state=='running' and t['id'] not in ACTIVE:state='paused'
            item=dict(t)|dict(state=state,done=len(rows),counts=dict(by),problems=sum(by[k] for k in BAD))
            if report:
                hidden=_visibility(c)
                task=c.execute('SELECT task FROM transfers WHERE id=?',(t['id'],)).fetchone()[0]
                try:plan=_task_codec(task,True)['entries'] if task else []
                except (ValueError,OSError):plan=[]
                report_rows=[]
                for row in rows:
                    idx=row['idx']
                    v=c.execute('SELECT * FROM ingested WHERE id=?',(row['doc'],)).fetchone()
                    e=json.loads(v['payload']) if v else plan[idx] if idx<len(plan) else {}
                    title='受保护的记录' if e.get('blocked') or v and not _visible(v,e,hidden) else e.get('title','')
                    report_rows.append(dict(number=idx+1,status=LABELS[row['status']],title=title,reason=row['info'],mode=e.get('processing'),story_map=e.get('story_map'),document=row['doc'] if title!='受保护的记录' else ''))
                item['report']=report_rows
            result.append(item)
        return {'items':result}


def _documents(resource,q,internal):
    with _db() as c:
        hidden=_visibility(c);items=[];groups={};folders=set();total=0
        start=max(0,int(q.get('offset',0)))
        limit=min(500,max(1,int(q.get('limit',100))))
        needle=str(q.get('q','')).casefold()[:240]
        doc=q.get('id')
        for r in c.execute('SELECT * FROM ingested '+('WHERE id=?' if doc else '')+' ORDER BY seen DESC,id',(doc,) if doc else ()):
            e=json.loads(r['payload'])
            if not _visible(r,e,hidden):continue
            if q.get('paper') and q['paper']!=r['paper']:continue
            if not internal:
                e.pop('notes',None);e.pop('meta',None)
            if needle and needle not in w.enc(e).casefold():continue
            if resource=='sources':
                slot=groups.setdefault((r['source'],r['scope']),dict(source=r['source'],name=(e.get('folders') or [[KINDS[r['source']]]])[0][0],shared=bool(e.get('shared')),count=0))
                slot['count']+=1;continue
            if resource=='collections':
                for p in e.get('folders',[]):folders.add((e['source'],tuple(p)))
                continue
            total+=1
            if total<=start or len(items)>=limit:continue
            data={k:e.get(k) for k in ('title','authors','doi','year','folders','tags','name','bytes','shared','source','version','url','processing')}
            data.update(id=r['id'],paper=r['paper'],state=r['state'],removed=bool(r['removed']),family=r['family'],sha256=r['sha'])
            if internal:
                data.update(notes=e.get('notes',[]),info=e.get('info',''),meta=e.get('meta',{}))
            items.append(data)
        if resource=='sources':return dict(items=list(groups.values()))
        if resource=='collections':return dict(items=[dict(source=s,path=list(p)) for s,p in sorted(folders)])
        return dict(items=items,total=total,offset=start)


def public(resource,q=None):
    if resource=='imports':return _history()
    if resource not in ('sources','documents','collections'):raise ValueError('未知资料接口')
    return _documents(resource,q or {},False)


def handle(d):
    act=d.get('action','status');src=d.get('source')
    if act=='preview-file':return preview(d.get('id'))
    if act=='status':
        return dict(_history(),enabled={k:_on(k) for k in ('ima','zotero')})
    if act=='documents':return _documents('documents',d,True)
    if act=='report':return _history(d.get('id'),True)
    if act in ('start','pause','resume','retry'):return _schedule(d,act)
    if act=='libraries':
        _supported(src)
        if src=='zotero':
            with httpx.Client(timeout=12,trust_env=False,follow_redirects=False) as client:
                return dict(items=_zlibs(client))
        if src=='ima':return dict(items=_ilibs(_headers(d)))
    if act in ('scan','extension'):
        if act=='extension':d=dict(d,source='extension')
        plan=_scan(d)
        identity=uuid.uuid4().hex
        with LOCK:
            for k,v in list(SCANS.items()):
                if w.stamp()-v['created']>1800000:SCANS.pop(k,None)
            while len(SCANS)>=6:SCANS.pop(next(iter(SCANS)))
            SCANS[identity]=plan
        return _plan_view(identity,plan)
    if act=='discard':
        with LOCK:SCANS.pop(d.get('id'),None)
        return {'ok':True}
    raise ValueError('未知迁移操作')


def _on(source):
    try:_supported(source)
    except ValueError:return False
    return True

def preview(blob,*,entry=False):
    """Read-only text preview; never run macros or embedded markup."""
    import zipfile
    from lxml import etree
    with w.GUARD:
        if entry:
            from .entries import file_info
            path,name,_=file_info(blob)
        else:path,name=attachment(blob)
        ext=Path(name).suffix.lower()
        if ext in ('.txt','.md','.bib','.ris','.tex','.csv','.tsv','.json'):
            with path.open('rb') as src:content=src.read(2_000_001)
            return dict(name=name,text=content[:2_000_000].decode('utf8','replace'),truncated=len(content)>2_000_000)
        if ext not in ('.docx','.pptx','.xlsx'):raise ValueError('此格式请另存原件后查看')
        parser=etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False)
        lines=[];size=0;cut=False
        try:
            with zipfile.ZipFile(path) as z:
                exp={'.docx':r'word/document\.xml','.pptx':r'ppt/slides/slide\d+\.xml','.xlsx':r'xl/(?:worksheets/sheet\d+|sharedStrings)\.xml'}[ext]
                names=sorted((p for p in z.namelist() if re.fullmatch(exp,p)),key=lambda name:int((re.findall(r'\d+',name) or ['0'])[0]))
                shared=[]
                for member in names:
                    size+=z.getinfo(member).file_size
                    if size>16_000_000:cut=True;break
                    doc=etree.fromstring(z.read(member),parser)
                    if member=='xl/sharedStrings.xml':
                        shared=[''.join(x.itertext()) for x in doc];continue
                    if ext=='.xlsx':
                        lines.append('工作表 '+re.search(r'\d+',member)[0])
                        for row in doc.iter('{*}row'):
                            vals=[]
                            for cell in row.iter('{*}c'):
                                val=cell.findtext('{*}v','') or ''.join(t.text or '' for t in cell.iter('{*}t'))
                                if cell.get('t')=='s' and val.isdigit() and int(val)<len(shared):val=shared[int(val)]
                                vals.append(val)
                            lines.append('\t'.join(vals))
                    else:
                        if ext=='.pptx':lines.append('第'+re.search(r'\d+',member)[0]+'页')
                        for para in doc.iter('{*}p'):
                            line=''.join(t.text or '' for t in para.iter('{*}t'))
                            if line:lines.append(line)
        except (zipfile.BadZipFile,etree.XMLSyntaxError,RuntimeError):raise ValueError('原件无法提取正文，请另存后查看') from None
        text='\n'.join(lines)
        if not text:raise ValueError('没有可预览的文本，请另存后查看。')
        return dict(name=name,text=text[:350000],truncated=cut or len(text)>350000)

