const {chromium,launch}=require('./fixture_browser.cjs'),assert=require('node:assert/strict'),{pathToFileURL}=require('url');
(async()=>{
 const b=await chromium.launch(launch);
 const url=process.argv[2],ext=[],errors=[];assert.match(url,/^http:\/\/127\.0\.0\.1:[0-9]{4,5}$/);assert.notEqual(new URL(url).port,'8765');
 try{
 const ctx=await b.newContext({viewport:{width:1440,height:900}});
 await ctx.route('**/*',r=>{const href=r.request().url();if(/^https?:/.test(href)&&!href.startsWith(url+'/')){ext.push(href);return r.abort()}return r.continue()});
 const page=async()=>{const p=await ctx.newPage();p.setDefaultTimeout(6500);p.on('pageerror',e=>errors.push(e.message));return p};
 const p=await page();
 await p.goto(url);await p.locator('article h2 a').first().waitFor();
 const f=url+'/library/sample-valley/published/reader.html',n=url+'/library/sample-ridge/published/reader.html';
 await p.locator('#q').fill('ridgeprobe08');await p.locator('a[href*="#u13"]').first().click();await p.waitForTimeout(550);
 assert.deepEqual(errors,[]);assert.equal(await p.evaluate(()=>study.ctx.id),'u13');assert.match(await p.locator('#u13').innerText(),/ridgeprobe08/);assert.equal(await p.locator('[data-tab=ai]').count(),0);
 await p.locator('#u0 [data-term=GRID]').first().click();assert.match(await p.locator('#termPanel').innerText(),/数字高程模型/);await p.keyboard.press('Escape');
 let a=await p.evaluate(async()=>{let x=await fetch('/api/ask',{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'2'},body:JSON.stringify({paper:PAPER.id,enabled:true})});return x.status});assert.equal(a,403);
 await p.goto(pathToFileURL(process.argv[3]).href);await p.waitForTimeout(300);assert.deepEqual(errors,[]);assert.equal(await p.locator('[data-tab=ai]').count(),0);assert.ok(await p.locator('#u0 [data-term=GRID]').count());
 await p.goto(f+'#u14');await p.waitForTimeout(550);assert.equal(await p.evaluate(()=>study.ctx.id),'u14');
 await p.locator('#mode').selectOption('pdf');await p.locator('.ps-pdf img').evaluate(e=>e.decode());assert.match(await p.locator('.ps-pdf img').getAttribute('src'),/\/2$/);
 await p.locator('#mode').selectOption('both');
 await p.locator('[data-tab=ai]').click();await p.locator('[data-do=prefs]').click();await p.locator('#ps-transport').selectOption('service');assert.ok(await p.locator('#ps-scope').isVisible());await p.locator('#question').fill('当前段落');await p.locator('[data-do=context]').click();assert.ok((await p.locator('#notebook textarea').inputValue()).includes('valleyprobe09'));await p.locator('#archiveDialog .close').click();
 const other=await page();await other.goto(f+'#u3');await other.waitForTimeout(350);
 for(const x of [p,other])await x.locator('[data-tab=notes]').click();
 await p.locator('#nbBody').fill('test-in-tab-one');await other.locator('#nbBody').fill('test-in-tab-two');
 await p.locator('[data-do=save]').click();await other.locator('[data-do=save]').click();await p.waitForTimeout(700);
 const after=await p.evaluate(async()=>await PS.api('state'));assert.ok(after.records.some(r=>r.kind==='note'&&r.value.body==='test-in-tab-one'&&r.value.anchor==='u14'));assert.ok(after.records.some(r=>r.kind==='note'&&r.value.body==='test-in-tab-two'&&r.value.anchor==='u3'));
 const fresh=await b.newContext();await fresh.route('**/*',r=>new URL(r.request().url()).origin===url?r.continue():r.abort());const z=await fresh.newPage();await z.goto(f+'#u14');await z.waitForTimeout(350);await z.locator('[data-tab=notes]').click();assert.match(await z.locator('#workspace').innerText(),/test-in-tab-one/);await fresh.close();
 await p.goto(f+'#term-GRID');await p.locator('#termPanel').waitFor();await p.locator('#termPanel textarea').fill('term has meaning');await p.waitForTimeout(500);await p.reload();await p.locator('#termPanel').waitFor();assert.equal(await p.locator('#termPanel textarea').inputValue(),'term has meaning');await p.keyboard.press('Escape');
 await p.goto(url);await p.locator('[data-tab=概念]').click();await p.locator('#q').fill('DEM');await p.locator('.term-link').first().waitFor();
 await p.locator('[data-tab=笔记]').click();await p.locator('#q').fill('test-in-tab-one');await p.waitForTimeout(350);assert.ok((await p.locator('#rows').innerText()).includes('test-in-tab-one'));await p.locator('[data-tab=管理]').click();await p.getByText('立即备份').click();
 assert.deepEqual(errors,[]);assert.deepEqual(ext,[]);
 console.log('PASS · shelf, deep links, restricted AI and export, original pages, two concurrent tabs, new profile, concepts, search and archive.');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})

