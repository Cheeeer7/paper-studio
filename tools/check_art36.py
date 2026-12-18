"""Offline acceptance: safe SVG export, role routing, bounded requests, one-shot migration.

Uses a fresh temporary library and current-user test vault. No network or AI calls.
"""
from pathlib import Path
import asyncio
import io
import json
import os
import secrets
import sys
import tempfile
import threading
import time


def refused(fn,*args,**kwargs):
    try:fn(*args,**kwargs)
    except (ValueError,PermissionError,FileNotFoundError):return
    raise AssertionError('unexpectedly accepted invalid input')


def until(test,seconds=4):
    deadline=time.monotonic()+seconds
    while not test():
        if time.monotonic()>deadline:raise AssertionError('operation did not finish in time')
        time.sleep(.015)


DRAW='''<svg viewBox="0 0 900 1200" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="dawn"><stop offset="0%" stop-color="#e52c18"/>
<stop offset="1" stop-color="#0233fc"/></linearGradient>
<clipPath id="crop"><rect x="0" y="0" width="450" height="1200"/></clipPath>
<rect id="shape" width="60" height="60" fill="#00ff00"/></defs>
<rect width="100%" height="100%" fill="url(#dawn)"/>
<rect y="200" width="900" height="400" clip-path="url(#crop)" fill="#eeccaa"/>
<g transform="translate(100 50)"><use href="#shape" x="30" y="0"/></g>
<path d="M0 1200V840Q300 357 800 925L900 1200Z" style="fill:#102838;opacity:.8"/>
</svg>'''


