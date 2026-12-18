"""Paper Studio exchange protocol v1. Only a local encrypted object store is enabled."""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
import threading
import uuid
from typing import Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from filelock import FileLock, Timeout

from . import core, workspace as w, jobs, imports, storage

CHUNK=2*1024*1024
MAGIC=b'PSV3\x00\x01'
GUARD=threading.Lock()
STOP=threading.Event()
KINDS={'note','term','draft','topic','prefs','last','bookmark','course','personal','highlight'}
HASH=re.compile(r'[a-f0-9]{64}\Z')
ROOT_FILES={'source.pdf','source.txt','paper.json','ingestion.json','catalog.json','story-map.json'}
EXT={'.json','.html','.pptx','.webp','.jpg','.jpeg','.png','.gif','.svg','.avif','.pdf','.csv','.txt','.md','.tex','.tiff','.tif','.mp4'}
SECRET=re.compile(r'(?i)sk-[\w-]{12,}|bearer\s+[a-z0-9._-]{12,}|-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----')
RESERVED={'webdav','s3','nas','studio-server'}


class StorageProvider(Protocol):
    def capabilities(self)->dict: ...
    def head(self)->dict: ...
    def read(self,identifier:str)->bytes: ...
    def put(self,identifier:str,content:bytes)->bool: ...
    def commit(self,manifest:dict,expected:int)->None: ...
    def cancel(self)->None: ...


def _check():
    if STOP.is_set():raise InterruptedError()


def _hash(data):return hashlib.sha256(data).hexdigest()


def _key(value):return _hash(w.enc(value).encode('utf-8'))


def _location(value):
    if not isinstance(value,str) or not value.strip():raise ValueError('请选择本机加密副本目录')
    target=Path(value.strip())
    if not target.is_absolute() or target==target.parent or target.drive.startswith('\\\\') or '..' in target.parts:
        raise ValueError('只允许本机独立目录，不支持网络路径')
    for s in target.parts[1:]:
        if ':' in s or s.endswith(('.',' ')):raise ValueError('无效路径')
    if os.name=='nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(target.anchor)) not in (2,3,6):
            raise ValueError('仅支持本机磁盘')
    for p in [*reversed(target.parents),target]:storage._plain(p)
    path=target.resolve()
    for root in (core.DATA,core.ROOT,storage.LOCAL):
        if path.is_relative_to(root) or root.is_relative_to(path):raise ValueError('副本目录不能与资料、设置或程序目录重叠')
    if path.exists() and (not path.is_dir() or any(path.iterdir()) and not (path/'vault.psv').is_file()):
        raise ValueError('请选择空目录或有效的加密副本目录')
    return path


def _file_ok(path):
    info=storage._plain(path)
    if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1):raise ValueError('无效副本文件')


def _atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    _file_ok(path)
    tmp=path.with_name('.'+uuid.uuid4().hex+'.part')
    try:
        with tmp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


