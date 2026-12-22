"""Explicit offline exports and release activation."""
from pathlib import Path
import os,re,zipfile,io,base64,json,uuid,shutil,time,contextlib
from . import core,workspace as w
from lxml import etree
MIME='application/vnd.openxmlformats-officedocument.presentationml.presentation'
_COURSE='<script id="forty-course-data" type="application/json">'
_IMAGE=re.compile(r'^(?:media/)([0-9a-f]{24})\.webp$')


def _local_file(folder,key):
    # The caller supplies only a canonical display asset or a numeric PPTX key.
    path=folder/key
    if path.resolve()!=path.absolute() or not path.is_file() or path.stat().st_nlink!=1:
        raise ValueError('出版文件缺失或不支持链接：'+key)
    return path.read_bytes()


def _course_payload(text,folder=None,secret=False):
    """Rehydrate the same-origin resources of a legacy, already-hosted edition."""
    start=text.find(_COURSE)
    if start<0:return text
    start+=len(_COURSE);end=text.find('</script>',start)
    if end<0 or text.find(_COURSE,end)>=0:raise ValueError('课件数据区不完整或重复')
    body=text[start:end]
    # The standard unpacker has already checked every digest. Avoid decoding
    # multiple copies of a large inline PPTX when there are no local references.
    if not secret and '"href"' not in body and 'media/' not in text:return text
    import hashlib
    images={}
    def image(key):
        if not isinstance(key,str):raise ValueError('课件图片无效')
        if key.startswith(('data:image/webp;base64,','data:image/png;base64,','data:image/jpeg;base64,')):return key
        match=_IMAGE.fullmatch(key)
        if folder is None or not match:raise ValueError('只允许本篇已发布的图片')
        if key not in images:
            raw=_local_file(folder,key)
            if raw[:4]!=b'RIFF' or raw[8:12]!=b'WEBP' or hashlib.sha256(raw).hexdigest()[:24]!=match[1]:
                raise ValueError('课件图片校验失败：'+key)
            images[key]='data:image/webp;base64,'+base64.b64encode(raw).decode('ascii')
        return images[key]
    data=json.loads(body)
    if not isinstance(data,dict) or not isinstance(data.get('slides'),list) or not isinstance(data.get('files'),dict):
        raise ValueError('课件索引不完整')
    for slide in data['slides']:
        if not isinstance(slide,dict) or not isinstance(slide.get('frames'),list) or not slide['frames']:
            raise ValueError('课件画面缺失')
        slide['frames']=[image(x) for x in slide['frames']]
        slide['thumb']=image(slide.get('thumb') or slide['frames'][-1])
    for key,item in data['files'].items():
        if not re.fullmatch(r'full|m[1-9][0-9]{0,3}',key) or not isinstance(item,dict):raise ValueError('课件编号无效')
        if 'href' in item:
            rel=item.pop('href')
            if folder is None or 'b' in item or not isinstance(rel,str) or not re.fullmatch(r'course\.pptx|modules/[0-9]{2,4}\.pptx',rel):
                raise ValueError('课件引用无效，仅允许本篇发布目录内的课件')
            raw=_local_file(folder,rel)
            if not zipfile.is_zipfile(io.BytesIO(raw)):raise ValueError('课件文件损坏')
            item['b']=base64.b64encode(raw).decode('ascii')
        if not isinstance(item.get('b'),str) or not item['b']:raise ValueError('课件文件缺失')
        name=item.get('name','')
        if not isinstance(name,str) or not name.lower().endswith('.pptx') or re.search(r'[\\/:*?"<>|\x00-\x1f]',name):
            name=key+'.pptx'
        item['name']=('秘_' if secret else '')+name
        if secret:
            raw=base64.b64decode(item['b'],validate=True)
            item['b']=base64.b64encode(deck(raw,True)).decode('ascii')
    offline=json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')
    text=text[:start]+offline+text[end:]
    # The renderer uses these same content-addressed images in figures and guide layers.
    if 'media/' in text:
        text=re.sub(r'((?:\bsrc=|"src"\s*:\s*)")(media/[0-9a-f]{24}\.webp)"',lambda m:m[1]+image(m[2])+'"',text)
    return text


def offline_reader(folder,pid,*,secret=False):
    """Render an existing edition or an MCP temporary build without changing it."""
    from .optimize import full_html
    from .teaching import enhance
    if w.private(pid) and not secret:raise PermissionError()
    folder=Path(folder).absolute()
    if folder.resolve()!=folder:raise ValueError('出版目录不可为链接')
    text=enhance(full_html(folder),pid)
    if secret:return restrict(text,True,folder)
    text=_course_payload(text,folder)
    try:
        from .evidence_store37 import offline_html
        return offline_html(text,pid,folder=folder)
    except (FileNotFoundError,ValueError,RuntimeError,OSError):
        # Evidence is additive; a source-layout issue must never make an
        # existing independently readable edition or course unexportable.
        return text


