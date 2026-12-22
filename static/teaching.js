/* A viewer owns its choices. The account vault and other reader windows are never mutated. */
window.PaperChatChoice=(()=>{
 'use strict';
 const levels=[['auto','自动'],['none','关闭'],['minimal','最低'],['low','低'],['medium','中'],['high','高'],['xhigh','极高']];
 const make=(tag,text='')=>{const n=document.createElement(tag);n.textContent=text;return n};
 let session=null,menu=null;
 function attach(host,profile,load,change,disabled=false){
  if(!host||!profile?.id||!profile.revision||!host.isConnected)return;
  if(!session||session.revision!==profile.revision||session.provider!==profile.id){
   menu?.close();session={provider:profile.id,revision:profile.revision,model:profile.model,effort:profile.effort||'auto',models:[]}
  }
  const choice=session,bar=make('div'),model=make('button'),effort=make('select');bar.className='ps-chat-choice';
  model.type='button';model.setAttribute('aria-haspopup','dialog');model.setAttribute('aria-label','选择问读模型');
  effort.title='推理强度 · 仅本窗口';effort.setAttribute('aria-label','推理强度');
  for(const [key,name] of levels)effort.add(new Option('推理 · '+name,key));
  bar.append(model,effort);host.replaceChildren(bar);
  function value(){return {provider:choice.provider,revision:choice.revision,model:choice.model,effort:choice.effort}}
  function update(){model.textContent=choice.model;model.setAttribute('aria-label','选择问读模型 · '+choice.model);model.title=profile.name+' · '+choice.model+'（仅本窗口）';effort.value=choice.effort;change(value())}
  function lock(on){effort.disabled=model.disabled=!!on}
  effort.onchange=()=>{choice.effort=effort.value;update()};
  model.onclick=()=>{
   if(menu?.open||model.disabled)return;
   const dialog=menu=make('dialog'),head=make('div'),title=make('strong','本次问读模型'),close=make('button','×'),search=make('input'),info=make('div'),list=make('div'),foot=make('div'),refresh=make('button','刷新列表'),reset=make('button','恢复全局选择');
   dialog.className='ps-chat-options';dialog.setAttribute('aria-label','选择问读模型');head.className='pc-head';list.className='pc-list';foot.className='pc-foot';info.className='pc-status';info.setAttribute('role','status');
   close.type=refresh.type=reset.type='button';close.setAttribute('aria-label','关闭模型选择');close.onclick=()=>dialog.close();head.append(title,close);
   search.type='search';search.autocomplete='off';search.maxLength=180;search.placeholder='搜索模型或输入模型标识';search.setAttribute('aria-label','搜索问读模型');foot.append(reset,refresh);dialog.append(head,search,info,list,foot);document.body.append(dialog);
   function place(){const box=model.getBoundingClientRect();dialog.style.left=Math.max(8,Math.min(box.left,innerWidth-dialog.offsetWidth-8))+'px';dialog.style.top=Math.max(8,Math.min(innerHeight-dialog.offsetHeight-8,box.bottom+dialog.offsetHeight+14<=innerHeight?box.bottom+6:box.top-dialog.offsetHeight-6))+'px'}
   function choose(s,level){if(session===choice&&model.isConnected&&!model.disabled){choice.model=s;if(level)choice.effort=level;update()}dialog.close()}
   reset.onclick=()=>choose(profile.model,profile.effort||'auto');
   function paint(){
    const q=search.value.trim(),all=[...new Set([profile.model,choice.model,...choice.models])],matches=all.filter(x=>x.toLowerCase().includes(q.toLowerCase()));list.replaceChildren();
    const add=(name,custom=false)=>{const b=make('button');b.type='button';b.title=name;b.setAttribute('aria-pressed',String(name===choice.model));b.append(make('span',(custom?'使用「':'')+name+(custom?'」':'')));if(name===profile.model)b.append(make('small','默认'));b.onclick=()=>choose(name);list.append(b)};
    for(const name of matches)add(name);
    if(q&&!all.includes(q)&&!/[<>\\\x00-\x1f]|:\/\//.test(q))add(q,true);
    place()
   }
   async function discover(){
    if(refresh.disabled)return;refresh.disabled=true;info.textContent='正在获取可用模型…';place();
    try{const result=await load(value());if(!dialog.open||choice!==session)return;
     choice.models=(result.models||[]).filter(x=>typeof x==='string'&&x.trim()&&x.length<=180);info.textContent=choice.models.length?'':'未提供模型列表，可输入模型标识。';paint()
    }catch(e){if(dialog.open){info.textContent='未获取到列表，可重试或输入模型标识。';place()}}
    finally{refresh.disabled=false}
   }
   const lifetime=new AbortController();window.addEventListener('resize',place,{signal:lifetime.signal});
   dialog.onclose=()=>{lifetime.abort();if(menu===dialog)menu=null;dialog.remove();if(model.isConnected)model.focus({preventScroll:true})};
   dialog.onpointerdown=e=>{const b=dialog.getBoundingClientRect();if(e.target===dialog&&(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom))dialog.close()};
   dialog.onkeydown=e=>{
    if(e.isComposing)return;
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();dialog.close();return}
    if(e.key==='Enter'&&e.target===search){e.preventDefault();list.firstElementChild?.click();return}
    if(!['ArrowDown','ArrowUp'].includes(e.key)||!(e.target===search||list.contains(e.target)))return;
    e.preventDefault();const down=e.key==='ArrowDown',n=e.target===search?(down?list.firstElementChild:list.lastElementChild):(down?e.target.nextElementSibling:e.target.previousElementSibling);(n||search).focus()
   };
   search.oninput=paint;refresh.onclick=discover;dialog.showModal();paint();search.focus({preventScroll:true});if(!choice.models.length)discover()
  };
  lock(disabled);update();return {value,lock}
 }
 function clear(){menu?.close();session=null}
 window.addEventListener('studio-provider-change',clear);
 return {attach,clear}
})();