def run():
    with tempfile.TemporaryDirectory(prefix='ps-art36-') as name:
        root=Path(name);sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        os.environ.update(PAPERSTUDIO_DATA_DIR=str(root/'data'),LOCALAPPDATA=str(root/'profile'),CODEX_HOME=str(root/'cx'))
        from PIL import Image
        from paperstudio import providers as p, jackets, jacket_svg as svg, core, storage, jobs
        assert core.DATA==root/'data' and p.location().is_relative_to(root)
        assert storage.initialize();jobs.startup(recover=True)
        png,clean=svg.render('```svg\n'+DRAW+'\n```')
        assert svg.sanitize(clean.decode())==clean
        with Image.open(io.BytesIO(png)) as image:
            assert image.size==(900,1200)
            assert image.getpixel((10,20))[0]>205 and image.getpixel((870,20))[2]>210
            assert image.getpixel((300,300))[:3]==(238,204,170)
            assert image.getpixel((670,300))[:3]!=(238,204,170)
            assert image.getpixel((150,75))[:3]==(0,255,0)
        assert svg.render(DRAW[:-6])[1]==clean
        namespace='http://www.w3.org/2000/svg'
        assert svg.render(DRAW.replace(' xmlns="'+namespace+'"',''))[1]==clean
        for alias in ('https://www.w3.org/2000/svg','http://www.w3.org/2000/svg/','[redacted]','[REDACTED_URL]'):
            relay=DRAW.replace(namespace,alias)
            assert svg.render(relay)[1]==clean
            for bad in ('<script/>','<g xmlns="urn:x"/>','<path onclick="start()"/>',
                        '<use href="https://example.org/a"/>','<foreignObject/>'):
                refused(svg.sanitize,relay.replace('</svg>',bad+'</svg>'))
        refused(svg.sanitize,DRAW.replace(namespace,'urn:unknown'))
        refused(svg.sanitize,DRAW.replace(namespace,'https://example.org/2000/svg'))
        print('PASS: host-owned SVG namespace, relay variants and strict child/reference checks')
        for bad in ['<script/>','<g onload="x"/>','<rect style="fill:url(https://example.org/a)"/>',
                    '<use href="file:///c:/bad"/>','<use href="#bad"/>','<g id="a"><use href="#a"/></g>',
                    '<foreignObject/>','<image href="data:unknown"/>','<g xmlns="urn:x"/>',
                    '<polygon points="1e100 10 5 5" />','<g transform="scale(1e8000)"/>',
                    '<rect style="background:blue"/>','<filter/>','<animate/>','<use href="javascript:noop"/>',
                    '<g fill="url(#crop)"/>','<g id="dawn"/>','<g clip-path="url(#shape)"/>']:
            refused(svg.sanitize,DRAW.replace('</svg>',bad+'</svg>'))
        refused(svg.sanitize,'<!DOCTYPE svg>'+DRAW);refused(svg.render,'<svg><rect width="1" height="1"/></svg>')
        print('PASS: no network; gradient, clipping, reuse, transform, sanitizer, viewport and blank-art checks')
        rejected={'error':{'code':'unsupported_parameter','param':'reasoning.effort'}}
        assert p._effort_rejected(json.dumps(rejected))
        assert not p._effort_rejected(json.dumps({**rejected,'usage':{'total_tokens':4}}))
        assert not p._effort_rejected(json.dumps({**rejected,'output':['part']}))
        assert not p._effort_rejected('{"error":{"code":"server_error"}}')
        from paperstudio import jacket_draw
        for raw in ('','no SVG returned','<svg><script/></svg>'):
            refused(jacket_draw._repair,raw,'invalid',None,threading.Event(),{})
        print('PASS: rejected reasoning option is distinct from partial, metered and failed responses')
        token=secrets.token_urlsafe(34);form=dict(action='save',name='QA',url='https://example.org',key=token,model='A',effort='low',activate=True)
        a=p.handle(form)['active'];p.handle(dict(form,name='QA-B',model='B',activate=False));b=p.handle({})['items'][-1]['id']
        route=p.model_routing({});assert route['mode']=='single' and token not in json.dumps(route)
        assert not p.role_binding() and p.role_profile('lead')['effort']=='xhigh' and p.role_profile('helper')['effort']=='medium'
        cfg={'mode':'dual','action':'set','roles':{'lead':{'id':a},'helper':{'id':b,'effort':'auto'}},'revision':route['revision']}
        p.model_routing(cfg);assert p.role_profile('helper')['model']=='B' and p.role_profile('review')['id']==a and p.role_binding()
        refused(p.model_routing,cfg)
        cfg['revision']=p.model_routing({})['revision'];cfg['mode']='custom';cfg['roles']['review']={'id':b,'effort':'high'}
        p.model_routing(cfg);assert p.role_profile('review')['model']=='B' and p.role_profile('review')['effort']=='high'
        assert p.active_profile(a,p.current()['revision'])['effort']=='low'
        p.handle({'action':'delete','id':b});refused(p.role_profile,'helper');assert p.model_routing({})['missing']==['helper','review']
        p.model_routing({'action':'reset'});assert p.role_profile('review')['id']==a
        assert token.encode() not in p.location().read_bytes();print('PASS: three routing modes, active chat independence, conflicts and deleted providers')
        p.set_request_limit(1);order=[];stop=threading.Event()
        def wait(lane):
            try:
                with p.request_slot(stop if lane=='cancel' else None,purpose=lane):order.append(lane)
            except InterruptedError:pass
        with p.request_slot():
            threads=[]
            for i,lane in enumerate(['cover','study','ask','cancel']):
                t=threading.Thread(target=wait,args=(lane,));t.start();threads.append(t);until(lambda:p.request_status()['queued']==i+1)
            stop.set();until(lambda:p.request_status()['queued']==3)
        for t in threads:t.join(2)
        assert order==['ask','study','cover'] and not p.request_status()['active']
        async def try_cancel():
            async with p.async_request_slot():
                async def other():
                    async with p.async_request_slot():raise AssertionError('wrong limit')
                task=asyncio.create_task(other());await asyncio.sleep(.075);task.cancel()
                try:await task
                except asyncio.CancelledError:pass
        asyncio.run(try_cancel());assert p.request_status()['queued']==p.request_status()['active']==0
        p.set_request_limit(4)
        try:
            with p.request_slot():raise ValueError('HTTP 429')
        except ValueError:pass
        assert p.request_status()['capacity']==3
        print('PASS: user priority, async cancellation, no leaked slots, adaptive reduction')
        pid='art360';folder=core.LIB/pid;pub=folder/'published';pub.mkdir(parents=True)
        source='9'*64;core.save(folder/'ingestion.json',dict(id=pid,sha256=source,page_count=1))
        core.save(pub/'analysis.json',dict(id=pid,source_sha256=source,title='Glaciers',overview={'lead':'Before and after.'}))
        (pub/'reader.html').write_text('<title>QA</title>','utf8');folder,art,_=jackets._paper(pid);art.mkdir()
        jackets._record(art,source,'failed','previous timeout')
        assert not jackets.resume_failed()
        assert jackets.authorize_retry36([pid,pid])['queued']==1
        assert pid.encode() not in jackets._retry_path().read_bytes();assert not jackets.authorize_retry36([pid])['registered']
        # A manual selection made between upgrade and launch overrides the pending retry.
        item=dict(kind='ai',key=__import__('hashlib').sha256(clean).hexdigest()[:32],x=50,y=50,medium='vector')
        status=jackets._commit(pid,art,source,item,jackets._webp(jackets.decoded(png)),clean)
        assert status['kind']=='ai' and status['svg']
        assert not jackets._claim_retry(jackets._retry_path())
        assert not jackets._read_retry(jackets._retry_path())['claimed']
        assert not jackets.authorize_retry36([pid])['registered']
        assert not jackets._claim_retry(jackets._retry_path())
        args={'paper':pid,'action':'svg','version':status['version']}
        assert jackets.handle(args)['svg']==clean.decode()
        for wide,size in [(True,(1440,480)),(False,(480,640))]:
            with Image.open(io.BytesIO(jackets.image_bytes(pid,wide))) as image:assert image.size==size
        file=art/(item['key']+'.svg');file.write_bytes(b'changed');refused(jackets.handle,args);file.write_bytes(clean)
        from paperstudio import replica
        source_bytes=b'Vector restoration check.'
        (folder/'source.txt').write_bytes(source_bytes)
        core.save(folder/'ingestion.json',dict(id=pid,sha256=source,source_type='abstract',stored_sha256=replica._hash(source_bytes),page_count=1))
        core.save(folder/'paper.json',dict(id=pid,source_sha256=source))
        vault=replica.LocalVault(root/'vault',secrets.token_urlsafe(24));report=dict(bytes=0,files=0)
        files=replica._put_files(vault,folder,report);rel='jackets/'+file.name
        assert rel in files and 'jackets/progress.json' not in files
        stage=root/'restore';stage.mkdir();replica._restore_files(vault,stage,pid,dict(files=files,sha=source))
        assert (stage/rel).read_bytes()==clean
        file.write_text('<svg><script/></svg>','utf8');refused(replica._put_files,vault,folder,report);file.write_bytes(clean)
        extra='jackets/'+('0'*32)+'.svg';stage=root/'bad-restore';stage.mkdir()
        refused(replica._restore_files,vault,stage,pid,dict(files={**files,extra:files[rel]},sha=source))
        assert not replica._valid('jackets/cover-retry-36.json') and not replica._valid('jackets/../a.svg')
        (folder/'.restricted').touch();refused(jackets.handle,args)
        assert pid not in replica._scan(True)[0]
        print('PASS: encrypted vault SVG round trip, orphan rejection, digest mismatch, private exclusion')
        jobs.shutdown();print('PASS: one-shot migration, manual precedence, vector source, sizes, safe export and privacy')


if __name__=='__main__':run()
