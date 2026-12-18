"""Disposable, offline integration checks for the scheduler. No user documents or upstream calls."""
from pathlib import Path
import json, os, sys, tempfile, time


def run():
    with tempfile.TemporaryDirectory(prefix='ps-resume-') as folder:
        root=Path(folder)
        os.environ.update(PAPERSTUDIO_DATA_DIR=str(root/'study'),LOCALAPPDATA=str(root/'profile'),CODEX_HOME=str(root/'codex'))
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from paperstudio import jobs,core,recovery,workspace as w,page_repair as repair
        assert core.DATA==root/'study'
        jobs.startup(recover=True)
        sentence='Seasonal accumulation is measured at the same field site in each year.'
        pdf=root/'reading.pdf'
        with core.fitz.open() as doc:
            doc.new_page().insert_text((48,94),sentence);doc.save(pdf)
        pid=core.ingest(pdf)['id'];p=core.archive(pid);source=core.digest(p/'source.pdf')
        pair=dict(en=sentence,zh='每年在同一野外观测点测量季节累积量。',section='方法',paragraph='1',
                  gist='固定空间采样点',explanation='固定观测位置有助于减少不同地点之间的差异对跨年比较的影响。',
                  depth='brief',proof=None,syntax='',concepts=[],relates_previous=False)
        next_pair=dict(pair,en='In the following year the same instruments were used.',zh='次年沿用同一套仪器。',gist='固定测量仪器')
        partial='{"pairs":['+w.enc(pair)+',{"en":"unfin'
        more='{"remaining":['+w.enc(next_pair)+',{"en":"par'
        second=recovery.progressed(partial,more)
        assert recovery.prefix(second)['pairs']==[pair,next_pair]
        assert recovery.prefix(recovery.progressed(second,more))['pairs']==[pair,next_pair]
        for message,received,kind in [('连接中断',0,'offline'),('HTTP 503',0,'offline'),('HTTP 429',0,'rate'),
                                      ('上游报告请求失败',9902,'response'),('HTTP 401',0,'blocked'),('额度不足',0,'blocked')]:
            assert recovery.classify(message,received)==kind
        assert [recovery.delay('offline',i) for i in range(1,7)]==[5,15,30,60,120,300]
        run='qa-recover';key=(pid,run,source)
        with w.db() as c:
            c.execute('INSERT INTO study_jobs VALUES(?,?,?,?,?,?,?,?,?,?)',(*key,'reuse','running',0,1,'',w.stamp(),0))
            job=dict(c.execute('SELECT * FROM study_jobs WHERE pid=?',(pid,)).fetchone())
        a=jobs.Worker(job)
        for _ in range(2):a._charge(dict(response_id='duplicate-event',total_tokens=31),'study','offline')
        with w.db() as c:
            assert c.execute('SELECT tokens FROM study_jobs WHERE pid=?',(pid,)).fetchone()[0]==31
            assert c.execute('SELECT count(*) FROM token_events').fetchone()[0]==1
            c.execute('INSERT INTO study_streams VALUES(?,?,?,?,?,?,?,?)',(*key,1,0,'',partial,w.stamp()))
        jobs.shutdown(recover=True);jobs.startup(recover=True)
        assert jobs.snapshot(pid)['items'][0]['state']=='waiting'
        jobs.action(dict(action='pause',papers=[pid]));jobs.shutdown(recover=True);jobs.startup(recover=True)
        assert jobs.snapshot(pid)['items'][0]['state']=='paused'
        # Exercise a real recoverable filesystem failure, then remove its cause.
        with w.db() as c:
            c.execute("UPDATE study_jobs SET state='waiting' WHERE pid=?",(pid,))
        jobs.schedule()
        def until(predicate,seconds):
            limit=time.monotonic()+seconds
            while time.monotonic()<limit:
                current=jobs.snapshot(pid)['items'][0]
                if predicate(current):return current
                time.sleep(.05)
            raise AssertionError(current)
        result=until(lambda x:x.get('retry_kind')=='local',6)
        assert result['state']=='waiting' and result['done']==0
        (p/'published').mkdir(exist_ok=True)
        core.save(p/'published/analysis.json',dict(units=[dict(id='u0',page=1,zh=pair['zh'],note=pair['explanation'])],overview={'lead':pair['gist']}))
        jobs.shutdown(recover=True);jobs.startup(recover=True);jobs.schedule()
        row=until(lambda x:x['state']=='done',12)
        assert row['done']==1 and row['tokens']==31
        # The commit precedes the scheduler's finally block. Do not reuse the
        # same PID for the out-of-order fixture until that worker has left.
        until(lambda _row:pid not in jobs.ACTIVE,6)
        with w.db() as c:
            for table in ('study_recovery','study_streams','study_parts','study_drafts'):
                assert not c.execute('SELECT 1 FROM '+table+' WHERE pid=?',(pid,)).fetchone()
        # Page 20 can be in flight although only 15 pages have passed. A truncated earlier
        # response may have only a stream, another may have no bytes to checkpoint.
        with w.db() as c:
            c.execute('DELETE FROM study_pages WHERE pid=?',(pid,))
            c.execute("UPDATE study_jobs SET mode='study',state='running',done=15,total=20 WHERE pid=?",(pid,))
            pages=[*range(1,13),17,18,19]
            c.executemany('INSERT INTO study_pages VALUES(?,?,?)',[(pid,n,w.enc({'summary':str(n)})) for n in pages])
            for n in [14,20]:c.execute('INSERT INTO study_streams VALUES(?,?,?,?,?,?,?,?)',(*key,n,0,'',partial,w.stamp()))
            job=dict(c.execute('SELECT * FROM study_jobs WHERE pid=?',(pid,)).fetchone())
        worker=jobs.Worker(job);jobs.ACTIVE[pid]=worker
        try:
            worker.activity=(time.monotonic(),'test',20)
            v=jobs.snapshot(pid,preview=True)['items'][0]
            assert (v['done'],v['total'],v['current_page'],v['review_pages'],v['remaining'])==(15,20,20,[13,14,15,16],0)
            assert 'preview' not in v
            worker.summary='new'
            assert jobs.snapshot(pid,preview=True)['items'][0]['preview']==dict(page=20,text='new',draft=True)
            worker.summary='';worker.activity=(time.monotonic(),'test',14)
            with w.db() as c:c.execute('INSERT INTO study_pages VALUES(?,?,?)',(pid,20,w.enc({'summary':'20'})))
            v=jobs.snapshot(pid,preview=True)['items'][0]
            assert v['done']==16 and v['revisiting'] and v['review_pages']==[13,15,16] and 'preview' not in v
            with w.db() as c:
                c.execute('INSERT INTO study_pages VALUES(?,?,?)',(pid,14,w.enc({'summary':'14'})))
                c.execute("UPDATE study_jobs SET state='paused',done=17 WHERE pid=?",(pid,))
            v=jobs.snapshot(pid,preview=True)['items'][0];assert v['preview']['page']==14 and v['review_pages']==[13,15,16]
        finally:jobs.ACTIVE.pop(pid,None)
        print('PASS: progress counts, interrupted gaps, latest accepted page, current summary and out-of-order repair')
        jobs.shutdown()
        print('PASS: two stream interruptions, usage deduplication, backoff, pause, restart, timer and unattended recovery')


if __name__=='__main__':run()
