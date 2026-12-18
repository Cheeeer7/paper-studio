"""Local lossless publication storage and conservative PDF maintenance. No AI or network.

The immutable source SHA is used for discovery. The stored SHA is used for bytes.
HTML editing never needs to mutate the manuscript or the user's exported files.
"""
from __future__ import annotations
import base64,contextlib,functools,hashlib,io,json,os,queue,re,shutil,sys,tempfile,threading,time,uuid
from pathlib import Path
from filelock import FileLock,Timeout
from PIL import Image,ImageStat,ImageFilter,ImageChops
from . import core,storage,workspace as w

MIB=1024**2
TTL=30*24*3600
SHA=re.compile(r'[a-f0-9]{64}\Z')
MAGIC=b'\xef\xbb\xbf<!--PS32-PACK:'
PATTERN=re.compile(rb'<script>.*?</script>|<style(?: id="[A-Za-z0-9_-]+")?>.*?</style>|data:image/webp;base64,[A-Za-z0-9+/=]{50,}|"b": "[A-Za-z0-9+/=]{32,}"',re.S)
_STOP=threading.Event();_LOCK=threading.RLock();_QUEUE=queue.Queue();_CANCEL=threading.Event()
_worker=None;_PENDING=set();_TASK={'state':'idle','done':0,'total':0,'changes':[]};_PLAN={}

@functools.lru_cache(maxsize=1)
def _codec():
    try:import zstandard as z
    except ImportError:
        if (core.ROOT/'.installed').is_file():raise ValueError('缺少内置Zstandard组件，请修复安装')
        # Only the developer checkout, never a user-selected data root.
        sys.path.append(str(core.ROOT/'.qa/zstd32'));import zstandard as z
    return z

def _hash(data):return hashlib.sha256(data).hexdigest()

def _blob(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);storage._plain(path)
    tmp=path.with_name('.'+uuid.uuid4().hex+'.part')
    try:
        with tmp.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)

def _check_path(p):
    if p.resolve()!=p.absolute():raise ValueError('不支持链接文件')
    storage._plain(p);return p

def _library(folder):
    # The archive can be a previously relocated copy, e.g. while verifying migration.
    root=folder.parent
    if root.name=='history' and folder.name!='published' and not folder.name.startswith('.publish-'):root=root.parent
    if not core.ID.fullmatch(root.name) or root.name in core.RESERVED:raise ValueError('无效的出版位置')
    return _check_path(root.parent)

def _shared(folder,key):
    if not re.fullmatch(r'[0-9a-f]{64}\.(?:js|css)',key):raise ValueError('资源名无效')
    return _check_path(_library(folder)/'.objects'/'public'/key)

def _dep(folder,key):
    if re.fullmatch(r'media/[a-f0-9]{24}\.webp|course\.pptx|modules/[0-9]{2,4}\.pptx',key):return _check_path(folder/key)
    return _shared(folder,key)

def _read_packed(blob):
    if not blob.startswith(MAGIC):return None,blob
    end=blob.find(b'-->',len(MAGIC))
    if end<0 or end>16*MIB:raise ValueError('网页资源清单损坏')
    packed=base64.b64decode(blob[len(MAGIC):end],validate=True)
    z=_codec();length=z.frame_content_size(packed)
    if not 0<length<=64*MIB:raise ValueError('网页资源清单过大')
    meta=json.loads(z.ZstdDecompressor().decompress(packed,max_output_size=64*MIB));body=blob[end+3:]
    if meta['body']!=_hash(body):raise ValueError('网页正文摘要不一致，请从历史恢复')
    return meta,body

def _unpack(folder,blob,hosted=False):
    meta,body=_read_packed(blob)
    if not meta:return body
    cursor=0;out=io.BytesIO()
    for first,last,kind,key,digest,before,after in meta['refs']:
        if not (cursor<=first<last<=len(body)) or kind not in ('js','css','webp','pptx'):raise ValueError('无效的网页资源清单')
        out.write(body[cursor:first]);cursor=last
        if hosted and kind in ('webp','pptx'):
            out.write(body[first:last]);continue
        file=_dep(folder,key);data=file.read_bytes()
        if _hash(data)!=digest:raise ValueError('出版资源校验失败：'+key)
        out.write(before.encode());out.write(base64.b64encode(data) if kind in ('webp','pptx') else data);out.write(after.encode())
    out.write(body[cursor:]);data=out.getvalue()
    if not hosted and meta['source']!=_hash(data):raise ValueError('离线网页复原校验未通过')
    return data

