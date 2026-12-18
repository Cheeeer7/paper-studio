"""Local-only cover sources. The caller authorizes the archive, never a path from the UI.

Only small immutable descriptors are memoized; no page renders or article contents are
retained. A hand-authored illustration takes precedence over PDF layout heuristics.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import stat
import threading
import time

from PIL import Image, ImageOps
import pymupdf as fitz
from . import core, storage

_MAX_EDGE = 2400
_FORMATS = ('PNG','WEBP','JPEG','BMP','TIFF')
_LOCK = threading.RLock()
_CAPTION = re.compile(
    r'^\s*(?P<extra>(?:extended\s+data|supplementary|supplemental)\s+|扩展数据|附|补充)?'
    r'(?:fig(?:ure)?\.?|图)\s*(?P<num>[Ss]?\d{1,4}(?:[.\-–]\d{1,3})?)[\s:：|.。—–-]+',re.I)
_KEY = re.compile(r'(?:fig|auto):[a-f0-9]{16}\Z')
_PAGE = re.compile(r'page:([1-9][0-9]{0,8})\Z')


@dataclass(frozen=True)
class _Source:
    id: str
    title: str
    page: int | None
    path: str = ''
    box: tuple = ()  # displayed page for saved crops; unrotated page for detected regions


def _key(prefix, *fields):
    data=json.dumps(fields,ensure_ascii=True,separators=(',',':')).encode()
    return prefix+':'+hashlib.sha256(data).hexdigest()[:16]


def _root(folder):
    root=Path(folder).absolute()
    if root.resolve()!=root or not root.is_dir():raise ValueError('论文目录不可用')
    storage._plain(root)
    return root


def _file(root, name):
    # Only constants and relative, allow-listed asset components reach this function.
    if not isinstance(name,str) or len(name)>240 or ':' in name or '\\' in name:return None
    if name not in ('paper.json','published/analysis.json','source.pdf'):
        if not name.startswith('assets/') or Path(name).suffix.lower() not in {'.png','.jpg','.jpeg','.webp','.tif','.tiff','.bmp'}:return None
    current=root
    for part in name.split('/'):
        if not part or part.endswith((' ','.')) or part.split('.')[0].lower() in core.RESERVED or not part.isprintable():return None
        current=current/part
        try:info=storage._plain(current)
        except (OSError,ValueError):return None
        if info is None:return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or current.resolve()!=current:return None
    return current


def _stamp(path):
    if not path:return None
    try:
        st=path.stat();tag=None
        # Coarse FAT/exFAT clocks can round two same-size saves to the same second.
        # Fingerprint fresh, bounded manuscripts, never hash a whole PDF per card.
        if (path.suffix=='.json' and st.st_size<=32*1024**2 and
                st.st_mtime_ns%1_000_000_000==0 and (st.st_size<=131072 or abs(time.time()-st.st_mtime)<4)):
            digest=hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(65536),b''):digest.update(chunk)
            tag=digest.digest()
        return (st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino,tag)
    except OSError:return None


def _clean(s):
    return ' '.join(s.split())[:96] if isinstance(s,str) else ''


def _box(values):
    if not isinstance(values,(list,tuple)) or len(values)!=4:return ()
    if not all(type(v) in (float,int) and 0<=v<=1000 for v in values):return ()
    scale=1000 if max(values)>1 else 1
    x,y,r,b=(v/scale for v in values)
    return (x,y,r,b) if x<r and y<b and min(r-x,b-y)>.006 else ()


@lru_cache(maxsize=96)
def _artwork(src,stamp):
    # Cache only the descriptors, not the manuscript or the decoded illustrations.
    if not src or not stamp or stamp[0]>32*1024**2:return ()
    try:data=core.read(src)
    except (OSError,ValueError,RecursionError):return ()
    if not isinstance(data,dict):return ()
    overview=data.get('overview');overview=overview if isinstance(overview,dict) else {}
    ranks=Counter()
    for group in (overview.get('metrics'),data.get('claims'),data.get('slides')):
        if not isinstance(group,list):continue
        for item in group[:800]:
            if not isinstance(item,dict):continue
            for attr in ('anchors','sources','figure'):
                value=item.get(attr)
                if isinstance(value,str):ranks[value]+=1
                elif isinstance(value,list):ranks.update(v for v in value[:64] if isinstance(v,str))
    assets=data.get('assets');out={}
    if not isinstance(assets,list):return ()
    for n,item in enumerate(assets[:1024]):
        if not isinstance(item,dict) or item.get('kind')!='figure':continue
        ident=item.get('id');page=item.get('page');path=item.get('path')
        if not isinstance(ident,str) or not ident or len(ident)>180:continue
        if isinstance(page,str) and re.fullmatch(r'[0-9]{1,8}(?:[–-][0-9]{1,8})?',page):page=int(re.split('[–-]',page)[0])
        if type(page)!=int or not 1<=page<=999999999:page=None
        if isinstance(path,str):path=path.replace('\\','/')
        if not isinstance(path,str) or not path.startswith('assets/') or len(path)>240:path=''
        box=_box(item.get('box')) if page else ()
        if not path and not box:continue
        signature=path or (page,box)
        lead=ident==overview.get('figure')
        name=_clean(item.get('title')) or _clean(item.get('caption_zh')) or f'图版 {n+1}'
        src=_Source(_key('fig',ident,path,page,box),('导读图 · ' if lead else '')+name,page,path,box)
        rank=(not lead,-ranks[ident],n)
        if signature not in out or rank<out[signature][0]:out[signature]=(rank,src)
    return tuple(s for _,s in sorted(out.values(),key=lambda item:item[0])[:32])


@lru_cache(maxsize=512)
def _readable(file,stamp):
    if not file or not stamp or not 0<stamp[0]<=40*1024**2:return False
    try:
        with Image.open(file,formats=_FORMATS) as im:return im.width*im.height<=32000000
    except (ValueError,OSError,Image.DecompressionBombError):return False


def _available(root,name):
    # exFAT does not reliably update the parent mtime. Re-check the small set of
    # referenced files directly even when the published manuscript hasn't changed.
    src=_file(root,name);valid=[]
    for item in _artwork(src,_stamp(src)):
        file=_file(root,item.path) if item.path else None
        if _readable(file,_stamp(file)):valid.append(item)
        elif item.box:valid.append(replace(item,path=''))
    return tuple(valid)


def _graphics(page,w,h):
    # Text extraction is not enough: plots and maps are frequently vector drawings.
    shapes=[]
    for kind,coords,*_ in page.get_bboxlog()[:50000]:
        if kind not in ('fill-image','fill-path','stroke-path','fill-shade'):continue
        x,y,r,b=coords
        if not all(math.isfinite(v) for v in coords) or r-x>w*1.04 or b-y>h*1.04:continue
        rect=fitz.Rect(max(0,x),max(0,y),min(w,r),min(h,b))
        if rect.is_empty or rect.width*rect.height>.86*w*h or rect.y1<h*.05 or rect.y0>h*.94:continue
        shapes.append((kind,rect))
    return shapes


def _regions(page):
    w,h=page.cropbox.width,page.cropbox.height
    if not (20<=w<=15000 and 20<=h<=15000):return []
    shapes=_graphics(page,w,h)
    if not shapes:return []
    blocks=[];captions=[]
    for x,y,r,b,txt,_,kind,*_ in page.get_text('blocks',flags=fitz.TEXTFLAGS_BLOCKS & ~fitz.TEXT_PRESERVE_IMAGES)[:3000]:
        if kind or not txt.strip() or not all(math.isfinite(v) for v in (x,y,r,b)):continue
        rect=fitz.Rect(x,y,r,b);name=' '.join(txt[:260].split());m=_CAPTION.match(name)
        label=None
        if m:
            label=('附图' if m['extra'] or m['num'][0].lower()=='s' else '图')+m['num']
            captions.append((rect,label))
        blocks.append((rect,bool(label) or (len(name)>68 and rect.height>22 and sum(c.isalpha() for c in name)>30)))
    results=[]
    for rect,label in captions[:12]:
        # A long preceding paragraph (or preceding figure caption) bounds this figure.
        left,right=0,w
        if rect.x0>w*.48:left=w*.5
        elif rect.x0<w*.21 and rect.x1<w*.51:right=w*.5
        y1=rect.y0-1; y0=h*.05
        for line,body in blocks:
            if body and line.y1<=y1 and min(line.x1,right)-max(line.x0,left)>20:y0=max(y0,line.y1)
        if y1-y0<h*.055:continue
        zone=fitz.Rect(left,y0,right,y1);bounds=fitz.Rect();count=0;raster=0
        for kind,b in shapes:
            if b.x0<left-3 or b.x1>right+3 or b.y0<y0-3 or b.y1>y1+2:continue
            bounds|=b;count+=1
            if kind=='fill-image':raster+=b.get_area()
        if (count<6 and raster<w*h*.018) or bounds.is_empty or y1-bounds.y1>h*.15:continue
        if bounds.width<w*.10 or bounds.height<h*.05:continue
        # Keep panel letters, ticks, and legends alongside all parts of a multi-panel plot.
        margin=fitz.Rect(bounds.x0-w*.13,bounds.y0-h*.055,bounds.x1+w*.13,y1)
        for b,body in blocks:
            if not body and zone.contains(b) and margin.intersects(b):bounds|=b
        b=fitz.Rect(bounds.x0-4,bounds.y0-4,bounds.x1+4,bounds.y1+4)&zone
        area=b.get_area()/(w*h)
        if area<.024:continue
        score=(2 if label.startswith('图') else 1)+area+.05*min(count,80)/80
        results.append((score,label,(b.x0/w,b.y0/h,b.x1/w,b.y1/h)))
    if not results:
        # When no caption can be read, use the actual page, not an arbitrary panel
        # cut out of its legend. Exclude full-page scan backgrounds and page banners.
        images=[b for k,b in shapes if k=='fill-image' and b.height>=h*.12 and b.width>=w*.15]
        if images and sum(b.get_area() for b in images)>=w*h*.065:
            results.append((.5,'图像页',()))
    return results


def _open(path):
    try:doc=fitz.open(path)
    except (ValueError,OSError,RuntimeError) as exc:raise ValueError('无法读取原始PDF') from exc
    if not doc.is_pdf or doc.needs_pass or not len(doc):
        doc.close();raise ValueError('无法读取原始PDF')
    return doc


@lru_cache(maxsize=64)
def _index(root,version,artwork):
    file=_file(root,'source.pdf');document=None;choices=[];count=0
    try:
        if file:
            try:
                document=_open(file);count=len(document)
            except (ValueError,OSError,RuntimeError):pass
        for items in artwork:
            for item in items:
                if item.page and item.page>count:item=replace(item,page=None,box=())
                if item.path or item.box:choices.append(item)
            if choices:break
        if document is not None and len(choices)<8:
            occupied={c.page for c in choices};ranked=[]
            # Bound work for monographs: favor the first 24 pages, then sample the rest.
            pages=list(range(min(24,count)))
            if count>24:pages.extend(sorted({24+i*(count-25)//11 for i in range(12)}))
            for i in pages:
                if i+1 in occupied:continue
                try:regions=_regions(document[i])
                except (ValueError,RuntimeError,OSError):continue
                for score,label,box in regions:
                    box=tuple(round(q,6) for q in box)
                    key=_key('auto',i+1,box) if box else f'page:{i+1}'
                    ranked.append((score,_Source(key,f'{label} · 第{i+1}页',i+1,box=box)))
            choices.extend(v for _,v in sorted(ranked,key=lambda p:(-p[0],p[1].page)))
            if not choices:choices.append(_Source('page:1','原文首页',1))
        return tuple(choices[:8])
    finally:
        if document is not None:document.close()


def _list(root):
    artwork=tuple(_available(root,name) for name in ('published/analysis.json','paper.json'))
    return _index(root,_stamp(_file(root,'source.pdf')),artwork)


def candidates(folder:Path)->list[dict]:
    with _LOCK:
        return [dict(id=x.id,title=x.title,page=x.page) for x in _list(_root(folder))]


def _render(root,page,box=(),*,displayed=False):
    src=_file(root,'source.pdf')
    if not src:raise ValueError('这篇资料没有可用的原始PDF')
    with _open(src) as doc:
        if not 1<=page<=len(doc):raise ValueError('原页超出范围')
        pg=doc[page-1];rect=pg.rect
        if box:
            size=pg.rect if displayed else pg.cropbox
            w,h=size.width,size.height
            candidate=fitz.Rect(box[0]*w,box[1]*h,box[2]*w,box[3]*h)
            rect=(candidate if displayed else candidate*pg.rotation_matrix)&pg.rect
        if rect.is_empty or not (1<=rect.width<=15000 and 1<=rect.height<=15000):raise ValueError('原页尺寸异常')
        scale=min(8,(_MAX_EDGE-1)/max(rect.width,rect.height))
        pix=pg.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=rect,colorspace=fitz.csRGB,alpha=False,annots=False)
        return Image.frombytes('RGB',(pix.width,pix.height),pix.samples)


def load(folder:Path,key:str)->Image.Image:
    if not isinstance(key,str) or len(key)>32:raise ValueError('请选择本篇候选图或原页')
    with _LOCK:
        root=_root(folder);number=_PAGE.fullmatch(key)
        if number:return _render(root,int(number[1]))
        if not _KEY.fullmatch(key):raise ValueError('请选择本篇候选图或原页')
        source=next((x for x in _list(root) if x.id==key),None)
        if not source:raise ValueError('候选已更新，请重新选择原图')
        file=_file(root,source.path) if source.path else None
        if file and file.stat().st_size<=40*1024**2:
            try:
                with Image.open(file,formats=_FORMATS) as im:
                    if im.width*im.height>32000000:raise ValueError('原图分辨率过高')
                    im.thumbnail((_MAX_EDGE,_MAX_EDGE),Image.Resampling.LANCZOS)
                    im=ImageOps.exif_transpose(im).convert('RGBA');out=Image.new('RGB',im.size,'white');out.paste(im,mask=im.getchannel('A'))
                    return out
            except (ValueError,OSError,Image.DecompressionBombError):pass
        if source.page and source.box:return _render(root,source.page,source.box,displayed=source.id.startswith('fig:'))
        raise ValueError('无法读取这张原图，请选择其他候选或直接指定原页')
