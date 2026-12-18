'use strict';
// Run with Node + Playwright and Edge. --baseline retains a separate pre-fix report.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process'),{once}=require('node:events');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),net=require('node:net');
const assert=require('node:assert/strict');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const root=path.resolve(__dirname,'..'),qa=path.join(root,'.qa');
const prefix=process.argv.includes('--baseline')?'switches-before':'switches-after';
const file=name=>path.join(qa,prefix+name);
const scratch=fs.mkdtempSync(path.join(os.tmpdir(),'paperstudio-switch-'));
const state=path.join(scratch,'state'),instance=path.join(state,'instance');
let browser,service,base;
async function start(){
 const socket=net.createServer();
 socket.listen(0,'127.0.0.1');await once(socket,'listening');
 const {port}=socket.address();socket.close();await once(socket,'close');
 assert.notEqual(port,8765);base='http://127.0.0.1:'+port;
 const env={...process.env,LOCALAPPDATA:path.join(scratch,'Profile'),PAPERSTUDIO_DATA_DIR:path.join(scratch,'Empty'),CODEX_HOME:path.join(scratch,'Codex')};
 for(const key of Object.keys(env))if(/api[_-]?key|token|secret|password/i.test(key))delete env[key];
 const code=[
  'import sys, pathlib',
  'from paperstudio import storage, core, webapp',
  'tmp=pathlib.Path(sys.argv[1]).resolve()',
  'assert storage.LOCAL.is_relative_to(tmp) and core.DATA.is_relative_to(tmp)',
  'assert not core.LIB.exists() or not any(core.LIB.iterdir())',
  'webapp.serve(core.ROOT,tmp/"state",int(sys.argv[2]))'
 ].join('\n');
 service=spawn(path.join(root,'.venv','Scripts','python.exe'),['-B','-X','utf8','-c',code,scratch,String(port)],{cwd:root,env,windowsHide:true,stdio:['ignore','ignore','pipe']});
 let log='';service.stderr.on('data',b=>log=(log+b).slice(-1600));
 for(let i=0;i<220;i++){
  if(service.exitCode!==null)break;
  if(fs.existsSync(instance)){
   const r=await fetch(base+'/').catch(()=>null);
   if(r?.ok&&r.headers.get('x-paperstudio-shelf-instance')===fs.readFileSync(instance,'ascii'))return;
  }
  await sleep(100);
 }
 throw Error('Failed to start isolated empty server: '+log);
}
async function stop(){
 if(!service||service.exitCode!==null)return;
 const done=once(service,'exit');
 if(fs.existsSync(instance)){
  const id=fs.readFileSync(instance,'ascii');
  if(/^[0-9a-f]{32}$/.test(id))fs.writeFileSync(path.join(state,'stop-'+id),'');
 }
 for(let i=0;i<60&&service.exitCode===null;i++)await sleep(100);
 if(service.exitCode===null)service.kill();
 await done;
}

