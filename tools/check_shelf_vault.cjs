// Execute the real browser storage code, but do not contact any server. The
// fixed desktop origin is fulfilled entirely from two temporary publications.
'use strict';
const {chromium,launch,samples}=require('./fixture_browser.cjs');
const {readFileSync}=require('node:fs');
const {randomUUID}=require('node:crypto');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const origin='http://127.0.0.1:8765';
const endpoint='https://api.openai.com/v1/responses';
const cases=samples(),routes=new Map(cases.map(x=>[`${origin}/library/${x.id}/published/reader.html`,x.file]));
const addresses=[...routes.keys()],errors=[],blocked=[];
const marker='TEST-ONLY-'+randomUUID(),note='LOCAL-NOTE-'+randomUUID();
async function isolated(browser){
  const c=await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:1480,height:920}});
  c.setDefaultTimeout(7500);
  c.on('page',p=>{p.on('pageerror',e=>errors.push(e.message));p.on('console',e=>assert(!e.text().includes(marker)))});
  await c.route('**/*',r=>{
    const req=r.request(),url=req.url();
    if(req.method()==='GET'&&routes.has(url))return r.fulfill({status:200,contentType:'text/html; charset=utf-8',body:readFileSync(routes.get(url))});
    if(req.method()==='GET'&&url===origin+'/favicon.ico')return r.fulfill({status:204});
    if(req.method()==='GET'&&url===pathToFileURL(cases[0].file).href)return r.continue();
    if(url===endpoint&&req.method()==='POST'){
      const payload=req.postData()||'';assert(!payload.includes(marker)&&!payload.includes(note));blocked.push('explicit test');
    }else errors.push('Unexpected request blocked: '+req.resourceType());
    return r.abort();
  });
  return c;
}
async function open(c,url){
  const p=await c.newPage();await p.goto(url);await p.locator('[data-tab=ai]').click();
  await p.locator('[data-do=prefs]').click();await p.waitForFunction(()=>!ShelfCredential.status.loading);
  return p;
}
async function enter(p,remember){
  const input=p.locator('#ai-key');assert.equal(await input.getAttribute('type'),'password');assert.equal(await input.inputValue(),'');
  if(remember)await p.locator('[name=key-scope][value=browser]').check();
  await input.fill(marker);await p.locator('#key-form button[type=submit]').click();
  await p.waitForFunction(permanent=>permanent?ShelfCredential.status.saved:ShelfCredential.status.temporary,remember);
  assert(!await p.evaluate(m=>[location.href,document.body.innerText,JSON.stringify(localStorage),JSON.stringify(sessionStorage)].some(s=>s.includes(m)),marker));
}
(async()=>{
 const browser=await chromium.launch(launch);
 try{
  const c=await isolated(browser),a=await open(c,addresses[0]),b=await open(c,addresses[1]);
  assert(!await a.evaluate(()=>ShelfCredential.status.ready));await enter(a,true);
  await b.waitForFunction(()=>ShelfCredential.status.saved);await a.reload();await a.waitForFunction(()=>ShelfCredential.status.saved);
  await a.locator('[data-tab=notes]').click();await a.locator('#nbBody').fill(note);await a.locator('[data-do=save]').click();
  await a.locator('[data-do=library]').click();const saved=a.waitForEvent('download');await a.locator('[data-do=export]').click();
  const exported=readFileSync(await (await saved).path(),'utf8');assert(exported.includes(note)&&!exported.includes(marker));
  await a.locator('#archiveDialog .close').click();await a.locator('[data-tab=ai]').click();
  assert.equal(blocked.length,0);await a.locator('#question').fill('Verify the request boundary offline.');await a.locator('[data-do=remoteAsk]').click();
  await a.waitForFunction(()=>!!document.querySelector('#remoteStatus')?.textContent.includes('Key未删除'));
  assert.equal(blocked.length,1);
  const separate=await isolated(browser),fresh=await open(separate,addresses[0]);assert(!await fresh.evaluate(()=>ShelfCredential.status.ready));
  const local=await open(separate,pathToFileURL(cases[0].file).href);assert.equal(await local.locator('[name=key-scope][value=browser]').count(),0);
  await enter(local,false);await local.reload();assert(!await local.evaluate(()=>ShelfCredential.status.ready));
  b.once('dialog',dlg=>dlg.accept());await b.locator('[data-do=forgetKey]').click();await a.waitForFunction(()=>!ShelfCredential.status.ready);
  await b.reload();await b.evaluate(()=>ShelfCredential.init);assert(!await b.evaluate(()=>ShelfCredential.status.ready));
  await a.locator('[data-tab=notes]').click();assert((await a.locator('#workspace').innerText()).includes(note));
  assert.deepEqual(errors,[]);assert.equal(blocked.length,1);
  console.log('PASS: isolated browser, temporary and persistent UI, export privacy, forget across tabs; upstream blocked before network');
 }finally{await browser.close()}
})().catch(e=>{console.error(String(e.stack||e).split(marker).join('[test input]'));process.exitCode=1});
