// Real notes and context export, using only the temporary synthetic publications.
'use strict';
const {offline}=require('./fixture_browser.cjs');
const assert=require('node:assert/strict');
offline(async (page,entry)=>{
  assert.equal(await page.evaluate(()=>PAPER.id),entry.id);
  assert.equal(await page.locator('.course-top .start').count(),0,'No course for an HTML-only publication');
  await page.locator('[data-tab=notes]').click();
  await page.locator('#nbBody').fill('离线验收笔记');
  await page.locator('[data-do=save]').click();
  await page.reload();await page.locator('[data-tab=notes]').click();
  assert.match(await page.locator('.notecard').first().innerText(),/离线验收/);
  await page.getByRole('button',{name:'打开笔记库',exact:true}).click();
  const wrong={format:'paperstudio-notes-1',paper:'foreign-paper',notes:[]};
  await page.locator('#importFile').setInputFiles({name:'other.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(wrong))});
  await page.waitForFunction(()=>document.querySelector('#toast').textContent.includes('不是'));
  await page.locator('#archiveDialog .close').click();
  await page.locator('[data-tab=ai]').click();await page.locator('#question').fill('这句的依据是什么？');
  await page.locator('[data-do=context]').click();
  const output=await page.locator('#notebook textarea').inputValue();
  assert.match(output,/这句的依据是什么/);assert.doesNotMatch(output,/离线验收笔记/);
  await page.locator('#archiveDialog .close').click();
  for(const width of [320,390,800,1024,1440]){
    await page.setViewportSize({width,height:850});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),'horizontal overflow '+width);
  }
}).catch(e=>{console.error(e);process.exitCode=1});
