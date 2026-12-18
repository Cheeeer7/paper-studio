"""Disposable integration checks for the 3.6 local reader and fixed registry."""
from pathlib import Path
import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time


def refused(fn):
    try:fn()
    except (ValueError,PermissionError,FileNotFoundError):return
    raise AssertionError('unsafe update accepted')


def test():
    with tempfile.TemporaryDirectory(prefix='ps36-saved-') as name:
        qa=Path(name).resolve();data=qa/'reading data';account=qa/'profile';source=Path(__file__).resolve().parents[1]
        os.environ.update(PAPERSTUDIO_DATA_DIR=str(data),LOCALAPPDATA=str(account),CODEX_HOME=str(qa/'codex'))
        sys.path.insert(0,str(source))
        from paperstudio import workspace as w, core, storage, reading_state as rs, docview
        assert core.DATA==data and storage.LOCAL.is_relative_to(qa)
        assert storage.initialize()
        pdf=qa/'archive.pdf'
        with core.fitz.open() as doc:
            for i in range(5):doc.new_page().insert_text((60,65),'Reading position testing - page '+str(i))
            doc.save(pdf)
        pid=core.ingest(pdf)['id'];sha=core.digest(pdf);lib=storage.library_id()
        with w.db() as c:
            c.executescript(docview.SQL)
            c.execute('INSERT INTO reading_marker VALUES(?,?,?)',(pid,w.enc(dict(anchor='u1',percent=.1,offset=50)),50))
            c.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?)',(pid,'last','reader.last',1,w.enc({'anchor':'u2','offset':72}),0,51))
            c.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?)',(pid,'course','course.v1',1,w.enc(dict(page=4,step=2)),0,51))
            c.execute('INSERT INTO docview_state VALUES(?,?,?,?)',('paper',pid,w.enc(dict(anchor='page=3',percent=.42,offset=7)),59))
        init=rs.handle({});assert set(init['positions'][pid])=={'course','pdf','html'}
        assert init['positions'][pid]['course']['step']==2 and init['positions'][pid]['html']['anchor']=='u2'
        req=dict(action='save',paper=pid,source=sha,format='html',library=lib,position=dict(anchor='u82',percent=.84,offset=-80))
        assert rs.handle(req)['saved'];assert not rs.handle(dict(req,time=400,position=dict(anchor='u0')))['saved']
        assert rs.reader_session(pid)['reading']['html']['anchor']=='u82'
        pref=dict(action='pref',library=lib,name='compare',value=.63);rs.handle(pref)
        assert rs.handle({'action':'list'})['prefs']['compare']==.63
        refused(lambda:rs.handle(dict(pref,name='api_key',value='x')))
        refused(lambda:rs.handle(dict(req,library='0'*32)))
        refused(lambda:rs.handle(dict(req,source='1'*64)))
        refused(lambda:rs.handle(dict(req,position=dict(anchor='page=4'))))
        refused(lambda:rs.handle(dict(req,position=dict(anchor='u3',percent=float('nan')))))
        up=dict(action='position',kind='paper',id=pid,anchor='page=5',percent=.91,offset=60,zoom=1.6,rotation=90,spread=True,fit='')
        docview.handle(up);docstate=docview.handle(dict(action='state',kind='paper',id=pid))
        assert docstate['source']==sha and docstate['position']['zoom']==1.6 and docstate['position']['spread']
        assert docstate['position']['anchor']=='page=5' and rs.reader_session(pid)['reading']['html']['anchor']=='u82'
        with w.db() as c:backup=w.backup(c,True)
        time.sleep(.005);rs.handle(dict(req,position=dict(anchor='u200')));w.restore(backup,True)
        assert rs.reader_session(pid)['reading']['html']['anchor']=='u82'
        mark=data/'library'/pid/'ingestion.json';info=core.read(mark);core.save(mark,dict(info,sha256='2'*64))
        assert rs.reader_session(pid)['reading']['html'] is None
        assert docview.handle(dict(action='state',kind='paper',id=pid))['position'] is None
        core.save(mark,info)
        (mark.parent/'.standalone').touch();refused(lambda:rs.handle(req));(mark.parent/'.standalone').unlink()
        if os.name=='nt':
            staged=dict(req,time=w.stamp()+30,position=dict(anchor='u185',percent=.8,title='not cached'))
            assert rs._queue(rs._validate(staged))['queued'];files=list(rs._pending().glob('*.pending'));assert len(files)==1
            assert all(x not in files[0].read_bytes() for x in [b'u185',b'not cached'])
            assert rs.replay()==1 and rs.reader_session(pid)['reading']['html']['anchor']=='u185' and not files[0].exists()
        print('PASS: independent HTML, PDF zoom, course steps, migration, stale writers, field validation, offline queue and backup')
        # Exercise two real, separate module installations with different location hashes.
        first=qa/'Install A';second=qa/'Install B';profile=qa/'registry-user';store=profile/'PaperStudio/Storage';store.mkdir(parents=True)
        for path in (first,second):
            path.mkdir();(path/'.installed').touch();pkg=path/'testapp';pkg.mkdir();(pkg/'__init__.py').touch()
            for f in ('storage.py','core.py'):shutil.copy2(source/'paperstudio'/f,pkg/f)
        install=hashlib.sha256(os.path.normcase(str(first)+'|').encode()).hexdigest()[:20]
        (store/(install+'.json')).write_text(json.dumps(dict(root=str(data),generation='legacy',save_chat=True)),'utf8')
        env=dict(os.environ,LOCALAPPDATA=str(profile));env.pop('PAPERSTUDIO_DATA_DIR',None)
        def probe(root):
            snippet="import sys;sys.path.insert(0,sys.argv[1]);from testapp import storage as s;print(s.initialize(),s.library_id(),s.status()['save_chat'],s.DATA,sep='|')"
            return subprocess.check_output([sys.executable,'-B','-X','utf8','-c',snippet,str(root)],cwd=root,env=env,encoding='utf8').strip().split('|')
        a=probe(first);b=probe(second);assert a==b and a[0]=='True' and a[2]=='True' and a[3]==str(data),(a,b)
        disconnected=qa/'unmounted';assert data.parent==qa and not disconnected.exists();data.rename(disconnected)
        try:
            offline=probe(second);assert offline[0]=='False' and offline[1:]==a[1:] and not data.exists()
        finally:disconnected.rename(data)
        assert probe(second)==a
        sys.path.insert(0,str(source/'tools'));from upgrade_snapshot import snapshot
        file=snapshot(first);assert file and file.is_file()
        with contextlib.closing(sqlite3.connect(file.as_uri()+'?mode=ro',uri=True)) as c:
            assert c.execute('pragma quick_check').fetchone()[0]=='ok' and c.execute('select count(*) from reading36').fetchone()[0]>=3
        print('PASS: cross-install registration, offline refusal, stable identity, in-place upgrade database snapshot')


if __name__=='__main__':test()
