'use strict';
const {chromium,launch,samples}=require('./fixture_browser.cjs'),assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
const sample=String.raw`## 模型与误差

**水平偏移**与$\tan\alpha$、\(d_h\)相关。

\[
\begin{aligned}
r_i &= \frac{dh_i}{\tan\alpha_i} \\
    &= a\cos(b-\Psi_i)+c
\end{aligned}
\]

$$\begin{bmatrix}1 & 0\\0 & 1\end{bmatrix}$$

|变量|含义|
|--|--|
|$a$|长度|

- 仅记录**一次**
- 避免重复

> 保留条件

![图片](https://example.com/image.png)

<img src="https://example.com/test.png">

[危险链接](javascript:alert(1))
`+'\n\n'+'```js\nconst literal = "$x$";\n```\n\n```math\n\\sum_{k=1}^{n} z^k\n```';
(async()=>{
 const b=await chromium.launch(launch);
 try{
 for(const {id:pid,file} of samples()){
  const ctx=await b.newContext({offline:true,viewport:{width:1500,height:970}});
  const p=await ctx.newPage(),errors=[],net=[];p.setDefaultTimeout(4500);
  p.on('request',r=>{if(/^https?:/.test(r.url()))net.push(r.url())});p.on('pageerror',e=>errors.push(e.message));
  await p.goto(pathToFileURL(path.resolve(file)).href+'#u2');
  await p.waitForFunction(()=>window.PaperTypeset&&document.querySelector('main .ps-math'));
  assert.equal(await p.locator('main .ps-tex-source').count(),0);
  assert.ok(await p.evaluate(()=>[...document.fonts].some(x=>x.family.includes('KaTeX')&&x.status==='loaded')));
  assert.ok(await p.locator('#u2 .english .mfrac').count());
  const link=p.locator('#u0 .chinese [data-term=GRID]').first();await link.click();
  assert.equal(await p.locator('#termPanel').getAttribute('data-sense'),'GRID');await p.keyboard.press('Escape');
  const k='u3';await p.locator('#'+k+' .derivation-entry').first().click();
  await p.locator('.dp-line .katex').first().waitFor();
  await p.locator('.dp-line .dp-math').first().click();
  await p.locator('.dp-extra .katex').first().waitFor();
  assert.equal(await p.locator('.dp-math .ps-tex-source').count(),0);
  await p.locator('.dp-line .katex').first().click({button:'right'});
  assert.ok(await p.locator('.ps-copy-tex').isVisible());await p.keyboard.press('Escape');
  assert.ok(await p.locator('#termPanel').isVisible());await p.keyboard.press('Escape');
  await p.locator('#workspace [data-tab=notes]').click();await p.locator('#nbBody').fill(sample);
  await p.locator('[data-do=preview]').click();assert.equal(await p.locator('#nbBody').isVisible(),false);const preview=p.locator('.ps-note-preview');await preview.waitFor();
  const check=async host=>{
   assert.equal(await host.locator('.katex').count(),6,await host.locator('.ps-tex-source').allTextContents().then(items=>items.join(' / ')));
   assert.ok(await host.locator('strong').count());assert.ok(await host.locator('table').count());
   assert.ok(await host.locator('ul>li').count());assert.ok(await host.locator('pre code').count());
   assert.equal(await host.locator('pre .katex,img,a[href^="javascript:"],script').count(),0)
  };
  await check(preview);await p.locator('[data-do=save]').click();
  await check(p.locator('.notecard').first());await p.locator('#workspace [data-tab=ai]').click();
  await p.locator('[data-do=prefs]').click();const box=p.locator('#pasteAnswer');await box.evaluate(el=>el.closest('details').open=true);
  await box.fill(sample);await p.locator('[data-do=receive]').click();await check(p.locator('#answer'));
  await p.locator('[data-do=allAnswer]').click();assert.equal(await p.locator('#nbBody').inputValue(),sample);
  await p.setViewportSize({width:390,height:844});await p.waitForTimeout(260);
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  assert.deepEqual(errors,[]);assert.deepEqual(net,[]);console.log(pid,'offline KaTeX, symbols, derivation, Markdown, note draft, answer and mobile passed');
  await ctx.close()
 }
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
