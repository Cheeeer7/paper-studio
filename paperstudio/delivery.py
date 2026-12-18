"""Explicit offline exports and release activation."""
from pathlib import Path
import os,re,zipfile,io,base64,json,uuid,shutil,time,contextlib
from . import core,workspace as w
from lxml import etree
MIME='application/vnd.openxmlformats-officedocument.presentationml.presentation'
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

def restrict(s,export=False):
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
        pattern=r'(<script id="forty-course-data" type="application/json">)(.*?)(</script>)'
        def convert(m):
            course=json.loads(m[2])
            for v in course['files'].values():
                v['b']=base64.b64encode(deck(base64.b64decode(v['b']),True)).decode()
                v['name']='秘_'+v['name']
            return m[1]+json.dumps(course,ensure_ascii=False).replace('<',r'\u003c')+m[3]
        s=re.sub(pattern,convert,s,flags=re.S)
    return s
def export_bytes(pid,fmt,confirm=False):
    with w.GUARD:
        p=core.LIB/w.ident(pid)/'published';secret=w.private(pid)
        if secret and not confirm:raise PermissionError()
        if fmt=='pptx':
            if not (p/'course.pptx').is_file():raise ValueError('此文尚未制作课件。')
            b=(p/'course.pptx').read_bytes()
            return (deck(b,True) if secret else b),MIME
        if fmt!='html':raise ValueError('导出类型无效')
        from .optimize import full_html
        from .teaching import enhance
        text=enhance(full_html(p),pid)
        if secret:text=restrict(text,True)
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

