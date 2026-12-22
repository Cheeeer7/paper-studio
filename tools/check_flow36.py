"""Local 3.6 integration checks. Run under an isolated, temporary data root."""
from pathlib import Path
import sys,os,time,tempfile,datetime as dt,sqlite3,contextlib,threading,statistics

def run():
    with tempfile.TemporaryDirectory(prefix='ps-flow-') as name:
        base=Path(name);os.environ.update(PAPERSTUDIO_DATA_DIR=str(base/'library-test'),LOCALAPPDATA=str(base/'appdata'),CODEX_HOME=str(base/'profile'))
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from paperstudio import workspace as w,core,activity as a,fastpath as f,jobs,webapp,storage
        assert core.DATA==base/'library-test';assert storage.initialize();jobs.startup(recover=True)
        assert not a.handle({})['enabled'] and not f.notes({})['records']
        pid='ice';path=core.LIB/pid;path.mkdir();core.save(path/'ingestion.json',dict(id=pid,sha256='a'*64,page_count=1));core.save(path/'paper.json',dict(id=pid,title='Mountain',title_zh='冰川',overview={},units=[],terms=[],concepts=[]))
        # A first snapshot succeeds even if subsequent nonempty delta polls fail.
        with w.db() as c:
            c.execute('INSERT INTO study_jobs VALUES(?,?,?,?,?,?,?,?,?,?)',(pid,'run','a'*64,'study','running',0,1,'研读第 1 页',w.stamp(),0))
        def events(versions):return webapp.api('job-events',dict(versions=versions,preview=True))
        first=events({});assert first['reset'] and first['items'][0]['done']==0
        steady=events(first['versions']);assert steady['items']==[] and steady['removed']==[]
        with w.db() as c:
            c.execute('INSERT INTO study_pages VALUES(?,?,?)',(pid,1,'{}'))
            c.execute('UPDATE study_jobs SET done=1 WHERE pid=?',(pid,))
        delta=events(first['versions']);assert delta['items'][0]['done']==1 and delta['removed']==[]
        with w.db() as c:c.execute('DELETE FROM study_jobs WHERE pid=?',(pid,))
        removed=events(delta['versions']);assert removed['removed']==[pid] and not removed['items']
        with w.db() as c:
            assert c.execute('SELECT data FROM study_pages WHERE pid=? AND n=1',(pid,)).fetchone()[0]=='{}'
            c.execute('DELETE FROM study_pages WHERE pid=?',(pid,))
        print('PASS: job delta after first poll, saved page update, removal and checkpoint isolation')
        x=f.notes({});assert f.notes(dict(version=x['version']))['unchanged']
        for i in range(3):w.save_record(dict(paper=pid,kind='note',id=str(i),value=dict(body='NOTE-PRIVATE'+str(i))))
        x=f.notes({'limit':2});assert len(x['records'])==2 and x['next']==2
        assert len(f.notes({'offset':2})['records'])==1 and len(f.notes({'query':'private1'})['records'])==1
        assert len(f.notes({'privacy':'private'})['records'])==0
        with w.GUARD:
            done=[];t=threading.Thread(target=lambda:done.append(f.notes({'known':True})));t.start();t.join(1);assert done,'notes blocked on writer guard'
        cfg=a.handle(dict(action='set',enabled=True,idle=5));now=w.stamp()-500
        def put(*spans):return a.handle(dict(action='log',epoch=cfg['epoch'],library=cfg['library'],spans=[dict(begin=x,stop=y,kind=k,paper=p) for x,y,k,p in spans]))
        put((now-25000,now-10000,'read',pid));put((now-25000,now-10000,'read',pid),(now-16000,now,'ask',pid));assert a.handle(dict(action='summary'))['total']==25000
        assert a.handle(dict(action='summary'))['per_paper'][pid]==25000
        day=int(dt.datetime.combine(dt.date.today(),dt.time()).timestamp()*1000);assert [end-start for _,start,end in a._split(day-1000,day+2000)]==[1000,2000]
        f.save_cards(webapp.overview()['papers']);assert f.offline()['papers'][0]['title']=='冰川';assert b'NOTE-PRIVATE' not in (f.root()/'cards.json').read_bytes()
        w.flags(pid,True);assert f.offline()['papers']==[] and a.handle(dict(action='summary'))['per_paper']=={}
        put((now-28000,now-25000,'read',pid));assert a.handle(dict(action='summary'))['total']==28000
        assert not a.handle(dict(action='export'))['per_paper'];a.handle(dict(action='clear',confirm=True));assert put((now-2000,now,'read',pid))['skipped'];assert a.handle(dict(action='summary'))['total']==0
        assert not f.job_events({})['items'];assert f.cache(dict(action='clear'))['bytes']==0
        jobs.shutdown();print('PASS: independent notes under writer lock; revision, paging, cache purge, focus interval union, midnight, privacy and erased epoch')
if __name__=='__main__':run()
