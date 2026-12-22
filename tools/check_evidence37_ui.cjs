'use strict';
// Source-linked UI exercised on the shipped reader and local PDF.js, isolated
// from user archives, prior progress and model credentials.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),net=require('node:net');
const {once}=require('node:events'),{spawn,execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const {chromium,launch,root,py,args,env}=require('./fixture_browser.cjs');
const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function serve(dir){
 const socket=net.createServer();socket.listen(0,'127.0.0.1');await once(socket,'listening');const port=socket.address().port;socket.close();await once(socket,'close');assert.notEqual(port,8765);
 const child=spawn(py,[...args(dir),String(port)],{cwd:root,env:env(dir),windowsHide:true,stdio:['ignore','ignore','inherit']});const done=once(child,'exit');
 const state=path.join(dir,'server','instance');return {origin:'http://127.0.0.1:'+port,
 async ready(){for(let i=0;i<600;i++){if(child.exitCode!==null)throw Error('Isolated host exited');if(fs.existsSync(state))return;await wait(100)}throw Error('Isolated host did not start')},
 async stop(){if(fs.existsSync(state)){const key=fs.readFileSync(state,'ascii');if(/^[a-f0-9]{32}$/.test(key))fs.writeFileSync(path.join(dir,'server','stop-'+key),'')}
 if(child.exitCode===null)await Promise.race([done,wait(2500)]);if(child.exitCode===null){child.kill();await done}}}
}
async function fixture(p){
 const image=await p.evaluate(()=>{const c=document.createElement('canvas');c.width=900;c.height=500;const g=c.getContext('2d');g.fillStyle='#b8e0da';g.fillRect(0,0,450,500);g.fillStyle='#335f74';g.fillRect(450,0,450,500);return c.toDataURL('image/webp')});
 const units=Array.from({length:36},(_,i)=>({id:'u'+i,page:Math.floor(i/12)+1,paragraph:'p'+i,text:'Synthetic sentence '+i,spans:['l'+i]}));
 const spans=units.map((u,i)=>({id:'l'+i,page:u.page,text:u.text,box:[.06,.04+(i%12)*.07,.83,.06+(i%12)*.07]}));
 const targets={f1:{kind:'figure',label:'Fig. 1',caption:'Synthetic figure',image,page:3,box:[.1,.1,.9,.55],panels:{a:[.1,.1,.5,.55],b:[.5,.1,.9,.55]}},t1:{kind:'table',label:'Table 1',caption:'Sample parameters',rows:[['Distance','Height'],['4','1']],page:3,box:[.1,.61,.9,.85]},eq1:{kind:'equation',label:'Eq. (1)',caption:'$e=md$',page:2,box:[.2,.13,.7,.19]},ref1:{kind:'reference',label:'[1]',caption:'Teaching reference',page:3,box:[.1,.9,.8,.93]}};
 const links={},reverse={};function link(i,target,relation='direct',box=spans[i].box){const id='u'+i;(links[id]??=[]).push({target,relation,label:targets[target].label,page:units[i].page,box});(reverse[target]??=[]).push(id)}
 link(11,'f1');link(12,'eq1');link(13,'t1');link(14,'t1','context',null);link(15,'ref1','citation');
 return {units,spans,targets,links,reverse,joins:[{left:'u11',right:'u12',kind:'sentence',confidence:'high'},{left:'u13',right:'u14',kind:'paragraph',confidence:'high'},{left:'u14',right:'u15',kind:'sentence',confidence:'review',reason:'Ambiguous boundary'}],review:[]}
}
function inject(html,data,pdf){
 const marker='<script type="application/json" id="paper-evidence-37">'+JSON.stringify({...data,pdf}).replace(/</g,'\\u003c')+'</script>';
 html=html.replace(/<script[^>]*id="paper-evidence-37"[^>]*>[\s\S]*?<\/script>/gi,'');
 if(pdf)return html.replace('</head>','<link rel="stylesheet" href="/static/evidence37.css"><script defer src="/static/evidence37.js"></script></head>').replace('</body>',marker+'</body>');
 const css=fs.readFileSync(path.join(root,'static','evidence37.css'),'utf8'),js=fs.readFileSync(path.join(root,'static','evidence37.js'),'utf8');
 return html.replace('</body>',()=>marker+'<style>'+css+'</style><script>'+js.replace(/<\/script/gi,'<\\/script')+'</script></body>')
}
async function zoom(p,pdf){
 const frame=p.locator('.ev37-frame');await p.locator('.ev37-frame[data-ready=true]').waitFor();const r=await frame.boundingBox();assert.ok(r.width>150&&r.height>=95);
 const scroll=()=>p.evaluate(pdf=>pdf?document.querySelector('#dv-scroll').scrollTop:scrollY,pdf);
 const before=await scroll();await p.mouse.move(r.x+r.width/2,r.y+r.height/2);await p.mouse.wheel(0,-490);await p.locator('.ev37-frame[data-zoomed=true]').waitFor();
 assert.equal(await p.locator('.ev37-pin').getAttribute('aria-pressed'),'true');assert(await p.locator('.ev37-minimap').isVisible());
 const transform=()=>p.locator('.ev37-media').evaluate(e=>e.style.transform),original=await transform();
 await p.mouse.down();await p.mouse.move(r.x+r.width/2+48,r.y+r.height/2+28,{steps:6});await p.mouse.up();assert.notEqual(await transform(),original);
 assert.equal(await scroll(),before,'Image zoom or drag moved the document');
 await p.locator('[data-panel="a"]').click();const a=await transform();await p.locator('[data-panel="b"]').click();assert.notEqual(await transform(),a,'Panel B did not change focus');
 await p.locator('[data-panel="a"]').click();assert.equal(await transform(),a,'Panel A was cropped twice');await p.locator('.ev37-reset').click();
 assert.equal(await p.locator('.ev37-frame').getAttribute('data-zoomed'),'false');assert.equal(await scroll(),before);
 const nav=p.locator('.ev37-panel-nav');
 assert(await nav.evaluate(n=>n.scrollWidth<=n.clientWidth+1&&n.querySelector('.ev37-plus').getBoundingClientRect().right<=n.querySelector('.ev37-expand').getBoundingClientRect().left));
 await nav.locator('.ev37-expand').click();await p.locator('#imageView.ps-lens[open] .lens-plane:not([hidden])').waitFor();
 const field=p.locator('#imageView .lens-field'),tools=p.locator('#imageView .lens-tools');
 assert(await tools.evaluate(n=>n.getBoundingClientRect().left>=0&&n.getBoundingClientRect().right<=innerWidth+1));
 await field.hover();await p.mouse.wheel(0,-320);await p.locator('.lens-overview:not([hidden])').waitFor();
 await p.keyboard.press('Escape');await p.locator('#imageView.ps-lens').waitFor({state:'detached'});
 assert.equal(await scroll(),before,'Full-size image changed the document position');
 assert(await nav.locator('.ev37-expand').evaluate(b=>b===document.activeElement))
}
async function htmlSuite(p){
 await p.waitForTimeout(900);const diag=await p.evaluate(()=>({study:!!window.study,evidence:!!window.Evidence37,workspace:!!document.querySelector('#workspace'),scripts:[...document.scripts].map(s=>s.textContent.slice(0,55)),errors:performance.getEntriesByType('resource').filter(x=>x.name.includes('evidence37')).map(x=>x.name),inline:document.querySelectorAll('#u11 .ev37-inline').length}));if(!diag.study)console.log('HTML DIAG',JSON.stringify(diag));await p.waitForFunction(()=>window.study&&window.Evidence37&&document.querySelector('#u11 .ev37-inline'));await p.evaluate(()=>document.fonts.ready);
 assert.equal(await p.locator('.ev37-flow .ev37-join-anchor').count(),2);assert.equal(await p.locator('.ev37-flow .ev37-english .ev37-fragment').count(),2);assert(await p.locator('#u15 .ev37-review').isVisible());assert.equal(await p.locator('#u15.ev37-join-anchor').count(),0);
 const target=p.locator('#u11 .ev37-inline');await target.evaluate(b=>b.scrollIntoView({block:'center',behavior:'instant'}));await p.waitForTimeout(350);
 const top=()=>p.locator('#u11').evaluate(e=>e.getBoundingClientRect().top);const before=await top();await target.click();await p.locator('.ev37-pane[data-target=f1]').waitFor();await p.waitForTimeout(220);
 const drift=Math.abs((await top())-before);assert(drift<=2,`HTML drift ${drift}`);assert.match(await p.locator('.ev37-context').innerText(),/原页 1–2/);
 const layout=await p.evaluate(()=>{const row=s=>document.querySelector(s).getBoundingClientRect();const m=row('.shell main'),e=row('.ev37-pane'),marg=row('#margin');return {width:innerWidth,body:m.right,view:e.left,edge:e.right,side:marg.left,docWidth:document.documentElement.scrollWidth}});
 if(layout.width>=1041)assert(layout.body<=layout.view+1,JSON.stringify(layout));if(layout.width>=1590)assert(layout.edge<=layout.side+1,JSON.stringify(layout));
 await zoom(p,false);await p.locator('#u13').evaluate(e=>e.click());assert.equal(await p.locator('.ev37-pane').getAttribute('data-target'),'f1');await p.locator('.ev37-pin').click();await p.locator('.ev37-table').waitFor();assert.equal(await p.locator('.ev37-table td').count(),2);
 await p.locator('#u14 .ev37-inline').evaluate(e=>e.click());assert.match(await p.locator('.ev37-label').innerText(),/上下文/);await p.locator('#u15 .ev37-inline').evaluate(e=>e.click());assert.match(await p.locator('.ev37-label').innerText(),/文献/);
 await p.locator('#u12 .ev37-inline').evaluate(e=>e.click());await p.locator('.ev37-equation').waitFor();await p.keyboard.press('Escape');assert(await p.locator('.ev37-pane').isHidden());
 console.log('PASS HTML',layout.width,'anchor drift',drift)
}
async function pdfSuite(p){
 await p.locator('#dv-page .page canvas').first().waitFor();await p.locator('.ev37-page-mark[data-source=u11]').waitFor();assert.equal(await p.locator('.ev37-page-mark[data-source=u14]').count(),0);
 await p.waitForTimeout(650);const a=p.locator('.ev37-page-mark[data-source=u11]');await a.evaluate(e=>e.scrollIntoView({block:'center'}));await p.waitForTimeout(200);await a.click();await p.locator('.dv-evidence .ev37-frame[data-ready=true]').waitFor();await p.waitForTimeout(250);
 const layout=await p.evaluate(()=>{const e=document.querySelector('.dv-evidence').getBoundingClientRect(),m=document.querySelector('#dv-main').getBoundingClientRect();return {overlap:Math.min(e.right,m.right)-Math.max(e.left,m.left)>1&&Math.min(e.bottom,m.bottom)-Math.max(e.top,m.top)>1,w:innerWidth}});assert(!layout.overlap,JSON.stringify(layout));await zoom(p,true);
 await p.locator('.ev37-origin').click();await p.waitForFunction(()=>document.querySelector('.dv-current input').value==='3');await p.keyboard.press('Escape');
 const angle=await p.evaluate(()=>(window.__paperEvidence37Pdf.pdf.viewer.pagesRotation+90)%360);
 await p.getByRole('button',{name:'顺时针旋转'}).click();
 await p.waitForFunction(n=>document.querySelector(`.ev37-page-layer[data-rotation="${n}"]`),angle);
 await p.evaluate(()=>{const s=document.querySelector('#dv-scroll');s.scrollTop=s.scrollHeight});await p.waitForTimeout(650);await p.evaluate(()=>window.flushReader36());
 const position=await p.evaluate(async()=>{const r=await fetch('/api/docview',{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'2'},body:JSON.stringify({action:'state',kind:'paper',id:'sample-ridge'})});return (await r.json()).position});assert.equal(position?.percent,1,JSON.stringify(position));
 console.log('PASS PDF.js',layout.w,'rotated marks, reverse navigation, 100% saved')
}
(async()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'ps-evidence-ui-'));let host,browser;
 try{
  host=await serve(dir);await host.ready();browser=await chromium.launch(launch);
  const seed=await browser.newPage(),data=await fixture(seed);await seed.close();
  const file=path.join(dir,'data','library','sample-ridge','published','reader.html'),view=path.join(dir,'test.html');
  // reader.html is storage-packed in the archive. Exercise the same hydrated
  // bytes used by the local server and standalone exporter, not the compressed
  // on-disk envelope opened directly through file://.
  const hydrate="import sys;from pathlib import Path;from paperstudio.optimize import full_html;print(full_html(Path(sys.argv[1])/'data/library/sample-ridge/published'),end='')";
  const readable=execFileSync(py,['-B','-X','utf8','-c',hydrate,dir],{cwd:root,env:env(dir),maxBuffer:32*1024*1024,encoding:'utf8'});
  fs.writeFileSync(view,inject(readable,data,false));
  for(const width of [1920,1280,390]){
   const ctx=await browser.newContext({serviceWorkers:'block',viewport:{width,height:width===390?840:960},hasTouch:width===390,reducedMotion:width===1280?'reduce':'no-preference'});
   try{const p=await ctx.newPage(),errors=[];p.setDefaultTimeout(7000);p.on('pageerror',e=>{errors.push(e.message);console.error('PAGE ERROR',e.message)});await ctx.setOffline(true);await p.goto(pathToFileURL(view).href);await htmlSuite(p);assert.deepEqual(errors,[]);
    if(width===1280)continue;
    await ctx.setOffline(false);await p.route('**/viewer/paper/sample-ridge',async r=>{const res=await r.fetch();await r.fulfill({response:res,body:inject(await res.text(),data,true)})});
    for(const ext of ['css','js'])await p.route('**/static/evidence37.'+ext,r=>r.fulfill({path:path.join(root,'static','evidence37.'+ext),contentType:ext==='js'?'text/javascript':'text/css'}));
    await p.goto(host.origin+'/viewer/paper/sample-ridge');await pdfSuite(p);assert.deepEqual(errors,[])
   }finally{await ctx.close()}
  }
 }finally{await browser?.close();await host?.stop();const real=fs.realpathSync(dir);assert.equal(path.dirname(real),fs.realpathSync(os.tmpdir()));assert.match(path.basename(real),/^ps-evidence-ui-[a-zA-Z0-9]{6}$/);fs.rmSync(real,{recursive:true,maxRetries:4,retryDelay:200})}
})().catch(e=>{console.error(e.stack||e);process.exitCode=1});