class LocalVault:
    def __init__(self,path,password):
        self.path=path
        self.header=path/'vault.psv'
        self.blocks=path/'objects'
        _file_ok(self.header);storage._plain(self.blocks)
        if not isinstance(password,str) or not 12<=len(password)<=1024:raise ValueError('请设置至少12个字符的副本口令')
        if self.header.exists():
            if self.header.stat().st_size>256*1024**2:raise ValueError('清单过大')
            with self.header.open('rb') as f:header=f.read(len(MAGIC)+16)
            if not header.startswith(MAGIC) or len(header)!=len(MAGIC)+16:raise ValueError('无法识别的副本格式')
            self.salt=header[len(MAGIC):]
        else:self.salt=os.urandom(16)
        raw=Scrypt(salt=self.salt,length=64,n=2**15,r=8,p=1).derive(password.encode('utf8'))
        self.aead=AESGCM(raw[:32]);self.index_key=raw[32:]

    def capabilities(self):return dict(protocol=1,atomic=True,incremental=True,online=False,chunk=CHUNK)
    def cancel(self):STOP.set()

    def _seal(self,plain,aad):
        nonce=os.urandom(12)
        return nonce+self.aead.encrypt(nonce,plain,MAGIC+self.salt+aad)

    def _open(self,content,aad):
        if len(content)<28:raise ValueError('副本数据不完整')
        try:return self.aead.decrypt(content[:12],content[12:],MAGIC+self.salt+aad)
        except InvalidTag:raise ValueError('副本口令不正确或内容已损坏，未应用这份数据。') from None

    def head(self):
        if not self.header.exists():return dict(generation=0,papers={},events=[])
        data=self.header.read_bytes()
        manifest=json.loads(self._open(data[len(MAGIC)+16:],b'manifest'))
        if not isinstance(manifest.get('papers'),dict) or not isinstance(manifest.get('events'),list):
            raise ValueError('无效的副本清单')
        return manifest

    def _object(self,identifier):
        if not HASH.fullmatch(identifier):raise ValueError('无效的对象ID')
        name=hmac.new(self.index_key,identifier.encode(),hashlib.sha256).hexdigest()
        out=self.blocks/name;_file_ok(out);return out

    def read(self,identifier):
        _check();p=self._object(identifier)
        if not p.exists() or p.stat().st_size>CHUNK+28:raise ValueError('副本块缺失或大小不正确')
        plain=self._open(p.read_bytes(),identifier.encode())
        if _hash(plain)!=identifier:raise ValueError('数据块摘要不匹配')
        return plain

    def put(self,identifier,content):
        _check();p=self._object(identifier)
        if p.exists():
            self.read(identifier)
            return False
        if _hash(content)!=identifier:raise ValueError('写入前摘要不匹配')
        _atomic(p,self._seal(content,identifier.encode()))
        return True

    def commit(self,manifest,expected):
        if self.head()['generation']!=expected:raise ValueError('副本已被其他设备更新，请先拉取')
        _atomic(self.header,MAGIC+self.salt+self._seal(w.enc(manifest).encode('utf8'),b'manifest'))


def _paths(folder):
    for name in sorted(ROOT_FILES):
        f=folder/name
        if f.is_file():_file_ok(f);yield name,f
    for top in ('assets','published','editorial','jackets'):
        directory=folder/top
        if not directory.is_dir():continue
        storage._plain(directory)
        for f in sorted(directory.rglob('*')):
            storage._plain(f)
            if not f.is_file():continue
            rel=f.relative_to(folder).as_posix()
            if _valid(rel):
                if f.resolve()!=f:raise ValueError('不支持联接文件')
                _file_ok(f)
                yield rel,f


def _valid(rel):
    if rel in ROOT_FILES:return True
    if re.fullmatch(r'jackets/(?:album\.json|[0-9a-f]{32}\.(?:webp|svg))',rel):return True
    p=PurePosixPath(rel)
    if not p.parts or p.is_absolute() or '\\' in rel or ':' in rel or p.parts[0] not in ('published','assets','editorial'):return False
    if any(n.startswith('.') or n.endswith((' ','.')) or n.lower().split('.')[0] in core.RESERVED for n in p.parts):return False
    if re.search(r'(?i)(?:^|/)(?:credentials?|providers?|secrets?|conversations?|chat|auth|tokens?|sessions?|private|cache|keys?)(?:[/._-]|$)',rel):return False
    return p.suffix.lower() in EXT


def _scan(include_shared):
    result={};skipped=0
    for manifest in sorted(core.LIB.glob('*/ingestion.json')):
        _check();pid=manifest.parent.name
        if not core.ID.fullmatch(pid) or pid in core.RESERVED:continue
        if w.private(pid) or (manifest.parent/'.standalone').exists() or not include_shared and imports.is_shared(pid):
            skipped+=1;continue
        root=core.archive(pid);ingested=core.read(root/'ingestion.json')
        if ingested.get('id')!=pid:raise ValueError('资料标识异常')
        src=root/('source.txt' if ingested.get('source_type')=='abstract' else 'source.pdf')
        if not src.is_file():raise ValueError('原始文件不完整')
        result[pid]=(root,ingested['sha256'])
    return result,skipped