// Sample only visible content at the top-level paint boundary. Hidden iframe
// preparation is fine; displaying its standalone header or empty rows is not.
function observe(){
 const visible=node=>!!node&&node.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&node.getClientRects().length>0;
 const stats=window.switchStats={frames:0,green:0,header:0,blank:0,emptyRows:0,unexpectedShelf:0,transitions:[]};
 let last='';
 function sample(){
  const shelf=visible(document.querySelector('#shelf h1'));
  const frame=document.querySelector('#work iframe');
  const doc=visible(frame)?frame.contentDocument:null;
  const lead=doc?.querySelector('.lead'),h=doc?.querySelector('h1');
  const heading=visible(h)?h.textContent.trim():'';
  const header=visible(doc?.querySelector('header'));
  const green=visible(lead)&&doc.defaultView.getComputedStyle(lead).backgroundColor==='rgb(23, 61, 57)';
  const emptyRows=!!heading&&!visible(doc.querySelector('#rows > *'));
  const name=shelf?'我的书架':heading||'blank';
  stats.frames++;
  if(green)stats.green++;
  if(header)stats.header++;
  if(emptyRows)stats.emptyRows++;
  if(name==='blank')stats.blank++;
  if(heading==='研究书架'&&!window.allowArchive)stats.unexpectedShelf++;
  const key=[name,header,green,emptyRows].join(':');
  if(last!==key){
   stats.transitions.push({frame:stats.frames,name,header,green,emptyRows});
   last=key;
  }
  requestAnimationFrame(sample);
 }
 requestAnimationFrame(sample);
}
async function verify(){
 const context=await browser.newContext({viewport:{width:1440,height:900}});
 const errors=[],delays={home:0,catalog:0,terms:0};
 let documents=0;
 await context.route('**/*',async route=>{
  const req=route.request(),url=new URL(req.url());
  if(url.origin!==base){errors.push('external request');return route.abort()}
  // Slow only genuine application responses; no fixture data or mocked result.
  if(req.frame().parentFrame()){
   if(url.pathname==='/static/home.js'){delays.home++;await sleep(160)}
   if(url.pathname==='/api/catalog'){delays.catalog++;await sleep(120)}
   if(url.pathname==='/api/terms'){delays.terms++;await sleep(270)}
  }
  await route.continue();
 });
 const page=await context.newPage();page.setDefaultTimeout(5000);
 page.on('pageerror',e=>errors.push(e.message));
 page.on('framenavigated',f=>{if(f.parentFrame()&&f.url().startsWith(base+'/'))documents++});
 await page.goto(base+'/desk');
 await page.locator('#list .empty').waitFor();
 assert.equal(await page.locator('#count').innerText(),'0');
 await page.evaluate(observe);
 const click=name=>page.locator('#nav [data-section="'+name+'"]').click();
 const ready=async title=>page.waitForFunction(title=>{
  const f=document.querySelector('#work iframe'),d=f?.contentDocument;
  return f?.getClientRects().length&&d?.querySelector('h1')?.textContent===title&&d.querySelector('#rows > *');
 },title);
 const shot=async name=>page.screenshot({path:file('-'+name+'.png')});
 const shelf=async()=>page.locator('#shelf h1').isVisible();
 await click('概念');
 await page.waitForTimeout(90);await shot('cold');
 await ready('概念与用法');await shot('terms');
 await click('笔记');await ready('研究笔记');await shot('notes');
 await click('专题');await ready('我的专题');await shot('topics');
 await click('书架');await page.waitForTimeout(520);
 const nativeShelf=await shelf();
 if(!nativeShelf)await page.locator('#brand').click();
 for(let i=0;i<3;i++)for(const name of ['概念','笔记','专题','书架'])await click(name);
 await page.waitForTimeout(820);
 const stayedOnShelf=await shelf();
 if(!stayedOnShelf)await page.locator('#brand').click();
 await click('概念');await click('专题');await click('笔记');
 await ready('研究笔记');await page.waitForTimeout(650);
 const lastTitle=await page.frameLocator('#work iframe').locator('h1').innerText();
 await page.locator('#brand').click();
 await page.locator('#import').click();
 await page.evaluate(()=>window.allowArchive=true);
 await page.getByRole('button',{name:/原有上传、秘文与DOI入口/}).click();
 const archive=page.frameLocator('#work iframe');
 await archive.locator('#modal[open] #secret').waitFor();
 await ready('研究书架');
 await archive.locator('#modal .x').click();
 await page.locator('#shelf h1').waitFor();
 await page.waitForTimeout(300);await shot('shelf');
 const stats=await page.evaluate(()=>window.switchStats);
 // A fresh desk has no in-memory terms. Hold the real response until *after*
 // the shelf was selected, so the ordering does not depend on the CPU speed.
 const cancelPage=await context.newPage();cancelPage.setDefaultTimeout(5000);
 cancelPage.on('pageerror',e=>errors.push(e.message));
 await cancelPage.goto(base+'/desk');await cancelPage.locator('#list .empty').waitFor();
 await cancelPage.evaluate(observe);
 let release,seen;
 const requested=new Promise(resolve=>seen=resolve),hold=new Promise(resolve=>release=resolve);
 await cancelPage.route('**/api/terms',async route=>{
  seen();await hold;await route.continue();
 });
 await cancelPage.locator('#nav [data-section="概念"]').click();
 try{
  const started=await Promise.race([requested.then(()=>true),sleep(5000).then(()=>false)]);
  assert.ok(started,'The first concept request was not observed');
  await cancelPage.locator('#nav [data-section="书架"]').click();
 }finally{release()}
 await cancelPage.waitForLoadState('networkidle');await cancelPage.waitForTimeout(250);
 const coldReturn=await cancelPage.locator('#shelf h1').isVisible();
 const coldStats=await cancelPage.evaluate(()=>window.switchStats);
 const report={...stats,documents,nativeShelf,stayedOnShelf,lastTitle,delays,errors,coldReturn,coldStats};
 fs.writeFileSync(file('.json'),JSON.stringify(report,null,2));
 const {transitions,coldStats:details,...summary}=report;console.log(JSON.stringify(summary));
 assert.deepEqual(errors,[]);
 assert.equal(lastTitle,'研究笔记');
 assert.ok(stats.frames>20&&delays.terms>0&&delays.catalog>0);
 for(const scenario of [stats,coldStats])for(const name of ['green','header','blank','emptyRows','unexpectedShelf'])assert.equal(scenario[name],0,name+' frames');
 assert.ok(coldReturn,'A late first concept response replaced the shelf');
 assert.ok(nativeShelf&&stayedOnShelf,'Top shelf switch must restore and retain the native shelf');
 assert.equal(documents,1,'Workspace must reuse one document, including legacy import');
}
(async()=>{
 try{
  fs.mkdirSync(qa,{recursive:true});await start();
  browser=await chromium.launch({headless:true,executablePath:process.env.EDGE_PATH||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  await verify();
 }finally{
  if(browser)await browser.close();
  await stop();
  if(path.dirname(scratch)===path.resolve(os.tmpdir())&&path.basename(scratch).startsWith('paperstudio-switch-'))fs.rmSync(scratch,{recursive:true,force:true,maxRetries:3});
 }
})().catch(err=>{console.error(err);process.exitCode=1});
