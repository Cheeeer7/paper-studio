const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright'),path=require('path'),fs=require('fs'),cp=require('child_process'),assert=require('assert');
(async()=>{
 const base=path.resolve(process.env.PS_TEST_ROOT||path.resolve(__dirname,'..')),qa=path.resolve(__dirname,'../.qa'),dir=fs.mkdtempSync(path.join(qa,'color33-')),env={...process.env,PAPERSTUDIO_DATA_DIR:path.join(dir,'empty'),LOCALAPPDATA:path.join(dir,'profile'),CODEX_HOME:path.join(dir,'isolated-codex')};
 const src=path.join(dir,'synthetic.pdf');env.PS_CHECK_PDF=src;env.PS_CHECK_DIR=dir;console.log('QA',dir);fs.mkdirSync(env.CODEX_HOME,{recursive:true});let browser;
 const server=cp.spawn(path.join(base,'.venv/Scripts/python.exe'),['-B','-X','utf8','-c',`from paperstudio import webapp,core
from pathlib import Path
import sys,socket
p=Path(sys.argv[1]);assert core.DATA==p/'empty'
import os,pymupdf as fitz,json
from paperstudio import storage,workspace as w,organizer as org,lookup,replica
assert storage.LOCAL.is_relative_to(p);assert not core.LIB.exists();core.save(storage.CONFIG,{**storage._settings(),'keep_original':True})
f=Path(os.environ['PS_CHECK_PDF']);assert f.parent==p
from PIL import Image,ImageDraw
art=Image.new('RGB',(960,640),'#c4dfdb');canvas=ImageDraw.Draw(art)
for i in range(12):canvas.line([(0,110+i*34),(400,45+i*34),(640,195+i*34),(960,88+i*34)],fill='#327573',width=7)
art.save(p/'pattern.png')
with fitz.open() as sample:
 sample.set_metadata({'title':'Synthetic displacement experiment'})
 for i in range(20):
  page=sample.new_page(width=600,height=860);page.insert_text((52,70),'Synthetic displacement experiment: PAGE %d'%(i+1),fontsize=20);page.insert_text((52,110),'GRACE | Offline layout fixture; not a scientific observation.')
  page.insert_image(fitz.Rect(52,170,545,480),filename=str(p/'pattern.png'));page.insert_text((52,515),'Illustration %d. Synthetic contours.'%(i+1))
 sample.save(f)
digest=core.digest(f);r=core.ingest(f,'synthetic-contours');assert core.ingest(f)['reused'] and core.digest(core.LIB/r['id']/'source.pdf')==digest
assert r['pages']==len(fitz.open(f))==20;index=lookup.index_source(r['id']);assert index['indexed']==20,index
hits=lookup.search('GRACE',r['id'],semantic=False)['items'];assert hits and all(x['paper']==r['id'] for x in hits)
with fitz.open() as doc:
 page=doc.new_page();page.insert_text((100,100),'Grocery list');doc.set_metadata({'title':'Grocery list'});doc.save(p/'list.pdf')
core.ingest(p/'list.pdf','grocery-control')
ids=['synthetic-contours','grocery-control'];toggle=lambda keys,n:org.folders(dict(action='color',items=keys,slot=n))
for n in (0,10,None,'1',True):
 try:toggle(ids,n)
 except ValueError:pass
 else:raise AssertionError('invalid color')
assert toggle(ids[:1],1)['enabled'];assert toggle(ids,1)['enabled'];assert not toggle(ids,1)['enabled'];assert toggle(ids,9)['enabled']
with w.db() as c:backup=w.backup(c,True)
assert not toggle(ids,9)['enabled'];assert w.restore(backup,True)['applied'];assert org.folders({})['colors']==dict.fromkeys(ids,256)
assert 'colors' not in org.folders({},human=False)
manifest={'papers':{k:{'sha':core.read(core.LIB/k/'ingestion.json')['sha256']} for k in ids}};assert replica._push_layout(manifest,False,'A');assert manifest['layout'][ids[0]]['colors']['9'][1]==1
with w.db() as c:c.execute('DELETE FROM paper_colors')
replica._pull_layout(manifest,False);assert org.folders({})['colors']==dict.fromkeys(ids,256);toggle(ids,9);replica._pull_layout(manifest,False);assert not org.folders({})['colors'];assert replica._push_layout(manifest,False,'B');assert manifest['layout'][ids[0]]['colors']['9'][1]==0
(p/'qa.json').write_text(json.dumps(dict(sha=digest,pages=index,hits=len(hits),title=w.catalog(True)[1]['title'] if w.catalog(True)[1]['id']==ids[0] else w.catalog(True)[0]['title'])))
with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
(p/'port').write_text(str(port));webapp.serve(core.ROOT,p,port)`,dir],{env,cwd:base,windowsHide:true});server.stderr.on('data',d=>console.log(d.toString().slice(-600)));
 const sleep=t=>new Promise(r=>setTimeout(r,t));
 try{
  for(let i=0;i<420&&!fs.existsSync(path.join(dir,'instance'));i++)await sleep(100);
  const origin='http://127.0.0.1:'+fs.readFileSync(path.join(dir,'port'),'utf8');browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const p=await browser.newPage({viewport:{width:1380,height:840}});p.setDefaultTimeout(14500);const errors=[];p.on('pageerror',e=>errors.push(e.message));p.on('dialog',d=>d.accept());
  const info=JSON.parse(fs.readFileSync(path.join(dir,'qa.json')));console.log('PASS copy/dedup, page indexing, keyword lookup, tag validation, snapshot and sync',info);
  const capture=async name=>p.screenshot({path:path.join(qa,'demo33',name+'.png')});const bad=[];p.on('request',r=>{if(!r.url().startsWith(origin+'/')&&!r.url().startsWith('data:')&&!r.url().startsWith('blob:'))bad.push('external '+r.url().split('/')[2]);if(/\/api\/(ask|models|job-action)/.test(r.url()))bad.push('model call')});p.on('response',r=>{if(r.status()>=400)bad.push(r.status()+' '+r.url())});
  const row=p.locator('.row[data-pid="synthetic-contours"]').first(),dots=row.locator('.paper-dot'),check=row.locator('.org-check'),other=p.locator('.row[data-pid="grocery-control"]').first();const wait=async n=>p.waitForFunction(n=>document.querySelectorAll('.row[data-pid="synthetic-contours"] .paper-dot').length===n,n);
  try{
   await p.goto(origin+'/desk');await p.locator('#welcome footer button').first().click();await row.waitFor();await row.locator('.book').click();assert(await check.isChecked());await p.keyboard.press('1');await wait(1);assert.equal(await dots.first().getAttribute('data-slot'),'1');
   for(const n of '23456789')await p.keyboard.press(n);await wait(9);assert.equal(new Set(await dots.evaluateAll(xs=>xs.map(x=>getComputedStyle(x).backgroundColor))).size,9);
   await p.keyboard.down('1');await p.keyboard.down('1');await p.keyboard.up('1');await wait(8);await p.waitForTimeout(140);assert.equal(await dots.count(),8);await p.keyboard.press('1');await wait(9);await p.keyboard.press('Shift+2');await p.keyboard.press('Control+3');await p.waitForTimeout(100);assert.equal(await dots.count(),9);
   await p.locator('#q').focus();await p.keyboard.press('2');assert.equal(await p.locator('#q').inputValue(),'2');await p.fill('#q','');await p.waitForTimeout(380);assert.equal(await dots.count(),9);await p.locator('#shelf-heading').click();await p.keyboard.press('Escape');await row.focus();await p.keyboard.press('Space');assert(await check.isChecked());
   await other.locator('.org-check').check();await p.keyboard.press('2');await other.locator('[data-slot="2"]').waitFor();await p.keyboard.press('2');await wait(8);assert.equal(await other.locator('.paper-dot').count(),0);await p.keyboard.press('Escape');await row.locator('.org-check').check();for(const n of '35678')await p.keyboard.press(n);await wait(3);console.log('PASS shortcuts, mixed selection, key repeat, all nine colors, input and modifiers');
   await p.locator('.color-tools [data-color="9"]').click();await wait(2);await p.keyboard.press('Escape');await p.locator('.color-filters [data-color="1"]').click();await p.waitForFunction(()=>document.querySelectorAll('#list .row').length===1);assert(await row.isVisible());await p.reload();await wait(2);await row.locator('.book').click();await capture('tags');
   await p.setViewportSize({width:390,height:840});await p.waitForTimeout(250);assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1&&document.querySelector('#shelf-inner').scrollWidth<=document.querySelector('#shelf-inner').clientWidth+1));await capture('tags-mobile');await p.setViewportSize({width:1380,height:840});
   await p.click('#preferences');await p.click('[data-pane=about]');
   assert.equal(await p.locator('.about-link').count(),3);assert.equal(await p.locator('.about-link').first().getAttribute('href'),'https://github.com/Cheeeer7/paper-studio/tree/v3.6.1');
   for(const e of await p.locator('.about-text').all()){
    await e.locator('summary').click();await e.locator('pre:not(:empty)').waitFor();assert((await e.locator('pre').textContent()).length>300);await e.locator('summary').click()
   }
   await p.click('[data-pane=appearance]');await p.locator('[data-tone="#5256ad"]').click();await p.locator('.aw-editor input[type=file]').setInputFiles(path.join(dir,'pattern.png'));await p.locator('.aw-photo').waitFor();await p.locator('.aw-editor input[type=range]').first().evaluate(e=>{e.value=47;e.dispatchEvent(new Event('input',{bubbles:true}))});await p.getByRole('button',{name:'保存外观'}).click();await p.getByText('外观已保存在本机。').waitFor();await capture('preferences');await p.click('#pref-x');await p.reload();await wait(2);await p.waitForFunction(()=>getComputedStyle(document.documentElement).getPropertyValue('--aw-opacity').trim()==='0.47');assert.equal(await dots.first().evaluate(e=>getComputedStyle(e).backgroundColor),'rgb(237, 69, 75)');await p.locator('.color-filters [data-color="1"]').click();await p.waitForTimeout(240);await capture('wallpaper');console.log('PASS label persistence, filter, 390px, appearance reload and stable marker color');
   await row.locator('.buttons button').first().click();const f=p.frameLocator('#stage iframe');await f.locator('.pdfViewer .page canvas').first().waitFor();await p.waitForTimeout(700);const doc=await p.locator('#stage iframe').elementHandle(),r=await doc.contentFrame();await r.evaluate(()=>PaperDocs.go('page=4'));await r.waitForSelector('.page[data-page-number="4"] canvas');await p.waitForTimeout(1000);const y=await r.locator('#dv-scroll').evaluate(x=>x.scrollTop);await f.getByRole('button',{name:'放大查看当前页，滚轮缩放'}).click();await f.locator('.ps-lens[open] .lens-field').waitFor();await p.waitForTimeout(800);const field=await f.locator('.lens-field').boundingBox();await p.mouse.move(field.x+field.width*.49,field.y+field.height*.34);for(let i=0;i<3;i++)await p.mouse.wheel(0,-240);await f.locator('.lens-overview').waitFor();await p.waitForTimeout(850);const zoom=await f.locator('.lens-scale').innerText();assert(parseInt(zoom)>100);const before=await f.locator('.lens-window').boundingBox();await p.mouse.down();await p.mouse.move(field.x+field.width*.55,field.y+field.height*.46,{steps:9});await p.mouse.up();await p.waitForTimeout(790);const after=await f.locator('.lens-window').boundingBox();assert(Math.abs(before.y-after.y)>1);await capture('figure3');await p.keyboard.press('Escape');await f.locator('.ps-lens[open]').waitFor({state:'detached'});assert.equal(await r.locator('#dv-scroll').evaluate(x=>x.scrollTop),y);console.log('PASS indexed PDF page 4, wheel '+zoom+', drag, minimap, Esc, original position',y);
   await r.evaluate(()=>PaperDocs.go('page=6'));await r.waitForSelector('.page[data-page-number="6"] canvas');await p.waitForTimeout(720);await f.getByRole('button',{name:'放大查看当前页，滚轮缩放'}).click();await p.waitForTimeout(700);await p.mouse.move(field.x+field.width*.5,field.y+field.height*.46);for(let i=0;i<3;i++)await p.mouse.wheel(0,-240);await f.locator('.lens-overview').waitFor();await p.waitForTimeout(860);await capture('figure5');await p.keyboard.press('Escape');await p.waitForTimeout(260);assert.equal(await r.locator('.dv-current input').inputValue(),'6');assert(!bad.length,bad.join(' / '));assert(!errors.length,errors.join(' / '));assert.equal(require('crypto').createHash('sha256').update(fs.readFileSync(src)).digest('hex'),info.sha);console.log('PASS page 6 and source SHA, no network/model calls or JS errors');
  }catch(e){await capture('error');console.log({errors,bad});throw e}
 }finally{if(browser)await browser.close();const stamp=path.join(dir,'instance');if(fs.existsSync(stamp))fs.writeFileSync(path.join(dir,'stop-'+fs.readFileSync(stamp,'utf8')),'');else server.kill()}
})().catch(e=>{console.error(e);process.exitCode=1})
