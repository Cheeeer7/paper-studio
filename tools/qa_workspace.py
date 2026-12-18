"""Offline integration tests with synthetic PDF editions and a temporary account."""
from pathlib import Path
import sys, tempfile, json, zipfile, io, threading, time, subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fixture_public import isolated, pair, IDS

def checks():
    from paperstudio import workspace as w, core, lookup, delivery, gateway, sources,validation
    from paperstudio.research import draft
    from pptx import Presentation
    pid,other=IDS
    assert w.HOME==core.DATA/'workspace'
    doc=Presentation();doc.slides.add_slide(doc.slide_layouts[6]);buf=io.BytesIO();doc.save(buf)
    private_ppt=delivery.deck(buf.getvalue(),True)
    w.flags(pid,True)
    assert [p['id'] for p in core.list_papers()]==[other]
    for fn in [lambda:draft(pid),lambda:core.page(pid,1),lambda:gateway.context({'paper':pid,'scope':'all','query':'ridgeprobe08'}),lambda:delivery.export_bytes(pid,'html'),lambda:lookup.search('ridgeprobe08',pid)]:
        try:fn()
        except PermissionError:pass
        else:raise AssertionError('private document was available')
    assert not any(r['paper']==pid for r in lookup.search('ridgeprobe08')['items'])
    assert any(r['paper']==pid for r in lookup.search('ridgeprobe08',human=True)['items'])
    assert all(x['paper']!=pid for x in gateway.context({'paper':other,'scope':'all','query':'稳定地形'}))
    with w.db() as c:assert not c.execute('select count(*) from vec where pid=?',(pid,)).fetchone()[0]
    b,_=delivery.export_bytes(pid,'html',True)
    assert b"connect-src 'none'" in b and b'api.openai.com' not in b
    (w.HOME/'restricted-copy.html').write_bytes(b)
    with zipfile.ZipFile(io.BytesIO(private_ppt)) as z:
        assert '秘'.encode() in z.read('ppt/slides/slide1.xml')
        assert not any(b'TargetMode="External"' in z.read(n) for n in z.namelist() if n.endswith('.rels'))
    assert not w.records()
    a={'paper':other,'kind':'note','id':'race','value':{'id':'race','anchor':'u0','source':'个人笔记','time':1,'tags':[],'refs':[],'body':'A'}}
    one=w.save_record(a);two=w.save_record(dict(a,value={**a['value'],'body':'B'}))
    assert two.get('kept') and len(w.records())==2
    with w.db() as c:name=w.backup(c,True)
    w.save_record(dict(one,deleted=True))
    assert w.restore(name)['applied']==False
    assert w.restore(name,True)['applied']
    assert len([x for x in w.records() if not x['deleted']])==2 and w.private(pid)
    d=core.read(core.LIB/other/'paper.json')
    for name,change in [
            ('翻译',lambda d:d['units'][4].update(zh='')),
            ('总览',lambda d:d['overview'].update(metrics=[dict(value='25%',sources=['u999'])])),
            ('表头',lambda d:d['assets'][0]['rows'][0].pop()),
            ('数字绑定',lambda d:d.update(bindings=[dict(path=['units','u4','zh'],values=['99.42%'])])),
            ('前置循环',lambda d:d['terms'][0].update(requires=['GRID']))]:
        mod=json.loads(json.dumps(d));change(mod);core.save(core.LIB/other/'paper.json',mod);assert not validation.inspect(other)['ok'],name
    core.save(core.LIB/other/'paper.json',d)
    text=sources.import_text(text='Rain gauge observations. Reported results.',title='Test abstract')
    assert core.page(text['id'],1)['image'] is None
    detached=sources.import_text(text='Standalone abstract.',title='Detached',standalone=True)
    assert detached['id'] not in {p['id'] for p in w.catalog(True)}
    assert not lookup.search('Standalone abstract',human=True,semantic=False)['items']
    print('PASS · access control, secret offline export, PPT, stale edits, backup/restore, numeric and terminology negative tests',flush=True)
def main():
    from fixture_public import ROOT as original
    import uvicorn,socket
    with tempfile.TemporaryDirectory(prefix='ps-public-workspace-') as tmp:
        base=isolated(Path(tmp));pair(base)
        from paperstudio import workspace as w, core, webapp
        checks()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        assert port!=8765
        webapp.app.state.host='127.0.0.1:'+str(port)
        srv=uvicorn.Server(uvicorn.Config(webapp.app,host='127.0.0.1',port=port,log_level='warning',access_log=False))
        thread=threading.Thread(target=srv.run,daemon=True);thread.start()
        try:
            for i in range(100):
                if srv.started:break
                time.sleep(.05)
            assert srv.started
            subprocess.run(['node',str(original/'tools/qa_workspace.cjs'),'http://'+webapp.app.state.host,str(w.HOME/'restricted-copy.html')],check=True,cwd=original,timeout=135)
        finally:srv.should_exit=True;thread.join(timeout=10)
if __name__=='__main__':main()
