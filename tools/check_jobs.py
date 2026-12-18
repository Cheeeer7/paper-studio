"""Concurrent reuse, pausing and restart on two synthetic publications; never calls an AI service."""
import sys,time,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fixture_public import isolated, pair

def check():
    with tempfile.TemporaryDirectory(prefix='ps-qa-jobs-') as tmp:
        root=isolated(Path(tmp))
        from paperstudio import core, jobs, workspace as w
        names=pair(root)
        jobs.startup()
        jobs.action(dict(action='limit',limit=2))
        with w.GUARD:
            res=jobs.action(dict(action='start',papers=names,mode='reuse'))
            assert all(x['state']=='running' for x in res['items']) and len(jobs.ACTIVE)==2
            print('同时运行',list(jobs.ACTIVE),flush=True)
            jobs.action(dict(action='pause',papers=names[:1]))
            assert any(r['state']=='paused' for r in jobs.snapshot()['items'])
        until=time.time()+60
        while time.time()<until:
            res=jobs.snapshot()
            if not jobs.ACTIVE:
                if any(r['state']=='paused' for r in res['items']):
                    jobs.shutdown()
                    jobs.startup()
                    assert jobs.LIMIT==2
                    jobs.action(dict(action='resume',papers=names[:1]))
                    continue
                break
            time.sleep(.1)
        assert not jobs.ACTIVE and len(res['items'])==2
        for row in res['items']:
            print(row['pid'],row['done'],row['state'],row['tokens'],row['stage'][:65],flush=True)
        assert all(x['state']=='done' for x in res['items'])
        for pid in names:
            result=jobs.results(pid)
            assert result['memory'] and len(result['pages'])==core.read(core.LIB/pid/'ingestion.json')['page_count']
            assert not any('memory' in pg for pg in result['pages'])
        assert jobs.memory(names[0])!=jobs.memory(names[1])
        (core.LIB/names[0]/'.restricted').touch()
        jobs.restrict(names[0])
        assert not jobs.memory(names[0]) and len(jobs.snapshot()['items'])==1
        try: jobs.action(dict(action='start',papers=names))
        except PermissionError: pass
        else: raise AssertionError('privacy')
        jobs.action(dict(action='cancel',papers=names[1:]))
        assert not jobs.snapshot()['items']
        jobs.shutdown()
        print('PASS: independent jobs, persisted results, privacy and cancellation')
if __name__=='__main__': check()
