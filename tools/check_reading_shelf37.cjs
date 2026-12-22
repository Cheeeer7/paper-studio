'use strict';
// Browser-level regression check for personal reading progress on published
// papers. Runs only against newly generated synthetic papers in an isolated
// data root and an ephemeral loopback server.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const net=require('node:net');
const {once}=require('node:events');
const {spawn}=require('node:child_process');
const {chromium,launch,args,env,py}=require('./fixture_browser.cjs');
const root=path.resolve(__dirname,'..');
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));

async function isolate(temp){
 const socket=net.createServer();socket.listen(0,'127.0.0.1');await once(socket,'listening');
 const port=socket.address().port;socket.close();await once(socket,'close');assert.notEqual(port,8765);
 const state=path.join(temp,'server');
 const child=spawn(py,[...args(temp),String(port)],{cwd:root,env:env(temp),windowsHide:true,stdio:['ignore','ignore','inherit']});
 const exited=once(child,'exit');
 return {
  origin:'http://127.0.0.1:'+port,
  async ready(){for(let i=0;i<600;i++){if(child.exitCode!==null)throw Error('Synthetic shelf failed to start');if(fs.existsSync(path.join(state,'instance')))return;await pause(100)}throw Error('Synthetic shelf start timeout')},
  async close(){const f=path.join(state,'instance');if(fs.existsSync(f)){const id=fs.readFileSync(f,'ascii');if(/^[a-f0-9]{32}$/.test(id))fs.writeFileSync(path.join(state,'stop-'+id),'')}if(child.exitCode===null)await Promise.race([exited,pause(2500)]);if(child.exitCode===null){child.kill();await exited}}
 };
}