def full_html(folder):
    folder=Path(folder)
    return _unpack(folder,_check_path(folder/'reader.html').read_bytes()).decode('utf-8-sig')

def hosted_html(file):
    file=Path(file);source=file.with_name('reader.html')
    if file.name=='online.html' and source.is_file():
        with source.open('rb') as f:
            if f.read(len(MAGIC))==MAGIC:file=source
    return _unpack(file.parent,_check_path(file).read_bytes(),True).decode('utf-8-sig')

@functools.lru_cache(maxsize=1)
def _public_assets():
    # Only *exact* installed scripts/styles are shared. Never share document text,
    # unverified inline JS, a user-supplied stylesheet, a password, or personal JSON.
    src=core.ROOT/'static';assets=set()
    for file in src.iterdir():
        if file.suffix not in ('.js','.css') or not file.is_file():continue
        s=file.read_text('utf-8-sig');assets.add(_hash(s.encode()));assets.add(_hash(s.replace('</script','<\\/script').encode()))
    css='\n'.join((src/f).read_text('utf-8-sig') for f in ('reader.css','style.css','course.css','reading.css','depth.css','typeset.css','comfort.css'))
    assets.add(_hash(css.encode()));return assets

def _compact_data(folder,original,write=True):
    if original.startswith(MAGIC) or b'id="studio-session"' not in original:return original
    out=io.BytesIO();cursor=0;refs=[];deck={}
    for file in [folder/'course.pptx',*sorted((folder/'modules').glob('*.pptx'))]:
        key=file.relative_to(folder).as_posix()
        if file.is_file() and re.fullmatch(r'course\.pptx|modules/[0-9]{2,4}\.pptx',key):deck[core.digest(_check_path(file))]=key
    for match in PATTERN.finditer(original):
        line=match[0];before=after=''
        if line.startswith(b'<'):
            kind='js' if line.startswith(b'<script') else 'css';x=line.find(b'>')+1;y=line.rfind(b'<')
            before=line[:x].decode();after=line[y:].decode();data=line[x:y];digest=_hash(data)
            if len(data)<1024 or digest not in _public_assets():continue
            key=digest+'.'+kind;dest=_shared(folder,key)
            prefix=os.path.relpath(dest,folder).replace('\\','/')
            pointer=('<script src="'+prefix+'"></script>' if kind=='js' else '<link rel="stylesheet" href="'+prefix+'">').encode()
        elif line.startswith(b'data:'):
            before='data:image/webp;base64,';kind='webp';data=base64.b64decode(line[len(before):],validate=True);digest=_hash(data)
            key='media/'+digest[:24]+'.webp';dest=_dep(folder,key);pointer=key.encode()
        else:
            before='"b": "';after='"';kind='pptx';data=base64.b64decode(line[len(before):-1],validate=True);digest=_hash(data)
            if digest not in deck:continue
            key=deck[digest];dest=_dep(folder,key);pointer=('"href": "'+key+'"').encode()
        if write:
            if not dest.exists():_blob(dest,data)
            if core.digest(dest)!=digest:raise ValueError('已有素材摘要冲突，未替换网页')
        out.write(original[cursor:match.start()]);cursor=match.end();start=out.tell();out.write(pointer)
        refs.append((start,out.tell(),kind,key,digest,before,after))
    if not refs:return original
    out.write(original[cursor:]);body=out.getvalue()
    meta={'refs':refs,'body':_hash(body),'source':_hash(original)}
    return MAGIC+base64.b64encode(_codec().ZstdCompressor(level=7,write_checksum=True).compress(w.enc(meta).encode()))+b'-->'+body

def _archive_online(folder):
    # Preserve the old hosted variant exactly in separately verified, compressed
    # form. New publications never create a second hosted HTML file on disk.
    page=_check_path(folder/'online.html')
    if not page.is_file():return
    old=page.read_bytes();dest=_check_path(folder/'.online.zst');packed=_codec().ZstdCompressor(level=7,write_checksum=True).compress(old)
    if len(packed)>=len(old) or dest.exists():return
    _blob(dest,packed)
    if _codec().ZstdDecompressor().decompress(dest.read_bytes())==old and core.digest(page)==_hash(old):page.unlink()

