// Graph-control checks only: no PDF, publication, service credentials or models involved.
const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict'),http=require('node:http'),path=require('node:path'),fs=require('node:fs');
const root=path.resolve(__dirname,'..'),css=fs.readFileSync(path.join(root,'static/atlas.css'),'utf8'),js=['atlas.vendor.js','atlas.js'].map(x=>fs.readFileSync(path.join(root,'static',x),'utf8'));
const html='<meta charset=utf-8><style>body{margin:0;background:#f3f5f6}'+css+'</style><button id="open">地图</button>'+js.map(x=>'<script>'+x+'</script>').join('');
const server=http.createServer((req,res)=>{if(req.url==='/static/atlas.worker.js'){res.writeHead(200,{'Content-Type':'text/javascript'});res.end(fs.readFileSync(path.join(root,'static/atlas.worker.js')))}else if(req.url==='/'){res.writeHead(200,{'Content-Type':'text/html'});res.end(html)}else{res.writeHead(404);res.end()}});
(async()=>{let browser;
 try{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const p=await browser.newPage({viewport:{width:1380,height:840}});p.setDefaultTimeout(5800);const errors=[];p.on('pageerror',err=>errors.push(err.message));
 for(const offline of [false,true]){
  if(offline){await p.goto('about:blank');await p.setContent(html)}else await p.goto('http://127.0.0.1:'+server.address().port+'/');
  await p.evaluate(()=>{
   const names=['做准备','搭乘地铁','乘车换线','到达目的地'];let levels=[4,8,16,64].map((n,t)=>Array.from({length:n},(_,i)=>({id:'i'+t+'-'+i,role:['计划','分段','沿途','站点'][t],title:t===0?names[i]:'线路节点 '+(i+1),count:64/n,start:i*64/n,end:(i+1)*64/n-1,purpose:'线路说明 '+(i+1),anchor:'u'+(i*64/n),children:t<3?[1,2]:[]})));
   const map={title:'换乘路线',scope:'full',count:64,summary:'本地地图控件检查',coverage:'线路示意',levels,links:[{source:'i3-0',target:'i3-20',why:'换乘'}]};
   document.getElementById('open').onclick=()=>PaperAtlas.open({paper:'controls',map,anchor:'u20',navigate:(pid,k)=>{window.result=k}})
  });
  await p.click('#open');await p.waitForSelector('.at-node');if(!offline)await p.waitForSelector('.ps-atlas[data-layout=elk]');
  await p.screenshot({path:path.join(root,'.qa/atlas-'+(offline?'offline':'live')+'.png')});
  await p.locator('.at-node').first().dblclick();await p.waitForSelector('[data-depth="1"]');
  await p.getByRole('button',{name:'在读处',exact:true}).click();await p.waitForSelector('[data-depth="3"]');await p.getByText('线路说明 21',{exact:true}).waitFor();
  await p.locator('.at-dep').click();await p.getByText('线路说明 1',{exact:true}).waitFor();await p.locator('.at-canvas svg').focus();await p.keyboard.press('ArrowDown');await p.getByText('线路说明 2',{exact:true}).waitFor();
  await p.locator('.at-links button').first().click();assert.equal(await p.evaluate(()=>window.result),'u1');await p.click('#open');await p.waitForSelector('[data-depth="3"]');await p.getByText('线路说明 2',{exact:true}).waitFor();
  await p.setViewportSize({width:390,height:780});await p.waitForTimeout(300);const widths=await p.evaluate(()=>[...document.querySelectorAll('.ps-atlas,.at-bar,.at-body,.at-canvas,.at-inspect')].map(e=>[e.scrollWidth,e.clientWidth]));assert(widths.every(([a,b])=>a<=b+1),JSON.stringify(widths));
  if(!offline)await p.screenshot({path:path.join(root,'.qa/atlas-mobile.png')});await p.keyboard.press('Escape');await p.locator('dialog').waitFor({state:'detached'});await p.setViewportSize({width:1380,height:840});
  console.log(offline?'PASS: offline fixed geometry':'PASS: ELK Worker', 'D3 navigation, directed link, 4 levels, source, return and 390px')
 }
 // The graph widget can present a non-document glossary from local data without a server.
 await p.goto('about:blank');await p.setContent(html);
 await p.addScriptTag({content:`const SESSION={secret:false},PS=(()=>{const items=new Map();return {host:false,get(k,id,f){return items.get(k+id)||f},commit(k,id,value,deleted){if(deleted)items.delete(k+id);else items.set(k+id,value)}}})();
 const PAPER={id:'geometry',title:'几何符号表',terms:[{id:'P',name:'点',brief:'空间中的一个位置。',anchors:[],sources:[],code:'P',origin:'定义'},{id:'L',name:'线段',brief:'直线上两个端点及其间的部分。',requires:['P'],anchors:[],sources:[],code:'L',origin:'定义'}]};PaperAtlas.concept({paper:'geometry',id:'L',name:'线段'});`});
 await p.locator('.at-branch').click();await p.locator('.at-root').getByText('点',{exact:true}).or(p.locator('.at-root').filter({hasText:'点'})).first().waitFor();
 await p.getByRole('button',{name:'‹ 返回'}).click();await p.getByRole('button',{name:'收藏概念 · 线段'}).click();await p.getByRole('button',{name:'取消收藏 · 线段'}).waitFor();
 await p.screenshot({path:path.join(root,'.qa/atlas-glossary.png')});
 await p.keyboard.press('Escape');await p.locator('dialog').waitFor({state:'detached'});console.log('PASS: offline glossary navigation, incoming and outgoing edges, favorite and return');
 assert.deepEqual(errors,[]);
 }finally{if(browser)await browser.close();server.close()}
})().catch(err=>{console.error(err);process.exitCode=1});