(async()=>{
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'paperstudio-reading-37-'));
 let server,browser;
 try{
  server=await isolate(temp);await server.ready();browser=await chromium.launch(launch);
  const context=await browser.newContext({viewport:{width:1480,height:920},serviceWorkers:'block'});
  try{
   const page=await context.newPage(),errors=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.goto(server.origin+'/desk');await page.locator('#list .row[data-pid]').first().waitFor();
   const catalog=await page.evaluate(async()=>{const r=await fetch('/api/catalog',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:'{"desk":true}'});return r.json()});
   const paper=catalog.papers.find(x=>x.id==='sample-ridge');assert.ok(paper?.published&&paper.source_sha256);
   const state=await page.evaluate(async()=>{const r=await fetch('/api/reading-state',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:'{"action":"list"}'});return r.json()});
   const stamp=Date.now()+10;
   async function write(format,percent,anchor,time){
    const body={action:'save',library:state.library,kind:'paper',paper:paper.id,source:paper.source_sha256,format,
     time,position:{anchor,percent,title:format==='html'?'Synthetic sentence':'Synthetic PDF page',offset:48}};
    const response=await page.evaluate(async value=>{const r=await fetch('/api/reading-state',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify(value)});return {status:r.status,body:await r.json()}},body);
    assert.equal(response.status,200,JSON.stringify(response.body));assert.equal(response.body.saved,true,JSON.stringify(response.body));return response.body
   }
   await write('html',.42,'u8',stamp);
   await write('pdf',.73,'page=3',stamp+1);
   await page.reload();await page.locator('#list .row[data-pid="sample-ridge"] .org-mark progress').waitFor();
   const row=page.locator('#list .row[data-pid="sample-ridge"]'),mark=row.locator('.org-mark');
   assert.match(await mark.innerText(),/73%/,'PDF/HTML progress must display the latest personal position');
   assert.equal(await mark.locator('progress').getAttribute('aria-label'),'阅读位置');
   assert.equal(await row.locator('.entry-progress').isVisible(),false,'AI task progress must not replace or masquerade as reading progress');

   // The completed reading boundary must remain visible as 100%, not disappear.
   await write('html',1,'u35',stamp+2);await page.reload();
   await page.locator('#list .row[data-pid="sample-ridge"] .org-mark progress').waitFor();
   assert.match(await page.locator('#list .row[data-pid="sample-ridge"] .org-mark').innerText(),/100%/);
   assert.equal(await page.locator('#list .row[data-pid="sample-ridge"] .entry-progress').isVisible(),false);

   // Exercise the real reader -> persistence -> shelf path on the second
   // synthetic paper, instead of relying only on direct API writes.
   const fresh=page.locator('#list .row[data-pid="sample-valley"]');
   await fresh.locator('.title').click();
   const reader=page.frameLocator('#stage iframe').first();await reader.locator('.pair').nth(8).waitFor();
   const first=()=>page.locator('#list .row[data-pid]').first().getAttribute('data-pid');
   await page.locator('#home').click();assert.equal(await first(),'sample-valley','Opening without scrolling should change order');
   await page.evaluate(()=>ReadingState36.flush());
   await write('html',.94,'u34',Date.now()+1); // Late cursor write from a different pane.
   await page.reload();await page.waitForFunction(()=>window.ReadingState36?.library&&document.querySelector('#list .row'));
   assert.equal(await first(),'sample-valley','A late cursor must not outrank a deliberate open');
   await row.locator('button[aria-label^="论文操作"]').click();
   await page.getByRole('menuitem',{name:'打开原件'}).click();
   await page.locator('#stage iframe[src^="/viewer/paper/"]').waitFor();
   await page.locator('#home').click();assert.equal(await first(),'sample-ridge','PDF open should update order immediately');
   await page.locator('#sort').click();await page.locator('#sort').click();
   const nameOrder=await first(),other=nameOrder==='sample-ridge'?fresh:row;
   await other.locator('.title').click();await page.locator('#home').click();
   assert.equal(await first(),nameOrder,'Opening a paper should not cancel explicit title sorting');
   await page.locator('#sort').click();
   await fresh.locator('.title').click();await reader.locator('.pair').nth(8).waitFor();
   await reader.locator('body').evaluate(body=>{
    const win=body.ownerDocument.defaultView;
    win.dispatchEvent(new WheelEvent('wheel',{bubbles:true,deltaY:700}));
    win.scrollTo({top:Math.max(450,win.document.documentElement.scrollHeight*.38),behavior:'instant'});
   });
   await page.waitForFunction(async()=>{
    const r=await fetch('/api/reading-state',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:'{"action":"list"}'});
    const d=await r.json();return !!d.positions?.['sample-valley']?.html?.anchor
   },null,{timeout:7000});
   await page.locator('#home').click();
   const live=page.locator('#list .row[data-pid="sample-valley"] .org-mark progress');
   await live.waitFor();assert.ok(await live.evaluate(el=>el.value>0&&el.value<1),'Live reader position should appear without waiting for a full shelf refresh');
   await page.evaluate(async()=>{
    for(const name of ['First.txt','Second.txt'])await PaperModes.uploadFile(new File([name],name,{type:'text/plain'}));
    await window.refreshStudioShelf()
   });
   const files=page.locator('#shelf-rail button[title="其他资料"]');
   await files.click();
   const docs=page.locator('#list .row .title');await docs.nth(1).waitFor();
   const chosen=await docs.nth(1).innerText();await docs.nth(1).click();
   await page.locator('.dv-document header button').first().click();assert.equal(await docs.first().innerText(),chosen);
   await page.evaluate(()=>ReadingState36.flush());await page.reload();
   await page.waitForFunction(()=>window.ReadingState36?.library&&document.querySelector('#list .row'));
   await files.click();await docs.nth(1).waitFor();assert.equal(await docs.first().innerText(),chosen);
   console.log('PASS: last-open order, stationary HTML/PDF and plain files, late progress, explicit sorting and reload');
   assert.deepEqual(errors,[]);
   console.log('PASS: published HTML/PDF positions survive reload, latest format wins, 100% remains visible, live reader -> shelf updates, task progress stays separate');
  }finally{await context.close()}
 }finally{
  await browser?.close();await server?.close();
  const real=fs.realpathSync(temp);assert.equal(path.dirname(real),fs.realpathSync(os.tmpdir()));
  assert.match(path.basename(real),/^paperstudio-reading-37-/);fs.rmSync(real,{recursive:true,force:true,maxRetries:4})
 }
})().catch(e=>{console.error(e.stack||e);process.exitCode=1});
