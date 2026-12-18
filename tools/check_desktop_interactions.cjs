'use strict';
/* Real WebView content and shelf routes. Never point this check at a running user's desk. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const net = require('node:net');
const { once } = require('node:events');
const { spawn } = require('node:child_process');
const {chromium,launch,args,env,py}=require('./fixture_browser.cjs');
const root = path.resolve(__dirname,'..');
const pause = ms => new Promise(resolve=>setTimeout(resolve,ms));
async function isolate(temp) {
  const socket=net.createServer();
  socket.listen(0,'127.0.0.1');await once(socket,'listening');
  const port=socket.address().port;socket.close();await once(socket,'close');
  assert.notEqual(port,8765);
  const state=path.join(temp,'server');
  const processHandle=spawn(py,[...args(temp),String(port)],{cwd:root,env:env(temp),windowsHide:true,stdio:['ignore','ignore','inherit']});
  const childExit=once(processHandle,'exit');
  return {
    origin:'http://127.0.0.1:'+port,
    async ready(){
      for(let i=0;i<600;i++){
        if(processHandle.exitCode!==null)throw Error('Isolated shelf failed to start');
        if(fs.existsSync(path.join(state,'instance')))return;
        await pause(100);
      }
      throw Error('Isolated shelf start timeout');
    },
    async close(){
      const file=path.join(state,'instance');
      if(fs.existsSync(file)){
        const instance=fs.readFileSync(file,'ascii');
        if(/^[a-f0-9]{32}$/.test(instance))fs.writeFileSync(path.join(state,'stop-'+instance),'');
      }
      if(processHandle.exitCode===null)await Promise.race([childExit,pause(2500)]);
      if(processHandle.exitCode===null){processHandle.kill();await childExit}
    }
  };
}
const failures=[];
async function nativeViewport(browser,origin){
  const ctx=await browser.newContext({viewport:null}),pg=await ctx.newPage();
  try{
    await ctx.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort());
    await pg.goto(origin+'/desk');await pg.locator('.row').first().waitFor({timeout:4500});
    const toggle=async()=>{await pg.locator('#more').click();await pg.locator('#menu').getByText('切换全屏').click();await pause(650)};
    await toggle();
    const granted=await pg.evaluate(()=>!!document.fullscreenElement);
    assert.ok(granted,'The full-screen menu must enter fullscreen on a native viewport');
    await toggle();
    assert.equal(await pg.evaluate(()=>!!document.fullscreenElement),false);
    console.log('PASS menu enters and exits full screen with native viewport');
  }finally{await ctx.close()}
}
async function run(browser,origin,touch=false){
  const context=await browser.newContext({viewport:touch?{width:1000,height:820}:{width:1600,height:1000},hasTouch:touch});
  const external=[],errors=[];
  await context.route('**/*',r=>{
    const url=r.request().url();
    if(/^https?:/.test(url)&&new URL(url).origin!==origin){external.push(new URL(url).origin);return r.abort()}
    return r.continue()
  });
  const p=await context.newPage();p.setDefaultTimeout(5000);
  p.on('pageerror',e=>errors.push(e.message));
  const menu=p.locator('#menu'),more=p.locator('#more'),rows=p.locator('.row .buttons button[aria-haspopup=menu]');
  const show=async(trigger,tap=false)=>{
    if(tap)await trigger.tap();else await trigger.click();
    await menu.waitFor();await pause(160);
    assert.equal(await trigger.getAttribute('aria-expanded'),'true','Unexpected menu dismissal on '+await trigger.getAttribute('aria-label'));
    assert.equal(await menu.getAttribute('role'),'menu');
    assert.equal(await menu.getAttribute('aria-label'),await trigger.getAttribute('aria-label'));
    const rect=await menu.boundingBox(),v=p.viewportSize();
    assert.ok(rect&&rect.x>=0&&rect.y>=0&&rect.x+rect.width<=v.width+1&&rect.y+rect.height<=v.height+1,'menu escapes viewport');
  };
  const hidden=async trigger=>{
    await menu.waitFor({state:'hidden',timeout:1500});
    if(trigger)assert.equal(await trigger.getAttribute('aria-expanded'),'false');
  };
  const leave=async trigger=>{await p.mouse.move(7,86);await hidden(trigger)};
  const focused=async n=>assert.ok(await n.evaluate(el=>el===document.activeElement),'keyboard focus was lost');
  async function check(name,fn){
    try{await fn();console.log('PASS',name)}
    catch(e){
      failures.push(name+': '+e.message.slice(0,420));
      console.error('FAIL',failures.at(-1));await p.keyboard.press('Escape')
    }
  }
  try {
    await p.goto(origin+'/desk');
    try{await rows.first().waitFor()}catch(e){throw Error('No shelf rows: '+errors.join(', ')+' '+await p.locator('#count').textContent())}
    assert.equal(await rows.count(),2);
    if(touch){
      await check('touch retains menu without hover and dismisses outside',async()=>{
        await show(more,true);await pause(330);assert.ok(await menu.isVisible());
        await p.touchscreen.tap(12,100);await hidden(more);
        await show(rows.first(),true);await rows.first().tap();await hidden(rows.first());
      });
      return;
    }
    await check('top and both paper menus: trigger, pointer path, leave, re-click',async()=>{
      for(const t of [more,rows.first(),rows.last()]){
        await show(t);
        const rect=await menu.boundingBox(),btn=await t.boundingBox();
        const y=rect.y>btn.y?rect.y+15:rect.y+rect.height-15;
        await p.mouse.move(rect.x+rect.width-15,y,{steps:4});await pause(360);
        assert.ok(await menu.isVisible(),'menu dismissed while entering it');
        await leave(t);
        await show(t);await t.click();await hidden(t);
        await show(t);await leave(t);
      }
    });
    await check('outside click, focus transfer, switching to another menu',async()=>{
      await show(more);await p.mouse.click(8,85);await hidden(more);
      await show(rows.first());await p.locator('#q').focus();await hidden(rows.first());
      await show(more);await show(rows.first());assert.equal(await more.getAttribute('aria-expanded'),'false');
      await p.keyboard.press('Escape');await hidden(rows.first());await focused(rows.first());
    });
    await check('keyboard open, traversal, wrap, Escape and Tab',async()=>{
      for(const trigger of [more,rows.first(),rows.last()]){
        await trigger.focus();await p.keyboard.press('ArrowUp');
        const buttons=menu.getByRole('menuitem');
        await focused(buttons.last());
        await p.keyboard.press('ArrowDown');await focused(buttons.first());
        await p.keyboard.press('End');await focused(buttons.last());
        await p.keyboard.press('Home');await focused(buttons.first());
        await p.keyboard.press('Escape');await hidden(trigger);await focused(trigger);
        await p.keyboard.press('Enter');await focused(buttons.first());
        await p.keyboard.press('Tab');await hidden(trigger);
      }
    });
    await check('resize and scrolling dismiss only the current popup',async()=>{
      await show(more);await p.setViewportSize({width:1180,height:545});await hidden(more);
      await p.setViewportSize({width:1180,height:325});await show(more);await p.mouse.move(650,250);await p.mouse.wheel(0,390);await hidden(more);
      assert.ok(await p.locator('#shelf-inner').evaluate(n=>n.scrollTop>0));
      await p.setViewportSize({width:1600,height:1000});
      await p.locator('#shelf-inner').evaluate(n=>n.scrollTop=0);await pause(250)
    });
    await check('task panel and backdrop, menu action and settings',async()=>{
      await show(rows.first());await menu.getByText('处理方式',{exact:true}).click();await hidden();
      await p.locator('#jobs[open] #job-choices label').first().waitFor();await p.mouse.click(4,78);await p.locator('#jobs').waitFor({state:'hidden'});
      await pause(300);await show(more);await menu.getByText('工作台设置',{exact:true}).click();await hidden(more);
      await p.locator('dialog[open]').waitFor();await p.keyboard.press('Escape');await p.locator('dialog[open]').waitFor({state:'hidden'})
    });
    await check('settings keyboard access, width options and storage isolation',async()=>{
      await p.keyboard.press('Control+,');await p.locator('#settings[open]').waitFor();
      await p.locator('[data-pane=data]').click();const data=await p.locator('#pref-body .pref-code').first().innerText();
      assert.match(data,/paperstudio-interactions-.*data/i);assert.equal(await p.locator('#pref-body input[type=checkbox]').first().isChecked(),false);
      await p.locator('[data-pane=reading]').click();
      for(const [caption,width] of [['紧凑','compact'],['均衡','balanced'],['铺满窗口','fluid']]){
        await p.getByRole('button',{name:caption,exact:true}).click();
        assert.equal(await p.locator('html').getAttribute('data-width'),width);
      }
      await p.locator('#pref-x').click();await p.locator('#settings').waitFor({state:'hidden'})
    });
    await check('full-screen width at 2560 px and F11',async()=>{
      await p.setViewportSize({width:2560,height:1260});await pause(350);
      const width=await p.locator('#shelf-inner').evaluate(n=>(n.clientWidth+document.querySelector('#shelf-rail').clientWidth)/window.innerWidth);
      console.log('shelf effective width',width.toFixed(3));assert.ok(width>.98,'shelf and collection rail do not fill the viewport');
      const wrapWidth=await p.locator('#shelf .wrap').evaluate(n=>n.getBoundingClientRect().width);
      assert.ok(wrapWidth>=1440 && wrapWidth<=1480,'shelf must retain the readable width cap');
      await p.evaluate(()=>{
        window.fullscreenEvents=[];
        for(const kind of ['fullscreenchange','fullscreenerror','keydown','click'])document.addEventListener(kind,e=>{
          window.fullscreenEvents.push([kind,e.key,document.fullscreenEnabled,!!document.fullscreenElement,navigator.userActivation.isActive,e.defaultPrevented])
        })
      });
      await p.keyboard.press('F11');await pause(550);
      const report=await p.evaluate(()=>({events:window.fullscreenEvents,on:!!document.fullscreenElement}));
      assert.ok(report.events.some(e=>e[0]==='keydown'&&e[1]==='F11'),'F11 did not reach the desk');
      assert.ok(!report.events.some(e=>e[0]==='fullscreenerror'),'F11 caused fullscreen error: '+JSON.stringify(report));
      if(report.on){
        await p.keyboard.press('F11');await pause(550);
        assert.ok(await p.evaluate(()=>!document.fullscreenElement),'F11 did not exit fullscreen');
      } else {
        assert.ok(report.events.some(e=>e[0]==='keydown'&&!e[5]),'Reserved F11 shortcut consumed without entering fullscreen');
      }
    });
    await p.locator('.row .buttons button').first().click();
    const reader=p.frameLocator('#stage iframe').first();
    await reader.locator('.pair').first().waitFor();await pause(600);
    await check('reader width and no horizontal overflow at 2560 px',async()=>{
      const sizes=await reader.locator('.shell').evaluate(n=>({ratio:n.getBoundingClientRect().width/n.ownerDocument.documentElement.clientWidth,overflow:n.ownerDocument.documentElement.scrollWidth-n.ownerDocument.documentElement.clientWidth}));
      console.log('reader effective width',sizes);assert.ok(sizes.ratio>.88);assert.ok(sizes.overflow<=2);
    });
    await check('reader settings immediately apply width & motion to open paper',async()=>{
      await p.locator('#preferences').click();await p.locator('[data-pane=reading]').click();
      await p.getByRole('button',{name:'紧凑',exact:true}).click();
      await p.locator('#pref-body input[type=checkbox]').check();await pause(400);
      assert.equal(await reader.locator('html').getAttribute('data-motion'),'reduce');
      const compact=await reader.locator('.shell').evaluate(n=>n.getBoundingClientRect().width);
      await p.getByRole('button',{name:'铺满窗口',exact:true}).click();await pause(400);
      const fluid=await reader.locator('.shell').evaluate(n=>n.getBoundingClientRect().width);
      assert.ok(compact<fluid,'Compact and fluid reading widths are identical');
      await p.locator('#pref-body input[type=checkbox]').uncheck();
      await p.locator('#pref-x').click();await p.locator('#settings').waitFor({state:'hidden'});
    });
    await check('iframe click and scroll dismiss main menu',async()=>{
      await show(more);await reader.locator('.cover .ct').click();await hidden(more);
      await show(more);await reader.locator('body').evaluate(b=>b.ownerDocument.defaultView.scrollBy(0,250));await hidden(more)
    });
    await check('cross-paper selection and split-pane keyboard controls',async()=>{
      await p.locator('#compare').click();await p.locator('#matches button').first().click();
      await p.frameLocator('#stage .side-right iframe').locator('.pair').first().waitFor();
      await pause(420);await show(more);
      const right=p.frameLocator('#stage .side-right iframe');await right.locator('.cover .ct').click();await hidden(more);
      await p.locator('#divider').focus();await p.keyboard.press('ArrowRight');
      assert.equal(await p.locator('#divider').getAttribute('aria-valuenow'),'53');
      await p.keyboard.press('Home');assert.equal(await p.locator('#divider').getAttribute('aria-valuenow'),'50');
      const before=await p.locator('#stage .side-left').getAttribute('data-id');
      const frameDocument=await p.locator('#stage .side-left iframe').evaluateHandle(f=>f.contentDocument);
      await p.locator('#swap').click();assert.equal(await p.locator('#stage .side-right').getAttribute('data-id'),before);
      await pause(350);
      assert.ok(await p.locator('#stage .side-right iframe').evaluate((f,doc)=>f.contentDocument===doc,frameDocument),'Swap reloaded the reader frame');
      await frameDocument.dispose();
      await p.locator('#compare').click();assert.equal(await p.locator('#stage iframe').count(),1);
      await p.locator('#home').click();await p.locator('#shelf').waitFor()
    });
    await check('reduced-motion handling',async()=>{
      await p.emulateMedia({reducedMotion:'reduce'});await show(more);
      const anim=await menu.evaluate(el=>el.getAnimations().filter(a=>a.playState==='running').length);assert.equal(anim,0);await p.keyboard.press('Escape')
    });
  }finally{
    await context.close();
    if(errors.length||external.length)failures.push(JSON.stringify({errors,external}));
  }
}
(async()=>{
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'paperstudio-interactions-'));
  let server,browser;
  try{
    server=await isolate(tmp);await server.ready();
    browser=await chromium.launch(launch);
    await nativeViewport(browser,server.origin);
    await run(browser,server.origin);await run(browser,server.origin,true);
    assert.deepEqual(failures,[]);
    console.log('PASS: independent temp library, no remote requests or runtime exceptions')
  }finally{
    await browser?.close();await server?.close();
    if(path.dirname(tmp)===path.resolve(os.tmpdir())&&path.basename(tmp).startsWith('paperstudio-interactions-'))fs.rmSync(tmp,{recursive:true,force:true,maxRetries:4});
  }
})().catch(e=>{console.error(e.message);process.exitCode=1});