def _sanitize(value):
    if isinstance(value,dict):
        return {k:_sanitize(v) for k,v in value.items() if not re.search(
            r'(?i)^(authorization|api[_-]?key|password|token|key|secret|conversations?|chat|raw|credential|prompt|question|response|tool_calls)$',k)}
    if isinstance(value,list):return [_sanitize(x) for x in value]
    if isinstance(value,str):return SECRET.sub('[已隐藏]',value)
    return value


def _merge_records(old,pid,device):
    result=dict(old)
    for row in w.records(pid):
        if row['deleted'] or row['kind'] not in KINDS:continue
        payload=row['value']
        if not isinstance(payload,dict) or payload.get('syncConflict') or payload.get('syncDevice'):continue
        if row['kind']=='personal' and row['id'].startswith('detail-'):continue
        value=_sanitize(payload)
        key=_key([device,row['kind'],row['id']])
        result[key]=dict(device=device,k=row['kind'],id=row['id'],value=value,time=row['time'],v=row['rev'])
    return result


def _save_records(c,pid,records,device):
    conflicts=added=0
    for key,row in records.items():
        _check()
        k=row['k'];rid=row['id'];value=row['value'];updated=row['time']
        if k not in KINDS or not isinstance(rid,str) or not 0<len(rid)<=240 or not isinstance(value,dict):raise ValueError('无效的研究记录')
        if row.get('device')==device:continue
        if k=='last':
            rid='replica-'+_key([row['device'],rid]);value=dict(value,syncDevice=row['device'])
        payload=w.enc(_sanitize(value))
        prior=c.execute('SELECT * FROM records WHERE pid=? AND k=? AND rid=?',(pid,k,rid)).fetchone()
        if prior and (prior['deleted'] or prior['payload']==payload):continue
        if prior and k=='last' and prior['updated']>=updated:continue
        if prior and k!='last':
            if c.execute('SELECT 1 FROM versions WHERE pid=? AND k=? AND rid=? AND payload=?',(pid,k,rid,payload)).fetchone():continue
            new='fork-'+_key([key,payload])
            if c.execute('SELECT 1 FROM records WHERE pid=? AND k=? AND rid=?',(pid,k,new)).fetchone():continue
            value.update(conflictOf=rid,syncConflict=row['device'],id=new)
            payload=w.enc(value);rid=new;prior=None;conflicts+=1
        args=(pid,k,rid,prior['v']+1 if prior else 1,payload,0,updated)
        c.execute('INSERT OR REPLACE INTO records VALUES (?,?,?,?,?,?,?)',args)
        c.execute('INSERT INTO versions VALUES (?,?,?,?,?,?,?)',args)
        added+=1
    return added,conflicts


def _vector_index(folder,source):
    # Only signed-in-library artwork named by this edition's album is portable.
    # A queue marker, response, discarded draft or unreferenced file is not.
    from . import jackets
    root=folder/'jackets';storage._plain(root)
    versions={}
    for item in jackets._album(root,source):
        digest=item.get('vector_sha')
        if not digest:continue
        if (item['kind']!='ai' or item.get('medium')!='vector' or not isinstance(digest,str)
                or not HASH.fullmatch(digest) or item['key']!=digest[:32]):
            raise ValueError('副本中的SVG封面记录无效。')
        versions['jackets/'+item['key']+'.svg']=digest
    return versions