def deck(blob,secret=False):
    buf=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(blob)) as src,zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as dest:
        for name in src.namelist():
            v=src.read(name)
            if name=='ppt/presProps.xml':v=v.replace(b'showAnimation="0"',b'showAnimation="1"')
            if secret and name.endswith('.rels'):
                doc=etree.fromstring(v)
                for rel in list(doc):
                    if rel.get('TargetMode')=='External':doc.remove(rel)
                v=etree.tostring(doc,encoding='utf8',xml_declaration=True)
            dest.writestr(name,v)
    if not secret:return buf.getvalue()
    from pptx import Presentation
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    doc=Presentation(buf)
    for sl in doc.slides:
        shape=sl.shapes.add_textbox(doc.slide_width-Pt(54),Pt(4),Pt(50),Pt(26))
        r=shape.text_frame.paragraphs[0].add_run();r.text='秘';r.font.size=Pt(11);r.font.color.rgb=RGBColor.from_string('A72B20')
    out=io.BytesIO();doc.save(out);return out.getvalue()

def restrict(s,export=False,folder=None):
    if 'id="studio-session"' not in s:raise ValueError('请先升级旧版网页')
    s=s.replace('id="studio-session">{}</script>','id="studio-session">{"secret":true,"exported":true}</script>') if export else s
    s=s.replace('<head>',"""<head><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'">""" if export else '<head>')
    s=re.sub(r' href="https?://[^"]+"','',s)
    s=re.sub(r'<script>/\* Only the fixed shelf.*?</script>','<script>const ShelfCredential={status:{}};</script>',s,flags=re.S)
    s=re.sub(r'<script>/\* Read-only tools.*?</script>','<script>const FortyAsk={validEvidence:()=>false,doc:()=>null};</script>',s,flags=re.S)
    s=s.replace(",['ai','✧ 问读']","").replace(",['ai','问读']","")
    # Remove the offline network implementations, retaining local editing and evidence displays.
    s=re.sub(r'function keyState\(\).*?function render\(\)', 'function aiPane(){return ""}function render()',s,flags=re.S)
    s=re.sub(r'async function local\(path,options,timeout\).*?function docAction\(e\)', 'function docAction(e)',s,flags=re.S)
    s=re.sub(r" if\(action==='replaceKey'.*? if\(action==='bookmark'", " if(action==='bookmark'",s,flags=re.S)
    s=re.sub(r" if\(action==='copy'\|\|action==='context'\).*?function showPack\(\)", "}\nfunction showPack()",s,flags=re.S)
    s=s.replace('api.openai.com','disabled')
    s=s.replace('href="https://','data-offline="https://')
    s=s.replace('target="_blank" rel="noopener" href="', 'target="_blank" rel="noopener" data-offline="')
    s=s.replace('target="_blank" rel="noopener noreferrer" href="', 'target="_blank" rel="noopener noreferrer" data-offline="')
    if export:
        s=_course_payload(s,folder,True)
    return s
def export_bytes(pid,fmt,confirm=False):
    with w.GUARD:
        p=core.LIB/w.ident(pid)/'published';secret=w.private(pid)
        if secret and confirm is not True:raise PermissionError()
        if p.resolve()!=p.absolute():raise ValueError('出版目录不可为链接')
        if fmt=='pptx':
            if not (p/'course.pptx').is_file():raise ValueError('此文尚未制作课件。')
            b=_local_file(p,'course.pptx')
            return (deck(b,True) if secret else b),MIME
        if fmt!='html':raise ValueError('导出类型无效')
        text=offline_reader(p,pid,secret=secret)
        return text.encode(),'text/html; charset=utf-8'
def activate(pid,stage,expected):
    from .validation import inspect_outputs,inspect
    p=core.archive(pid);f=p/'published';prev=p/'history'/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
    with core.lock(p):
        if core.digest(p/'paper.json')!=expected:raise ValueError('源稿已更新，请重新核对')
        d=core.read(stage/'analysis.json')
        info=core.read(p/'ingestion.json')
        if d['id']!=pid or info['sha256']!=d['source_sha256'] or core.digest(p/'source.pdf')!=info.get('stored_sha256',d['source_sha256']):raise ValueError('原件不匹配')
        if inspect_outputs(stage,d):raise ValueError('验收失败')
        prev.parent.mkdir(exist_ok=True)
        shutil.copyfile(p/'paper.json',p/'.pre-v2.json')
        f.rename(prev)
        try:
            stage.rename(f)
            shutil.copyfile(f/'analysis.json',p/'.revision.tmp');os.replace(p/'.revision.tmp',p/'paper.json')
            check=inspect(pid)
            if not check['ok']:raise ValueError(check['errors'])
        except BaseException:
            if f.exists():f.rename(stage)
            prev.rename(f);os.replace(p/'.pre-v2.json',p/'paper.json');raise
        from .optimize import compact,rebase
        with contextlib.suppress(OSError,ValueError,ImportError,RuntimeError):rebase(prev)
        with contextlib.suppress(OSError,ValueError,ImportError,RuntimeError):rebase(f);compact(f)
        return str(prev)