def compact(folder):
    """Atomic compaction only after equality to the exact original HTML is proven."""
    folder=Path(folder);source=_check_path(folder/'reader.html')
    if not source.is_file():return 0
    original=source.read_bytes()
    if original.startswith(MAGIC):return 0
    packed=_compact_data(folder,original)
    if len(packed)>=len(original):return 0
    if _unpack(folder,packed)!=original or core.digest(source)!=_hash(original):raise ValueError('网页已变动，保留原件')
    _blob(source,packed);_archive_online(folder)
    return len(original)-len(packed)

def rebase(folder):
    """Move a packed publication into history without breaking direct file: links."""
    file=folder/'reader.html'
    if not file.is_file():return
    with file.open('rb') as f:
        if f.read(len(MAGIC))!=MAGIC:return
    blob=file.read_bytes();original=_unpack(folder,blob);packed=_compact_data(folder,original)
    if _unpack(folder,packed)!=original:raise ValueError('历史资源校验失败')
    _blob(file,packed)

def _release_dirs(p):
    yield _check_path(p/'published')
    hist=_check_path(p/'history')
    if hist.is_dir():
        for item in hist.iterdir():
            if not item.name.startswith('.') and _check_path(item).is_dir():yield item

def detach(p):
    """Rehydrate optional references before the paper enters the restricted partition."""
    _recover(p)
    info=core.read(p/'ingestion.json')
    if info.get('stored_sha256'):
        if _backup(p).is_file():_restore(p)
        # If the user already purged the original, classification always wins:
        # retain those bytes in place, never expose them or run optimization again.
    for folder in _release_dirs(p):
        file=_check_path(folder/'reader.html')
        if not file.is_file():continue
        blob=file.read_bytes()
        if blob.startswith(MAGIC):_blob(file,_unpack(folder,blob))


def _backup(p):return _check_path(p/'.original'/'source.pdf')
def _journal(p):return _check_path(p/'.pdf-transaction.json')
def _info(p):return core.read(_check_path(p/'ingestion.json'))

def _recover(p):
    journal=_journal(p)
    if not journal.is_file():return
    info=_info(p);entry=core.read(journal);src=_check_path(p/'source.pdf');digest=core.digest(src)
    if info['id']!=p.name or info['sha256']!=entry['original']:raise ValueError('资料来源已更换')
    if digest==entry['original']:
        info.pop('stored_sha256',None);info.pop('optimization',None)
    elif digest==entry['current']:
        info.update(stored_sha256=digest,optimization=entry['optimization'])
    else:raise ValueError('PDF事务校验失败，请检查保留原件')
    core.save(p/'ingestion.json',info);journal.unlink()

def _restore(p):
    _recover(p);info=_info(p);backup=_backup(p);src=_check_path(p/'source.pdf')
    if not backup.is_file() or core.digest(backup)!=info['sha256']:raise ValueError('无有效保留原件')
    if info.get('stored_sha256'):
        if core.digest(src)!=info['stored_sha256']:raise ValueError('当前PDF已改变，请先核对')
        core.save(_journal(p),dict(original=info['sha256'],current=info['stored_sha256'],optimization=info['optimization']))
        os.replace(backup,src);_recover(p)
    elif core.digest(src)!=info['sha256']:raise ValueError('本地原件校验失败')
    elif backup.exists():backup.unlink()
    (p/'.optimize-pending').unlink(missing_ok=True)

def _eligible(pid):
    if not isinstance(pid,str) or not core.ID.fullmatch(pid) or pid in core.RESERVED or w.private(pid):return False
    p=core.LIB/pid
    return p.resolve()==p and (p/'ingestion.json').is_file() and not (p/'.standalone').exists()

def _archives():
    for k in sorted(core.LIB.glob('*/ingestion.json')):
        if _eligible(k.parent.name):yield k.parent

CACHE_LIMIT=512*MIB
_CACHE_AT=0.