def _vector_bytes(file,digest):
    from . import jacket_svg
    _file_ok(file)
    if not file.is_file() or file.stat().st_size>jacket_svg.MAX_SVG:raise ValueError('SVG封面未找到或过大。')
    raw=file.read_bytes()
    if _hash(raw)!=digest or jacket_svg.sanitize(raw.decode('utf8'))!=raw:
        raise ValueError('SVG封面未通过净化或来源核验。')
    return raw


def _put_files(vault,folder,report):
    import io
    files={};vectors=_vector_index(folder,core.read(folder/'ingestion.json')['sha256'])
    for rel,f in _paths(folder):
        pieces=[];total=hashlib.sha256();written=False
        if rel.startswith('jackets/') and rel.endswith('.svg'):
            if rel not in vectors:continue
            source=io.BytesIO(_vector_bytes(f,vectors[rel]))
        elif rel=='published/reader.html':
            from .optimize import full_html
            source=io.BytesIO(full_html(f.parent).encode('utf8'))
        else:source=f.open('rb')
        with source as src:
            while block:=src.read(CHUNK):
                _check();digest=_hash(block);pieces.append(digest);total.update(block)
                if vault.put(digest,block):
                    report['bytes']+=len(block);written=True
        files[rel]=dict(parts=pieces,digest=total.hexdigest())
        if written:report['files']+=1
    if set(vectors)-files.keys():raise ValueError('封面原稿缺失，未提交本次副本。')
    return files


def _push_aux(vault,manifest,shared,r):
    snapshot,blocked=imports.auxiliary_snapshot(shared)
    data=manifest.setdefault('materials',{})
    changed=[]
    for identifier in blocked:
        if identifier in data:
            del data[identifier];changed.append('material:'+identifier)
    for identifier,item in snapshot.items():
        _check()
        info=_sanitize(item);digest=info['sha']
        if digest:
            path,_=imports.attachment(identifier)
            if path.suffix.lower()=='.pdf':continue
            hasher=hashlib.sha256();parts=[];written=False
            with path.open('rb') as f:
                while block:=f.read(CHUNK):
                    _check();hasher.update(block);key=_hash(block);parts.append(key)
                    if vault.put(key,block):written=True;r['bytes']+=len(block)
            if written:r['files']+=1
            if hasher.hexdigest()!=digest:raise ValueError('迁移期间附件已变更')
            info['parts']=parts
        if info!=data.get(identifier):
            data[identifier]=info;changed.append('material:'+identifier)
    r['materials']=len(data)
    return changed


def _pull_aux(vault,manifest,shared,r):
    for identifier,item in manifest.get('materials',{}).items():
        _check()
        if item.get('shared') is not False and not shared:
            r['skipped']+=1;continue
        with tempfile.TemporaryDirectory(prefix='.replica-',dir=core.LIB) as td:
            temp=None;size=0
            if item.get('sha'):
                temp=Path(td)/'attachment'
                with temp.open('xb') as f:
                    for part in item['parts']:
                        block=vault.read(part);f.write(block);size+=len(block)
                if core.digest(temp)!=item['sha']:raise ValueError('附件校验失败')
            if imports.restore_auxiliary(identifier,item,temp,shared):
                r['materials_added']+=1
                if temp:r['files']+=1;r['bytes']+=size


def _layout_scope(manifest,shared):
    # Only attach metadata to objects that passed the same visibility policy as
    # the file transfer. Never copy the whole navigation database or share flags.
    materials=imports.auxiliary_snapshot(shared)[0]
    docs={('file',key):'d:'+m['sha'] for key,m in materials.items() if m.get('sha') and key in manifest.get('materials',{}) and manifest['materials'][key].get('sha')==m['sha']}
    for pid,item in manifest['papers'].items():
        p=core.LIB/w.ident(pid)
        if not (p/'ingestion.json').is_file() or w.private(pid) or (p/'.standalone').exists():continue
        if not shared and (item.get('shared') or imports.is_shared(pid)):continue
        if core.read(p/'ingestion.json')['sha256']==item['sha']:docs['paper',pid]=pid
    return docs


