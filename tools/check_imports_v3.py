"""Exercise genuine local disk imports in a separate profile. No remote sources or user library."""
import os,sys,time,tempfile,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main(base):
    os.environ['PAPERSTUDIO_DATA_DIR']=str(base/'managed')
    os.environ['LOCALAPPDATA']=str(base/'account')
    from paperstudio import imports as service,core,workspace as w,extensions
    import pymupdf
    assert core.LIB==base/'managed'/'library'
    def api(action,**d):return service.handle(dict(d,action=action))
    def wait(run):
        until=time.monotonic()+120
        while service.ACTIVE and time.monotonic()<until:time.sleep(.03)
        assert not service.ACTIVE
        return api('report',id=run)['items'][0]
    def scan(paths):return api('scan',source='local',paths=[str(p) for p in paths])
    extensions.handle(dict(action='safe',value=True))
    for connector in ('zotero','ima'):
        try:service._supported(connector)
        except ValueError:pass
        else:raise AssertionError('safe mode must block source access')
    extensions.handle(dict(action='safe',value=False))
    def complete(x,selected=None):
        run=api('start',id=x['id'],selected=selected if selected is not None else list(range(x['total'])))['id']
        return wait(run)
    folder=base/'资料来源';(folder/'专题甲').mkdir(parents=True)
    file=folder/'水体土地利用.pdf'
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((28,20),'Year round study');pdf.save(file)
    shutil.copyfile(file,folder/'专题甲'/'另一名称.pdf')
    text=folder/'讨论.md';text.write_text('Interannual variability',encoding='utf8')
    binary=folder/'other.ini';binary.write_text('excluded')
    x=scan([folder])
    assert x['total']==3 and not list(core.LIB.glob('*/source.pdf'))
    res=complete(x)
    assert res['counts']=={'saved':2,'reused':1},res
    records=api('documents')['items'];assert len(records)==3
    assert api('preview-file',id=next(x['id'] for x in records if x.get('name')=='讨论.md'))['text']=='Interannual variability'
    pdfs=[d for d in records if d['paper']];assert len(pdfs)==2 and len({d['paper'] for d in pdfs})==1
    assert len({d['family'] for d in pdfs})==1
    pid=pdfs[0]['paper'];p=core.archive(pid)
    assert not list((p/'pages').iterdir()) and not (p/'published').exists()
    assert core.digest(p/'source.pdf')==core.digest(file)
    assert module_file_hash(service,pdfs[1])==core.digest(file)
    assert len(service.exports_for_sync(pid))==2
    seen={}
    assert core.ingest(file,known_hashes=seen)['reused']
    assert core.digest(file) in seen
    standalone=base/'independent.pdf'
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((28,20),'Independent file');pdf.save(standalone)
    core.ingest(standalone,standalone=True)
    try:core.ingest(standalone,known_hashes=seen)
    except PermissionError:pass
    else:raise AssertionError('standalone reused by public import')
    assert not service.import_sync_metadata(pid,service.exports_for_sync(pid))
    assert complete(scan([folder]))['counts']=={'reused':3}
    assert all(v['change']=='known' for v in scan([folder])['items'])
    text.write_text('Revised text',encoding='utf8');x=scan([folder]);assert sum(v['change']=='changed' for v in x['items'])==1
    assert complete(x)['counts']=={'saved':1,'reused':2}
    assert len(api('documents')['items'])==4
    text.unlink();complete(scan([folder]))
    assert sum(v['removed'] for v in api('documents')['items'])==2
    result=complete(api('extension',name='测试文献',items=[dict(title='Writing',doi='10.1/abc',authors='N.',year=2010)]))
    assert result['counts']=={'metadata':1}
    w.flags(pid,True);assert not api('documents',paper=pid)['items']
    try:core.ingest(file,known_hashes=seen)
    except PermissionError:pass
    else:raise AssertionError('cached public paper escaped subsequent privacy restriction')
    try:service.attachment(pdfs[0]['id'])
    except PermissionError:pass
    else:raise AssertionError('private attachment served')
    assert all(r.get('state')=='denied' for r in scan([folder])['items'])
    w.flags(pid,False)
    pause=base/'批量';pause.mkdir()
    for n in range(35):(pause/f'{n}.txt').write_text('record-'+str(n))
    s=scan([pause]);run=api('start',id=s['id'],selected=list(range(s['total'])))['id']
    api('pause',id=run);item=wait(run);assert item['state']=='paused'
    api('resume',id=run);item=wait(run);assert item['state']=='done' and item['done']==35
    pending=base/'aborted.txt';pending.write_text('retry');s=scan([pending]);pending.unlink()
    first=complete(s);assert first['counts']['missing']==1
    pending.write_text('retry');api('retry',id=s['id']);assert wait(s['id'])['counts']=={'saved':1}
    print('PASS: independent profile, preview without copies, lazy PDF, SHA-256, folder tree, deduplication, versions, incremental source removal, manifests, access control, pause/resume, retry.')
def module_file_hash(module,d):
    path,name=module.attachment(d['id'])
    assert name==d['name']
    return module.core.digest(path)

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='paper-v3-import-') as tmp:main(Path(tmp))
