from pathlib import Path
import sys,os,time,tempfile,json,subprocess,hashlib,ast,uuid,threading
BASE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
for file in (BASE/'paperstudio').glob('*.py'):ast.parse(file.read_text('utf-8-sig'))
for name in 'desk settings imports home organizer teaching controls jobs lab reading atlas docview optimize'.split():subprocess.run(['node','--check',BASE/'static'/(name+'.js')],check=True)
with tempfile.TemporaryDirectory(dir=BASE/'.qa') as td:
    tmp=Path(td);os.environ.update(PAPERSTUDIO_DATA_DIR=str(tmp/'empty'),LOCALAPPDATA=str(tmp/'account'),CODEX_HOME=str(tmp/'codex'))
    from paperstudio import workspace as w, core,organizer as org, teaching as teach, imports,developer,webapp,notebook,jobs,atlas
    assert core.DATA==tmp/'empty';jobs.startup();assert w.catalog(True)==[]
    try:
        f=tmp/'书签.md';f.write_text('# 水果\n葡萄和梨。','utf8');entry=imports.accept_upload(f,f.name)
        assert len(org.auxiliaries('葡萄'))==1
        duplicate=imports.accept_upload(f,'我的书签.md');assert duplicate['key']==entry['key'] and len(org.auxiliaries())==1
        def folder(action,**kw):return org.folders(dict(action=action,kind='files',**kw))
        a=folder('create',name='清单')['id'];b=folder('create',name='十二月',parent=a)['id'];ids=[entry['key']]
        for fid in (a,b):folder('add',id=fid,items=ids)
        assert len(folder('list')['links'])==2 and not developer.v2read('folders',{})['items']
        try:folder('move',id=a,parent=b)
        except ValueError:pass
        else:raise AssertionError('cycle allowed')
        folder('delete',id=a);assert folder('list')['items'][0]['parent']=='' and len(folder('list')['links'])==1
        assert imports.attachment(entry['id'])[0].read_bytes()==f.read_bytes()
        print('PASS: document-only import, content dedup, local index, multi-folder assignment, cycle refusal and safe delete')
        v=teach.rules({'action':'read'});new=teach.rules(dict(action='save',revision=v['revision'],text='# 测试规则\n仅展示单位'))
        assert new['history'] and '仅展示单位' in teach.instructions('ask');assert '仅展示单位' not in str(developer.v2read('teaching-rules',{}))
        try:teach.rules(dict(action='save',revision=v['revision'],text='覆盖'))
        except ValueError:pass
        else:raise AssertionError('lost update')
        assert teach.rules(dict(action='reset',revision=new['revision']))['text']==teach.DEFAULT
        for code in ('print(1)\n'*31,'import os','while True: pass'):
            try:teach._validate(code)
            except ValueError:pass
            else:raise AssertionError('oversized cell')
        try:teach.experiment(dict(action='run',local=True,code='print(1)'))
        except PermissionError:pass
        else:raise AssertionError('unconfirmed run')
        assert not teach.experiment(dict(action='cached',file=entry['id'],code='print(1)'))['cached']
        print('PASS: AGENTS.md preferences, conflict protection/history, private rules not exposed, no automatic execution')
        batch=[{'name':'control.pdf'},{'name':'notes.txt'},{'name':'other.pdf'}]
        try:imports._modes(batch,[0,1,2],{})
        except ValueError:pass
        else:raise AssertionError('missing mode')
        selected=imports._modes(batch,[0,1,2],{'mode':'study','documents':[2],'story_map':True});assert selected[0]['story_map'] and not selected[1]['processing'] and not selected[2]['story_map']
        assert set(['experiments','topics','concept-graph','story-map','teaching-rules','storage-audit','folders']) <= {k[1:] for k in developer.schema_v2()['paths']}
        assert developer.v2read('storage-audit',{})['documents']==0;assert not developer.v2read('topics',{})['items'];print('PASS: mode and map flags, scope, redacted v2 API')
        py,pkgs=notebook.runtime();worker=(BASE/'paperstudio/topic_worker.py').read_text('utf8');groups=['apples orchard blossom','parabola tangent graph','kitchen recipe bread','bus metro tram','piano guitar strings']
        rows={f'obj-{n}':[{k:k for k in groups[n%5].split()},groups[n%5]+f' entry{n}',[],[],groups[n%5].split()] for n in range(1200)}
        start=time.monotonic();out=subprocess.run([py,'-I','-B','-X','utf8','-c',worker,pkgs],input=json.dumps([rows,{}]).encode(),capture_output=True,timeout=140)
        if out.returncode:raise ValueError(out.stderr.decode('utf8','replace')[-1000:]);
        ans=json.loads(out.stdout);assert len(ans['related'])==1200 and len(ans['items'])==5 and all(len(v['also'])<=2 for v in ans['related'].values());assert all(len({int(p.split('-')[1])%5 for p in v['papers']})==1 for v in ans['items']);print('TOPICS:',len(ans['items']),len(ans['related']),'of',len(rows),'items in',round(time.monotonic()-start,2),'seconds')
        rows['isolated']=[{},'xylophone',[],[],[]]
        retry=subprocess.run([py,'-I','-B','-X','utf8','-c',worker,pkgs],input=json.dumps([rows,ans]).encode(),capture_output=True,timeout=140,check=True)
        updated=json.loads(retry.stdout);assert updated['items']==ans['items'] and 'isolated' not in updated['related']
        from paperstudio import docview
        with w.db() as c:
            c.executescript(docview.SQL);c.execute("INSERT INTO docview_drafts VALUES('file',?,'暂存文字',12)",(entry['id'],));c.execute("INSERT INTO docview_notes VALUES('file',?,'abc','line=1','清单','水果',11)",(entry['id'],));c.execute("INSERT INTO docview_state VALUES('file',?,'{}',13)",(entry['id'],));c.commit();snap=w.backup(c,True)
            for table in ('docview_drafts','docview_notes','docview_state','shelves','ownership'):c.execute('DELETE FROM '+table)
        assert w.restore(snap,True)['applied']
        with w.db() as c:
            for table in ('docview_drafts','docview_notes','docview_state','shelves','ownership'):assert c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]==1
        print('PASS: stable topic ids, unrelated singleton omitted, restored folder memberships, reading position, note and draft')
    finally:jobs.shutdown()