/* One concept, one small experiment. Only typed, locally audited renderers may auto-run. */
(()=>{'use strict';
if(window.PaperTeaching)return;
const $=s=>document.querySelector(s),el=(tag,txt='',cls='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=txt;return n},btn=(label,fn)=>{const b=el('button',label);b.type='button';b.onclick=async e=>{try{await fn(e)}catch(err){const box=b.closest('.ps-experiment');if(box)box.querySelector('output').textContent=err.message;else window.study?.toast(err.message)}};return b};
const hosted=location.protocol!=='file:',reader=!!$('#paper-data'),paper=reader?PAPER.id:'',secret=()=>reader&&SESSION.secret;
function capability(){try{return window.top.document.querySelector('meta[name=studio-lab]')?.content}catch{return ''}}
async function request(action,data){const key=capability();if(!key||!hosted)throw Error('请在桌面工作台运行Python。');const r=await fetch('/api/experiments',{method:'POST',headers:{'X-Studio':'2','X-Studio-Lab':key,'Content-Type':'application/json'},body:JSON.stringify({action,...data})});const value=await r.json();if(!r.ok)throw Error(value.error||'实验未完成');return value}
const cache=new Map();
function openFull(code){if(window===top)window.dispatchEvent(new CustomEvent('studio-experiment',{detail:{code}}));else top.postMessage({type:'open-experiment',code},location.origin)}
function params(source){const found=[];const rows=source.split('\n');for(let i=0;i<rows.length&&found.length<3;i++){
 const m=rows[i].match(/^([a-zA-Z_]\w*)\s*=\s*(-?[\d.]+)\s*#\s*@param\s+(-?[\d.]+)\s+(-?[\d.]+)\s+([\d.]+)\s*(.*)$/);if(!m)continue;
 const [v,low,high,step]=m.slice(2,6).map(Number);if(![v,low,high,step].every(Number.isFinite)||low>=high||step<=0||v<low||v>high||(high-low)/step>10000)continue;
 found.push({i,v,low,high,step,k:m[1],label:m[6]||m[1]})
 }return found}
function experiment(pre,code,ctx={}){
 if(pre.dataset.atomic||pre.closest('.ps-experiment')||secret()||!code.trim())return;
 pre.dataset.atomic='1';const box=el('section','','ps-experiment'),head=el('header'),show=el('details'),out=el('output'),controls=el('div','','ex-params'),tools=el('div','','ex-actions');
 const active=[...code.split('\n')].filter(s=>s.trim()&&!s.trim().startsWith('#')).length;const small=active<=30&&code.length<=5000;
 const summary=el('summary','查看代码 · '+active+' 行');show.append(summary);pre.replaceWith(box);show.append(pre);box.append(head,controls,show,tools,out);
 const source=code.split('\n'),label=el('strong',small?'随文实验':'完整代码'),hint=el('small');head.append(label,hint);out.setAttribute('aria-live','polite');
 const raw=()=>source.join('\n');const origin=ctx.anchor||window.study?.ctx?.id||'';const detail=()=>({paper:ctx.paper||paper,file:ctx.file||'',local:!ctx.paper&&!paper&&!ctx.file,anchor:origin,sense:ctx.sense||'',code:raw()});
 let state=0,started=false,timer,waiting=false,deferred=false;
 function paint(result){out.replaceChildren();save.hidden=true;let failed=false;for(const o of result.outputs||[]){if(o.type==='image'){const img=el('img');img.src='data:image/png;base64,'+o.data;img.alt='本次计算图像';out.append(img)}else{out.append(el('pre',o.text,o.type==='error'?'ex-error':''));if(o.type==='error')failed=true}}
  save.hidden=failed||!out.childElementCount;hint.textContent=failed?'请检查代码':result.cached?'已保存的结果':'本机计算';if(!out.childElementCount)out.textContent='运行完成，没有可见输出。'
 }
 async function run(lookup=false){
  if(!box.isConnected||secret())return;if(waiting){if(!lookup)deferred=true;return}const v=++state,k=JSON.stringify(detail());
  if(cache.has(k)){if(!lookup)started=true;paint({...cache.get(k),cached:true});return}
  if(!capability()||!hosted){if(!lookup)out.textContent='此文件可阅读代码。运行需在桌面工作台打开。';return}
  if(!lookup){waiting=true;started=true;runBtn.disabled=true;box.setAttribute('aria-busy','true');hint.textContent='正在计算…'}
  try{const x=await request(lookup?'cached':'run',{...detail(),confirmed:!lookup});if(!x.outputs||v!==state||!box.isConnected)return;if(!x.outputs.some(o=>o.type==='error')){cache.set(k,x);while(cache.size>24)cache.delete(cache.keys().next().value)}paint(x)}
  catch(e){if(!lookup&&v===state){hint.textContent='';out.textContent=e.message}}
  finally{if(!lookup){waiting=false;box.removeAttribute('aria-busy');runBtn.disabled=false;if(deferred){deferred=false;run()}}}
 }
 for(const a of small?params(code):[]){const l=el('label',a.label),bar=el('input'),val=el('span',String(a.v));Object.assign(bar,{type:'range',min:a.low,max:a.high,step:a.step,value:a.v});bar.oninput=()=>{state++;val.textContent=bar.value;source[a.i]=a.k+' = '+bar.value+'  # @param '+[a.low,a.high,a.step,a.label].join(' ');pre.querySelector('code').textContent=raw();out.replaceChildren();save.hidden=true;hint.textContent='参数已更新';clearTimeout(timer);if(started)timer=setTimeout(()=>run(),350)};l.append(bar,val);controls.append(l)}
 const save=btn('保存实验',()=>{
  const doc=document.implementation.createHTMLDocument('随文实验'),meta=doc.createElement('meta');meta.setAttribute('charset','utf-8');doc.head.prepend(meta);
  const lock=doc.createElement('meta');lock.httpEquiv='Content-Security-Policy';lock.content="default-src 'none'; img-src data:; style-src 'unsafe-inline'";doc.head.append(lock);
  doc.head.append(el('style','body{margin:40px auto;padding:0 22px;max-width:760px;color:#193636;font:16px/1.7 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:16px;background:#f2f6f5;border-radius:12px}img{max-width:100%}small{color:#526e69}'));
  const metaText=[paper||ctx.paper,origin,'随机种子 42'].filter(Boolean).join(' · ');
  doc.body.append(el('h1','随文实验'),el('small',metaText),el('h2','代码与参数'),el('pre',raw()),el('h2','计算结果'),out.cloneNode(true));
  const a=el('a');a.href=URL.createObjectURL(new Blob(['<!doctype html>',doc.documentElement.outerHTML],{type:'text/html;charset=utf-8'}));a.download='随文实验.html';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),45000)
 });save.hidden=true;
 const runBtn=btn('运行',()=>run());if(small&&hosted&&capability())tools.append(runBtn);else show.open=true;
 if(hosted&&capability())tools.append(btn('转到实验区 ↗',()=>openFull(raw())));tools.append(btn('复制代码',async()=>{await navigator.clipboard.writeText(raw());hint.textContent='已复制'}));
 tools.append(save);if(!small)out.textContent='多步骤代码请在完整实验区运行。';else if(hosted&&capability())run(true);
}
function attach(host,context={}){if(!host||secret())return;for(const n of host.querySelectorAll('pre>code.language-python,pre>code.language-py,pre>code.lang-python'))experiment(n.parentNode,n.textContent,context)}
function trusted(host,t){
 if(!t||!['matrix','slope'].includes(t.visual)||host.querySelector('.ex-known,.ps-visual,canvas'))return;
 const box=el('details','','ps-experiment ex-known'),summary=el('summary',t.visual==='slope'?'坡度与高差':'精度的分母'),out=el('output');box.append(summary);host.append(box);
 const line=(name,v,max,step=1)=>{const l=el('label',name),b=el('input'),n=el('span',v);Object.assign(b,{type:'range',value:v,min:0,max,step});b.oninput=()=>{n.textContent=b.value;draw()};l.append(b,n);box.append(l);return ()=>Number(b.value)};
 let draw;if(t.visual==='slope'){const offset=line('顺坡位移 / m',4,20,.5),angle=line('坡度 / °',20,70);draw=()=>{out.textContent='平面坡近似：高差 = 位移 × tan(坡度) = '+(offset()*Math.tan(angle()*Math.PI/180)).toFixed(2)+' m。'+(angle()<1?'近水平坡面不宜除以坡度正切。':'')}}else{const tp=line('正确识别',60,100),fp=line('误报',20,100),fn=line('漏报',40,100);const ratio=n=>n?(100*tp()/n).toFixed(1)+'%':'未定义';draw=()=>{out.textContent='简单计数：UA = '+ratio(tp()+fp())+'，PA = '+ratio(tp()+fn())+'。分层抽样需改用相应权重。'}}box.append(out,el('small','教学参数，不是论文观测值。'));draw()
}
function offer(host,ctx){
 if(!host||secret()||ctx.secret||!host.isConnected||host.querySelector(':scope>.ex-offer')||!hosted||!capability())return;
 const b=btn('用小实验理解',async()=>{const anchor=ctx.anchor||window.study?.ctx?.id;const term=ctx.name||'';const q='仅围绕'+(term||'当前选中的论证')+'，用一个最小Python实验说明机制。给出可调参数、预期现象和适用条件。';
  if(reader&&anchor&&window.study&&(!ctx.paper||ctx.paper===PAPER.id)){if($('#question')?.value?.trim()&&!confirm('保留当前文字并追加实验问题？'))return;const el=document.getElementById(anchor);if(!el)return;window.study.open('ai',el,[$('#question')?.value,q].filter(Boolean).join('\n'));host.closest('dialog')?.close();const termPanel=$('#termPanel');if(termPanel&&!termPanel.hidden)termPanel.querySelector('[aria-label^=关闭]')?.click();$('#question')?.focus();return}
  host.closest('dialog')?.close();if(window===top)window.dispatchEvent(new CustomEvent('studio-experiment-question',{detail:{...ctx,text:q}}));else top.postMessage({type:'experiment-question',...ctx,text:q},location.origin)
 });b.className='ex-offer';b.title='把当前问题带入问读，由你确认后再发送';host.append(b)
}
function readerSetup(){
 const root=document.documentElement,shell=$('.shell'),left=$('.rail'),right=$('#margin'),main=$('main');if(!shell||!left||!right||!main)return;
 root.dataset.studyLayout='32';const pairs=[...main.querySelectorAll('.pair')],order=new Map(pairs.map((n,i)=>[n,i]));
 const token=()=>['ps32.split',PAPER.source_type||'pdf',document.body.dataset.mode,Math.round(innerWidth/250)].join('.');
 let widths=[],hold=null,drag=null,delay=0,move=0,focus=null,saveTimer=0,reviewing=false,interactive=false;
 const marker=()=>{const r=main.getBoundingClientRect(),at=document.elementFromPoint(Math.max(2,Math.min(innerWidth-1,r.x+r.width/2)),Math.min(160,innerHeight*.28));const n=at?.closest('.pair,.tablebox,.plate,.bib')||pairs.find(n=>n.getBoundingClientRect().bottom>=75);return n?[n,n.getBoundingClientRect().top]:null};
 const align=m=>{if(!m||!m[0].isConnected)return;const y=m[0].getBoundingClientRect().top-m[1];if(Math.abs(y)>.55)scrollBy({top:y,behavior:'instant'})};
 const bars=['left','right'].map((side,i)=>{const e=el('div','','teach-divider '+side);e.tabIndex=0;e.setAttribute('role','separator');e.setAttribute('aria-orientation','vertical');e.setAttribute('aria-label',i?'调整讲解栏宽度':'调整目录宽度');e.title='拖动调整 · 双击复原';document.body.append(e);
  e.onpointerdown=x=>{if(x.button!==0)return;x.preventDefault();e.setPointerCapture(x.pointerId);drag=i;hold=marker();root.classList.add('teach-sizing')};
  e.onpointermove=x=>{if(drag!==i)return;const r=shell.getBoundingClientRect(),cs=getComputedStyle(shell);const v=i?r.right-x.clientX-parseFloat(cs.paddingRight):x.clientX-r.left-parseFloat(cs.paddingLeft);widths[i]=v<(i?132:80)?0:v;paint()};
  e.onlostpointercapture=()=>{if(drag!==i)return;drag=null;root.classList.remove('teach-sizing');align(hold);hold=null;write()};
  e.ondblclick=()=>{hold=marker();widths[i]=null;paint();write();hold=null};
  e.onkeydown=x=>{if(!['Home','End','ArrowLeft','ArrowRight','Enter'].includes(x.key))return;x.preventDefault();hold=marker();const step=(i?-1:1)*(x.key==='ArrowLeft'?-1:1)*20;widths[i]=x.key==='Home'?0:x.key==='Enter'||x.key==='End'?null:Math.max(0,Number(e.getAttribute('aria-valuenow'))+step);paint();write();hold=null};return e});
 function write(){try{localStorage.setItem(token(),JSON.stringify(widths));if(hosted&&parent!==window)parent.ReadingState36?.pref(token(),JSON.stringify(widths))}catch{}}
 function reset(){const css=getComputedStyle(root);root.style.setProperty('--teach-zh-count',parseFloat(css.getPropertyValue('--reading-zhW'))||36);root.style.setProperty('--teach-en-count',parseFloat(css.getPropertyValue('--reading-enW'))||70);try{widths=JSON.parse(localStorage.getItem(token()))||[]}catch{widths=[]}paint()}
 function paint(){
  const narrow=innerWidth<1041,hide=document.body.classList.contains('quiet')||document.body.dataset.mode==='focus';
  root.classList.toggle('teach-triptych',!narrow&&!hide);for(const n of bars)n.hidden=narrow||hide;
  if(narrow||hide){root.classList.remove('fold-left','fold-right');return}
  const r=shell.getBoundingClientRect(),cs=getComputedStyle(shell),pad=parseFloat(cs.paddingLeft),gap=Math.min(30,Math.max(13,Math.round(innerWidth*.012))),room=r.width-2*pad-2*gap;
  const rw=document.body.dataset.mode==='pdf'?.41:.275;
  const clamp=(v,min,max)=>Math.round(v===0?0:Math.min(max,Math.max(min,v)));
  let a=clamp(widths[0]??Math.min(265,room*.15),136,room*.34),b=document.body.classList.contains('deskoff')?0:clamp(widths[1]??Math.min(630,room*rw),268,room*.62);
  if(drag===0)a=Math.max(0,Math.min(a,room-b-344));else b=Math.max(0,Math.min(b,room-a-344));
  root.classList.toggle('fold-left',!a);root.classList.toggle('fold-right',!b);
  for(const [k,v] of Object.entries({left:a,right:b,gap}))shell.style.setProperty('--teach-'+k,v+'px');
  for(const [i,x] of [r.left+pad+a+gap/2,r.right-pad-b-gap/2].entries()){const e=bars[i];e.style.left=Math.round(x-6)+'px';e.setAttribute('aria-valuenow',String(Math.round(i?b:a)));e.setAttribute('aria-valuemin','0');e.setAttribute('aria-valuemax',String(Math.round(room*(i?.62:.34))))}
  align(hold)
 }
 const spread=btn('双栏',()=>{document.body.dataset.columns=document.body.dataset.columns==='spread'?'single':'spread';spread.setAttribute('aria-pressed',String(document.body.dataset.columns==='spread'));localStorage.setItem('ps.spread',document.body.dataset.columns)});spread.className='teach-spread';spread.title='超宽屏专注阅读双栏排版';document.body.dataset.columns=localStorage.getItem('ps.spread')||'single';$('.toolbar .tools')?.append(spread);
 const layout=new MutationObserver(()=>{const a=hold||focus;reset();requestAnimationFrame(()=>{align(a);focus=null})});layout.observe(document.body,{attributes:true,attributeFilter:['class','data-mode']});new ResizeObserver(()=>paint()).observe(shell);
 addEventListener('resize',()=>{clearTimeout(delay);delay=setTimeout(reset,100)});
 // The reader restores the selected sentence synchronously. Reuse its anchor
 // for the later split-pane paint, rather than moving to the preceding row.
 const layoutMarker=()=>window.PaperLayout?.capture?.()||marker();
 document.addEventListener('change',e=>{if(e.target.id==='mode')focus=layoutMarker()},true);
 document.addEventListener('click',e=>{if(e.target.closest('#notesBtn,#larger,#smaller,#navBtn')){focus=layoutMarker();if(e.target.closest('#notesBtn')&&widths[1]===0){e.stopImmediatePropagation();widths[1]=null;write();paint()}}
  if(e.target.closest('a[href^="#"],.sp-pane [data-travel],.at-overlay,[data-peek]'))reviewing=true;
  else if(e.target.closest('main .pair')){reviewing=false;interactive=true;store()}
 },true);
 let lastMarker='';
 function currentPosition(){
  if(!interactive||reviewing||drag!=null||!document.body.offsetWidth||$('dialog[open]'))return null;
  const m=marker();if(!m)return null;
  const n=m[0],idx=order.get(n),progress=idx==null?scrollY/Math.max(1,document.documentElement.scrollHeight-innerHeight):(idx+1)/Math.max(1,pairs.length);
  if(!n.id)return null;
  return {anchor:n.id,offset:Math.round(m[1]),percent:scrollY+innerHeight>=document.documentElement.scrollHeight-3?1:Math.max(0,Math.min(1,progress)),title:n.closest('.chapter')?.querySelector('header h2')?.textContent||'正文'}
 }
 function persist(){
  clearTimeout(saveTimer);const pos=currentPosition();if(!pos)return;
  const key=JSON.stringify(pos);if(key===lastMarker)return;lastMarker=key;
  if(hosted&&SESSION.managed){
   pos.source=SESSION.fingerprint;pos.library=SESSION.library;pos.time=Date.now();
   if(parent!==window&&parent.ReadingState36)parent.ReadingState36.save(paper,'html',pos);
   if(parent!==window)parent.postMessage({type:'reading-position',pid:paper,position:pos},location.origin);
   else if(SESSION.library&&SESSION.fingerprint)PS.api('reading-state',{action:'save',library:SESSION.library,source:SESSION.fingerprint,format:'html',position:pos,time:pos.time}).catch(()=>{lastMarker=''});
   else PS.write('paperstudio.'+paper+'.reader.last',pos)
  }else if(typeof PS!=='undefined')PS.write('paperstudio.'+paper+'.reader.last',pos)
 }
 window.captureReading36=persist;
 function store(){clearTimeout(saveTimer);saveTimer=setTimeout(persist,300)}
 document.addEventListener('visibilitychange',()=>{if(document.hidden)persist()});
 window.addEventListener('pagehide',persist);
 if(hosted&&SESSION.managed&&parent===window&&!location.hash&&SESSION.reading?.html){
  const target=SESSION.reading.html;
  addEventListener('load',()=>requestAnimationFrame(()=>requestAnimationFrame(()=>{
   if(interactive)return;const n=document.getElementById(target.anchor);if(n)align([n,target.offset]);
  })),{once:true})
 }
 const unlock=e=>{if(e.target?.closest?.('aside,dialog,.ps-panel,.ps-experiment'))return;reviewing=false;interactive=true};
 for(const n of ['wheel','touchmove'])addEventListener(n,unlock,{passive:true});addEventListener('keydown',e=>{if(['PageDown','PageUp','ArrowDown','ArrowUp',' '].includes(e.key))unlock(e)});addEventListener('scroll',store,{passive:true});
 const web=()=>{if(!secret()&&parent!==window)parent.postMessage({type:'open-web',side:'right'},location.origin)};
 function refresh(){
  const tabs=$('#workspace .sp-tabs');if(tabs&&!secret()&&hosted&&parent!==window&&!tabs.querySelector('.teach-web')){const b=btn('网页',web);b.className='teach-web';tabs.insertBefore(b,tabs.lastElementChild)}
  const composer=$('#workspace .composer'),provider=!secret()&&SESSION.managed&&typeof FortyAsk!=='undefined'&&FortyAsk.provider;
  if(composer&&provider&&FortyAsk.choose&&!composer.querySelector('.ps-chat-choice')){
   const host=el('div');composer.querySelector('.ai-send')?.before(host);
   PaperChatChoice.attach(host,provider,({provider,revision})=>PS.api('models',{enabled:true,provider,revision}),FortyAsk.choose,!!composer.querySelector('[data-do=remoteStop], [data-do=remoteAsk]:disabled'));
   const duplicate=$('#remoteSettings .ai-meta');if(duplicate)duplicate.hidden=true
  }
  const ans=$('#answer');if(ans&&!$('.ai-thinking,[data-do=remoteStop]')&&!$('#remoteStatus')?.textContent.includes('不完整'))attach(ans);
  const science=$('#workspace .science');if(science)offer(science.parentElement,{paper,anchor:window.study?.ctx?.id});
  const term=$('#termPanel');if(term&&!term.hidden)offer(term,{paper,anchor:term.dataset.teachAnchor||window.study?.ctx?.id,sense:term.dataset.teachSense,name:term.querySelector('h2')?.textContent});
  for(const host of document.querySelectorAll('.c-guide:not(:empty)'))offer(host,{paper,anchor:window.study?.ctx?.id,name:host.querySelector('h2,h3')?.textContent});
 }
 const observer=new MutationObserver(()=>{if(document.hidden||move)return;move=requestAnimationFrame(()=>{move=0;if(!document.hidden)refresh()})});observer.observe(document.body,{childList:true,subtree:true});refresh();reset()
}
async function settings({body,call,make,note,line,group,act,say,dirty,stale}){
 const scope=make('select',body);scope.setAttribute('aria-label','规则作用范围');scope.add(new Option('全局 · 工作台 AGENTS.md',''));
 const r=await fetch('/api/lab',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json','X-Studio-Lab':capability()},body:'{"action":"projects"}'});const x=await r.json();if(stale())return;
 for(const p of x.items||[])scope.add(new Option('项目 · '+p.name,p.id));
 const place=make('div',body);let last='';async function draw(){
  const project=scope.value;const d=await call('teaching-rules','read',{project});if(stale()||scope.value!==project)return;last=project;place.replaceChildren();
  note(project?'仅补充此项目的科研对话与文稿审改。':'用于精读、随文问读、扩写和知识库。不会修改桌面版Codex设置。',place);
  const field=make('textarea',place,'','teaching-editor');field.value=d.text;field.rows=10;field.maxLength=4800;field.setAttribute('aria-label','教学规则 Markdown');
  const preview=make('details',place);make('summary',preview,'预览生效内容');const content=make('div',preview);const show=()=>PaperTypeset.render(content,[d.base,field.value,d.experiment].filter(Boolean).join('\n\n'));
  field.oninput=()=>{dirty(field.value!==d.text);if(preview.open)show()};preview.ontoggle=show;
  const tools=make('div',place,'','pref-actions');
  act(tools,'保存',async()=>{await call('teaching-rules','save',{project,revision:d.revision,text:field.value});dirty(false);await draw();say('已保存，下次请求生效。')},'pref-main');
  act(tools,'恢复默认',async()=>{if(!confirm('将当前规则存入历史并恢复默认？'))return;await call('teaching-rules','reset',{project,revision:d.revision});dirty(false);await draw()});
  const history=make('select',place);history.setAttribute('aria-label','教学规则历史');history.add(new Option('历史版本',''));for(const name of d.history)history.add(new Option(new Date(+name.split('-')[0]).toLocaleString(),name));
  const diff=make('div',place);history.onchange=async()=>{diff.replaceChildren();if(!history.value)return;const value=await call('teaching-rules','history',{project,name:history.value});for(const [label,text] of [['历史版本',value.text],['当前编辑',field.value]]){make('strong',diff,label);make('pre',diff,text,'teaching-diff')}
    act(diff,'载入此版本',()=>{field.value=value.text;field.oninput()})};note(d.path,place);scope.onchange=()=>{if(field.value!==d.text&&!confirm('放弃当前修改？')){scope.value=last;return}dirty(false);draw().catch(e=>say(e.message,true))}
 }await draw()
}
window.PaperTeaching={attach,settings,experiment};
document.addEventListener('atlas-render',e=>{const {host,term,node}=e.detail;trusted(host,term);offer(host,{secret:term?.secret,name:term?.name||node?.title,anchor:host.dataset.teachAnchor,sense:host.dataset.teachSense,paper:host.dataset.teachPaper})});
for(const scope of [window,document])scope.addEventListener('studio-doc-answer',e=>{const {host,kind,id,anchor}=e.detail;if(host)attach(host,{paper:kind==='paper'?id:'',file:kind==='file'?id:'',anchor})});
if(reader)readerSetup();
})();

/* PS_IMAGE_LENS_33 */
// All image coordinates refer to the full source, even when PDF.js is painting only a tile.
(()=>{
 'use strict';
 if(window.PaperLens)return;
 const make=(tag,cls,text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
 const clip=(v,a,b)=>Math.max(a,Math.min(b,v));
 const paths={minus:'M5 12h14',plus:'M5 12h14 M12 5v14',fit:'M9 4H4v5 M15 4h5v5 M4 15v5h5 M20 15v5h-5',close:'M6 6l12 12M18 6L6 18',map:'M3 5h18v14H3z M12 10h6v6h-6z'};
 function control(name,label,fn){
  const b=make('button','lens-'+name);b.type='button';b.title=label;b.setAttribute('aria-label',label);b.onclick=fn;
  const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
  icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');p.setAttribute('d',paths[name]);icon.append(p);b.append(icon);return b
 }
 let active=null;
 function open({image,title,source,origin,focusPoint}){
  if(active||(!source&&!image?.src))return;
  const original=document.getElementById('imageView'),dialog=original||make('dialog',''),saved=[...dialog.childNodes];
  dialog.id='imageView';dialog.classList.add('ps-lens');dialog.setAttribute('aria-labelledby','imageTitle');
  const opener=origin||document.activeElement,scroll=[scrollX,scrollY];
  const head=make('div','lens-head'),caption=make('strong','lens-title',title||image?.alt||'查看原图');caption.id='imageTitle';caption.title=caption.textContent;
  const tools=make('div','lens-tools'),field=make('div','lens-field'),plane=make('div','lens-plane'),mini=make('div','lens-overview'),thumb=make('canvas','lens-thumb'),rect=make('div','lens-window');
  tools.setAttribute('role','group');tools.setAttribute('aria-label','图像查看工具');
  const reduced=()=>document.documentElement.dataset.motion==='reduce'||matchMedia('(prefers-reduced-motion: reduce)').matches;
  let exiting=false,stepMotion;
  function dismiss(){
   if(exiting||!dialog.open)return;
   if(reduced()||!dialog.animate){dialog.close();return}
   exiting=true;dialog.classList.add('lens-leaving');
   const end=dialog.animate([{opacity:1,transform:'none'},{opacity:0,transform:'scale(.987)'}],{duration:130,easing:'ease-in',fill:'forwards'});
   end.onfinish=()=>{end.cancel();if(dialog.open)dialog.close()}
  }
  const preview=make(source?'canvas':'img','lens-media'),status=make('span','lens-state','正在载入…');status.setAttribute('role','status');
  const value=make('button','lens-scale','100%');value.type='button';value.setAttribute('aria-label',source?'恢复适应窗口':'切换原始尺寸与适应窗口');value.title=source?'相对适应窗口的缩放比例 · 按 0 复原':'切换原始尺寸与适应窗口 · 按 0 复原';value.onclick=()=>step(!source&&z<=1&&fw?iw/fw:1);
  const minus=control('minus','缩小图片（−）',()=>step(z/1.35)),plus=control('plus','放大图片（＋）',()=>step(z*1.35));
  const fit=control('fit','适应窗口（0）',()=>step(1));value.id='magnify';
  const map=control('map','切换缩略导航',()=>{showMap=!showMap;paint()});map.setAttribute('aria-pressed','true');
  const close=control('close','关闭大图（Esc）',dismiss);
  const instructions=make('span','lens-hint','滚轮缩放 · 拖动平移 · 双击放大或复原');
  field.tabIndex=0;field.setAttribute('aria-label','查看大图，滚轮缩放、拖动平移，方向键移动，0复原');field.setAttribute('role','group');
  mini.title='点击或拖动定位';mini.setAttribute('aria-hidden','true');mini.hidden=map.disabled=true;
  preview.draggable=false;preview.setAttribute('aria-label',caption.textContent);if(!source)preview.alt=caption.textContent;
  tools.append(minus,value,plus,fit,map,close);head.append(caption,instructions,tools);mini.append(thumb,rect);plane.append(preview);field.append(plane,mini,status);dialog.replaceChildren(head,field);
  if(!dialog.isConnected)document.body.append(dialog);
  const lifetime=new AbortController(),{signal}=lifetime;
  let w=0,h=0,fw=0,fh=0,x=0,y=0,z=1,iw=0,ih=0,showMap=true,pending=0,detail=null,paintTask=null,baseTask=null,revision=0,ready=false,mapGrip=null;
  const points=new Map(),maxZoom=24;
  function resize(){
   if(!iw||!ih||!field.clientWidth||!field.clientHeight)return;
   const u=fw?(w/2-x)/(fw*z):.5,v=fh?(h/2-y)/(fh*z):.5;
   w=field.clientWidth;h=field.clientHeight;
   const fitScale=Math.min((w-20)/iw,(h-20)/ih,source?Infinity:1);
   fw=iw*fitScale;fh=ih*fitScale;x=w/2-u*fw*z;y=h/2-v*fh*z;
   plane.style.width=fw+'px';plane.style.height=fh+'px';
   const k=Math.min(clip(w*.14,84,184)/iw,clip(h*.22,74,174)/ih);
   mini.style.width=iw*k+'px';mini.style.height=ih*k+'px';paint()
  }
  function zoom(next,px=w/2,py=h/2,dx=0,dy=0){
   if(!fw)return;
   stepMotion?.cancel();
   const nz=clip(next,1,maxZoom),r=nz/z;
   px=clip(px,x,x+fw*z);py=clip(py,y,y+fh*z);
   x=px-(px-x)*r+dx;y=py-(py-y)*r+dy;z=nz;paint()
  }
  function step(next,px,py){
   if(!fw)return;
   const before=getComputedStyle(plane).transform;
   zoom(next,px,py);
   if(!reduced()&&plane.animate)stepMotion=plane.animate([{transform:before},{transform:plane.style.transform}],{duration:165,easing:'cubic-bezier(.2,.8,.2,1)'})
  }
  function paint(){
   if(!fw)return;
   const bw=fw*z,bh=fh*z,gx=(w-fw)/2,gy=(h-fh)/2;
   // Keep the original fitted margins available: zooming into a portrait figure stays under the pointer.
   x=clip(x,w-bw-gx,gx);y=clip(y,h-bh-gy,gy);
   plane.style.transform=`translate3d(${x}px,${y}px,0) scale(${z})`;
   field.classList.toggle('is-zoomed',z>1.0001);value.textContent=Math.round(z*(source?1:fw/iw)*100)+'%';minus.disabled=fit.disabled=z<=1;plus.disabled=z>=maxZoom;
   const left=clip(-x/bw,0,1),right=clip((w-x)/bw,0,1),top=clip(-y/bh,0,1),bottom=clip((h-y)/bh,0,1);
   map.disabled=z<=1;map.setAttribute('aria-pressed',String(showMap));mini.hidden=map.disabled||!showMap||!ready;
   if(!mapGrip){const free=parseFloat(mini.style.width)+34;if(x>=free&&x+bw>w-free)mini.classList.add('park-left');else if(x<free||x+bw<=w-free)mini.classList.remove('park-left')}
   Object.assign(rect.style,{left:left*100+'%',top:top*100+'%',width:(right-left)*100+'%',height:(bottom-top)*100+'%'});
   if(!source||!ready)return;
   clearTimeout(pending);const rev=++revision;
   if(paintTask){paintTask.cancel();paintTask=null}
   if(z<=1.001){detail?.remove();detail=null;return}
   pending=setTimeout(()=>refine(rev,bw,bh),125)
  }
  async function refine(rev,bw,bh){
   if(signal.aborted||rev!==revision)return;
   // Bound memory on 4K displays; never allocate an enlarged page-sized bitmap.
   const l=Math.max(0,Math.floor(-x-56)),t=Math.max(0,Math.floor(-y-56));
   const width=Math.min(bw-l,w+112),height=Math.min(bh-t,h+112);
   const density=Math.min(Math.max(devicePixelRatio,1.4),Math.sqrt(5400000/(width*height)),6000/Math.max(width,height));
   if(bw*density<=preview.width*1.01){detail?.remove();detail=null;return}
   const tile=make('canvas','lens-tile');tile.width=Math.ceil(width*density);tile.height=Math.ceil(height*density);
   Object.assign(tile.style,{left:l/z+'px',top:t/z+'px',width:tile.width/density/z+'px',height:tile.height/density/z+'px'});
   let task;
   try{
    task=paintTask=source.draw(tile,bw/iw*density,-l*density,-t*density);await task.promise;
    if(signal.aborted||rev!==revision)return;
    detail?.remove();detail=tile;plane.append(tile);status.hidden=true
   }catch{if(!signal.aborted&&rev===revision){status.hidden=false;status.textContent='当前显示预览图，移动后重试高清渲染。'}}
   finally{if(paintTask===task)paintTask=null}
  }
  function prepared(){
   if(signal.aborted)return;
   iw=source?.width||preview.naturalWidth;ih=source?.height||preview.naturalHeight;
   if(!iw||!ih)throw Error('缺少图像尺寸');
   thumb.width=Math.max(1,Math.round(340*iw/Math.max(iw,ih)));thumb.height=Math.max(1,Math.round(340*ih/Math.max(iw,ih)));
   const c=thumb.getContext('2d');c.imageSmoothingQuality='high';c.drawImage(preview,0,0,thumb.width,thumb.height);
   ready=true;status.hidden=true;plane.hidden=false;resize();
   if(focusPoint){z=Math.min(3,Math.max(2,w/fw));x=w/2-focusPoint.x*fw*z;y=h/2-focusPoint.y*fh*z;paint()}
  }
  function failed(){if(!signal.aborted){status.hidden=false;status.textContent='图片暂时无法载入，请关闭后重试。'}}
  const sizeObserver=new ResizeObserver(resize);
  function cleanup(){
   if(signal.aborted)return;
   lifetime.abort();active=null;sizeObserver.disconnect();clearTimeout(pending);paintTask?.cancel();baseTask?.cancel();points.clear();
   stepMotion?.cancel();preview.onload=preview.onerror=null;dialog.replaceChildren(...saved);dialog.classList.remove('ps-lens','lens-leaving');if(!original)dialog.remove();
   if(opener?.isConnected)opener.focus({preventScroll:true});if(scroll[0]!==scrollX||scroll[1]!==scrollY)window.scrollTo({left:scroll[0],top:scroll[1],behavior:'instant'})
  }
  active=dialog;dialog.addEventListener('close',cleanup,{once:true});plane.hidden=true;dialog.showModal();field.focus({preventScroll:true});sizeObserver.observe(field);
  if(source){
   iw=source.width;ih=source.height;
   const k=Math.min(2000/Math.max(iw,ih),Math.sqrt(3200000/(iw*ih)));
   preview.width=Math.ceil(iw*k);preview.height=Math.ceil(ih*k);
   try{baseTask=source.draw(preview,k,0,0);baseTask.promise.then(()=>{baseTask=null;prepared()}).catch(failed)}catch{failed()}
  }else{preview.onload=()=>{try{prepared()}catch{failed()}};preview.onerror=failed;preview.src=image.currentSrc||image.src}
  const local=e=>{const r=field.getBoundingClientRect();return {x:e.clientX-r.left,y:e.clientY-r.top}};
  const stop=e=>{if(e.cancelable)e.preventDefault();e.stopImmediatePropagation()};
  window.addEventListener('wheel',e=>{
   if(!dialog.open)return;stop(e);
   const d=e.deltaY*(e.deltaMode===1?17:e.deltaMode===2?Math.max(1,h):1);
   if(!d)return;
   const p=field.contains(e.target)&&!mini.contains(e.target)?local(e):{x:w/2,y:h/2};
   zoom(z*Math.exp(-clip(d,-260,260)*.0021),p.x,p.y)
  },{capture:true,passive:false,signal});
  window.addEventListener('keydown',e=>{
   if(!dialog.open)return;
   if(e.key==='Escape'){stop(e);dismiss();return}
   if(e.ctrlKey||e.metaKey||e.altKey||e.isComposing)return;
   const delta=e.shiftKey?140:52;
   const keys={ArrowLeft:[delta,0],ArrowRight:[-delta,0],ArrowUp:[0,delta],ArrowDown:[0,-delta]};
   if(Object.hasOwn(keys,e.key)){stop(e);zoom(z,w/2,h/2,...keys[e.key])}
   else if(['+','=','-','0','Home'].includes(e.key)){stop(e);step(e.key==='0'||e.key==='Home'?1:z*(e.key==='-'?1/1.35:1.35))}
   else if(['PageUp','PageDown','End'].includes(e.key)||e.target===field&&e.key===' ')stop(e)
  },{capture:true,signal});
  const center=a=>a.length===1?a[0]:{x:(a[0].x+a[1].x)/2,y:(a[0].y+a[1].y)/2};
  const distance=a=>Math.max(1,Math.hypot(a[1].x-a[0].x,a[1].y-a[0].y));
  field.onpointerdown=e=>{if(e.button!==0||points.size>=2||!ready||mini.contains(e.target))return;
   field.setPointerCapture(e.pointerId);points.set(e.pointerId,local(e));field.classList.add('is-grabbing')};
  field.onpointermove=e=>{if(!points.has(e.pointerId))return;const prev=[...points.values()];points.set(e.pointerId,local(e));const cur=[...points.values()],p=center(prev),q=center(cur);
   zoom(z*(cur.length===2?distance(cur)/distance(prev):1),p.x,p.y,q.x-p.x,q.y-p.y)};
  field.onlostpointercapture=field.onpointercancel=field.onpointerup=e=>{points.delete(e.pointerId);if(!points.size)field.classList.remove('is-grabbing')};
  field.ondblclick=e=>{if(mini.contains(e.target))return;const p=local(e);step(z>1.01?1:2.5,p.x,p.y)};
  function mapMove(e,down=false){
   if(!down&&mapGrip?.id!==e.pointerId)return;
   const r=mini.getBoundingClientRect(),u=(e.clientX-r.left)/r.width,v=(e.clientY-r.top)/r.height;
   if(down){
    const inside=e.target===rect;mapGrip={id:e.pointerId,dx:inside?(w/2-x)/(fw*z)-u:0,dy:inside?(h/2-y)/(fh*z)-v:0};mini.setPointerCapture(e.pointerId)
   }
   x=w/2-(u+mapGrip.dx)*fw*z;y=h/2-(v+mapGrip.dy)*fh*z;paint()
  }
  mini.onpointerdown=e=>{if(e.button===0&&mapGrip==null)mapMove(e,true)};mini.onpointermove=e=>mapMove(e);
  mini.onlostpointercapture=mini.onpointercancel=mini.onpointerup=()=>mapGrip=null;
  dialog.addEventListener('cancel',e=>{e.preventDefault();dismiss()},{signal});
  dialog.addEventListener('click',e=>{if(e.target===dialog)dismiss()},{signal});
 }
 const selector='.ps-pdf img,.peek-scroll img,.ps-snippet img,.ps-experiment output img,#report .report-body img,#dv-page.dv-image img,#dv-page .dv-cell img,.paper-docx img';
 function trigger(e){
  if(active||e.defaultPrevented||e.type==='keydown'&&(!['Enter',' '].includes(e.key)||e.repeat))return;
  const t=e.composedPath()[0];if(!(t instanceof Element))return;
  const b=t.closest('button.zoom,.c-zoom,.ps-pdf .ps-head button');let image,title;
  if(b?.matches('button.zoom'))image=b.querySelector('img');
  else if(b?.matches('.c-zoom')){const root=b.closest('.course-page');image=root?.querySelector('.course-frame');title='课件 · '+(root?.querySelector('.c-index')?.textContent||'')}
  else if(b?.textContent.trim()==='放大')image=b.closest('.ps-pdf').querySelector('img');
  else if(t.matches(selector)&&!t.closest('a'))image=t;
  if(!image?.src)return;
  e.preventDefault();e.stopImmediatePropagation();open({image,title,origin:b||image})
 }
 window.addEventListener('click',trigger,true);
 window.addEventListener('keydown',trigger,true);
 function accessible(img){if(!img.matches(selector)||img.closest('a,button'))return;img.tabIndex=0;img.setAttribute('role','button');img.title='放大查看（Enter）'}
 document.addEventListener('load',e=>{if(e.target instanceof HTMLImageElement)accessible(e.target)},true);
 for(const image of document.querySelectorAll(selector))accessible(image);
 window.PaperLens={open,accessible,get active(){return !!active?.open}};
})();
