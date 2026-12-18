// Copyright (C) 2026 cheer · SPDX-License-Identifier: AGPL-3.0-only
// Run node tools/showcase/check.cjs [--capture]. Uses the installed Edge by
// default on Windows, or set PLAYWRIGHT_CHANNEL=chromium for bundled Chromium.
'use strict';
const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url'),os=require('node:os');
const base=path.resolve(__dirname,'../..'),assets=path.join(base,'docs/assets');
const file=pathToFileURL(path.join(base,'docs/index.html')).href;
const capture=process.argv.includes('--capture');
const work=capture?fs.mkdtempSync(path.join(os.tmpdir(),'showcase-')):null;
const minutes=[],failures=[];
const icons=fs.readFileSync(path.join(assets,'icon.svg'),'utf8');
const artwork=fs.readFileSync(path.join(__dirname,'ice.svg'),'utf8');
const image=s=>'data:image/svg+xml;base64,'+Buffer.from(s).toString('base64');
async function snapshot(page,duration){
 if(!work)return;
 await page.screenshot({path:path.join(work,`${minutes.length}.png`)});minutes.push(duration);
}
async function drawCard(browser){
 const page=await browser.newPage({viewport:{width:1280,height:640},offline:true});
 await page.setContent(`<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#103d42 url('${image(artwork)}') 67% center /cover no-repeat;color:#f5fbf7;font-family:'Segoe UI',sans-serif;padding:68px 74px}header{font-weight:600;display:flex;align-items:center;font-size:32px;gap:14px;letter-spacing:-1px}img{width:53px;height:53px}h1{font:normal 92px/1.03 Georgia,serif;letter-spacing:-3.5px;margin:102px 0 42px}em{color:#def0da}p{font:400 23px/1.5 'Segoe UI',sans-serif;color:#d0e6e2;margin:0}footer{margin-top:64px;color:#c7e2db;font-size:16px;letter-spacing:1px}</style><header><img src="${image(icons)}">Paper Studio</header><h1>Read beyond<br><em>translation.</em></h1><p>A local-first research workspace.</p><footer>OPEN SOURCE　 / 　AGPL-3.0-only　 / 　cheer</footer>`);
 await page.screenshot({path:path.join(assets,'social.png')});await page.close();
}
async function open(browser,width,height){
 const page=await browser.newPage({offline:true,colorScheme:'light',viewport:{width,height},hasTouch:width<500});
 page.on('pageerror',e=>failures.push(e.message));page.on('request',r=>{if(!['file:','data:'].includes(new URL(r.url()).protocol))failures.push('Unexpected request: '+r.url().slice(0,100))});
 page.on('console',e=>{if(e.type()==='error')failures.push(e.text().slice(0,150))});page.setDefaultTimeout(5000);
 await page.goto(file);await page.evaluate(()=>document.fonts.ready);await page.waitForSelector('#related button',{state:'attached'});await page.waitForTimeout(100);
 assert.equal(await page.locator('.pair').count(),9);assert.equal(await page.locator('.ps-tex-source').count(),0);
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
 assert.equal(await page.locator('#height').textContent(),'−2.31 m');return page;
}
async function desktop(browser){
 const p=await open(browser,1440,960);if(capture)await p.screenshot({path:path.join(assets,'reader.png')});await snapshot(p,1600);
 await p.click('#u1');await p.locator('#unit-tag').getByText('§ 02').waitFor();await snapshot(p,1300);
 await p.click('#grammar summary');assert(await p.locator('#syntax').isVisible());await snapshot(p,1200);await p.click('#grammar summary');
 await p.click('#related button:first-child');assert(await p.locator('#demo-panel[open] h3').isVisible());await p.click('#demo-panel .close');
 await p.click('#u0');const slider=p.locator('#shift');await slider.focus();
 for(const val of [-2,0,2,4,6,8]){await slider.press('ArrowRight');for(let i=0;i<3;i++)await slider.press('ArrowRight');assert.equal(await slider.inputValue(),String(val));await snapshot(p,val===8?900:160)}
 assert.equal(await p.locator('#height').textContent(),'+4.62 m');await p.locator('#slope').press('Home');assert.equal(await p.locator('#height').textContent(),'0.00 m');await p.click('#reset-lab');
 await p.click('.proof-link');assert.equal(await p.locator('.step:visible').count(),1);await snapshot(p,700);
 for(let k=2;k<=5;k++){await p.getByText('下一步',{exact:true}).click();assert.equal(await p.locator('.step:visible').count(),k);if(k===4)await snapshot(p,1450)}
 assert.equal(await p.locator('#demo-panel .ps-tex-source').count(),0);await p.click('#demo-panel .close');
 await p.locator('.rail').getByText('论文脉络',{exact:true}).click();await snapshot(p,1000);await p.click('#zoom-more');assert.equal(await p.locator('.map-detail').count(),9);await snapshot(p,1200);if(capture)await p.screenshot({path:path.join(assets,'map.png')});
 await p.click('#zoom-more');assert.equal(await p.locator('#level').innerText(),'句子');await p.click('#fit-story');await p.locator('.map-topic').nth(1).click();await p.locator('#u2.selected').waitFor();await p.click('#u3');await p.waitForTimeout(280);await snapshot(p,1300);
 await p.click('#skin');assert.equal(await p.locator('html').getAttribute('data-theme'),'night');await snapshot(p,1350);
 const top=()=>p.locator('#u3').evaluate(n=>n.getBoundingClientRect().top);const initial=await top();await p.click('#larger');await p.waitForTimeout(200);const scale=await p.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue('--size'));assert.equal(scale,'19px');await p.click('#smaller');await p.waitForTimeout(350);
 await p.reload();await p.waitForTimeout(450);assert.equal(await p.locator('html').getAttribute('data-theme'),'night');assert.equal(await p.locator('.pair.selected').getAttribute('id'),'u3');assert(Math.abs(initial-await top())<2.1,`Position moved: ${initial} -> ${await top()}`);
 await p.selectOption('#mode','zh');assert(!await p.locator('#u3 .english').isVisible());await p.selectOption('#mode','en');assert(!await p.locator('#u3 .chinese').isVisible());await p.selectOption('#mode','focus');assert(!await p.locator('#margin').isVisible());await p.selectOption('#mode','both');await p.click('#find');await p.fill('#query','等高线');await p.locator('.hit').first().click();assert.equal(await p.locator('.pair.selected').getAttribute('id'),'u5');
 await p.click('#glossary');assert.equal(await p.locator('.field-term').count(),7);await p.keyboard.press('Escape');await p.close();
 console.log('PASS desktop: bilingual reading, explanations, syntax, concepts, 5 derivation steps, experiment, story tiers, search, theme, saved position');
}
async function narrow(browser){
 for(const width of [320,390,768,1024,1280,1920]){
  const p=await open(browser,width,844);
  if(width<500){await p.tap('#u0');await p.waitForSelector('#margin.mobile');await p.tap('.dismiss-note');await p.tap('#navBtn');await p.locator('#drawer').getByText('坡面实验',{exact:true}).tap();await p.waitForSelector('#margin.mobile');await p.locator('#shift').press('End');assert.equal(await p.locator('#height').textContent(),'+4.62 m');await p.tap('.dismiss-note');
   if(width>=390){await p.tap('#mobile-map');await p.tap('#zoom-more');await p.locator('#story .close').tap();assert(!await p.locator('#story').isVisible())}
   await p.tap('#glossary');await p.locator('.field-term').first().tap();await p.tap('#demo-panel .close');if(capture&&width===390){await p.evaluate(()=>scrollTo(0,0));await p.screenshot({path:path.join(assets,'mobile.png')})}
  }
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width);await p.close();
 }
 console.log('PASS 320, 390, 768, 1024, 1280, 1920 px; touch, dialogs and no horizontal overflow');
}
(async()=>{const browser=await chromium.launch({channel:process.env.PLAYWRIGHT_CHANNEL||(process.platform==='win32'?'msedge':'chromium'),headless:true});try{
 if(capture)await drawCard(browser);await desktop(browser);await narrow(browser);assert.deepEqual(failures,[]);console.log('PASS offline; no external request or console errors');
 if(capture){fs.writeFileSync(path.join(work,'delays.json'),JSON.stringify(minutes));const cp=require('node:child_process');cp.execFileSync(process.env.PYTHON||'python',['-B',path.join(__dirname,'animation.py'),work],{stdio:'inherit'})}
}finally{await browser.close();if(work&&path.dirname(work)===os.tmpdir()&&path.basename(work).startsWith('showcase-'))fs.rmSync(work,{force:true,recursive:true})}})().catch(e=>{console.error(e,failures);process.exitCode=1});