def _color_changes(data):
    # Preserve independent colors across devices, including explicit removals.
    for slot,change in data.get('colors',{}).items():
        if (slot not in tuple('123456789') or not isinstance(change,list) or len(change)!=2
                or type(change[0])!=int or not 0<=change[0]<2**62
                or type(change[1])!=int or change[1] not in (0,1)):
            raise ValueError('副本中的颜色标签无效')
        yield slot,change


def _push_layout(manifest,shared,device):
    from . import docview
    docs=_layout_scope(manifest,shared);items=set(docs.values());live=set(manifest['papers'])|{'d:'+v['sha'] for v in manifest.get('materials',{}).values() if v.get('sha')}
    prev=manifest.get('layout',{});result={key:v for key,v in prev.items() if key in live and key not in items}
    with w.db() as c:
        c.executescript(docview.SQL)
        dirs={r['id']:r for r in c.execute('SELECT * FROM shelves')}
        for key in items:result[key]={'paths':[],'positions':dict(prev.get(key,{}).get('positions',{})),'notes':{}}
        for typ,pid in docs:
            if typ=='paper' and 'colors' in prev.get(pid,{}):
                result[pid]['colors']=dict(_color_changes(prev[pid]))
        for pid,slot,enabled,changed in c.execute('SELECT * FROM paper_colors'):
            if ('paper',pid) not in docs:continue
            colors=result[pid].setdefault('colors',{});prior=colors.get(str(slot))
            if not prior or changed>prior[0] or changed==prior[0] and enabled<prior[1]:colors[str(slot)]=[changed,enabled]
        for fid,key in c.execute('SELECT folder,item FROM ownership ORDER BY folder,item'):
            if key not in items:continue
            path=[];seen=set()
            while fid:
                if fid not in dirs or fid in seen:raise ValueError('资料目录层级无效')
                seen.add(fid);row=dirs[fid];path.append(_sanitize(row['name']));fid=row['parent']
            if path:result[key]['paths'].append(path[::-1])
        for key,body,stamp in c.execute('SELECT * FROM reading_marker'):
            if key in items:result[key]['positions'][device+':html']=[stamp,_sanitize(json.loads(body))]
        for typ,ident,body,stamp in c.execute('SELECT * FROM docview_state'):
            key=docs.get((typ,ident))
            if key:result[key]['positions'][device+':'+typ]=[stamp,_sanitize(json.loads(body))]
        for typ,ident,rid,anchor,quote,body,stamp in c.execute('SELECT kind,id,rid,anchor,quote,body,updated FROM docview_notes'):
            key=docs.get((typ,ident))
            if key:result[key]['notes'][rid]=_sanitize([anchor,quote,body,stamp])
        for key in items:
            result[key]['paths'].sort()
            result[key]['notes']={**prev.get(key,{}).get('notes',{}),**result[key]['notes']}
    manifest['layout']=result
    return prev!=result


