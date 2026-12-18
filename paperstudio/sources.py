"""Structured abstracts remain text sources, never fake PDF pages."""
from . import core,workspace as w
import re,hashlib,html,shutil,tempfile
from urllib.parse import quote
from filelock import FileLock
from pathlib import Path
def import_text(doi='',text='',title='',paper_id=None,standalone=False):
    doi=re.sub(r'^https?://(?:dx\.)?doi.org/','',doi.strip(),flags=re.I)
    authors=year=''
    if doi:
        if not re.fullmatch(r'10\.\d{4,9}/[^\s?#]+',doi):raise ValueError('DOI格式无效')
        for f in core.LIB.glob('*/paper.json'):
            if w.private(f.parent.name) and core.read(f).get('doi','').lower()==doi.lower():raise PermissionError()
        if not text.strip():
            import httpx
            r=httpx.get('https://api.crossref.org/works/'+quote(doi,safe='/'),timeout=20,follow_redirects=False)
            r.raise_for_status();m=r.json()['message']
            if m['DOI'].lower()!=doi.lower():raise ValueError('返回的DOI不匹配')
            title=title or (m.get('title') or [''])[0]
            authors=', '.join((a.get('given','')+' '+a.get('family',a.get('name',''))).strip() for a in m.get('author',[]))
            year=str(m.get('issued',{}).get('date-parts',[['']])[0][0] or '')
            text=html.unescape(re.sub('<[^>]*>',' ',m.get('abstract','')))
    text=' '.join(text.split())
    if not text:raise ValueError('未取得摘要，请粘贴自备摘要或导入原PDF。')
    if len(text)>400000:raise ValueError('摘要过长，请导入PDF')
    sha=hashlib.sha256(text.encode()).hexdigest()
    pid=w.ident(paper_id or 'abstract-'+sha[:12])
    core.storage.ensure_current()
    core.LIB.mkdir(exist_ok=True,parents=True)
    with w.GUARD,FileLock(str(core.LIB/'.ingest.lock')):
        for f in core.LIB.glob('*/ingestion.json'):
            if core.read(f)['sha256']==sha:return {'id':w.permitted(f.parent.name),'reused':True}
        dest=core.archive(pid,False)
        if dest.exists():raise ValueError('论文编号已占用')
        tmp=Path(tempfile.mkdtemp(dir=core.LIB,prefix='.abstract-'))
        try:
            (tmp/'pages').mkdir();(tmp/'assets').mkdir()
            (tmp/'source.txt').write_bytes(text.encode());(tmp/'pages/0001.txt').write_bytes(text.encode())
            core.save(tmp/'paper.json',dict(schema_version=1,id=pid,source_sha256=sha,source_type='abstract',title=title.strip() or doi or text[:48],title_zh='',doi=doi,authors=authors,year=year,license='摘要研读',language='en',overview={'lead':'','limit':'','metrics':[]},pages_reviewed=[],page_notes={},**{k:[] for k in core.COLLECTIONS}))
            core.save(tmp/'ingestion.json',dict(id=pid,sha256=sha,page_count=1,source_type='abstract',original_name='source.txt',pages=[dict(page=1,chars=len(text),flags=['abstract-only'])],imported=core.now()))
            if standalone:(tmp/'.standalone').touch()
            tmp.rename(dest)
        finally:
            if tmp.exists():shutil.rmtree(tmp)
    return dict(id=pid,reused=False,source_type='abstract')

