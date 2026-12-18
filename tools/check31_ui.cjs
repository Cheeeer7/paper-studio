const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright'),path=require('path'),fs=require('fs'),cp=require('child_process'),assert=require('assert');
(async()=>{
 const base=path.resolve(process.env.PS_TEST_ROOT||path.resolve(__dirname,'..')),qa=path.resolve(__dirname,'../.qa'),dir=fs.mkdtempSync(path.join(qa,'lab31-')),env={...process.env,PAPERSTUDIO_DATA_DIR:path.join(dir,'empty'),LOCALAPPDATA:path.join(dir,'profile'),CODEX_HOME:path.join(dir,'isolated-codex')};
 fs.mkdirSync(env.CODEX_HOME,{recursive:true});let browser;
 const server=cp.spawn(path.join(base,'.venv/Scripts/python.exe'),['-B','-X','utf8','-c',`from paperstudio import webapp,core
from pathlib import Path
import sys,socket
p=Path(sys.argv[1]);assert core.DATA==p/'empty'
with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
(p/'port').write_text(str(port));webapp.serve(core.ROOT,p,port)`,dir],{env,cwd:base,windowsHide:true});server.stderr.on('data',d=>console.log(d.toString().slice(-600)));
 const sleep=t=>new Promise(r=>setTimeout(r,t));
 try{
  for(let i=0;i<160&&!fs.existsSync(path.join(dir,'instance'));i++)await sleep(100);
  const origin='http://127.0.0.1:'+fs.readFileSync(path.join(dir,'port'),'utf8');browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  const p=await browser.newPage({viewport:{width:1380,height:840}});p.setDefaultTimeout(8500);const errors=[];p.on('pageerror',e=>errors.push(e.message));p.on('dialog',d=>d.accept());
  await p.goto(origin+'/desk');await p.click('#welcome .tour-next');await p.click('#welcome .tour-next');await p.click('#welcome .tour-next');await p.click('#welcome .tour-next');await p.waitForTimeout(330);await p.reload();await p.waitForSelector('#list .empty');assert(!await p.locator('#welcome').isVisible());
  await p.click('#import');await p.getByText('直接上传、秘文或DOI').click();const f=p.frameLocator('#work iframe');await f.locator('#modal[open]').waitFor();assert.equal(await f.locator('.mode-picker input[type=radio]').count(),3);assert(await f.locator('#commit-upload').isDisabled());await f.locator('#secret').check();assert.equal(await f.locator('.mode-picker input[type=radio]:disabled').count(),2);await f.locator('.x').click();
  await p.click('#preferences');await p.getByText('添加服务').click();assert.equal(await p.locator('#pref-body input[list]').inputValue(),'');await p.keyboard.press('Escape');
  await p.click('[data-section=知识库]');await p.click('#project-new');await p.fill('#project-form input','光谱响应 · 小型实验');await p.click('#project-form button');await p.waitForFunction(()=>document.querySelector('#lab-name').textContent.includes('光谱'));
  await p.waitForTimeout(1200);await p.screenshot({path:path.join(qa,'lab33.png')});await p.click('#lab-code');await p.fill('.lab-cell textarea','x = 42');await p.getByRole('button',{name:'保存',exact:true}).click();await p.getByText('实验稿已保存').waitFor();await p.click('#lab-close');await p.click('#lab-code');await p.waitForSelector('.lab-cell textarea');assert.equal(await p.locator('.lab-cell textarea').inputValue(),'x = 42');
  if(process.env.PS_TEST_ROOT){p.setDefaultTimeout(90000);
   await p.fill('.lab-cell textarea','x=42; print(x)');await p.getByRole('button',{name:'运行',exact:true}).click();await p.locator('.cell-output pre').getByText('42',{exact:true}).or(p.locator('.cell-output pre').filter({hasText:'42'})).first().waitFor();await p.waitForFunction(()=>!document.querySelector('.lab-thinking'));
   await p.getByRole('button',{name:'代码',exact:true}).click();await p.locator('.lab-cell textarea').last().fill('plt.plot([0,1],[0,x]);');await p.getByRole('button',{name:'运行',exact:true}).last().click();await p.locator('.cell-output img').waitFor();await p.waitForFunction(()=>!document.querySelector('.lab-thinking'));await p.screenshot({path:path.join(qa,'ipython33.png')});console.log('PASS: installed UI ran 2 stateful IPython cells and returned PNG.');p.setDefaultTimeout(8500)
  }
  await p.click('#lab-word');await p.getByRole('button',{name:'新建',exact:true}).click();await p.getByLabel('文稿标题').fill('购物清单').catch(async e=>{console.error('Word panel:',(await p.locator('#lab-content').innerText()).slice(0,260),errors);throw e});await p.getByLabel('新建文稿正文').fill('苹果\n梨子');await p.getByRole('button',{name:'创建文稿',exact:true}).click();await p.getByText('苹果',{exact:true}).first().waitFor();await p.waitForTimeout(200);await p.screenshot({path:path.join(qa,'word33.png')});
  await p.click('#lab-close');await p.click('#lab-refs');await p.getByText('没有匹配的非秘论文。').waitFor();await p.locator('#lab-content summary').first().click();await p.getByLabel('研究记录',{exact:true}).fill('下次检验单位换算。');await p.getByText('保存记录',{exact:true}).click();await p.getByText('研究记录已更新',{exact:true}).waitFor();await p.click('#lab-close');
  for(const width of [390,840,1366,1920]){await p.setViewportSize({width,height:840});await p.waitForTimeout(180);assert(await p.locator('#lab-input').isVisible());const x=await p.evaluate(()=>[document.documentElement.scrollWidth,innerWidth]);assert(x[0]<=x[1]+1,x.join('>'));if(width===390)await p.screenshot({path:path.join(qa,'narrow33.png')})}
  const label=await p.locator('#thread-list').innerText();console.log('History:',label.slice(0,65));assert.equal(errors.length,0,errors.join(';'));console.log('PASS: navigation, guide, import modes, privacy controls, settings, projects, stored code, Word, sources, 4 widths')
 }finally{if(browser)await browser.close();const stamp=path.join(dir,'instance');if(fs.existsSync(stamp))fs.writeFileSync(path.join(dir,'stop-'+fs.readFileSync(stamp,'utf8')),'');else server.kill()}
})().catch(e=>{console.error(e);process.exitCode=1})
