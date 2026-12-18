'use strict';
// Self-contained desktop settings regression. No user archives, credentials, ports or upstream calls.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process'),assert=require('node:assert/strict');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),net=require('node:net');
const {randomUUID}=require('node:crypto'),{once}=require('node:events');
const root=path.resolve(__dirname,'..'),qa=path.join(root,'.qa');
const python=path.join(root,'.venv','Scripts','python.exe');
const scratch=fs.mkdtempSync(path.join(os.tmpdir(),'paperstudio-ui-'));
const local=path.join(scratch,'Profile'),data=path.join(scratch,'QA'),dest=path.join(scratch,'新资料库');
const state=path.join(scratch,'state'),instance=path.join(state,'instance');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const secret=()=> 'unit-'+randomUUID()+randomUUID();
const ephemeralPort=async()=>{
 const server=net.createServer();server.listen(0,'127.0.0.1');await once(server,'listening');
 const {port}=server.address();server.close();await once(server,'close');
 assert.notEqual(port,8765);return port
};
const serviceCode=[
 'import sys, os, pathlib',
 'from paperstudio import webapp, storage, sources, core, workspace',
 'tmp=pathlib.Path(sys.argv[1]).resolve()',
 'assert storage.LOCAL.is_relative_to(tmp) and core.DATA.is_relative_to(tmp)',
 'if not (core.LIB/"qa-public"/"ingestion.json").exists():',
 '    sources.import_text(text="Public fixture for offline UI verification.",title="公开测试档案",paper_id="qa-public")',
 '    sources.import_text(text="Private fixture for offline UI verification.",title="隔离档案",paper_id="qa-private")',
 '    workspace.flags("qa-private",True)',
 'webapp.serve(core.ROOT,tmp/"state",int(sys.argv[2]))'
].join('\n');
let service,browser,port,base;
async function start(){
 const env={...process.env,LOCALAPPDATA:local,PAPERSTUDIO_DATA_DIR:data,CODEX_HOME:path.join(scratch,'Codex'),PYTHONUTF8:'1'};
 for(const key of Object.keys(env))if(/(?:api[_-]?key|token|secret|password)/i.test(key))delete env[key];
 service=spawn(python,['-B','-X','utf8','-c',serviceCode,scratch,String(port)],{cwd:root,env,stdio:['ignore','ignore','pipe'],windowsHide:true});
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
  p.on('pageerror',e=>errors.push(e.message));p.on('dialog',d=>d.accept());
  const dlg=p.locator('#settings'),body=dlg.locator('#pref-body');
  const by=(name,scope=dlg)=>scope.getByRole('button',{name,exact:true});
  const pane=async id=>{await dlg.locator('[data-pane="'+id+'"]').click();await body.locator(':scope > *').first().waitFor()};
  const shot=async name=>{await p.waitForTimeout(230);await dlg.screenshot({path:path.join(qa,'setting-'+name+'.png')})};
  const open=async()=>{await p.locator('#preferences').click();await by('添加服务').waitFor()};
  const admin=async(op,action)=>p.evaluate(async([op,action])=>{
   const r=await fetch('/api/'+op,{method:'POST',headers:{'X-Studio':'2','X-PaperStudio-Settings':'desk','Content-Type':'application/json'},body:JSON.stringify({action})});
   if(!r.ok)throw Error('settings HTTP '+r.status);return r.json()
  },[op,action]);
  const checkProvider=async(name,secretText)=>{
   await by('添加服务').click();
   await dlg.getByLabel('显示名称').fill(name);
   await dlg.getByLabel('基础地址').fill('https://'+name.slice(-1).toLowerCase()+'.example.invalid/v1');
   await dlg.locator('#provider-key').fill(secretText);
   await dlg.locator('input[list]').fill('research-model-'+name.slice(-1).toLowerCase());
   await by('保存').click();await dlg.locator('.pref-provider').filter({hasText:name}).waitFor();
   const saved=await admin('providers','list');
   assert.ok(saved.items.find(x=>x.id===saved.active)?.name===name);
   assert.ok(!JSON.stringify(saved).includes(secretText)&&!saved.items.some(x=>'key' in x));
   const bytes=fs.readFileSync(path.join(local,'PaperStudio','providers.dpapi'));
   assert.ok(bytes.length>0&&!bytes.includes(secretText)&&!bytes.includes(Buffer.from(secretText,'utf16le')));
  };
  await p.goto(base+'/desk');await p.locator('.row').first().waitFor();
  await p.keyboard.press('Control+,');await by('添加服务').waitFor();
  await p.keyboard.press('Escape');await dlg.waitFor({state:'hidden'});await open();
  await checkProvider('日常精读 A',secret());await checkProvider('公式讲解 B',secret());
  await p.reload();await open();
  const first=dlg.locator('.pref-provider').filter({hasText:'日常精读 A'});
  await by('使用',first).click();await first.locator('.pref-badge').waitFor();
  await shot('ai');
  await by('编辑',first).click();assert.ok((await dlg.locator('#provider-key').inputValue())==='');
  await shot('edit');
  await by('删除').click();await body.locator('.pref-provider').filter({hasText:'公式讲解 B'}).waitFor();await first.waitFor({state:'detached'});
  assert.equal((await admin('providers','list')).active,'');
  await by('编辑').click();await by('删除').click();
  await body.getByText(/还没有服务配置/).waitFor();
  assert.equal((await admin('providers','list')).items.length,0);
  console.log('PASS: settings shortcut, DPAPI persistence, no key echo, both providers selected and removed.');
  await pane('reading');await by('均衡').click();await body.getByRole('checkbox').check();
  await shot('reading');await p.reload();await p.locator('#preferences').waitFor();
  assert.deepEqual(await p.evaluate(()=>['width','motion'].map(n=>document.documentElement.dataset[n])),['balanced','reduce']);
  await open();await pane('reading');await by('铺满窗口').click();
  assert.equal(await p.locator('html').getAttribute('data-width'),'fluid');
  await p.setViewportSize({width:840,height:610});await shot('compact');
  assert.ok(await dlg.evaluate(d=>d.scrollWidth<=d.clientWidth+2));
  await p.setViewportSize({width:1480,height:960});
  console.log('PASS: persisted page width, reduced motion, compact window and fluid layout.');
  await pane('dev');await shot('developer');
  const get=async(token,route='papers')=>fetch(base+'/api/v1/'+route,{headers:token?{Authorization:'Bearer '+token}:{}});
  assert.equal((await get()).status,401);assert.equal((await get(null,'openapi.json')).status,200);
  await by('启用并生成令牌').click();const input=body.locator('input[readonly][type=password]');
  await input.waitFor();const token=await input.inputValue();assert.ok(token.startsWith('ps_'));
  const r=await get(token);assert.equal(r.status,200);assert.deepEqual((await r.json()).items.map(x=>x.id),['qa-public']);
  assert.equal((await get(token,'papers/qa-private')).status,404);
  await pane('reading');await pane('dev');assert.equal(await input.count(),0);
  await by('重新生成令牌').click();await input.waitFor();const next=await input.inputValue();
  assert.ok(next!==token);assert.equal((await get(token)).status,401);assert.equal((await get(next)).status,200);
  await by('停用').click();await by('启用并生成令牌').waitFor();assert.equal((await get(next)).status,401);
  console.log('PASS: local API first-use token, non-secret-only GET, rotation, revocation, OpenAPI.');
  await pane('data');assert.equal(path.normalize(await body.locator('.pref-code').innerText()),path.normalize(data));
  const archive=body.getByRole('checkbox');assert.equal(await archive.isChecked(),false);
  await archive.check();await dlg.getByText('已更新对话偏好。').waitFor();assert.equal((await admin('storage','status')).save_chat,true);
  await body.locator('#pref-path').fill(dest);await by('预览变更').click();await by('确认复制并切换').waitFor();
  assert.ok(!fs.existsSync(dest));await shot('data');await by('确认复制并切换').click();await body.getByText('新目录将在重启后生效').waitFor();
  assert.ok(fs.existsSync(path.join(dest,'library','qa-public','source.txt'))&&fs.existsSync(path.join(data,'library','qa-public','source.txt')));
  assert.equal((await get(null,'openapi.json')).status,409);
  await p.goto('about:blank');await stop();await start();await p.goto(base+'/desk');await open();await pane('data');
  assert.equal(path.normalize(await body.locator('.pref-code').innerText()),path.normalize(dest));
  assert.equal(await archive.isChecked(),true);await archive.uncheck();await dlg.getByText('已更新对话偏好。').waitFor();
  assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
  console.log('PASS: separate settings profile and port, archive toggle, copy preview, migration, restart, zero external requests.');
 }finally{
  if(browser)await browser.close();
  await stop();
  if(path.dirname(scratch)===path.resolve(os.tmpdir())&&path.basename(scratch).startsWith('paperstudio-ui-'))fs.rmSync(scratch,{recursive:true,force:true,maxRetries:3})
 }
})().catch(e=>{console.error(e.message);process.exitCode=1});
