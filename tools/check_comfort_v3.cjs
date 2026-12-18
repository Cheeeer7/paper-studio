'use strict';
// Local-only QA. Run from the project root with Node and Playwright installed.
const {chromium,launch,samples}=require('./fixture_browser.cjs');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const {pathToFileURL}=require('node:url');
const specs=samples().map(({id,file,dir})=>({id,file,dir,anchor:'u12',pairs:36,long:1,expect:/水平距离/,next:'u13'}));
const qa=specs[0].dir;
const sleep=t=>new Promise(r=>setTimeout(r,t));
async function settle(p){
 await p.evaluate(async()=>{
  await document.fonts.ready;
  await Promise.all(document.getAnimations().filter(a=>a.effect.getTiming().iterations!==Infinity)
                .map(a=>a.finished.catch(()=>{})));
  await new Promise(f=>requestAnimationFrame(()=>requestAnimationFrame(f)))
 });
 await sleep(180);
}
async function textSnapshot(p){
 return p.locator('main .pair').evaluateAll(rows=>rows.map(el=>[el.id,...['.english','.chinese'].map(sel=>el.querySelector(sel)?.textContent)]));
}
async function pinPosition(p,id,y=165){
 const a=p.locator('#'+id);
 await a.evaluate((n,y)=>window.scrollBy({top:n.getBoundingClientRect().top-y,behavior:'instant'}),y);
 await settle(p);
 await a.locator('.idline span').first().click();
 await settle(p);
 assert.equal(await p.evaluate(()=>study.ctx.id),id,'click should select the expected sentence');
 const top=await a.evaluate(el=>el.getBoundingClientRect().top);
 assert.ok(top>45&&top<450,'reader anchor outside working viewport: '+top);
 return top
}
async function measure(p,id,top,reason){
 await settle(p);
 const delta=await p.locator('#'+id).evaluate((el,top)=>el.getBoundingClientRect().top-top,top);
 assert.ok(Math.abs(delta)<=2,reason+' shifted '+id+' by '+delta+'px');
 return Math.abs(delta)
}
async function dimensions(p,ex,columns){
 const info=await p.evaluate(id=>{
  const a=document.getElementById(id);
  const c=a.querySelector('.chinese'),e=a.querySelector('.english');
  const C=c.getBoundingClientRect(),E=e.getBoundingClientRect();
  const maxRight=Math.max(C.right,E.right);
  return {width:innerWidth,overflow:document.documentElement.scrollWidth-document.documentElement.clientWidth,
   columns:C.left>=E.right-1&&Math.abs(C.top-E.top)<2,
   stacked:C.top>=E.bottom-1,
   maxRight,clipped:maxRight>a.getBoundingClientRect().right+1,
   selector:a.className,mode:document.body.dataset.mode,
   size:[getComputedStyle(e).fontSize,getComputedStyle(c).fontSize],
   rail:getComputedStyle(document.querySelector('#margin')).display,
   more:document.querySelectorAll('main .pair.para-start').length};
 },ex.anchor);
 console.log(ex.id,JSON.stringify(info));
 assert.equal(info.mode,'both');
 assert.ok(info.overflow<=1,'horizontal document overflow: '+info.overflow+'px');
 assert.ok(!info.clipped,'bilingual text clipped');
 assert.deepEqual(info.size,['18px','17px']);
 assert.ok(info.more>15,'paragraph structure missing');
 if(columns)assert.ok(info.columns,'expected wide parallel alignment at '+info.width);
 else assert.ok(info.stacked,'expected compact stacked translation at '+info.width);
}
async function scientific(p,spec,top){
 const panel=p.locator('#workspace'),content=panel.locator('.science');
 await content.waitFor();
 const lesson=await p.evaluate(a=>PAPER.lessons[a],spec.anchor);
 const explanation=await content.locator('.dp-body').innerText();
 assert.equal(explanation.replace(/\s/g,''),lesson.explanation.replace(/\s/g,''));
 assert.match(explanation,spec.expect);
 assert.notEqual(explanation.trim(),(await p.locator('#'+spec.anchor+' .chinese').innerText()).trim(),'explanation repeated translation');
 assert.ok(lesson.syntax.length>8,'missing sentence-specific syntax');
 assert.equal(await panel.locator('.sp-pane>h3').innerText(),lesson.gist);
 const toggle=panel.locator('[data-do=pinLesson]');
 await toggle.click();
 assert.equal(await toggle.getAttribute('aria-pressed'),'true');
 await p.locator('#'+spec.next+' .idline span').first().click();
 assert.equal(await p.evaluate(()=>study.ctx.id),spec.anchor,'pinned explanation changed when selecting next sentence');
 await toggle.click();
 assert.equal(await p.evaluate(()=>study.ctx.id),spec.next,'unpin did not follow new selection');
 await p.locator('#'+spec.anchor+' .idline span').first().click();
 const syntax=panel.locator('details.lesson-fold').filter({hasText:'句子结构'}).first();
 assert.equal(await syntax.evaluate(el=>el.open),false,'syntax must start folded');
 await syntax.locator('summary').click();
 assert.ok((await syntax.locator('p').innerText()).includes(lesson.syntax.slice(0,8)));
 await measure(p,spec.anchor,top,'syntax expansion');
 const context=panel.locator('details.lesson-fold').filter({hasText:'关联原文与数据'}).first();
 await context.locator(':scope > summary').click();await measure(p,spec.anchor,top,'source group');
 const button=context.locator(':scope > [data-peek]').first(),url=p.url();
 const anchor=await button.getAttribute('data-peek');
 assert.ok(lesson.context_links.includes(anchor)||lesson.source_refs?.includes(anchor),'first link is not a curated source');
 await button.evaluate(b=>{const box=b.closest('#margin'),r=b.getBoundingClientRect(),area=box.getBoundingClientRect();if(r.bottom>area.bottom-12)box.scrollTop+=r.bottom-area.bottom+80});
 await measure(p,spec.anchor,top,'source trigger revealed');
 await button.click();const preview=panel.locator('#local-peek');
 await preview.waitFor();
 assert.equal(await preview.getAttribute('data-peek-card'),anchor);
 assert.ok((await preview.locator('.peek-scroll').innerText()).trim().length>20);
 assert.equal(p.url(),url);
 await measure(p,spec.anchor,top,'source preview');
 await p.keyboard.press('Escape');
 await preview.waitFor({state:'detached'});
 assert.ok(await button.evaluate(e=>document.activeElement===e),'source trigger lost keyboard focus');
 await measure(p,spec.anchor,top,'source dismissal');
 await context.locator(':scope > summary').click();
 await syntax.locator('summary').click();
 await panel.evaluate(e=>e.closest('#margin').scrollTop=0);
}
async function desktop(b,spec,file){
 const ctx=await b.newContext({offline:true,serviceWorkers:'block',viewport:{width:1920,height:1080}});
 const p=await ctx.newPage(),errors=[],network=[];
 p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))network.push(new URL(r.url()).origin)});
 p.setDefaultTimeout(5200);
 try{
  await p.goto(file);await settle(p);
  assert.equal(await p.evaluate(()=>PAPER.id),spec.id);
  const before=await textSnapshot(p);assert.equal(before.length,spec.pairs);
  const stats=await p.evaluate(()=>{
   const lessons=PAPER.lessons||{},rows=[...document.querySelectorAll('main .pair')];
   return {count:Object.keys(lessons).length,
     unknown:rows.filter(n=>!lessons[n.id]?.explanation).map(n=>n.id),
     syntax:rows.filter(n=>lessons[n.id]?.syntax).length,
     broken:rows.flatMap(n=>[...(lessons[n.id]?.context_links||[]),...(lessons[n.id]?.source_refs||[])].filter(k=>!document.getElementById(k)))}
  });
  assert.equal(stats.count,spec.pairs);assert.ok(stats.syntax>=spec.long);assert.deepEqual(stats.broken,[]);assert.deepEqual(stats.unknown,[]);
  const initial=p.locator('#workspace [data-dp^="detail-paragraph-u0-"]');
  const detail=await p.evaluate(()=>PAPER.depth?.u0);
  assert.ok(detail);
  await initial.getByRole('button',{name:'展开详细解释'}).click();
  assert.equal(await initial.locator('.dp-insert').textContent(),detail);
  await p.reload();await settle(p);
  assert.equal(await initial.locator('.dp-insert').textContent(),detail,'expanded paragraph not remembered');
  await initial.getByRole('button',{name:'恢复原解释'}).click();
  await initial.getByRole('button',{name:'展开已有详解'}).click();
  assert.equal(await initial.locator('.dp-insert').textContent(),detail,'cached expansion unavailable offline');
  let top=await pinPosition(p,spec.anchor);
  await scientific(p,spec,top);await settle(p);
  await p.screenshot({path:path.join(qa,'v3-'+spec.id+'-wide.png')});
  for(const [width,height,parallel] of [[1280,800,false],[1920,1080,true],[2560,1440,true],[3840,1800,true]]){
   await p.setViewportSize({width,height});await settle(p);
   top=await pinPosition(p,spec.anchor);
   await dimensions(p,spec,parallel);
   const max=[];
   for(const [key,mode,showEN,showZH] of [['c','zh',false,true],['e','en',true,false],['b','both',true,true]]){
    await p.keyboard.press('Alt+'+key);
    max.push(await measure(p,spec.anchor,top,'Alt+'+key));
    assert.equal(await p.locator('#mode').inputValue(),mode);
    assert.equal(await p.locator('#'+spec.anchor+' .english').isVisible(),showEN);
    assert.equal(await p.locator('#'+spec.anchor+' .chinese').isVisible(),showZH)
   }
   for(const id of ['larger','smaller','skin','skin','skin','skin']){
    await p.locator('#'+id).click();
    max.push(await measure(p,spec.anchor,top,id));
   }
   await p.evaluate(()=>PaperLayout.update({...PaperLayout.value,mode:'stack'}));
   max.push(await measure(p,spec.anchor,top,'stack'));
   await p.evaluate(()=>PaperLayout.update({...PaperLayout.value,mode:'auto'}));
   max.push(await measure(p,spec.anchor,top,'auto'));
   console.log(spec.id,width,'max anchor movement',Math.max(...max).toFixed(2)+'px');
  }
  assert.deepEqual(await textSnapshot(p),before,'original or translation changed');
  assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
 }finally{await ctx.close()}
}
async function compact(b,spec,file,width,height,scale,touch){
 const ctx=await b.newContext({offline:true,serviceWorkers:'block',hasTouch:touch,deviceScaleFactor:scale,viewport:{width,height},reducedMotion:'reduce'});
 try{
  const p=await ctx.newPage(),network=[],errors=[];
  p.setDefaultTimeout(5400);
  p.on('pageerror',e=>errors.push(e.message));p.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url())});
  await p.goto(file+'#'+spec.anchor);await settle(p);
  assert.equal(await p.evaluate(()=>study.ctx.id),spec.anchor);await dimensions(p,spec,false);
  const pos=await p.locator('#'+spec.anchor).evaluate(el=>el.getBoundingClientRect().top);
  if(touch){
   if(!await p.locator('#margin').isVisible())await p.locator('#notesBtn').tap();
   await p.locator('#workspace .science').waitFor();
   await p.screenshot({path:path.join(qa,'v3-'+spec.id+'-mobile.png')});
   await p.locator('#workspace [data-do=hide]').tap();
   assert.ok(!await p.locator('#margin').isVisible());
   await measure(p,spec.anchor,pos,'touch panel dismissal')
  }else{
   assert.equal(await p.evaluate(()=>devicePixelRatio),2);
   await p.locator('#mode').selectOption('zh');
   await measure(p,spec.anchor,pos,'equivalent 200% zoom Chinese');
   await p.locator('#mode').selectOption('both');
   await measure(p,spec.anchor,pos,'equivalent 200% zoom bilingual');
  }
  assert.deepEqual(errors,[]);assert.deepEqual(network,[]);
 }finally{await ctx.close()}
}
(async()=>{
 fs.mkdirSync(qa,{recursive:true});
 const b=await chromium.launch(launch);
 let failed=0;
 try{
  for(const [i,spec] of specs.entries()){
   const file=pathToFileURL(spec.file).href;
   for(const [label,run] of [['desktop',()=>desktop(b,spec,file)],['mobile',()=>compact(b,spec,file,390,844,1,true)],['200%-equivalent',()=>compact(b,spec,file,960,540,2,false)]]){
    try{await run();console.log('PASS',spec.id,label)}
    catch(e){failed++;console.error('FAIL',spec.id,label,String(e.stack).slice(0,900))}
   }
  }
 }finally{await b.close()}
 if(failed)process.exitCode=1
})().catch(e=>{console.error(e);process.exitCode=1});