def touch_cache(file,created=False):
    """Record use of our own regenerable previews only, never edit file contents."""
    global _CACHE_AT
    file=Path(file);p=file.parent.parent
    try:
        if file.parent.name!='pages' or p.parent!=core.LIB or not re.fullmatch(r'[0-9]{4,7}\.png',file.name):return
        marker=file.with_suffix('.preview')
        if not created and not marker.is_file():return
        if not _eligible(p.name):return
        _check_path(marker)
        if created:core.save(marker,{'hash':core.digest(_check_path(file)),'source':_info(p)['sha256']})
        elif time.time()-marker.stat().st_mtime>30:marker.touch(exist_ok=True)
        with _LOCK:
            if _CACHE_AT<=time.monotonic():
                _CACHE_AT=time.monotonic()+120;_QUEUE.put(None);_start_worker()
    except (OSError,KeyError,ValueError,Timeout):pass

def _trim_cache():
    from . import jobs
    total=0;items=[]
    for tag in core.LIB.glob('*/pages/*.preview'):
        if _STOP.is_set():return
        p=tag.parent.parent
        if not re.fullmatch(r'[0-9]{4,7}',tag.stem) or not _eligible(p.name):continue
        image=_check_path(tag.with_suffix('.png'))
        if not image.is_file():continue
        size=image.stat().st_size;total+=size;items.append((_check_path(tag).stat().st_mtime,tag,size))
    for touched,tag,size in sorted(items):
        if total<=CACHE_LIMIT or time.time()-touched<300 or _STOP.is_set():break
        p=tag.parent.parent;image=tag.with_suffix('.png')
        with core.lock(p):
            if not _eligible(p.name) or p.name in jobs.ACTIVE or w.ACTIVE.get(p.name) or w.ACTIVE.get('_replica_'):continue
            if not tag.exists() or tag.stat().st_mtime!=touched or not image.exists():continue
            record=core.read(_check_path(tag));info=_info(p);source=_check_path(p/'source.pdf')
            if not source.is_file() or record.get('source')!=info['sha256'] or not 1<=int(tag.stem)<=info['page_count']:continue
            if core.digest(source)!=info.get('stored_sha256',info['sha256']) or core.digest(_check_path(image))!=record.get('hash'):continue
            # An edited manuscript may have promoted a preview to an illustration.
            if any(path.is_file() and image.name.encode() in path.read_bytes() for path in [p/'paper.json',p/'published/analysis.json']):continue
            image.unlink();tag.unlink();total-=size

def _keep():return storage._settings().get('keep_original') is True

def public_audit():
    with w.GUARD:
        count=total=saved=0
        for p in _archives():
            info=_info(p);src=_check_path(p/'source.pdf')
            if not src.is_file():continue
            count+=1;total+=src.stat().st_size
            if info.get('stored_sha256'):saved+=max(0,int(info.get('optimization',{}).get('saved',0)))
        return {'documents':count,'stored_bytes':total,'pdf_savings_before_retention':saved}

def _status():
    with _LOCK:
        item={**_TASK,'changes':list(_TASK.get('changes',[])),'pending':len(_PENDING)}
    item['keep_original']=_keep();item['retained']=[]
    with w.GUARD:
        for kept in core.LIB.glob('*/.original/source.pdf'):
            p=kept.parent.parent
            if not _eligible(p.name) or not _backup(p).is_file():continue
            info=_info(p);r=info.get('optimization') or {};until=r.get('until') or 0
            item['retained'].append(dict(id=p.name,name=info.get('original_name',p.name),size=_backup(p).stat().st_size,
                saved=r.get('saved',0),until=until,expired=bool(until and until<=time.time()),sha=info['sha256']))
    return item

def handle(d):
    cmd=d.get('cmd','status')
    if cmd=='preferences':
        if type(d.get('keep_original')) is not bool:raise ValueError('需要明确的原件保留偏好')
        with w.GUARD:core.save(storage.CONFIG,{**storage._settings(),'keep_original':d['keep_original']})
    elif cmd in ('restore','purge'):
        pid=d.get('paper');p=core.archive(pid)
        with core.lock(p):
            if not _eligible(pid):raise PermissionError()
            _recover(p);info=_info(p);old=_backup(p);now=info.get('optimization') or {}
            if d.get('confirm') is not True or d.get('sha')!=info['sha256']:raise ValueError('原件状态已更新，请再次确认')
            if cmd=='restore':_restore(p)
            else:
                if not 0<now.get('until',0)<=time.time() or not info.get('stored_sha256'):raise ValueError('原件保留期未结束')
                if core.digest(_check_path(p/'source.pdf'))!=info['stored_sha256'] or core.digest(old)!=info['sha256']:raise ValueError('校验不通过，未清理')
                old.unlink();now['purged']=int(time.time());core.save(p/'ingestion.json',info)
    elif cmd=='cancel':_CANCEL.set()
    elif cmd in ('scan','run'):_launch(cmd,d)
    elif cmd!='status':raise ValueError('未知空间管理操作')
    return _status()

