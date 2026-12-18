'use strict';
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict');
const {chromium}=require('playwright'),{spawn}=require('node:child_process'),{once}=require('node:events');
const wait=t=>new Promise(r=>setTimeout(r,t));
const root=path.resolve(__dirname,'..'),temp=fs.mkdtempSync(path.join(os.tmpdir(),'studio-migration-ui-'));
const profile=path.join(temp,'appdata'),data=path.join(temp,'archive'),state=path.join(temp,'state');
const src=path.join(temp,'资料来源'),python=path.join(root,'.venv','Scripts','python.exe');
async function run(){
 const socket=require('node:net').createServer();socket.listen(0,'127.0.0.1');await once(socket,'listening');
 const port=socket.address().port;socket.close();await once(socket,'close');
 const origin='http://127.0.0.1:'+port,script=[
  'import sys,pymupdf,shutil',
  'from pathlib import Path',
  'from paperstudio import webapp,core,extensions',
  "src=Path(sys.argv[1]);assert core.DATA==Path(sys.argv[2])",
  'src.mkdir();(src/"分类备份").mkdir()',
  "doc=pymupdf.open();doc.new_page().insert_text((28,20),'Local Paper');doc.save(src/'最近研究.pdf');doc.close()",
  "shutil.copyfile(src/'最近研究.pdf',src/'分类备份/另一版本相同内容.pdf')",
  "(src/'研究笔记.md').write_text('Offline comparison',encoding='utf8')",
  "extensions.handle(dict(action='toggle',id='zotero',value=False))",
  "webapp.serve(core.ROOT,Path(sys.argv[3]),int(sys.argv[4]))"
 ].join('\n');
 const child=spawn(python,['-B','-X','utf8','-c',script,src,data,state,String(port)],{cwd:root,env:{...process.env,PAPERSTUDIO_DATA_DIR:data,LOCALAPPDATA:profile,CODEX_HOME:path.join(temp,'codex')},windowsHide:true,stdio:['ignore','ignore','inherit']});
 let browser;
 try{
  for(let i=0;i<100&&!fs.existsSync(path.join(state,'instance'));i++)await wait(140);
  browser=await chromium.launch({executablePath:process.env.EDGE_PATH||'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
  const p=await browser.newPage({viewport:{width:1450,height:940}}),errors=[],urls=[];
  await p.route('**/*',r=>{if(new URL(r.request().url()).origin!==origin){urls.push(r.request().url());return r.abort()}return r.continue()});
  p.on('pageerror',e=>errors.push(e.message));p.setDefaultTimeout(5800);
  await p.goto(origin+'/desk');await p.locator('#import').click();
  const dlg=p.locator('#import-studio'),act=name=>dlg.getByRole('button',{name,exact:true});
  await dlg.getByText('连接器已停用 · 请到扩展设置中启用').waitFor();
  await dlg.getByText('本机文件与文件夹').click();await dlg.locator('textarea').fill(src);
  await act('扫描资料').click();await act('开始迁移').waitFor();
  assert.match(await dlg.innerText(),/已选 3 \/ 3/);
  assert.equal(fs.readdirSync(path.join(data,'library')).filter(n=>!n.startsWith('.')).length,0);
  await dlg.screenshot({path:path.join(root,'.qa','imports-v3.png')});
  await act('开始迁移').click();
  await dlg.getByText(/已完成\s+3 \/ 3/).waitFor();
  await act('查看资料').click();await dlg.getByText('共 3 条来源记录').waitFor();
  const srcFile=dlg.locator('.in-version').filter({hasText:'研究笔记.md'});
  const [dl]=await Promise.all([p.waitForEvent('download'),srcFile.getByText('另存原件').click()]);
  assert.equal((await dl.suggestedFilename()),'研究笔记.md');
  assert.equal(fs.readFileSync(await dl.path(),'utf8'),'Offline comparison');
  await p.setViewportSize({width:390,height:844});await wait(350);
  assert.ok(await dlg.evaluate(n=>n.scrollWidth<=n.clientWidth+1));
  await act('关闭资料迁移').click();await p.locator('#list .row').first().waitFor();
  assert.equal(await p.locator('#list .row').count(),1);
  assert.ok(!fs.existsSync(path.join(data,'library',fs.readdirSync(path.join(data,'library')).find(n=>n.startsWith('paper-')),'published')));
  assert.deepEqual(errors,[]);assert.deepEqual(urls,[]);
  console.log('PASS: independent HTTP/Edge, disabled source, tree preview, confirmed local transfer, deduplication, Markdown retrieval, 390px, no external traffic');
 }finally{
  if(browser)await browser.close();
  const file=path.join(state,'instance');
  if(fs.existsSync(file))fs.writeFileSync(path.join(state,'stop-'+fs.readFileSync(file,'ascii')),'');
  for(let i=0;i<30&&child.exitCode===null;i++)await wait(100);
  if(child.exitCode===null)child.kill();
  if(path.dirname(temp)===os.tmpdir()&&path.basename(temp).startsWith('studio-migration-ui-'))fs.rmSync(temp,{recursive:true,force:true,maxRetries:3})
 }
}
run().catch(e=>{console.error(e);process.exitCode=1})