def _pull_layout(manifest,shared):
    from . import docview,organizer
    docs=_layout_scope(manifest,shared)
    with w.db() as c:
        c.executescript(docview.SQL)
        for (typ,ident),key in docs.items():
            data=manifest.get('layout',{}).get(key)
            if not data:continue
            category='papers' if typ=='paper' else 'files'
            if typ=='paper':
                for slot,(stamp,enabled) in _color_changes(data):
                    c.execute("""INSERT INTO paper_colors VALUES(?,?,?,?) ON CONFLICT(pid,slot) DO UPDATE
                        SET changed=excluded.changed,enabled=excluded.enabled WHERE excluded.changed>paper_colors.changed
                        OR (excluded.changed=paper_colors.changed AND excluded.enabled<paper_colors.enabled)""",(key,int(slot),enabled,stamp))
            for path in data.get('paths',[]):
                parent=''
                for name in path:
                    name=organizer._title(name)
                    c.execute('INSERT OR IGNORE INTO shelves VALUES(?,?,?,?,?,0)',(uuid.uuid4().hex,parent,name,category,w.stamp()))
                    parent=c.execute('SELECT id FROM shelves WHERE parent=? AND kind=? AND name=?',(parent,category,name)).fetchone()[0]
                if parent:c.execute('INSERT OR IGNORE INTO ownership VALUES(?,?)',(parent,key))
            for channel,(stamp,body) in data.get('positions',{}).items():
                payload=w.enc(_sanitize(body));fmt=channel.rsplit(':',1)[-1]
                if fmt=='html':c.execute('INSERT INTO reading_marker VALUES(?,?,?) ON CONFLICT(item) DO UPDATE SET payload=excluded.payload,stamp=excluded.stamp WHERE excluded.stamp>reading_marker.stamp',(key,payload,stamp))
                elif fmt==typ:c.execute('INSERT INTO docview_state VALUES(?,?,?,?) ON CONFLICT(kind,id) DO UPDATE SET position=excluded.position,updated=excluded.updated WHERE excluded.updated>docview_state.updated',(typ,ident,payload,stamp))
            for rid,note in data.get('notes',{}).items():
                if not re.fullmatch('[a-f0-9]{32}',rid) or len(note)!=4:raise ValueError('资料笔记格式无效')
                c.execute('INSERT OR IGNORE INTO docview_notes VALUES(?,?,?,?,?,?,?)',(typ,ident,rid,*note))


def _push(vault,manifest,local,device,r,shared):
    expected=manifest['generation']
    if not vault.header.exists():vault.commit(manifest,0)
    changed=[]
    # Demotion is authoritative for this vault's current manifest. Retained
    # snapshots elsewhere cannot be revoked remotely.
    for pid in list(manifest['papers']):
        w.ident(pid)
        if w.private(pid) or (core.LIB/pid/'.standalone').exists():
            del manifest['papers'][pid]
            changed.append(pid)
    for pid,(folder,sha) in local.items():
        _check()
        with w.GUARD,core.lock(folder):
            if w.private(pid) or (folder/'.standalone').exists() or imports.is_shared(pid) and not shared:
                raise ValueError('资料权限已变更，请重试')
            old=manifest['papers'].get(pid,{})
            if old and old['sha']!=sha:
                r['conflicts']+=1;continue
            files=_put_files(vault,folder,r)
            if (files.get('source.pdf') or files.get('source.txt') or {}).get('digest')!=core.read(folder/'ingestion.json').get('stored_sha256',sha):
                raise ValueError('源文件摘要不同，未提交本次清单')
            records=_merge_records(old.get('records',{}),pid,device)
            sources=_sanitize(imports.exports_for_sync(pid,include_shared=shared))
            item=dict(sha=sha,files=files,records=records,meta=sources,
                memory=_sanitize(jobs.memory(pid)) or old.get('memory',''),shared=bool(imports.is_shared(pid) or old.get('shared')))
            if item['shared'] and not shared:
                r['skipped']+=1
                continue
            if old and old['files']!=files and old.get('owner')!=device:
                # A remote revision is retained instead of overwriting another device's changes.
                item['previous']=old['files'];r['conflicts']+=1
            elif old.get('previous'):item['previous']=old['previous']
            item['owner']=device if old.get('files')!=files else old.get('owner',device)
            if item!=old:changed.append(pid)
            r['records']+=len(records)
            manifest['papers'][pid]=item
    _check()
    with w.GUARD:
        changed.extend(_push_aux(vault,manifest,shared,r))
        if _push_layout(manifest,shared,device):changed.append("layout:folders")
    if changed:
        manifest['generation']+=1
        manifest['events'].append(dict(device=device,generation=manifest['generation'],changed=changed,at=core.now()))
        manifest['events']=manifest['events'][-100:]
        with w.GUARD:
            if any(w.private(pid) or (core.LIB/pid/'.standalone').exists() for pid in manifest['papers']):
                raise ValueError('迁移时资料权限已变更，本次未发布')
            vault.commit(manifest,expected)
    r.update(added=sum(':' not in x for x in changed),
             materials_added=sum(x.startswith('material:') for x in changed),
             generation=manifest['generation'],remote=len(manifest['papers']))