def startup():
    _STOP.clear()
    # No automatic pass over old publications or sources. Only explicitly queued new files.
    if core.LIB.is_dir():
        for path in core.LIB.glob('*/.pdf-transaction.json'):
            if _eligible(path.parent.name):
                with core.lock(path.parent):_recover(path.parent)
        for path in core.LIB.glob('*/.optimize-pending'):
            if _eligible(path.parent.name):enqueue(path.parent)

def shutdown():
    _STOP.set();_CANCEL.set()

def enqueue(p):
    if _keep() or not _eligible(p.name) or (p/'source.pdf').stat().st_size<MIB:return
    _check_path(p/'.optimize-pending').touch()
    with _LOCK:
        if p.name not in _PENDING:_PENDING.add(p.name);_QUEUE.put(p.name)
        _start_worker()

# PDF work is executed in a short-lived child. MuPDF must not run concurrently
# with document extraction on another server thread in the same interpreter.
def _guard_pdf(doc):
    if (doc.needs_pass or doc.is_encrypted or doc.is_repaired or doc.metadata.get('encryption')
            or doc.get_sigflags()>0 or doc.is_form_pdf or doc.embfile_count() or doc.get_ocgs()):
        raise ValueError('签名、加密、修复、分层、表单或附件文档只保留原件')
    if len(doc)>2400 or doc.xref_length()>250000:raise ValueError('资料过大，保留原件')
    if doc.xref_get_key(-1,'Encrypt')[0]!='null':raise ValueError('加密PDF只保留原件')
    special=re.compile(r'/(?:ByteRange|AcroForm|Sig|Perms|DocMDP|OpenAction|JavaScript|JS|AA|XFA|Launch|RichMedia|Movie|Sound|3D|EmbeddedFiles|Collection|OCProperties|GoToR|SubmitForm|FileAttachment|Rendition|Widget|Measure|Viewport|GEO|GPTS|VP)\b')
    for i in range(1,doc.xref_length()):
        if special.search(doc.xref_object(i,compressed=True)):raise ValueError('交互或地理定位文档保留原件')
    for page in doc:
        if page.first_annot or page.first_widget:raise ValueError('有批注的文档仅保留原件')
        if page.rect.is_empty or page.rect.is_infinite or page.rect.width*page.rect.height>2_500_000:raise ValueError('页面尺寸异常')

def _signature(page):
    text=page.get_text('words',sort=True)
    links=[{k:str(v) for k,v in x.items() if k not in ('xref','id')} for x in page.get_links()]
    return (tuple(page.rect),tuple(page.cropbox),tuple(page.mediabox),page.rotation,page.get_label(),text,links)

def _ssim(a,b):
    if a.size!=b.size:return 0
    if not ImageChops.difference(a,b).getbbox():return 1.0
    # Evaluate 64x64 local luminance SSIM, plus independent RGB and high-gradient
    # checks: small text and thin lines must not be hidden by empty white margins.
    a=a.convert('L');b=b.convert('L');w0,h0=a.size;total=0;area=0
    for y in range(0,h0,64):
        for x in range(0,w0,64):
            rect=(x,y,min(x+64,w0),min(y+64,h0));p=a.crop(rect);q=b.crop(rect);weight=p.width*p.height
            diff=ImageChops.difference(p,q);area+=weight
            if not diff.getbbox():total+=weight;continue
            sp=ImageStat.Stat(p);sq=ImageStat.Stat(q);u=sp.mean[0];v=sq.mean[0];var=sp.var[0]+sq.var[0]
            cov=var+(u-v)**2-ImageStat.Stat(diff).sum2[0]/weight
            score=((2*u*v+6.5025)*(cov+58.5225))/((u*u+v*v+6.5025)*(var+58.5225))
            if score<.985:return 0
            total+=weight*score
    return total/max(1,area)

def _image(page,zoom,clip):
    pm=page.get_pixmap(matrix=core.fitz.Matrix(zoom,zoom),clip=clip,colorspace=core.fitz.csRGB,alpha=False,annots=True)
    return Image.frombytes('RGB',(pm.width,pm.height),pm.samples)

