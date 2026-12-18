"""Offline regressions for source-bound library entries. Runs on a disposable database."""
import os, sys, tempfile, zipfile
from pathlib import Path


def fails(fn):
    try:fn()
    except (ValueError,PermissionError,FileNotFoundError):return
    raise AssertionError('unexpected access')


def run():
    with tempfile.TemporaryDirectory(prefix='ps-entry-') as folder:
        root=Path(folder)
        os.environ.update(PAPERSTUDIO_DATA_DIR=str(root/'study'),LOCALAPPDATA=str(root/'profile'),CODEX_HOME=str(root/'codex'))
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from paperstudio import core,workspace as w,entries,imports,jobs,webapp,docview
        assert core.DATA==root/'study'
        jobs.startup(recover=True)
        def ingest(name):
            pdf=root/name
            with core.fitz.open() as doc:
                doc.new_page().insert_text((42,66),name);doc.new_page();doc.save(pdf)
            return core.ingest(pdf)['id']
        pid=ingest('original.pdf');p=core.archive(pid);sha=core.digest(p/'source.pdf')
        assert core.ingest(root/'original.pdf')['reused']
        def entry(action='get',**kw):return webapp.api('entries',dict(paper=pid,action=action,**kw))
        assert len(webapp.overview()['papers'])==1 and entry()['preferred']=='pdf'
        with w.db() as c:
            c.execute('INSERT INTO study_jobs VALUES(?,?,?,?,?,?,?,?,?,?)',(pid,'run',sha,'study','running',1,2,'',w.stamp(),0))
            c.execute('INSERT INTO study_pages VALUES(?,?,?)',(pid,1,w.enc({'meta':{'title_zh':'已校验题名','year':'2022','authors':'A, B','doi':'10.1000/test'},'summary':'已保存页摘要'})))
        from paperstudio import pipeline
        assert pipeline.sync_frontmatter(pid) and not pipeline.sync_frontmatter(pid)
        assert w.catalog(True)[0]['title']=='已校验题名' and not pipeline.completed(p,sha)
        (p/'catalog.json').unlink()
        card=entry();assert card['job']['done']==1 and card['title']=='已校验题名' and card['job']['report'] and not card['published']
        with w.db() as c:c.execute("UPDATE study_jobs SET source='different'")
        assert entry()['job'] is None and entry()['title']!='已校验题名'
        with w.db() as c:c.execute('UPDATE study_jobs SET source=?',(sha,))
        entry('edit',rev=0,fields={'zh':'自定题名','keywords':'冰川；积累；冰川','journal':'Glaciology'})
        fails(lambda:entry('edit',rev=0,fields={'zh':'旧窗口'}))
        assert entry()['keywords']==['冰川','积累']
        for u in ('javascript:alert(1)','file:///x','https://a:b@example.org','https://x\\@example.org','data:text/html,x'):fails(lambda:entry('link',url=u))
        url='https://example.org/paper?lang=zh#figure';aid=entry('link',url=url)['id'];assert entry('link',url=url)['reused']
        archive=root/'数据.zip'
        with zipfile.ZipFile(archive,'w') as z:z.writestr('data.csv','a,b\n1,2')
        fid=entries.upload(pid,archive,archive.name)['id'];assert entries.upload(pid,archive,'copy.zip')['reused']
        assert entries.file_info(fid)[0].read_bytes()==archive.read_bytes()
        fails(lambda:entries.upload(pid,p/'source.pdf','extra.pdf'))
        more=root/'notes.html';more.write_text('<script>throw Error()</script>',encoding='utf8')
        html=entries.upload(pid,more,'extra.html')['id'];assert entry()['preferred']=='pdf' and docview.document('entry',html)[2]=='html'
        doc=root/'data.txt';doc.write_text('testing',encoding='utf8');m=imports.accept_upload(doc,doc.name)
        mid=entry('associate',doc=m['id'])['id'];assert entry('associate',doc=m['id'])['reused']
        assert len(entry()['attachments'])==4 and len(imports.public('documents')['items'])==1
        assert len(webapp.overview()['papers'])==1 and all(k not in w.catalog()[0] for k in ('job','rev','attachments','_origin','original_name'))
        with w.db() as c:backup=w.backup(c,True)
        entry('unlink',id=mid);assert imports.attachment(m['id'])[0].read_text()=='testing'
        entry('unlink',id=fid);fails(lambda:entries.file_info(fid));assert archive.is_file()
        w.restore(backup,True);assert len(entry()['attachments'])==4 and entries.file_info(fid)[0].is_file()
        # No publication without both artifacts. A PDF cursor must not change the preferred representation.
        pub=p/'published';pub.mkdir();core.save(pub/'analysis.json',core.read(p/'paper.json'));assert entry()['preferred']=='pdf'
        (pub/'reader.html').write_text('<title>Reader</title>','utf8');assert entry()['preferred']=='reader' and entry()['title']=='自定题名'
        assert core.digest(p/'source.pdf')==sha and len(webapp.overview()['papers'])==1
        other=ingest('other.pdf');fails(lambda:entries.handle(dict(action='unlink',paper=other,id=aid)))
        w.flags(pid,True);assert entry()['job'] is None and docview.document('entry',html)[3]
        fails(lambda:docview._chat_scope('entry',html));fails(lambda:entry('associate',doc=m['id']))
        assert pid not in [p['id'] for p in w.catalog()]
        (p/'.standalone').touch();fails(lambda:entry());fails(lambda:entries.file_info(fid))
        jobs.shutdown();print('PASS: source, publication, metadata, conflicts, duplicate uploads, scoped attachments, backup and privacy')

if __name__=='__main__':run()