def _restore_files(vault,stage,pid,item):
    for rel,desc in item['files'].items():
        _check()
        if not _valid(rel):raise ValueError('清单含不允许的文件')
        if rel.startswith('jackets/') and rel.endswith('.svg') and len(desc['parts'])!=1:raise ValueError('副本中的SVG封面无效。')
        target=core.bounded(stage,rel);target.parent.mkdir(parents=True,exist_ok=True)
        hasher=hashlib.sha256()
        with target.open('xb') as f:
            for part in desc['parts']:
                plain=vault.read(part);hasher.update(plain);f.write(plain)
        if hasher.hexdigest()!=desc['digest']:raise ValueError('恢复文件摘要不匹配')
    entry=core.read(stage/'ingestion.json');paper=core.read(stage/'paper.json')
    source=stage/('source.txt' if entry.get('source_type')=='abstract' else 'source.pdf')
    if (entry.get('id')!=pid or paper.get('id')!=pid or entry.get('sha256')!=item['sha']
            or paper.get('source_sha256')!=item['sha'] or core.digest(source)!=entry.get('stored_sha256',item['sha'])):
        raise ValueError('原件或出版档案不一致')
    vectors=_vector_index(stage,item['sha'])
    incoming={name for name in item['files'] if name.startswith('jackets/') and name.endswith('.svg')}
    if incoming!=set(vectors):raise ValueError('副本中的矢量图与封面清单不一致。')
    for rel,digest in vectors.items():_vector_bytes(core.bounded(stage,rel),digest)
    (stage/'pages').mkdir(exist_ok=True);(stage/'assets').mkdir(exist_ok=True)
    if entry.get('source_type')=='abstract':shutil.copyfile(source,stage/'pages/0001.txt')


def _pull(vault,manifest,local,device,r,shared):
    core.LIB.mkdir(parents=True,exist_ok=True)
    for pid,item in manifest['papers'].items():
        _check();w.ident(pid)
        if w.private(pid) or (core.LIB/pid/'.standalone').exists() or (item.get('shared') and not shared):
            r['skipped']+=1;continue
        folder=core.archive(pid,False)
        if folder.exists() and (pid not in local or local[pid][1]!=item['sha']):
            r['conflicts']+=1;continue
        with tempfile.TemporaryDirectory(prefix='.replica-',dir=core.LIB) as temp:
            stage=Path(temp)/'restore';stage.mkdir()
            _restore_files(vault,stage,pid,item)
            with w.GUARD:
                w.permitted(pid)
                if (folder/'.standalone').exists() or (not shared and imports.is_shared(pid)):
                    r['skipped']+=1;continue
                if not folder.exists():
                    stage.rename(folder)
                    r['added']+=1;r['files']+=len(item['files'])
                    r['bytes']+=sum((folder/n).stat().st_size for n in item['files'])
                else:
                    saved=core.read(folder/'ingestion.json')
                    if saved['sha256']!=item['sha']:raise ValueError('本机档案已变更')
                    def matches(name):
                        path=core.bounded(folder,name)
                        if not path.exists() or name=='ingestion.json':return True
                        if name=='published/reader.html':
                            from .optimize import full_html
                            digest=_hash(full_html(path.parent).encode('utf8'))
                        elif name=='source.pdf':
                            # Both byte streams have been checked against their own
                            # storage policy and refer to the same original hash.
                            return core.digest(path)==saved.get('stored_sha256',item['sha'])
                        else:digest=core.digest(path)
                        return digest==item['files'][name]['digest']
                    different=[n for n in item['files'] if not matches(n)]
                    if different:
                        # Keep a complete coherent alternate edition, never mix local and incoming pages.
                        version=core.bounded(folder,'history/replica-'+_key(item['files'])[:24])
                        if not version.exists():
                            version.parent.mkdir(exist_ok=True);stage.rename(version);r['conflicts']+=1
                    else:
                        for rel in item['files']:
                            dest=core.bounded(folder,rel)
                            if not dest.exists():
                                dest.parent.mkdir(parents=True,exist_ok=True);(stage/rel).rename(dest)
                                r['files']+=1;r['bytes']+=dest.stat().st_size
                imports.import_sync_metadata(pid,item.get('meta',[]),include_shared=shared)
                with w.db() as c:
                    c.executescript(jobs.SCHEMA)
                    additions,conflicts=_save_records(c,pid,item['records'],device)
                    r['records']+=additions;r['conflicts']+=conflicts
                    if item.get('memory'):
                        c.execute('INSERT OR IGNORE INTO study_memory VALUES(?,?,?)',(pid,item['sha'],item['memory']))
    _pull_aux(vault,manifest,shared,r)
    with w.GUARD:_pull_layout(manifest,shared)
    if r['added']:
        from .shelf import rebuild
        rebuild()
    r['local']=len(local)+r['added']