def _compare(left,right,lossy):
    if len(left)!=len(right) or left.get_toc()!=right.get_toc() or left.get_page_labels()!=right.get_page_labels():raise ValueError('页数或目录发生变化')
    worst=1.
    for i in range(len(left)):
        a,b=left[i],right[i]
        if _signature(a)!=_signature(b):raise ValueError('页面文字、方向或链接发生变化')
        for y in range(0,int(a.rect.height)+1,260):
            for x in range(0,int(a.rect.width)+1,260):
                clip=core.fitz.Rect(x,y,min(x+260,a.rect.width),min(y+260,a.rect.height))
                if clip.is_empty:continue
                u=_image(a,3.,clip);v=_image(b,3.,clip);diff=ImageChops.difference(u,v)
                if not diff.getbbox():continue
                if not lossy:raise ValueError('无损候选的渲染像素不同')
                if max(v for _,v in diff.getextrema())>24:raise ValueError('色差超过阈值')
                edge=u.convert('L').filter(ImageFilter.FIND_EDGES).point(lambda value:255 if value>38 else 0)
                if ImageChops.multiply(diff.convert('L'),edge).getextrema()[1]>9:raise ValueError('高对比边缘有变化')
                score=_ssim(u,v)
                if score<.995:raise ValueError('局部相似性不足')
                worst=min(worst,score)
    return worst

def _photos(doc):
    # Never re-encode lossless, indexed, bitonal, CMYK, masked or vector input.
    # A photo must be high-DPI in every occurrence and contain neither schematic
    # linework nor classification-style flat patches. Unknown formats stay intact.
    candidates={};blocked=set()
    for page in doc:
        text=page.get_text().lower()
        protected=bool(re.search(r'legend|classified|classificati|raster|satellite|sentinel|landsat|map\b|\bfig(?:ure)?\b|\btable\b|地物|分类|图例|遥感|卫星|地图|符号|图\s*\d',text))
        for xref,mask,width,height,bpc,cs,alt,name,flt,*_ in page.get_images(full=True):
            if not xref:continue
            if protected or mask or flt!='DCTDecode' or cs!='DeviceRGB' or bpc!=8 or width*height>22_000_000 or min(width,height)<1000:
                blocked.add(xref);continue
            if any(doc.xref_get_key(xref,k)[0]!='null' for k in ('Mask','SMask','Decode','Alternates','Metadata')):
                blocked.add(xref);continue
            rects=page.get_image_rects(xref)
            if not rects or any(r.is_empty or r.width*420>width*72 or r.height*420>height*72 for r in rects):blocked.add(xref);continue
            candidates[xref]=page.number
    changed=0
    for xref,n in candidates.items():
        if xref in blocked:continue
        original=doc.extract_image(xref)['image']
        if len(original)<MIB:continue
        with Image.open(io.BytesIO(original)) as pic:
            if pic.mode!='RGB' or pic.info.get('icc_profile') or pic.info.get('exif'):continue
            sample=pic.resize((320,320),Image.Resampling.LANCZOS).convert('L');stats=sample.histogram()
            if sample.entropy()<6.7 or max(stats)>4096:continue
            edge=sample.filter(ImageFilter.FIND_EDGES).histogram()
            if sum(edge[135:])>5000 or sum(edge[:2])>75000:continue
            stream=io.BytesIO();pic.save(stream,format='JPEG',quality=96,subsampling=0,optimize=True)
            if stream.tell()<len(original)*.85:
                doc[n].replace_image(xref,stream=stream.getvalue());changed+=1
    return changed

def _candidate(source,target):
    source=Path(source);target=Path(target)
    original=source.stat().st_size
    if original<MIB:return {'saved':0,'reason':'不足1 MiB'}
    if original>512*MIB:raise ValueError('文件较大，保留原件')
    with core.fitz.open(source) as source_pdf:
        _guard_pdf(source_pdf)
        for lossy in (False,True):
            if lossy:
                with core.fitz.open(source) as proposed:
                    if not _photos(proposed):break
                    proposed.save(target,garbage=4,deflate=True,deflate_images=True,deflate_fonts=True,use_objstms=1,raise_on_repair=True)
            else:source_pdf.save(target,garbage=4,deflate=True,deflate_images=True,deflate_fonts=True,use_objstms=1,raise_on_repair=True)
            size=target.stat().st_size;saved=original-size
            if saved<MIB or saved<original*.1:target.unlink();continue
            with core.fitz.open(target) as candidate:
                _guard_pdf(candidate)
                with core.fitz.open(source) as check:quality=_compare(check,candidate,lossy)
            return dict(saved=saved,stored=core.digest(target),worst=round(quality,7),pages=len(source_pdf),reason='连续色调图像优化' if lossy else '无损PDF优化')
    return {'saved':0,'reason':'预计收益不足，保留原件'}

