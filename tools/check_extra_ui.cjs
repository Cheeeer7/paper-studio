'use strict';
// Self-contained desktop settings regression. No user archives, credentials, ports or upstream calls.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {randomUUID}=require('node:crypto'),{once}=require('node:events');
const root=path.resolve(__dirname,'..'),qa=path.join(root,'.qa');
const python=path.join(root,'.venv','Scripts','python.exe');
const scratch=fs.mkdtempSync(path.join(os.tmpdir(),'paperstudio-extra-'));
const local=path.join(scratch,'Profile'),data=path.join(scratch,'QA'),dest=path.join(scratch,'新资料库');
const state=path.join(scratch,'state'),instance=path.join(state,'instance');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const secret=()=> 'unit-'+randomUUID()+randomUUID();
const ephemeralPort=async()=>{
 const server=net.createServer();server.listen(0,'127.0.0.1');await once(server,'listening');
 const {port}=server.address();server.close();await once(server,'close');
 assert.notEqual(port,8765);return port
};
let profile='A';
const serviceCode=[
 'import sys, os, pathlib',
 'from paperstudio import webapp, storage, sources, core, workspace',
 'tmp=pathlib.Path(sys.argv[1]).resolve()',
 'assert storage.LOCAL.is_relative_to(tmp) and core.DATA.is_relative_to(tmp)',
 'if sys.argv[3]=="A" and not (core.LIB/"qa-public"/"ingestion.json").exists():',
 '    from paperstudio import lessons',
 '    phrase="Plant cover depends on climate and management."',
 '    sources.import_text(text=phrase,title="公开测试档案",paper_id="qa-public")',
 '    record=dict(en=phrase,zh="植被覆盖受气候和经营的共同影响。",section="摘要",paragraph=1,gist="两类影响因素",explanation="同一气候下，耕作和放牧仍可能改变植被覆盖。",syntax="Plant cover是主语，depends on连接两个条件。",depth="standard",relates_previous=False,concepts=[])',
 '    lessons.build_release("qa-public",[dict(n=1,lesson="分类时需要考虑环境与人为活动。",summary="环境与经营共同影响覆盖",limit="本例是界面验收用例。",meta=dict(title="Reading verification",title_zh="公开测试档案",authors="QA"),pairs=[record])],"同时考虑自然条件和人为管理。")',
 '    sources.import_text(text="Private fixture for offline UI verification.",title="隔离档案",paper_id="qa-private")',
 '    workspace.flags("qa-private",True)',
 'webapp.serve(core.ROOT,tmp/"state",int(sys.argv[2]))'
].join('\n');
let service,browser,port,base;
async function start(){
 const env={...process.env,LOCALAPPDATA:local,PAPERSTUDIO_DATA_DIR:path.join(data,profile),CODEX_HOME:path.join(scratch,'Codex'),PYTHONUTF8:'1'};
 for(const key of Object.keys(env))if(/(?:api[_-]?key|token|secret|password)/i.test(key))delete env[key];
 service=spawn(python,['-B','-X','utf8','-c',serviceCode,scratch,String(port),profile],{cwd:root,env,stdio:['ignore','ignore','pipe'],windowsHide:true});
 let startup='';service.stderr.on('data',v=>startup=(startup+v).slice(-1600));
 for(let i=0;i<220;i++){
  if(service.exitCode!==null)throw Error('Isolated server exited: '+startup);
  if(fs.existsSync(instance)){
   const resp=await fetch(base+'/');
   if(resp.ok&&resp.headers.get('x-paperstudio-shelf-instance')===fs.readFileSync(instance,'ascii'))return
  }
  await sleep(100)
 }
 throw Error('Isolated server did not start: '+startup)
}
async function stop(){
 if(!service||service.exitCode!==null)return;
 const done=once(service,'exit');
 if(fs.existsSync(instance)){
  const id=fs.readFileSync(instance,'ascii');if(/^[0-9a-f]{32}$/.test(id))fs.writeFileSync(path.join(state,'stop-'+id),'');
 }
 for(let i=0;i<70&&service.exitCode===null;i++)await sleep(100);
 if(service.exitCode===null)service.kill();
 await done
}
(async()=>{
 try{
  fs.mkdirSync(qa,{recursive:true});port=await ephemeralPort();base='http://127.0.0.1:'+port;
  await start();
  browser=await chromium.launch({headless:true,executablePath:process.env.EDGE_PATH||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const ctx=await browser.newContext({viewport:{width:1480,height:960}}),external=[],errors=[];
  await ctx.route('**/*',route=>{
   if(route.request().url().startsWith(base+'/'))return route.continue();
   external.push('non-local request');return route.abort()
  });
  const p=await ctx.newPage();p.setDefaultTimeout(6500);
  let rejectNext=false;
  p.on('pageerror',e=>errors.push(e.message));p.on('dialog',d=>{if(rejectNext){rejectNext=false;d.dismiss()}else d.accept()});
  const dlg=p.locator('#settings'),body=dlg.locator('#pref-body');
  const by=(name,scope=dlg)=>scope.getByRole('button',{name,exact:true});
  const pane=async id=>{await dlg.locator('[data-pane="'+id+'"]').click();await body.locator(':scope > *').first().waitFor()};
  const shot=async name=>{await p.waitForTimeout(230);await dlg.screenshot({path:path.join(qa,'setting-'+name+'.png')})};
  const open=async()=>{await p.locator('#preferences').click();await by('添加服务').waitFor()};
  const admin=async(op,action='list')=>p.evaluate(async([op,action])=>{
   const r=await fetch('/api/'+op,{method:'POST',headers:{'X-Studio':'2','X-PaperStudio-Settings':'desk','Content-Type':'application/json'},body:JSON.stringify({action})});
   if(!r.ok)throw Error('settings HTTP '+r.status);return r.json()
  },[op,action]);

  const pack=name=>JSON.parse(fs.readFileSync(path.join(root,'examples',name+'.json'),'utf8'));
  const reader=pack('reading'),importer=pack('bibliography');
  const item=id=>body.locator('.pref-provider').filter({hasText:id});
  const plugin=()=>item(reader.name),upgraded={...reader,version:'1.1.0',recipe:{lines:['升级版：{selection}','{syntax}','{translation}']}};
  const upload=async (target,name,contents,mime='application/json')=>{
   const event=p.waitForEvent('filechooser');await target.click();
   const file=await event;
   await file.setFiles({name,mimeType:mime,buffer:Buffer.from(typeof contents==='string'?contents:JSON.stringify(contents))});
  };
  const idle=async()=>{await p.waitForFunction(()=>!document.querySelector('#settings').hasAttribute('aria-busy'))};
  async function install(input,expected=200,deny=false){
   rejectNext=deny;
   const accepted=expected===200&&!deny;
   const response=p.waitForResponse(r=>r.url()===base+'/api/extensions'&&r.request().method()==='POST'&&r.request().postDataJSON().action===(accepted?'install':'preview'));
   await upload(by('从文件安装'),'extension.json',input);
   const r=await response;assert.equal(r.status(),expected,'extension HTTP response');
   if(accepted)await item(input.name).getByText(new RegExp(input.version)).waitFor();
   if(expected!==200)await dlg.locator('#pref-msg.bad').waitFor();
   await idle();
  }
  const enabled=async id=>(await admin('extensions')).items.find(e=>e.id===id)?.active;
  const testLiveSelection=async(name,expected,toggleOnly=false)=>{
   const frame=p.frameLocator('#stage iframe').first();
   const text=frame.locator('#u0 .english');
   await text.waitFor();
   const original=await text.innerText();
   const y=await text.evaluate(el=>el.ownerDocument.defaultView.scrollY);
   await text.evaluate(el=>{
    const doc=el.ownerDocument,range=doc.createRange(),line=doc.createTreeWalker(el,NodeFilter.SHOW_TEXT).nextNode();
    const start=line.nodeValue.indexOf('Plant cover');
    if(start<0)throw Error('Missing sample English phrase');
    range.setStart(line,start);range.setEnd(line,start+11);
    const s=doc.getSelection();s.removeAllRanges();s.addRange(range);
    el.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,pointerType:'mouse'}));
   });
   const tools=frame.locator('.ps-select');await tools.waitFor();
   if(toggleOnly){
    assert.equal(await by(name,tools).count(),0,'disabled tool remained selectable');
    await text.evaluate(el=>el.ownerDocument.getSelection().removeAllRanges());return
   }
   const menu=by(name,tools);await menu.click();
   const output=frame.locator('#termPanel');await output.waitFor();
   const rendered=await output.innerText();
   assert.ok(rendered.includes(expected),name+' did not return its selection or syntax: '+rendered.slice(0,100));
   if(name===reader.name)assert.ok(rendered.includes('主语')&&rendered.includes('植被覆盖受气候和经营'),'granted sentence context missing');
   await p.keyboard.press('Escape');
   await output.waitFor({state:'hidden'});
   assert.equal(await text.innerText(),original);
   assert.ok(Math.abs(await text.evaluate(el=>el.ownerDocument.defaultView.scrollY)-y)<=2);
   await text.evaluate(el=>el.ownerDocument.getSelection().removeAllRanges());
  };
  const close=async()=>{await dlg.locator('#pref-x').click();await dlg.waitFor({state:'hidden'})};
  await p.goto(base+'/desk');await p.locator('.row').first().waitFor();
  await open();await pane('plugins');await by('从文件安装').waitFor();
  for(const name of ['Zotero 本地文献库','腾讯 ima 知识库','英语句法与逻辑关系']){
   const sw=item(name).getByRole('checkbox');assert.equal(await sw.isChecked(),true);
   await sw.uncheck();await idle();assert.equal(await sw.isChecked(),false);
   await sw.check();await idle();assert.equal(await sw.isChecked(),true)
  }
  const dev=body.getByRole('checkbox',{name:/开发者模式/});
  await dev.check();await body.locator('pre').waitFor();await dev.uncheck();await body.locator('pre').waitFor({state:'detached'});
  await install(reader,200,true);assert.equal(await enabled(reader.id),undefined,'rejected permission prompt should not install');
  await install('{',400);
  await install({...reader,permissions:['selection.read','sidebar.show']},403);
  await install({...reader,permissions:[...reader.permissions,'network.any']},403);
  await install({...reader,untrusted:'unrecognized field'},400);
  await install(reader);assert.equal(await enabled(reader.id),true);
  await plugin().getByRole('checkbox').uncheck();await idle();assert.equal(await enabled(reader.id),false);
  await plugin().getByRole('checkbox').check();await idle();assert.equal(await enabled(reader.id),true);
  await install(upgraded);
  assert.equal((await admin('extensions')).items.find(e=>e.id===reader.id).version,'1.1.0');
  const old=p.waitForResponse(r=>r.url()===base+'/api/extensions'&&r.request().postDataJSON().action==='install');
  await upload(by('从文件安装'),'downgrade.json',reader);
  assert.equal((await old).status(),400);await idle();
  await install(importer);await shot('extensions');
  await upload(by('选择题录文件'),'example.csv','Title,Authors,Year,DOI\n"Satellite cover, a field study",Researcher,2020,\n','text/csv');
  const preview=p.locator('#import-studio[open]');await by('开始迁移',preview).waitFor();
  assert.match(await preview.innerText(),/Satellite cover, a field study/);
  await by('关闭资料迁移',preview).click();
  assert.equal(await p.locator('.row').count(),2);
  console.log('PASS: 3 built-ins, developer mode, consent cancel, malformed/permission rejection, disable, upgrade, downgrade refusal, CSV worker preview only.');
  await p.locator('.row').filter({hasText:'公开测试档案'}).locator('.buttons button').first().click();
  const frame=p.frameLocator('#stage iframe').first();await frame.locator('#u0').waitFor();
  await testLiveSelection('句法','depends on连接两个条件');
  await testLiveSelection(reader.name,'升级版：Plant cover');
  await open();await pane('plugins');
  const safe=body.getByRole('checkbox',{name:/安全模式/});
  await safe.check();await idle();
  assert.equal(await by('从文件安装').isDisabled(),true);
  assert.ok((await admin('extensions')).items.every(e=>!e.active));
  await close();await sleep(300);await testLiveSelection(reader.name,'',true);await testLiveSelection('句法','',true);
  await open();await pane('plugins');await safe.uncheck();await idle();
  assert.equal(await enabled(reader.id),true);
  await by('移除',plugin()).click();await plugin().waitFor({state:'detached'});
  await by('移除',item(importer.name)).click();await item(importer.name).waitFor({state:'detached'});
  assert.equal((await admin('extensions')).items.length,3);
  console.log('PASS: syntax, selected-text worker, return to original, live safe mode revocation, removal.');
  const vault=path.join(scratch,'加密副本'),pw=secret();
  const access=async(pass,expected=200)=>{
   await body.locator('#replica-path').fill(vault);
   await body.locator('input[type=password]').fill(pass);
   const res=p.waitForResponse(r=>r.url()===base+'/api/replica'&&r.request().postDataJSON().action==='preview');
   await by('查看副本').click();const r=await res;
   assert.equal(r.status(),expected);await idle();return r.json()
  };
  const transfer=async(op,title)=>{
   const response=p.waitForResponse(r=>r.url()===base+'/api/replica'&&r.request().postDataJSON().action===op);
   await by(title).click();const r=await response;const d=await r.json();
   assert.equal(r.status(),200,d.error);await idle();assert.equal(await body.locator('input[type=password]').inputValue(),'');return d
  };
  await pane('sync');const first=await access(pw);
  assert.equal(first.local,1);assert.equal(first.skipped,1);assert.equal(first.remote,0);
  assert.equal(await by('取回到本机').isDisabled(),true);
  assert.ok(!fs.existsSync(vault),'preview must leave target untouched');
  const sent=await transfer('push','发布到副本');
  assert.ok(sent.generation>=1&&sent.files>0);assert.ok(fs.existsSync(path.join(vault,'vault.psv')));
  const files=fs.readdirSync(path.join(vault,'objects'));assert.ok(files.length>0);
  for(const file of [path.join(vault,'vault.psv'),...files.map(n=>path.join(vault,'objects',n))]){
   const bytes=fs.readFileSync(file);
   for(const marker of [pw,'qa-public','qa-private','Plant cover depends','公开测试档案'])assert.equal(bytes.includes(marker),false,'unexpected plaintext in replica');
  }
  await access(secret(),400);await body.locator('#replica-path').waitFor();
  assert.match(await dlg.locator('#pref-msg').innerText(),/口令不正确|损坏/);
  assert.equal(await by('发布到副本').count(),0);
  await access(pw);const again=await transfer('push','发布到副本');
  assert.equal(again.bytes,0,'identical publication must not transfer a second file copy');
  await shot('replica');
  await p.goto('about:blank');await stop();profile='B';port=await ephemeralPort();base='http://127.0.0.1:'+port;await start();
  await p.goto(base+'/desk');await open();await pane('sync');const plan=await access(pw);
  assert.equal(plan.local,0);assert.equal(plan.remote,1);
  const restored=await transfer('pull','取回到本机');assert.equal(restored.added,1);
  const file=path.join(data,profile,'library','qa-public','source.txt');
  assert.equal(fs.readFileSync(file,'utf8'),fs.readFileSync(path.join(data,'A','library','qa-public','source.txt'),'utf8'));
  assert.equal(fs.existsSync(path.join(data,profile,'library','qa-private')),false);
  await close();await p.reload();await p.locator('.row').filter({hasText:'公开测试档案'}).waitFor();
  assert.equal(await p.locator('.row').count(),1);
  assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
  console.log('PASS: A→B encrypted preview, push, wrong password, incremental deduplication, pull, private exclusion; no non-local requests or browser exceptions.');
 }finally{
  if(browser)await browser.close();
  await stop();
  if(path.dirname(scratch)===path.resolve(os.tmpdir())&&path.basename(scratch).startsWith('paperstudio-extra-'))fs.rmSync(scratch,{recursive:true,force:true,maxRetries:3})
 }
})().catch(e=>{console.error(String(e.stack).slice(0,1250));process.exitCode=1});
