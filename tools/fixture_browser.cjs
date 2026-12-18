// Generated PDFs and standalone readers live in a single, owned scratch folder.
'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const cp=require('node:child_process'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const root=path.resolve(__dirname,'..'),ids=['sample-ridge','sample-valley'];
const py=process.env.PAPERSTUDIO_QA_PYTHON||process.env.PYTHON||
  [path.join(root,'.venv','Scripts','python.exe'),path.join(root,'.venv','bin','python')].find(x=>fs.existsSync(x))||'python';
const chromium=require(process.env.PLAYWRIGHT_PATH||'playwright').chromium;
const launch={headless:true,...(process.env.EDGE_PATH?{executablePath:process.env.EDGE_PATH}:
  {channel:process.env.PLAYWRIGHT_CHANNEL||(process.platform==='win32'?'msedge':'chromium')})};
function remove(dir){
 const full=fs.realpathSync(dir);assert.equal(path.dirname(full),fs.realpathSync(os.tmpdir()));
 assert.match(path.basename(full),/^ps-public-[0-9A-Za-z]{6}$/);assert(!fs.lstatSync(dir).isSymbolicLink());
 fs.rmSync(full,{recursive:true,maxRetries:5,retryDelay:200});
}
function args(dir){return ['-B','-X','utf8',path.join(__dirname,'fixture_public.py'),dir]}
function env(dir){return {...process.env,LOCALAPPDATA:path.join(dir,'profile'),PAPERSTUDIO_DATA_DIR:path.join(dir,'data'),CODEX_HOME:path.join(dir,'codex')}}
function samples(){
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ps-public-'));
 process.once('exit',()=>remove(dir));
 cp.execFileSync(py,args(dir),{cwd:root,windowsHide:true,env:env(dir),timeout:90000});
 return ids.map(id=>({id,dir,file:path.join(dir,'data','library',id,'published','reader.html')}));
}
async function offline(suite){
 const items=samples(),browser=await chromium.launch(launch);
 try{for(const entry of items){
  const context=await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:1460,height:940}});
  try{const p=await context.newPage(),errors=[];p.setDefaultTimeout(7500);
   p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('Non-local request')});
   await p.goto(pathToFileURL(entry.file).href);await p.waitForFunction(()=>window.study&&document.querySelector('.pair'));
   await p.evaluate(()=>document.fonts.ready);assert.equal(await p.locator('.pair').count(),36);
   await suite(p,entry);assert.deepEqual(errors,[]);console.log('PASS:',entry.id,'offline reader');
  }finally{await context.close()}
 }}finally{await browser.close()}
}
module.exports={chromium,launch,root,py,ids,args,env,samples,offline};