def _child():
    try:out=_candidate(*sys.argv[1:3])
    except ValueError as exc:out={'saved':0,'reason':str(exc)[:65]}
    except Exception:out={'saved':0,'reason':'无法安全处理，保留原件'}
    print(json.dumps(out,ensure_ascii=True))

def _analyze(src,dest,cancel):
    import subprocess
    script="import sys;sys.path.insert(0,"+repr(str(core.ROOT))+");from paperstudio.optimize import _child;_child()"
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','PATHEXT','TEMP','TMP','LOCALAPPDATA','USERPROFILE','PAPERSTUDIO_DATA_DIR')}
    with subprocess.Popen([sys.executable,'-I','-B','-X','utf8','-c',script,str(src),str(dest)],cwd=core.ROOT,env=env,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)) as proc:
        deadline=time.monotonic()+1200
        while proc.poll() is None:
            if cancel.is_set() or _STOP.is_set() or time.monotonic()>deadline:
                proc.kill();proc.wait();raise InterruptedError()
            time.sleep(.15)
        if proc.returncode:raise ValueError('程序检查失败，保留原件')
        return json.loads(proc.stdout.read().strip().splitlines()[-1])

def _commit(p,candidate,verdict,expected):
    with core.lock(p):
        if not _eligible(p.name) or _keep():raise InterruptedError()
        info=_info(p);src=_check_path(p/'source.pdf');backup=_backup(p)
        if (info['sha256']!=expected or info.get('stored_sha256') or core.digest(src)!=expected
                or core.digest(candidate)!=verdict['stored'] or info['page_count']!=verdict['pages']):raise ValueError('原件已变更，未应用优化')
        if not backup.exists():
            backup.parent.mkdir(exist_ok=True)
            temp=backup.with_name('.'+uuid.uuid4().hex+'.part')
            try:
                shutil.copyfile(src,temp)
                if core.digest(temp)!=expected:raise ValueError('保留原件校验失败')
                os.replace(temp,backup)
            finally:temp.unlink(missing_ok=True)
        if core.digest(backup)!=expected:raise ValueError('保留原件摘要异常')
        result={**verdict,'until':int(time.time())+TTL,'version':1}
        core.save(_journal(p),dict(original=expected,current=verdict['stored'],optimization=result))
        # Never leave source.pdf absent, even across a power loss between replaces.
        try:os.replace(candidate,src)
        finally:_recover(p)


def _check_canceled():
    if _CANCEL.is_set() or _STOP.is_set():raise InterruptedError()

def _maintain(pid,scan=False,manual=False,plan=None):
    from . import jobs
    p=core.archive(pid)
    with w.GUARD:
        if not _eligible(pid) or pid in jobs.ACTIVE or w.ACTIVE.get('_replica_'):raise BlockingIOError()
        if not manual and not (p/'.optimize-pending').is_file():return None
        _recover(p);info=_info(p);sha=info['sha256'];src=_check_path(p/'source.pdf')
        if plan and plan['sha']!=sha:raise ValueError('资料已变化，请重新分析')
        w.ACTIVE.setdefault(pid,set()).add(_CANCEL.set)
    pdf={'saved':0,'reason':''};html=0
    try:
        if src.is_file() and not info.get('stored_sha256') and not _keep() and src.stat().st_size>=MIB:
            if core.digest(src)!=sha:raise ValueError('原件校验失败，保留现有文件')
            with tempfile.TemporaryDirectory(dir=p,prefix='.pdf-check-') as name:
                candidate=Path(name)/'candidate.pdf';pdf=_analyze(src,candidate,_CANCEL)
                _check_canceled()
                if not scan and pdf['saved']:
                    if plan and plan.get('pdf',0)<=0:raise ValueError('候选已变化，请重新分析')
                    _commit(p,candidate,pdf,sha)
        if manual:
            for folder in _release_dirs(p):
                _check_canceled()
                file=_check_path(folder/'reader.html')
                if not file.is_file():continue
                if scan:
                    raw=file.read_bytes();html+=max(0,len(raw)-len(_compact_data(folder,raw,False)))
                else:
                    with core.lock(p):
                        if not _eligible(pid):raise PermissionError()
                        html+=compact(folder)
        reasons=[pdf['reason']] if pdf['saved'] else []
        if html:reasons.append('网页资源去重')
        return {'id':pid,'sha':sha,'name':info.get('original_name',pid),'savings':pdf['saved']+html,'pdf':pdf['saved'],'reason':' · '.join(reasons) or pdf['reason'] or '无须优化'}
    finally:
        with w.GUARD:w.ACTIVE.get(pid,set()).discard(_CANCEL.set)