def handle(d):
    act=d.get('action','preview')
    if act=='cancel':
        STOP.set();return dict(canceled=True)
    if act not in ('preview','push','pull'):raise ValueError('未知副本操作')
    if d.get('provider','local')!='local':raise ValueError('远端适配器仅预留接口，未启用连接')
    if not GUARD.acquire(blocking=False):raise ValueError('已有副本操作正在进行')
    try:
        STOP.clear()
        if type(d.get('include_shared',False)) is not bool:raise ValueError('共享来源需要单独确认')
        shared=d.get('include_shared') is True
        path=_location(d.get('path'))
        device=_key([storage.INSTALL,os.path.normcase(str(core.DATA)),os.environ.get('COMPUTERNAME','')])[:20]
        r=dict(local=0,remote=0,files=0,added=0,bytes=0,conflicts=0,records=0,skipped=0,canceled=False,device=device,generation=0)
        if not path.exists() and act=='pull':raise ValueError('未找到加密副本')
        with w.GUARD:
            w.ACTIVE.setdefault('_replica_',set()).add(STOP.set)
            from . import jackets
            if jobs.ACTIVE or imports.ACTIVE or jackets._RUNS:raise ValueError('请先暂停研读、绘图与迁移任务')
        try:
            if act=='push':path.mkdir(parents=True,exist_ok=True)
            lock=FileLock(str(path.parent/('.studio-'+_key(str(path))[:18]+'.lock')),timeout=0) if act!='preview' else contextlib.nullcontext()
            with lock:
                vault=LocalVault(path,d.get('password'))
                manifest=vault.head();local,skipped=_scan(shared)
                r.update(local=len(local),skipped=skipped,remote=len(manifest['papers']),generation=manifest['generation'],
                         materials=len(manifest.get('materials',{})),materials_added=0,local_materials=len(imports.auxiliary_snapshot(shared)[0]))
                if act=='push':_push(vault,manifest,local,device,r,shared)
                elif act=='pull':
                    if not vault.header.exists():raise ValueError('未找到加密副本')
                    _pull(vault,manifest,local,device,r,shared)
        except InterruptedError:r['canceled']=True
        except Timeout:raise ValueError('另一设备正在发布同一副本，请稍后重试') from None
        except (OSError,KeyError,TypeError,json.JSONDecodeError):raise ValueError('副本不可用，检查磁盘、目录和清单完整性。') from None
        return r
    finally:
        try:
            with w.GUARD:w.ACTIVE.get('_replica_',set()).discard(STOP.set)
        finally:GUARD.release()
