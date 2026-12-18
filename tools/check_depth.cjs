// Run with Node + Playwright. All writes stay in disposable, offline browser contexts.
'use strict';
const {chromium,launch,samples:makeSamples}=require('./fixture_browser.cjs');
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

const samples=makeSamples().map(({id,file})=>({pid:id,file,term:'GRID',at:'u0',formula:'u3',sense:'BIAS'}));
async function settle(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all(document.getAnimations().filter(a => a.effect.getTiming().iterations !== Infinity)
      .map(a => a.finished.catch(()=>{})));
    await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  });
}
async function scrollPos(page) {return page.evaluate(() => scrollY)}
async function stable(page, y, message) {
  await settle(page);
  const now=await scrollPos(page);
  assert.ok(Math.abs(now-y)<=2, message+': '+y+' → '+now);
}
async function snapshot(page) {
  // Compare the full bilingual text, not just whichever line happens to be visible.
  return page.locator('main .pair').evaluateAll(rows=>rows.map(r=>[r.id,...['.english','.chinese'].map(s=>r.querySelector(s)?.textContent)]));
}
async function check(browser,s,file) {
  const ctx=await browser.newContext({offline:true,serviceWorkers:'block',viewport:{width:1520,height:960}});
  const p=await ctx.newPage(),errors=[],requests=[];
  p.setDefaultTimeout(6000);
  p.on('pageerror', e=>errors.push(e.message));
  p.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(new URL(r.url()).origin)});
  try {
    await p.goto(pathToFileURL(path.resolve(file)).href);
    await settle(p);
    const meta=await p.evaluate(({term,sense})=>{
      const t=PAPER.terms.find(x=>x.id===term),eq=PAPER.terms.find(x=>x.id===sense);
      return {pid:PAPER.id,full:PAPER.depth.u0,brief:t.brief,detail:t.detail,steps:eq.derivation,lemmas:eq.formula.lemmas};
    },s);
    assert.equal(meta.pid,s.pid);
    assert.ok(meta.full&&meta.detail&&meta.steps.length>=3);
    const before=await snapshot(p);
    assert.ok(before.length===36);
    const paragraph=p.locator('#workspace [data-dp^="detail-paragraph-u0-"]');
    const initial=await paragraph.locator('.dp-body').textContent();
    const y0=await scrollPos(p);
    await paragraph.getByRole('button',{name:'展开详细解释'}).click();
    assert.equal(await paragraph.locator('.dp-insert').textContent(),meta.full);
    await stable(p,y0,'段落展开改变阅读位置');
    await p.reload();await settle(p);
    assert.equal(await paragraph.locator('.dp-insert').textContent(),meta.full,'段落刷新后丢失');
    await paragraph.getByRole('button',{name:'恢复原解释'}).click();
    assert.equal(await paragraph.locator('.dp-body').textContent(),initial);
    await p.reload();await settle(p);
    assert.equal(await paragraph.locator('.dp-body').textContent(),initial,'手动收起后又展开');
    assert.equal(await paragraph.locator('.dp-insert').count(),0);
    await paragraph.getByRole('button',{name:'展开已有详解'}).click();
    assert.equal(await paragraph.locator('.dp-insert').textContent(),meta.full);
    console.log(s.pid,'paragraph saved, restored, reopened');

    const term=p.locator('#'+s.at+' .chinese [data-term="'+s.term+'"]').first();
    await term.scrollIntoViewIfNeeded();await settle(p);
    const y1=await scrollPos(p),panel=p.locator('#termPanel'),brief=panel.locator(':scope > .ps-brief').first();
    await term.click();
    assert.equal(await brief.locator('.dp-body').textContent(),meta.brief);
    await brief.getByRole('button',{name:'展开详细解释'}).click();
    assert.equal(await brief.locator('.dp-insert').textContent(),meta.detail);
    await p.keyboard.press('Escape');
    await panel.waitFor({state:'hidden'});
    await stable(p,y1,'概念关闭改变阅读位置');
    await term.click();
    assert.equal(await brief.locator('.dp-body').textContent(),meta.brief,'重开概念时未优先显示定义');
    assert.equal(await brief.locator('.dp-insert').count(),0);
    await brief.getByRole('button',{name:'展开已有详解'}).click();
    assert.equal(await brief.locator('.dp-insert').textContent(),meta.detail);
    await p.keyboard.press('Escape');
    await panel.waitFor({state:'hidden'});
    console.log(s.pid,'concept definition restored; explanation cached');

    const entry=p.locator('#'+s.formula+' .derivation-entry').filter({hasText:'错位高差'});
    await entry.scrollIntoViewIfNeeded();await settle(p);
    const y2=await scrollPos(p);
    await entry.click();await settle(p);
    const proof=panel.locator('details.dp-formula[open]'),rows=proof.locator('.dp-line');
    assert.equal(await rows.count(),meta.steps.length);
    const row=i=>rows.nth(i);
    const line=i=>row(i).locator(':scope > .dp-math');
    await line(0).click();
    assert.equal(await row(0).locator('.dp-extra .dp-working > .dp-math').count(),meta.steps[0].between.length);
    await line(2).click({modifiers:['Shift']});
    const selected=async()=>proof.locator('.dp-line.dp-chosen').evaluateAll(xs=>xs.map(x=>Number(x.dataset.step)));
    assert.deepEqual(await selected(),[0,1,2]);
    const midCount=meta.steps.slice(0,3).flatMap(x=>x.between).length;
    assert.equal(await row(2).locator('.dp-extra .dp-working > .dp-math').count(),midCount);
    await stable(p,y2,'局部推导改变正文位置');

    const source=row(0).locator('.dp-refs > button[aria-expanded]').first(),url=p.url();
    await source.click();
    const snippet=row(0).locator('.dp-refs > .ps-snippet:visible').first();
    await snippet.waitFor();
    assert.ok((await snippet.locator('p').first().innerText()).trim().length>0);
    assert.equal(p.url(),url);
    await stable(p,y2,'原位预览发生跳转');
    await source.click();
    assert.equal(await snippet.count(),0);
    const step=meta.steps.findIndex(x=>x.uses?.length);
    assert.ok(step>=0);
    const lemma=meta.lemmas[meta.steps[step].uses[0]];
    const link=row(step).getByRole('button',{name:'展开依据：'+lemma.name,exact:true});
    await link.scrollIntoViewIfNeeded();await settle(p);
    const panelY=await panel.evaluate(e=>e.scrollTop);
    await link.click();
    assert.equal(await proof.locator('.dp-proof-content > h4').textContent(),lemma.name);
    assert.equal(await rows.count(),lemma.steps.length);
    await line(0).click();
    assert.equal(await row(0).locator('.dp-extra .dp-working > .dp-math').count(),lemma.steps[0].between.length);
    await proof.getByRole('button',{name:'返回上一层推导'}).click();
    await settle(p);
    assert.equal(await rows.count(),meta.steps.length);
    const restored={selection:await selected(),steps:await row(2).locator('.dp-extra .dp-working > .dp-math').count(),
      positionPreserved:Math.abs(await panel.evaluate(e=>e.scrollTop)-panelY)<=2};
    await p.keyboard.press('Escape');
    await panel.waitFor({state:'hidden'});
    await stable(p,y2,'关闭推导改变阅读位置');
    const after=await snapshot(p);
    assert.equal(after.length,before.length);
    before.forEach((pair,i)=>assert.deepEqual(after[i],pair,pair[0]+'原文或译文被修改'));
    assert.deepEqual(errors,[]);
    assert.deepEqual(requests,[]);
    console.log(s.pid,before.length,'bilingual pairs intact; range, source, position and offline checks pass');
    assert.deepEqual(restored,{selection:[0,1,2],steps:midCount,positionPreserved:true},'辅助公式返回后应保留多行选择、补充推导和滚动位置');
    console.log(s.pid,'auxiliary proof restored');
  } finally {await ctx.close()}
}
(async()=>{
  const browser=await chromium.launch(launch);
  try{
    let failures=0;
    for(const [i,s] of samples.entries()){
      const file=s.file;
      try{await check(browser,s,file)}catch(e){console.error(s.pid,e);failures++}
    }
    if(failures)process.exitCode=1;
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