def _batch(cmd,docs):
    global _PLAN
    scan=cmd=='scan';saved=0;ready={};failed=0
    try:
        for pid in docs:
            _check_canceled()
            try:
                result=_maintain(pid,scan=scan,manual=True,plan=None if scan else _PLAN[pid])
                if result and result['savings']>0:
                    saved+=result['savings'];ready[pid]=result
                    with _LOCK:_TASK['changes'].append(result)
            except InterruptedError:raise
            except (OSError,ValueError,KeyError,Timeout,RuntimeError,ImportError):failed+=1
            with _LOCK:_TASK.update(done=_TASK['done']+1,savings=saved)
        if scan:_PLAN=ready
        with _LOCK:
            _TASK.update(state='ready' if scan and ready else 'done',token=uuid.uuid4().hex if scan else '',
                message=('已分析' if scan else '已整理')+f' {len(docs)} 项 · {len(ready)} 项'+('可优化' if scan else '已优化')+(f' · {failed} 项忙碌或未通过核验' if failed else ''))
    except InterruptedError:
        with _LOCK:_TASK.update(state='idle',message='已停止，完成项已保留。')
    except Exception:
        with _LOCK:_TASK.update(state='idle',message='检查未完成，未核验的原件保持不变。')

def _loop():
    while not _STOP.is_set():
        try:key=_QUEUE.get(timeout=1)
        except queue.Empty:continue
        try:
            if key is None:
                with contextlib.suppress(OSError,ValueError,KeyError,Timeout,RuntimeError):_trim_cache()
                continue
            if isinstance(key,tuple):_batch(*key);continue
            if _CANCEL.is_set():
                with _LOCK:
                    if _TASK['state'] not in ('scanning','running','stopping'):_CANCEL.clear()
            try:
                _maintain(key)
                with w.GUARD:
                    if _eligible(key):(core.LIB/key/'.optimize-pending').unlink(missing_ok=True)
            except BlockingIOError:
                if not _STOP.wait(.55):_QUEUE.put(key);continue
            except InterruptedError:pass
            except (OSError,ValueError,KeyError,Timeout,RuntimeError,ImportError):
                with _LOCK:_TASK['message']='部分文档未通过自动检查，原件保持不变。'
            with _LOCK:_PENDING.discard(key)
        finally:_QUEUE.task_done()

def _start_worker():
    global _worker
    if _worker is None or not _worker.is_alive():
        _worker=threading.Thread(target=_loop,name='paperstudio-storage',daemon=True);_worker.start()

def _launch(cmd,d):
    with w.GUARD:
        ids=[p.name for p in _archives()] if cmd=='scan' else d.get('papers')
    with _LOCK:
        if _TASK['state'] in ('scanning','running','stopping'):raise ValueError('正在整理，请稍后再试')
        if cmd=='run' and (not d.get('confirm') is True or _TASK.get('state')!='ready' or d.get('token')!=_TASK.get('token') or not isinstance(ids,list) or not ids or not all(isinstance(k,str) and k in _PLAN for k in ids)):
            raise ValueError('请重新分析并选择资料')
        ids=list(dict.fromkeys(ids));_CANCEL.clear()
        _TASK.clear();_TASK.update(state='scanning' if cmd=='scan' else 'running',done=0,total=len(ids),changes=[],savings=0,message='核验本地文件，不调用模型' if cmd=='scan' else '应用已确认的整理计划')
        _QUEUE.put((cmd,ids));_start_worker()
