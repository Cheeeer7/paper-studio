// Hover, term annotations, search and navigation on both synthetic editions.
'use strict';
const {offline}=require('./fixture_browser.cjs');
const assert=require('node:assert/strict');
offline(async(page,entry)=>{
  const term=page.locator('#u0 .chinese [data-term=GRID]').first();
  await term.scrollIntoViewIfNeeded();await term.hover();await page.locator('.ps-tip').waitFor();
  await page.locator('.ps-tip').hover();await page.waitForTimeout(240);assert(await page.locator('.ps-tip').isVisible());
  await page.keyboard.press('Escape');const y=await page.evaluate(()=>scrollY);
  await term.click();await page.locator('#termPanel').waitFor();
  assert.match(await page.locator('#termPanel').innerText(),/数字高程模型/);
  await page.locator('#termPanel textarea').fill('independent test');await page.keyboard.press('Escape');
  assert.ok(Math.abs((await page.evaluate(()=>scrollY))-y)<=2);
  await page.reload();await term.click();assert.equal(await page.locator('#termPanel textarea').inputValue(),'independent test');
  await page.keyboard.press('Escape');await page.locator('.rail nav a').nth(3).click();
  await page.waitForFunction(()=>study.ctx.id!=='u0');
  await page.locator('#find').click();await page.locator('#query').fill(entry.id==='sample-ridge'?'8301':'8302');
  await page.locator('.hit').first().click();await page.waitForFunction(()=>study.ctx.id==='t1');
  await page.setViewportSize({width:390,height:844});await term.click();await page.locator('#termPanel').waitFor();
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));await page.keyboard.press('Escape');
}).catch(e=>{console.error(e);process.exitCode=1});
