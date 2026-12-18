"""Two real local libraries, encrypted transfer, cancellation and divergent note recovery."""
import sys,os,tempfile,threading,time,secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def check(tmp):
    os.environ['LOCALAPPDATA']=str(tmp/'account')
    os.environ['PAPERSTUDIO_DATA_DIR']=str(tmp/'A')
    import pymupdf
    from paperstudio import core,storage,workspace as w,replica,jobs,imports
    a=tmp/'A';b=tmp/'B';vault=tmp/'exchange'
    assert core.DATA==a
    def select(folder):
        # Both data roots are private to this test process.
        core.DATA=folder;core.LIB=folder/'library';w.HOME=folder/'workspace'
        jobs.startup()
    password=secrets.token_urlsafe(27)
    def op(name,**kw):
        return replica.handle(dict(action=name,path=str(vault),password=password)|kw)
    select(a)
    for name in ['paper','secret','standalone','shared']:
        pdf=tmp/(name+'.pdf')
        with pymupdf.open() as doc:
            doc.new_page().insert_text((41,42),name+' LOCAL-ORIGINAL');doc.save(pdf)
        core.ingest(pdf,name,restricted=name=='secret',standalone=name=='standalone')
    p=core.archive('paper')
    (p/'assets/large.txt').write_bytes(os.urandom(5*1024**2))
    (p/'published').mkdir()
    (p/'published/reader.html').write_text('NONCONFIDENTIAL')
    (p/'published/course.pptx').write_bytes(b'LOCAL SERIALIZED DECK')
    (p/'published/analysis.json').write_bytes((p/'paper.json').read_bytes())
    (p/'published/conversations.json').write_bytes(b'DO-NOT-EXPORT')
    (w.HOME/'conversations').mkdir();(w.HOME/'conversations/secret.txt').write_text('PRIVATE')
    sf=tmp/'shared.pdf'
    e=imports._file(imports._entry('zotero','group','known','group material',shared=True),sf,{})
    imports._persist(e,sf,threading.Event())
    assert imports.is_shared('shared')
    extra=tmp/'local.md';extra.write_text('independent resource',encoding='utf8')
    imports._persist(imports._file(imports._entry('local','own','md','Local document',folders=[['Research']]),extra,{}),extra,threading.Event())
    imports._persist(imports._entry('extension','private','one','Metadata only',doi='10.example/123',folders=[['Research']]),None,threading.Event())
    imports._persist(imports._entry('zotero','own','note-id','Independent note',folders=[['Fieldwork']],notes=[dict(note='Private notebook content')]),None,threading.Event())
    imports._persist(imports._entry('zotero','group','shared-note','Shared note',folders=[['Team']],shared=True,notes=[dict(note='Shared content')]),None,threading.Event())
    imports._persist(imports._entry('zotero','group','associated','Associated note',parent='known',folders=[['Team']],shared=True,notes=[dict(note='Associated content')]),None,threading.Event())
    def note(s,revision=0):
        w.save_record(dict(paper='paper',kind='note',id='n1',value={'id':'n1','body':s,'anchor':'u0'},rev=revision))
    note('BASE')
    w.save_record(dict(paper='paper',kind='last',id='read',value=dict(anchor='u0')))
    w.save_record(dict(paper='paper',kind='settings',id='ignore',value=dict(secret='NEVER-SYNC')))
    with w.db() as c:c.execute('INSERT INTO study_memory VALUES(?,?,?)',('paper',core.read(p/'ingestion.json')['sha256'],'RESEARCH SUMMARY'))
    assert op('preview')['remote']==0 and not vault.exists()
    r=op('push');assert r['remote']==1 and r['skipped']==3,r
    assert b'RESEARCH SUMMARY' not in (vault/'vault.psv').read_bytes()
    assert op('push')['bytes']==0
    try:op('pull',password='wrong-and-rejected')
    except ValueError:pass
    else:raise AssertionError('wrong password accepted')
    select(b)
    r=op('pull');q=core.archive('paper')
    assert r['added']==1 and not (core.LIB/'secret').exists() and not (core.LIB/'standalone').exists()
    assert not (core.LIB/'shared').exists() and not (w.HOME/'conversations').exists()
    assert not (q/'published/conversations.json').exists()
    restored=imports.handle({'action':'documents'})['items']
    assert r['materials_added']==3 and len(restored)==3,r
    assert any(e['notes'] and e['notes'][0]['note']=='Private notebook content' for e in restored)
    record=next(e for e in restored if e['name']=='local.md')
    assert imports.attachment(record['id'])[0].read_bytes()==extra.read_bytes()
    assert core.digest(p/'source.pdf')==core.digest(q/'source.pdf')
    assert jobs.memory('paper')=='RESEARCH SUMMARY' and len(w.records('paper'))==2
    assert op('pull')['records']==0
    note('VERSION B',1);op('push')
    select(a);note('VERSION A',1)
    r=op('pull');assert r['conflicts']>=1,r
    assert {'VERSION A','VERSION B'}<={v['value'].get('body') for v in w.records('paper')}
    assert not op('pull')['conflicts']
    (p/'assets/extra.txt').write_bytes(os.urandom(8*1024**2))
    replies=[]
    thread=threading.Thread(target=lambda:replies.append(op('push')));thread.start()
    while thread.is_alive() and not replica.GUARD.locked():time.sleep(.001)
    time.sleep(.025);op('cancel');thread.join()
    assert replies and replies[0]['canceled'],replies
    assert op('push')['files']==1
    select(b);assert op('pull')['files']==1
    assert core.digest(q/'assets/extra.txt')==core.digest(p/'assets/extra.txt')
    select(a)
    assert op('push',include_shared=True)['remote']==2
    select(b)
    assert not op('pull')['added'] and not (core.LIB/'shared').exists()
    assert op('pull',include_shared=True)['added']==1 and imports.is_shared('shared')
    assert any(e['title']=='Shared note' for e in imports.handle({'action':'documents'})['items'])
    select(a)
    w.flags('shared',True)
    assert op('push')['remote']==1
    assert not any(e.get('metadata',{}).get('title')=='Associated note' for e in replica.LocalVault(vault,password).head()['materials'].values())
    store=replica.LocalVault(vault,password)
    obj=store._object(store.head()['papers']['paper']['files']['source.pdf']['parts'][0])
    raw=obj.read_bytes();obj.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
    try:op('pull')
    except ValueError:pass
    else:raise AssertionError('altered block accepted')
    print('PASS: full copy, incremental deduplication, conflict protection, device progress, privacy exclusions, cancellation, resume, integrity and bad password.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='studio-replica-v3-') as name:check(Path(name))
