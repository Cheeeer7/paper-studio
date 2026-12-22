/* Paper Studio 3.2 • One host interface for full documents and independent reference panes. */
(()=>{
 'use strict';
 const $=id=>document.getElementById(id);
 function el(tag,text='',cls=''){const e=document.createElement(tag);e.className=cls;e.textContent=text;return e}
 function put(parent,tag,text='',cls=''){const x=el(tag,text,cls);parent.append(x);return x}
 function btn(label,fn,tip='',cls=''){const b=el('button',label,cls);b.type='button';b.title=tip||label;b.setAttribute('aria-label',tip||label);b.onclick=async e=>{try{await fn(e)}catch(err){say(err.message||'操作未完成。',true)}};return b}
 function say(text='',error=false){const box=$('dv-status')||$('dv-b-message');if(!box)return;box.hidden=!text;box.textContent=text;box.classList.toggle('dv-error',error)}
 const clip=(x,l,h)=>Math.max(l,Math.min(x,h));
 const post=(path,data,signal)=>fetch('/api/'+path,{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify(data),signal});
 async function good(r){if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'当前资料不可用。');return r}
 // Only the local profile projection is obtained on opening. Discovery is user initiated.
 function choices(parent,identity,send){
  const slot=put(parent,'div'),read=async(action,d={})=>(await good(await post('docview/chat',{...identity,action,...d}))).json();
  let inputs=null;
  async function refresh(){
   send.disabled=true;inputs=null;
   try{
    const {profile}=await read('profile');if(!slot.isConnected)return;
    if(!profile){inputs=null;slot.replaceChildren(el('small','请先在「设置 → AI服务」启用服务商。'));return}
    inputs=PaperChatChoice.attach(slot,profile,({provider,revision})=>read('models',{provider,revision}),()=>{});
    send.disabled=false
   }catch(err){slot.replaceChildren(el('small',err.message))}
  }
  refresh();
  return {value:()=>inputs?.value(),lock:on=>inputs?.lock(on),refresh}
 }
 async function askStream(data,signal,out){
  const r=await good(await post('docview/ask',{...data,confirm:true},signal));
  const stream=r.body.pipeThrough(new TextDecoderStream()).getReader();let rest='',answer='',done=false;
  if(out)out.textContent='正在准备讲解…';
  while(true){const item=await stream.read();if(item.done)break;const lines=(rest+item.value).split('\n');rest=lines.pop();for(const line of lines){if(!line.trim())continue;const x=JSON.parse(line);if(x.error)throw Error(x.error);if(x.done)done=true;if(x.text){answer+=x.text;if(out)out.textContent=answer}}}
  signal.throwIfAborted();if(!done||!answer.trim())throw Error('回答中断，请重试。');return answer
 }
 // The selection owns this conversation. Only completed text goes into the
 // bounded follow-up window. Attachments are sent once, never auto-replayed.
 function selectionComposer(host,identity,text,anchor='',back){
  const group=put(host,'div'),input=put(group,'textarea'),slot=put(group,'div'),controls=put(host,'div'),out=put(host,'div','','dv-reply');
  const initial=text?'解释这段内容，指出关键前提':'输入问题或拖入图片…';
  input.placeholder=initial;input.rows=back?2:3;input.maxLength=2400;input.setAttribute('aria-label','选区问题');
  const media=window.PaperAskMedia.create();let turns=[],route='',ctl,detect,closed=false;
  const close=()=>{if(closed)return;closed=true;ctl?.abort();detect?.abort();turns=[];media.destroy();slot.replaceChildren()};
  const mount=(last='')=>media.mount(slot,{dropZone:group,concepts:PaperAskMedia.terms(text+'\n'+last),recognize:async images=>{
   const choice=options.value();if(!choice||closed||ctl||detect)throw Error('请先确认问读模型，或等待本次操作结束。');
   detect=new AbortController();send.disabled=reset.disabled=true;options.lock(true);
   try{return await askStream({...identity,...choice,images,recognize:true,text:'',question:'识别图中的概念'},detect.signal)}
   finally{detect=null;send.disabled=!options.value();reset.disabled=false;options.lock(false)}
  }});
  const reset=btn('新对话',()=>{turns=[];out.replaceChildren();media.clear();mount();input.placeholder=initial;input.focus()});
  const send=btn('发送问读',async e=>{
   if(ctl){ctl.abort();return}
   const choice=options.value();if(!choice||closed||detect)return;
   const key=JSON.stringify([choice.provider,choice.revision]);if(key!==route){route=key;turns=[]}
   const draft=input.value,{images}=media.value(),question=media.question(draft.trim())||(!turns.length&&text&&initial);
   if(!question){input.focus();return}
   const b=e.currentTarget;ctl=new AbortController();b.textContent='停止';options.lock(true);media.lock(true);reset.disabled=true;
   try{
    const answer=await askStream({...identity,...choice,text,anchor,question,history:turns,images},ctl.signal,out);
    if(closed||!out.isConnected)return;
    turns.push({question:question.slice(0,1600),answer:answer.slice(0,5000)});
    while(turns.length>6||turns.length>1&&JSON.stringify(turns).length>9500)turns.shift();
    if(input.value===draft)input.value='';input.placeholder='继续追问…';media.clear();mount(answer);
    PaperTypeset.render(out,answer);
    window.dispatchEvent(new CustomEvent('studio-doc-answer',{detail:{host:out,text:answer,...identity,anchor}}))
   }catch(err){
    if(closed)return;
    out.textContent=err.name==='AbortError'?'已停止。':err.message;
    if(/服务商已切换|配置已更新/.test(err.message))await options.refresh()
   }finally{ctl=null;b.textContent='发送问读';options.lock(false);media.lock(false);reset.disabled=false}
  },'发送问读','dv-primary');
  send.title='仅发送当前问题、选区和本次附图；追问附带本轮问答文字 · Ctrl+Enter';
  const options=choices(controls,identity,send);
  if(back)controls.append(btn('返回网页',()=>{close();back()}),btn('复制',()=>navigator.clipboard.writeText(text)));
  controls.append(send,reset);mount();
  input.onkeydown=e=>{if(!e.isComposing&&!ctl&&e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();send.click()}};
  input.focus();return {abort:close}
 }
 function host(){
  const native=window.chrome?.webview;let frame,container,old,closed,web,strip,box,urlInput,prompt,active=0,count=0,side='right',size=420,queued=false,lastBox='';const tabs=new Map();
  function send(action,fields={}){native?.postMessage('browser:'+JSON.stringify({action,id:active,...fields}))}
  function event(name,detail){window.dispatchEvent(new CustomEvent(name,{detail}))}
  function close(){if(!container)return;try{frame.contentWindow?.flushReader36?.().catch(()=>{})}catch{}container.remove();container=frame=null;old?.focus?.({preventScroll:true});closed?.();closed=null}
  function open(item,opts={}){
   close();old=document.activeElement;closed=opts.onClose;const kind=item.paper?'paper':'file',id=item.paper||item.id;
   if(!id)throw Error('未找到本机资料。');
   event('studio-doc-opened',{kind,id,source:item.sha||item.sha256||item.key?.replace(/^d:/,'')});
   container=put(document.body,'section','','dv-document');container.setAttribute('aria-label','资料阅读器');
   const head=put(container,'header');head.append(btn('‹ 返回',close,'返回书架'),el('strong',item.title||item.name||'阅读资料'));
   const file=put(head,'a','另存原件');file.download=item.name||'';file.href=kind==='paper'?'/source/'+encodeURIComponent(id):'/api/imports/files/'+encodeURIComponent(id);
   frame=put(container,'iframe');frame.title=item.name||item.title||'资料阅读器';frame.src='/viewer/'+kind+'/'+encodeURIComponent(id)+(opts.anchor?'#'+encodeURIComponent(opts.anchor).replace('%3D','='):'');container.style.setProperty('--dv-top',($('bar')?.getBoundingClientRect().bottom||0)+'px');
   const owner=frame;frame.onload=()=>{if(frame!==owner)return;frame.contentDocument?.addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.defaultPrevented&&frame===owner){e.preventDefault();close()}});frame.focus()};place()
  }
  function valid(raw){try{const u=new URL(/^https?:\/\//i.test(raw)?raw:'https://'+raw);if(u.protocol!=='https:'||u.port==='8765'||u.username||u.password||!u.hostname.includes('.')||/^(?:127\.|0\.|192\.168\.|10\.|169\.254\.|172\.(?:1[6-9]|2\d|3[01])\.)|\.(?:local|localhost|internal)$/i.test(u.hostname))return '';return u.href}catch{return ''}}
  const paths={add:'M12 5v14M5 12h14',close:'M6 6l12 12M18 6L6 18',swap:'M3 7h17l-4-4M21 17H4l4 4',back:'M15 5l-7 7 7 7',forward:'M9 5l7 7-7 7',reload:'M20 11a8 8 0 1 0-2 6M20 5v6h-6',open:'M14 4h6v6M20 4l-9 9M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5',go:'M4 12h15m-6-6 6 6-6 6',up:'M5 15l7-7 7 7',down:'M5 9l7 7 7-7',globe:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M3 12h18M12 3c-5 5-5 13 0 18 5-5 5-13 0-18Z'};
  function icon(name){
   const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
   svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');path.setAttribute('d',paths[name]);svg.append(path);return svg
  }
  function tool(name,fn,title){const b=btn('',fn,title,'dv-b-icon');b.append(icon(name));return b}
  let webChat,origin,dock,divider,layoutSeq=0;
  // Snap the native child to its final rectangle. Only animate the HTML chrome,
  // not native pixels, and restore each reader independently after reflow.
  function dockReaders(next,width){
   const body=document.body,reserve=width+'px';
   if((body.dataset.dvWeb||'')===next&&(!next||body.style.getPropertyValue('--dv-reserve')===reserve))return;
   const restore=[],seq=++layoutSeq;
   for(const f of document.querySelectorAll('#stage iframe,.dv-document iframe')){
    if(!f.clientWidth||!f.contentDocument)continue;
    const w=f.contentWindow,layout=w.PaperLayout,anchor=layout?.capture?.();
    if(anchor)restore.push(()=>layout.restore(anchor));
    else if(w.PaperDocs?.dockMarker)restore.push(w.PaperDocs.dockMarker())
   }
   if(next){body.dataset.dvWeb=next;body.style.setProperty('--dv-reserve',reserve)}
   else{delete body.dataset.dvWeb;body.style.removeProperty('--dv-reserve')}
   const align=()=>{if(layoutSeq===seq)for(const run of restore)run?.()};
   requestAnimationFrame(()=>{align();requestAnimationFrame(align)})
  }
  function hide(){
   if(!web||web.hidden)return;
   send('hide');lastBox='';webChat?.abort();webChat=null;web.hidden=true;dockReaders('',0);window.dispatchEvent(new Event('resize'));
   if(origin?.isConnected)origin.focus({preventScroll:true});origin=null
  }
  function place(){
   const y=$('bar')?.getBoundingClientRect().bottom||0;container?.style.setProperty('--dv-top',y+'px');if(!web||web.hidden||queued)return;
   queued=true;requestAnimationFrame(()=>{queued=false;if(web.hidden)return;const w=clip(size,Math.min(300,innerWidth),Math.min(820,Math.max(300,innerWidth*.62)));
    web.style.setProperty('--dv-top',y+'px');web.style.width=innerWidth<740?'100vw':w+'px';web.dataset.side=side;
    dockReaders(side,innerWidth<740?0:w);
    const title=side==='right'?'停靠到左侧':'停靠到右侧';dock.title=title;dock.setAttribute('aria-label',title);
    if(dock.hidden!==(innerWidth<740))dock.hidden=divider.hidden=innerWidth<740;
    divider.setAttribute('aria-valuenow',String(Math.round(w)));divider.setAttribute('aria-valuemin','300');divider.setAttribute('aria-valuemax',String(Math.round(Math.min(820,Math.max(300,innerWidth*.62)))));
    const r=box.getBoundingClientRect();const masked=document.hidden||!active||!tabs.get(active)?.url||!!document.querySelector('dialog[open],#menu:not([hidden])')||!prompt.hidden;
    const data={x:r.left,y:r.top,w:r.width,h:r.height,outer:innerWidth};const fresh=masked?'hide':active+JSON.stringify(data);if(lastBox===fresh)return;lastBox=fresh;send(masked?'hide':'box',data)
   })
  }
  function choose(id){webChat?.abort();webChat=null;if(active!==id&&$('dv-site-search')){$('dv-site-search').value='';if(active)send('find',{term:''})}active=id;const x=tabs.get(id);if(!x)return;urlInput.value=x.url;strip.replaceChildren();prompt.hidden=true;box.replaceChildren();say(x.error||'',!!x.error);
   for(const [key,t] of tabs){const entry=put(strip,'div','','dv-b-tab');entry.classList.toggle('dv-tab-active',key===id);
    const label=btn(t.title||'新网页',()=>{if(active!==key)choose(key)},t.title||'切换网页');label.setAttribute('aria-pressed',String(key===id));
    entry.append(label,tool('close',()=>{send('close',{id:key});tabs.delete(key);if(!tabs.size){active=0;hide()}else if(key===active)choose([...tabs.keys()].at(-1));else entry.remove()},'关闭网页'))}
   strip.querySelector('.dv-tab-active')?.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
   web.dataset.page=String(!!x.url);web.dataset.prompt='false';
   $('dv-back').disabled=!x.back;$('dv-forward').disabled=!x.forward;
   if(!native||!x.url){
    const blank=put(box,'div','','dv-b-blank');blank.append(icon('globe'));
    put(blank,'strong',x.url?new URL(x.url).hostname:'随文查阅');
    put(blank,'p',native?'输入网址，边读边查。':'浏览器版将在新标签页打开链接。');
    if(x.url&&!native){const link=put(blank,'a','在新标签页打开 ↗');link.href=x.url;link.target='_blank';link.rel='noopener noreferrer'}
    else blank.append(btn('输入网址',()=>urlInput.focus()))
   }
   place();if(!x.url)urlInput.focus()
  }
  function add(url=''){if(tabs.size>=6){say('最多保留6个网页，请先关闭一个标签。',true);return}const id=++count;tabs.set(id,{url,title:url?new URL(url).hostname:'新网页'});choose(id);if(url)send('navigate',{url})}
  function swap(){if(innerWidth<740)return;side=side==='right'?'left':'right';place()}
  function create(){
   web=put(document.body,'aside','','dv-browser');web.hidden=true;web.setAttribute('aria-label','侧边网页');const top=put(web,'header');strip=put(top,'div','','dv-b-tabs');strip.setAttribute('aria-label','网页标签');
   dock=tool('swap',swap,'停靠到左侧');top.append(tool('add',()=>add(),'新建网页'),dock,tool('close',hide,'收起网页'));
   const nav=put(web,'form'),back=tool('back',()=>send('back'),'后退'),next=tool('forward',()=>send('forward'),'前进'),reload=tool('reload',()=>send('reload'),'重新加载');
   back.id='dv-back';next.id='dv-forward';nav.append(back,next,reload);
   for(const b of [back,next,reload]){b.hidden=!native;b.classList.add('dv-history')}
   const address=put(nav,'div','','dv-address');urlInput=put(address,'input');urlInput.type='text';urlInput.inputMode='url';urlInput.spellcheck=false;urlInput.setAttribute('aria-label','网页地址');urlInput.autocomplete='off';urlInput.placeholder='输入 HTTPS 网址';urlInput.onfocus=()=>urlInput.select();
   address.append(tool('go',()=>nav.requestSubmit(),'打开网址'));
   nav.append(tool('open',()=>{const url=valid(urlInput.value.trim());if(!url)throw Error('请填写公开 HTTPS 地址。');if(native)send('system',{url});else window.open(url,'_blank','noopener,noreferrer')},'系统浏览器打开'));
   nav.onsubmit=e=>{e.preventDefault();const url=valid(urlInput.value.trim());if(!url){say('请填写公开 HTTPS 地址。',true);return}const x=tabs.get(active);if(!x)return;Object.assign(x,{url,title:new URL(url).hostname,error:''});choose(active);send('navigate',{url})};
   const actions=put(web,'div','','dv-b-actions');if(native){
    const search=el('input');search.type='search';search.maxLength=220;search.placeholder='页内查找';search.setAttribute('aria-label','查找网页内容');search.id='dv-site-search';
    let delay;search.oninput=()=>{clearTimeout(delay);const id=active;delay=setTimeout(()=>{if(id===active)send('find',{term:search.value})},240)};
    search.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();send(e.shiftKey?'find-prev':'find-next')}if(e.key==='Escape'){e.preventDefault();search.value='';send('find',{term:''});say('')}};
    actions.append(btn('选区问读',()=>send('selection'),'只读取当前选中的网页文字','dv-quote'),search,tool('up',()=>send('find-prev'),'网页上一个匹配'),tool('down',()=>send('find-next'),'网页下一个匹配'))
   }
   const message=put(actions,'span');message.id='dv-b-message';message.setAttribute('role','status');message.hidden=true;
   prompt=put(web,'div','','dv-b-prompt');prompt.hidden=true;box=put(web,'div','','dv-b-box');divider=put(web,'div','','dv-b-divider');divider.tabIndex=0;divider.setAttribute('role','separator');divider.setAttribute('aria-label','调整网页宽度');divider.setAttribute('aria-orientation','vertical');
   divider.onpointerdown=e=>{divider.setPointerCapture(e.pointerId);divider.onpointermove=ev=>{size=side==='right'?innerWidth-ev.clientX:ev.clientX;place()}};divider.onlostpointercapture=()=>divider.onpointermove=null;divider.ondblclick=()=>{size=420;place()};divider.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();size=web.offsetWidth+(e.key==='ArrowRight'?-24:24)*(side==='right'?1:-1);place()}};
   strip.onpointerdown=e=>{const x=e.clientX;strip.onpointermove=ev=>{if(!ev.buttons){strip.onpointermove=null;return}if(Math.abs(ev.clientX-x)>8&&!strip.hasPointerCapture(e.pointerId))strip.setPointerCapture(e.pointerId);if(side==='right'?ev.clientX<innerWidth*.28:ev.clientX>innerWidth*.72){swap();strip.onpointermove=null}}};strip.onpointerup=strip.onpointercancel=strip.onlostpointercapture=()=>strip.onpointermove=null;
   new ResizeObserver(place).observe(box);new MutationObserver(place).observe(document.body,{attributes:true,attributeFilter:['open','hidden'],subtree:true});
   addEventListener('resize',place);document.addEventListener('visibilitychange',place)
  }
  function browser(raw='',edge='right'){
   if(!web)create();const url=raw?valid(raw):'';if(raw&&!url)throw Error('仅支持公开 HTTPS 地址。');
   if(!url&&!web.hidden){if(edge===side||innerWidth<740)hide();else swap();return}
   if(web.hidden)origin=document.activeElement;
   side=edge==='left'?'left':'right';web.hidden=false;
   if(url){const known=[...tabs].find(([,x])=>x.url===url);if(known)choose(known[0]);else add(url)}else if(tabs.size)choose(active);else add();place()
  }
  function selection(text){if(!text.trim()){say('请先在网页中选中文字。');return}
   send('hide');lastBox='hide';webChat?.abort();prompt.hidden=false;prompt.replaceChildren();web.dataset.prompt='true';place();put(prompt,'strong','选区问读');put(prompt,'blockquote',text);
   webChat=selectionComposer(prompt,{kind:'web'},text,'',()=>{prompt.hidden=true;web.dataset.prompt='false';place()})
  }
  native?.addEventListener('message',e=>{const x=e.data;if(!x||typeof x!=='object')return;
   if(x.type==='browser-open'){try{browser(x.url,side)}catch{}return}if(!tabs.has(x.id))return;
   if(x.type==='browser-page'){
    const t=tabs.get(x.id),url=valid(x.url);if(!url)return;Object.assign(t,{url,title:String(x.title||new URL(url).hostname).slice(0,120),back:x.back,forward:x.forward,error:''});
    if(x.id===active){if(document.activeElement!==urlInput)urlInput.value=url;$('dv-back').disabled=!x.back;$('dv-forward').disabled=!x.forward;const b=strip.querySelector('.dv-tab-active button');if(b){b.textContent=t.title;b.title=t.title}}return
   }
   if(x.type==='browser-match'&&x.id===active)say($('dv-site-search')?.value?x.count+' 处':'');
   if(x.type==='browser-error'){tabs.get(x.id).error=x.message;if(x.id===active)say(x.message,true)}
   if(x.type==='browser-selection'&&x.id===active&&!web.hidden)selection(String(x.text||''))
  });
  addEventListener('message',e=>{if(e.origin!==location.origin||!e.data||typeof e.data!=='object')return;const f=[...document.querySelectorAll('iframe')].find(x=>x.contentWindow===e.source);if(!f||!f.src.startsWith(location.origin+'/viewer/'))return;
   const d=e.data;if(d.type==='open-experiment'&&f===frame&&typeof d.code==='string'&&d.code.length<=60000){close();event('studio-experiment',{code:d.code});return}if(['studio-doc-progress','studio-doc-ask','studio-doc-note'].includes(d.type))event(d.type,d.detail);else if(d.type==='dv-web')browser(d.url,side);else if(d.type==='dv-back'&&f===frame)close()
  });
  document.addEventListener('keydown',e=>{if(e.key!=='Escape'||e.defaultPrevented||document.querySelector('dialog[open]'))return;if(web&&!web.hidden){if(!prompt.hidden){webChat?.abort();prompt.hidden=true;web.dataset.prompt='false';place()}else hide();e.preventDefault()}else if(frame){e.preventDefault();close()}});
  document.addEventListener('click',e=>{if(container&&e.target.closest('#brand,#home,#nav button'))close()},true);
  window.PaperDocs={open,close,browser,hideBrowser:hide,toggleBrowser:(s='right')=>web&&!web.hidden&&side===s?hide():browser('',s),find:()=>frame?.contentWindow?.PaperDocs?.find()}
 }
 if(!$('dv-root')){host();return}
 const [kind,ident]=location.pathname.split('/').slice(2),payload={kind,id:decodeURIComponent(ident)},fileUrl=location.pathname;
 const page=$('dv-page'),scroller=$('dv-scroll'),top=$('dv-bar'),outline=$('dv-outline'),finder=$('dv-find'),side=$('dv-side'),pick=$('dv-pick');
 const postHost=(type,detail)=>{if(parent!==window)parent.postMessage({type,detail},location.origin)};
 async function api(action,fields={}){return (await good(await post('docview',{...payload,action,...fields}))).json()}
 async function load(type){return good(await fetch(fileUrl+'/'+type,{cache:'no-store'}))}
 function js(name){return new Promise((ok,no)=>{const s=el('script');s.src='/dv/'+name;s.onload=ok;s.onerror=()=>no(Error('离线阅读组件加载失败'));document.head.append(s)})}
 let meta,docstate,mode='block',editor,viewer,pdf,events,ratio=1,number=1,total=1,fit='page-width',timer,loaded=false,counter,text='',nodes=[],selected='',locked=0,docRev=0;
 function web(url=''){if(meta?.secret)return;if(parent!==window)parent.postMessage({type:'dv-web',url},location.origin);else if(url&&confirm('在新窗口打开外部文献？'))window.open(url,'_blank','noopener,noreferrer')}
 document.addEventListener('click',e=>{const link=e.target.closest('a');if(!link||link.hasAttribute('download'))return;const href=link.getAttribute('href')||'';if(link.closest('.pdfViewer')&&href.startsWith(location.origin+location.pathname+'#'))return;if(href.startsWith('#')){if(!link.closest('.pdfViewer')){e.preventDefault();document.getElementById(decodeURIComponent(href.slice(1)))?.scrollIntoView()}return}e.preventDefault();e.stopPropagation();if(/^https:\/\//i.test(href))web(href)},true);
 const previous=btn('‹',()=>go(number-1),'上一页或上一段'),next=btn('›',()=>go(number+1),'下一页或下一段');
 const pageNumber=el('input');pageNumber.type='number';pageNumber.min=1;pageNumber.value='1';pageNumber.setAttribute('aria-label','跳转页码或行号');pageNumber.onchange=()=>go(+pageNumber.value);
 const loc=el('div','','dv-current');loc.append(previous,pageNumber,el('small','/ 1'),next);
 const toc=btn('☰',()=>{outline.hidden=!outline.hidden;toc.setAttribute('aria-pressed',String(!outline.hidden));reflow()},'目录与缩略图');
 const title=el('strong','','dv-title'),tools=el('div','','dv-tools');top.append(toc,title,loc,tools);
 const small=btn('−',()=>scale(-1),'缩小'),big=btn('＋',()=>scale(1),'放大'),zoom=btn('适宽',()=>scale(0),'适合窗口宽度');tools.append(small,zoom,big);
 const q=put(finder,'input');q.type='search';q.placeholder='在当前文档中查找';q.setAttribute('aria-label','搜索文档');counter=put(finder,'small');finder.append(btn('↑',()=>search(-1),'上一个匹配'),btn('↓',()=>search(1),'下一个匹配'),btn('×',closeFind,'关闭查找'));
 function position(){
  if(mode==='line'&&editor){const v=editor.view,b=v.lineBlockAtHeight(Math.max(0,v.scrollDOM.scrollTop));number=v.state.doc.lineAt(b.from).number;total=v.state.doc.lines}
  else if(mode==='page'&&viewer)number=viewer.currentPageNumber;
  else if(nodes.length){const y=scroller.getBoundingClientRect().top+12;let l=0,h=nodes.length-1;while(l<h){const mid=Math.ceil((l+h)/2);if(nodes[mid].getBoundingClientRect().top<=y)l=mid;else h=mid-1}number=l+1;total=nodes.length}
  const anchor=mode+'='+number,here=viewer?viewer.getPageView(number-1)?.div:nodes[number-1];
  let offset=here?scroller.getBoundingClientRect().top-here.getBoundingClientRect().top:0;
  if(editor)offset=editor.view.scrollDOM.scrollTop-editor.view.lineBlockAt(editor.view.state.doc.line(number).from).top;
  const fraction=here?clip(offset/Math.max(1,here.getBoundingClientRect().height),0,.999):0;
  const label=nodes[number-1]?.matches?.('h1,h2,h3,h4')?nodes[number-1].textContent.slice(0,40):'';
  const where=label|| (mode==='page'?'第'+number+'页':mode==='line'?'第'+number+'行':'第'+number+'段');
  const atEnd=viewer&&scroller.scrollHeight>scroller.clientHeight+1&&scroller.scrollTop+scroller.clientHeight>=scroller.scrollHeight-2;
  return {...payload,anchor,offset:clip(offset,-100000,100000),percent:atEnd?1:clip((number-1+fraction)/Math.max(1,total),0,1),title:where,
   zoom:viewer?viewer.currentScale:ratio,fit:viewer?fit:'',rotation:viewer?.pagesRotation||0,spread:!!viewer?.spreadMode,
   x:clip(scroller.scrollLeft,0,100000),fraction:viewer?fraction:undefined,source:docstate.source,library:docstate.library}

 }
 function update(){if(document.activeElement!==pageNumber)pageNumber.value=number;pageNumber.max=total;loc.querySelector('small').textContent='/ '+total;previous.disabled=number<=1;next.disabled=number>=total;outline.querySelectorAll('.dv-thumb.current').forEach(x=>x.classList.remove('current'));outline.querySelector('[data-page="'+number+'"]')?.classList.add('current')}
 let lastPosition='',pendingPosition,pendingDraft;
 function flush(){
  clearTimeout(timer);
  if(!loaded||!scroller.clientWidth||!scroller.clientHeight||Date.now()<locked)return pendingPosition;
  const info=position(),version=JSON.stringify(info);update();
  if(version===lastPosition)return pendingPosition;
  lastPosition=version;postHost('studio-doc-progress',info);
  const fmt=kind==='paper'?'pdf':mode;
  if(parent!==window&&parent.ReadingState36)return pendingPosition=parent.ReadingState36.save(ident,fmt,info,kind,docstate.source);
  const body={action:'save',format:fmt,paper:ident,kind,position:info,source:docstate.source,library:docstate.library,time:Date.now()};
  pendingPosition=fetchPosition(body).then(good).catch(()=>{lastPosition='';say('阅读位置暂未保存。',true)});
  return pendingPosition
 }
 function fetchPosition(body){return fetch('/api/reading-state',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},keepalive:true,body:JSON.stringify(body)})}
 function moved(){if(!loaded||!scroller.clientWidth||!scroller.clientHeight)return;clearTimeout(timer);timer=setTimeout(flush,Math.max(300,locked-Date.now()+10))}
 function go(target,off=0){const n=typeof target==='string'?Number(target.match(/(?:page|block|line)=(\d+)/)?.[1]||1):target;number=clip(Math.floor(n)||1,1,total);
  if(viewer){viewer.currentPageNumber=number;viewer.scrollPageIntoView({pageNumber:number});if(off)scroller.scrollTop+=off}
  else if(editor){editor.go(number);if(off)requestAnimationFrame(()=>editor.view.scrollDOM.scrollTop+=off)}
  else if(nodes[number-1])scroller.scrollTop+=nodes[number-1].getBoundingClientRect().top-scroller.getBoundingClientRect().top+off;
  update();moved()
 }
 function restore(){const href=decodeURIComponent(location.hash.slice(1)),pos=docstate.position;locked=Date.now()+520;
  if(!viewer&&Number.isFinite(pos?.zoom)){
   ratio=clip(pos.zoom,editor ? .65 : .5,2.4);page.style.setProperty('--dv-scale',ratio);
   if(editor){page.style.fontSize=ratio*16+'px';editor.view.requestMeasure()}
   if(mode==='page')reflow();zoom.textContent=Math.round(100*ratio)+'%'
  }
  if(href&&/^(page|line|block)=/.test(href)&&href!==pos?.anchor)go(href);
  else if(pos?.anchor?.startsWith(mode+'=')){
   go(pos.anchor,pos.offset);
   if(viewer&&Number.isFinite(pos.fraction)){
    const here=viewer.getPageView(number-1)?.div;
    if(here)scroller.scrollTop+=pos.fraction*here.getBoundingClientRect().height-pos.offset
   }
   if(Number.isFinite(pos.x))scroller.scrollLeft=pos.x
  }else update();loaded=true;say('')
 }
 function find(){if(editor){editor.find();return}finder.hidden=false;q.focus();q.select()}
 function closeFind(){finder.hidden=true;CSS.highlights?.delete('dv-hit');events?.dispatch('findbarclose',{source:window});q.value='';counter.textContent='';scroller.focus({preventScroll:true})}
 function search(delta=0){const term=q.value.trim();if(!term){counter.textContent='';CSS.highlights?.delete('dv-hit');events?.dispatch('findbarclose',{source:window});return}
  if(events){events.dispatch('find',{source:window,type:delta?'again':'',query:term,phraseSearch:true,caseSensitive:false,entireWord:false,highlightAll:true,findPrevious:delta<0,matchDiacritics:false});return}
  const it=document.createTreeWalker(page.shadowRoot||page,NodeFilter.SHOW_TEXT);const a=[];let n;
  while((n=it.nextNode())&&a.length<3000){if(n.parentElement.closest('style,script,.katex-mathml'))continue;const s=n.data.toLowerCase(),v=term.toLowerCase();let k=0;while((k=s.indexOf(v,k))>=0&&a.length<3000){if(k+v.length>n.length)break;const r=new Range();r.setStart(n,k);r.setEnd(n,k+v.length);a.push(r);k+=v.length}}
  if(!a.length){counter.textContent='无匹配';CSS.highlights?.delete('dv-hit');return}
  const index=delta?((Number(q.dataset.index)||0)+delta+a.length)%a.length:0;q.dataset.index=index;
  if(CSS.highlights)CSS.highlights.set('dv-hit',new Highlight(...a));const bounds=a[index].getBoundingClientRect();scroller.scrollTop+=bounds.top-scroller.getBoundingClientRect().top-scroller.clientHeight*.35;counter.textContent=(index+1)+' / '+a.length
 }
 let debounce;q.oninput=()=>{clearTimeout(debounce);debounce=setTimeout(()=>search(),170)};q.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();search(e.shiftKey?-1:1)}};
 function scale(delta){
  moved();
  if(viewer){if(delta){if(delta===1)viewer.increaseScale();else viewer.decreaseScale();fit=''}else{fit='page-width';viewer.currentScaleValue=fit}zoom.textContent=Math.round(viewer.currentScale*100)+'%';return}
  if(editor){ratio=delta?clip(ratio+delta*.1,.65,2):1;page.style.fontSize=ratio*16+'px';editor.view.requestMeasure()}
  else{ratio=delta?clip(ratio+delta*.1,.5,2.4):1;page.style.setProperty('--dv-scale',ratio);if(mode==='page')reflow()}
  zoom.textContent=Math.round(100*ratio)+'%'
 }
 function reflow(){if(viewer&&fit){viewer.currentScaleValue=fit;zoom.textContent=Math.round(viewer.currentScale*100)+'%'}else if(mode==='page'&&!viewer&&nodes.length){const width=Math.max(...nodes.slice(0,30).map(x=>x.offsetWidth),1);page.style.zoom=clip((scroller.clientWidth-34)/width,.2,1.3)*ratio}}
 function dockMarker(){
  if(!loaded||!scroller.clientWidth||!scroller.clientHeight)return;
  const saved=position(),n=number,here=viewer?viewer.getPageView(n-1)?.div:nodes[n-1];
  if(!here&&!editor)return;
  const end=scroller.scrollHeight>scroller.clientHeight&&scroller.scrollTop+scroller.clientHeight>=scroller.scrollHeight-2;
  locked=Math.max(locked,Date.now()+140);
  return ()=>{
   if(!scroller.isConnected)return;
   if(editor){const v=editor.view;v.scrollDOM.scrollTop=v.lineBlockAt(v.state.doc.line(n).from).top+saved.offset;return}
   if(!here.isConnected)return;
   if(end){scroller.scrollTop=scroller.scrollHeight;return}
   const r=here.getBoundingClientRect(),offset=viewer&&saved.offset>0?r.height*saved.fraction:saved.offset;
   scroller.scrollTop+=r.top-scroller.getBoundingClientRect().top+offset
  }
 }
 window.PaperDocs={go,find,flush,dockMarker};
 async function pdfView(){
  mode='page';scroller.classList.add('dv-pdf');page.className='pdfViewer';
  const link=put(document.head,'link');link.rel='stylesheet';link.href='/dv/pdf_viewer.css';
  const lib=await import('/dv/pdf.min.mjs');lib.GlobalWorkerOptions.workerSrc='/dv/pdf.worker.min.mjs';const {PDFViewer,EventBus,PDFLinkService,PDFFindController,SpreadMode,LinkTarget}=await import('/dv/pdf_viewer.mjs');
  events=new EventBus();const service=new PDFLinkService({eventBus:events,externalLinkTarget:LinkTarget.BLANK});
  const control=new PDFFindController({eventBus:events,linkService:service,delay:125});
  viewer=new PDFViewer({container:scroller,viewer:page,eventBus:events,linkService:service,findController:control,textLayerMode:1,annotationMode:lib.AnnotationMode.ENABLE,annotationEditorMode:lib.AnnotationEditorType.NONE,enableAutoLinking:false,enablePermissions:true,imageResourcesPath:'/dv/images/',maxCanvasPixels:12582912});service.setViewer(viewer);
  const task=lib.getDocument({url:fileUrl+'/pdf',cMapUrl:'/dv/cmaps/',cMapPacked:true,standardFontDataUrl:'/dv/standard_fonts/',wasmUrl:'/dv/wasm/',iccUrl:'/dv/iccs/',enableXfa:false,disableWorkerRendering:true,isEvalSupported:false,useSystemFonts:true,enableHWA:false});
  task.onPassword=(submit,why)=>{const password=prompt(why===2?'密码有误，请重新输入：':'输入文档密码（不保存）：');if(password)submit(password);else task.destroy()};
  task.onProgress=e=>{if(!loaded&&e.total)say('正在读取PDF  '+Math.round(100*e.loaded/e.total)+'%')};
  pdf=await task.promise;total=pdf.numPages;
  events.on('pagesinit',()=>{
   const pos=docstate.position;
   if(pos?.rotation)viewer.pagesRotation=pos.rotation;
   if(pos?.spread){viewer.spreadMode=SpreadMode.ODD;spread.textContent='单页'}
   if(pos&&pos.fit===false&&Number.isFinite(pos.zoom)){fit='';viewer.currentScale=clip(pos.zoom,.1,10)}else viewer.currentScaleValue=fit;
   zoom.textContent=Math.round(100*viewer.currentScale)+'%';requestAnimationFrame(restore)
   const configNode=$('paper-evidence-37');if(!configNode)return;
   let config;try{config=JSON.parse(configNode.textContent)}catch{return}
   if(!config?.pdf)return;
   // A sibling keeps PDF.js in charge of the page and leaves notes intact.
   const evidence=el('div','','dv-evidence');evidence.hidden=true;side.before(evidence);
   function capture(){
    const n=viewer.currentPageNumber,div=viewer.getPageView(n-1)?.div;
    if(!div)return null;
    const r=div.getBoundingClientRect(),v=scroller.getBoundingClientRect(),y=Math.min(scroller.clientHeight*.3,160);
    return {n,y,f:(v.top+y-r.top)/r.height,atEnd:scroller.scrollTop+scroller.clientHeight>=scroller.scrollHeight-2}
   }
   function onPaneChange(open,marker){
    evidence.hidden=!open;
    if(open&&innerWidth<1200)outline.hidden=true;
    reflow();if(!marker)return;
    const realign=()=>{
     const div=viewer.getPageView(marker.n-1)?.div;if(!div)return;
     if(marker.atEnd){scroller.scrollTop=scroller.scrollHeight;return}
     const r=div.getBoundingClientRect();
     scroller.scrollTop+=r.top+marker.f*r.height-scroller.getBoundingClientRect().top-marker.y
    };realign();requestAnimationFrame(realign)
   }
   function locate(n,box){
    if(!Number.isInteger(n)||n<1||n>total)return;go(n);
    if(!box)return;
    const div=viewer.getPageView(n-1)?.div;if(!div)return;
    const r=div.getBoundingClientRect(),v=scroller.getBoundingClientRect();
    scroller.scrollTop+=r.top-v.top+r.height*box[1]-Math.min(100,scroller.clientHeight*.18);
    scroller.scrollLeft+=r.left-v.left+r.width*box[0]-Math.min(80,scroller.clientWidth*.12)
   }
   const detail={config,root:page,side:evidence,pdf:{viewer,root:page,toolbar:tools,events,locate,capture,onPaneChange,pageForAnchor:key=>Number(key.match(/^page=(\d+)$/)?.[1])||null}};
   window.__paperEvidence37Pdf=detail;
   document.dispatchEvent(new CustomEvent('evidence37:pdf-ready',{detail}))
  });
  events.on('pagechanging',e=>{number=e.pageNumber;update()});events.on('scalechanging',e=>{zoom.textContent=Math.round(100*e.scale)+'%'});
  events.on('updatefindmatchescount',e=>{const x=e.matchesCount;counter.textContent=x.current+' / '+x.total});events.on('updatefindcontrolstate',e=>{if(e.state===1)counter.textContent='无匹配'});
  service.setDocument(pdf);viewer.setDocument(pdf);
  // Open a separate layer. Only the visible crop is re-rendered on deep zoom.
  async function inspectPage(n,origin,focusPoint){
   if(!window.PaperLens||PaperLens.active)return;
   const row=await pdf.getPage(n),rotation=(row.rotate+viewer.pagesRotation)%360,original=row.getViewport({scale:1,rotation});
   if(!page.isConnected||PaperLens.active)return;
   const source={width:original.width,height:original.height,draw(canvas,scale,left,top){
    const viewport=row.getViewport({scale,rotation});
    return row.render({canvasContext:canvas.getContext('2d',{alpha:false}),viewport,transform:[1,0,0,1,left,top],annotationMode:lib.AnnotationMode.ENABLE,background:'white'})
   }};
   pick.hidden=true;PaperLens.open({title:'第 '+n+' 页　·　'+meta.name,source,origin,focusPoint})
  }
  const inspect=btn('看图',()=>inspectPage(viewer.currentPageNumber,inspect),'放大查看当前页，滚轮缩放');
  tools.insertBefore(inspect,big.nextSibling);
  page.addEventListener('dblclick',e=>{
   const block=e.target.closest('.page[data-page-number]');
   if(!block||e.target.closest('a,button,textarea,input,select,.textLayer span,.annotationLayer')||getText())return;
   e.preventDefault();const r=block.getBoundingClientRect();
   inspectPage(Number(block.dataset.pageNumber),scroller,{x:(e.clientX-r.left)/r.width,y:(e.clientY-r.top)/r.height}).catch(err=>say(err.message,true))
  });
  const spread=btn('双页',()=>{const on=viewer.spreadMode===SpreadMode.NONE;viewer.spreadMode=on?SpreadMode.ODD:SpreadMode.NONE;spread.textContent=on?'单页':'双页';reflow();moved()},'切换单双页');
  tools.append(btn('↻',()=>{viewer.pagesRotation=(viewer.pagesRotation+90)%360;reflow();moved()},'顺时针旋转'),spread);
  const nav=put(outline,'nav');const marks=await pdf.getOutline();
  async function jump(dest){if(dest)await service.goToDestination(dest)}
  function branch(rows,depth){if(depth>14)return;for(const x of rows){const a=btn(x.title||'书签',()=>x.url?web(x.url):jump(x.dest));a.style.paddingLeft=(9+depth*12)+'px';nav.append(a);if(x.items?.length)branch(x.items,depth+1)}}
  if(marks?.length)branch(marks,0);
  const thumbs=put(outline,'div','','dv-thumb-list');const lazy=new IntersectionObserver(rows=>{for(const x of rows){if(!x.isIntersecting)continue;lazy.unobserve(x.target);const n=+x.target.dataset.page;
   pdf.getPage(n).then(p=>{const v=p.getViewport({scale:1}),viewport=p.getViewport({scale:164/v.width}),c=el('canvas');c.width=Math.ceil(viewport.width);c.height=Math.ceil(viewport.height);x.target.prepend(c);return p.render({canvasContext:c.getContext('2d'),viewport}).promise}).catch(()=>{})
  }},{root:outline,rootMargin:'180px'});
  let shown=0;function addThumbs(){thumbs.querySelector('.dv-more')?.remove();const end=Math.min(shown+80,total);for(;shown<end;shown++){const n=shown+1,b=btn(String(n),()=>go(n),'第'+n+'页','dv-thumb');b.dataset.page=n;thumbs.append(b);lazy.observe(b)}if(shown<total)thumbs.append(btn('更多缩略图',addThumbs,'更多缩略图','dv-more'))}addThumbs();
  window.addEventListener('pagehide',()=>{lazy.disconnect();task.destroy()},{once:true})
 }
 function registerBlocks(scope,blocks){nodes=blocks.length?Array.from(blocks):[scope];total=nodes.length;outline.replaceChildren();let j=0;
  const hasHeadings=mode==='block'&&nodes.length>18&&scope.querySelector('h1,h2,h3');const stride=Math.max(1,Math.ceil(nodes.length/120));for(const [i,n] of nodes.entries()){
   const h=n.matches?.('h1,h2,h3,h4,[role=heading]');if(!h&&((i%stride)!==0||hasHeadings))continue;
   const text=mode==='page'?'第'+(i+1)+'页':n.textContent.trim().slice(0,68)||'第'+(i+1)+'段';const b=btn(text,()=>go(i+1));if(h)b.style.paddingLeft=(8+Math.max(0,+n.tagName[1]-1)*11)+'px';outline.append(b);if(++j>400)break
  }
  restore()
 }
 async function word(legacy=false){
  if(legacy&&!meta.word)throw Error('旧版 DOC 需要桌面版 Word。也可在其他电脑上另存为 DOCX 后查看。');
  if(legacy&&!confirm('通过本机Word只读转换一个临时副本？不改动原件，不启用宏。')){say('已取消转换。');return}
  mode='page';await js('jszip.js');await js('docx.js');const r=legacy?await good(await post('docview/convert',{id:ident,confirm:true})):await load('docx');
  const root=page.attachShadow({mode:'open'}),paper=put(root,'div'),style=put(root,'div');
  const options={renderAltChunks:false,renderComments:false,renderChanges:false,breakPages:true,ignoreLastRenderedPageBreak:false,renderHeaders:true,renderFooters:true,renderFootnotes:true,renderEndnotes:true,ignoreFonts:true,useBase64URL:true,className:'paper-docx'};
  const doc=await window.docx.parseAsync(await r.arrayBuffer(),options);
  const result=await window.docx.renderDocument(doc,options);
  // Render library output in a separate shadow tree; restrict every resource to an embedded image.
  for(const node of result){if(!node?.querySelectorAll)continue;
   for(const bad of node.querySelectorAll('script,iframe,object,embed,link,meta,form,base,video,audio,foreignObject'))bad.remove();
   for(const e of [node,...node.querySelectorAll('*')]){if(!e.attributes)continue;for(const a of [...e.attributes]){
    const k=a.name.toLowerCase(),v=a.value.trim();if(k.startsWith('on')||k==='srcdoc'||k==='srcset'||k==='formaction'||k==='href'&&!v.startsWith('#')&&!/^https:\/\//.test(v)||k==='src'&&!/^data:image\/(png|jpeg|jpg|gif|webp|bmp);base64,/i.test(v))e.removeAttribute(a.name)
   }}
   if(node.tagName==='STYLE')style.append(node);else paper.append(node)
  }
  const css=put(root,'style');css.textContent='.paper-docx-wrapper{padding:10px 0!important;background:transparent!important;align-items:center!important}.paper-docx-wrapper>section.paper-docx{margin:0 auto 15px!important;box-shadow:0 2px 6px #132f4017!important;background:white;color:#1c242c}.paper-docx img{max-width:100%;cursor:zoom-in}';
  for(const img of paper.querySelectorAll('img[src]'))window.PaperLens?.accessible(img);
  root.addEventListener('click',e=>{const a=e.target.closest('a');if(!a)return;e.preventDefault();const url=a.getAttribute('href')||'';if(url.startsWith('#'))root.getElementById(url.slice(1))?.scrollIntoView();else if(url.startsWith('https://'))web(url)});
  const list=paper.querySelectorAll('section.paper-docx');if(!list.length)throw Error('没有可显示的Word页面。');page.className='dv-word';nodes=[...list];reflow();registerBlocks(paper,list);
 }
 const normalize=value=>Array.isArray(value)?value.join(''):String(value??'');
 async function asText(encoding=''){
  const n=++docRev;loaded=false;say('正在整理正文…');const r=await (await load('text'+(encoding?'?encoding='+encodeURIComponent(encoding):''))).json();
  if(n!==docRev)return;editor?.view.destroy();editor=null;page.replaceChildren();page.className='dv-prose';outline.replaceChildren();mode='block';text=r.text;
  const ext=meta.ext;
  if(r.encoding){let codec=$('dv-encoding');if(!codec){codec=el('select');codec.id='dv-encoding';codec.setAttribute('aria-label','文本编码');for(const [key,label] of [['','自动识别'],['utf-8-sig','UTF-8'],['utf-16','UTF-16'],['utf-16-le','UTF-16 LE'],['utf-16-be','UTF-16 BE'],['gb18030','GB18030'],['big5','Big5'],['cp1252','Windows-1252']])codec.add(new Option(label,key));codec.onchange=()=>asText(codec.value).catch(e=>say(e.message,true));tools.append(codec)}codec.value=r.encoding}
  if(['md','markdown'].includes(ext)){
   PaperTypeset.render(page,text);registerBlocks(page,page.children)
  }else if(['html','htm'].includes(ext)){
   const safe=DOMPurify.sanitize(text,{RETURN_DOM_FRAGMENT:true,USE_PROFILES:{html:true},SANITIZE_NAMED_PROPS:true,FORBID_TAGS:['style','iframe','video','audio','svg','object','img','canvas','form','input','button','select','option','link','script','embed','template','meta','base','source','picture'],FORBID_ATTR:['src','srcset','style','class','id','hidden','target','name']});
   page.append(safe);registerBlocks(page,page.querySelectorAll('h1,h2,h3,h4,p,pre,table,li'))
  }else if(ext==='ipynb'){
   const nb=JSON.parse(text);if(!Array.isArray(nb.cells)||nb.cells.length>2500)throw Error('Notebook 格式无效或单元数量过多。');
   for(const c of nb.cells){const area=put(page,'section','','dv-cell');const src=normalize(c.source);if(c.cell_type==='markdown')PaperTypeset.render(area,src);else{put(area,'small','In ['+(Number(c.execution_count)||' ')+']');put(area,'pre',src);for(const data of (c.outputs||[]).slice(0,120)){const value=normalize(data.text||data.data?.['text/plain']||data.traceback);if(value)put(area,'pre',value.slice(0,64000),'dv-out');const png=normalize(data.data?.['image/png']);if(png&&png.length<3000000&&/^iVBORw0KGgo/.test(png)){const img=put(area,'img');img.src='data:image/png;base64,'+png;img.alt='已存储的输出，不运行代码'}}}}
   registerBlocks(page,page.children)
  }else if(ext==='pptx'){
   mode='page';for(const part of text.split(/(?=^第\d+页$)/m).filter(x=>x.trim())){const s=put(page,'section','','dv-slide'),lines=part.trim().split('\n');put(s,'small',lines.shift());if(lines.length)put(s,'h2',lines.shift());for(const x of lines)put(s,'p',x)}registerBlocks(page,page.children)
  }else if(['csv','tsv','xlsx'].includes(ext)&&text.length<1_500_000){
   const rows=text.split(/\r?\n/);const table=put(page,'table');page.classList.add('dv-data');const delim=ext==='csv'?',':'\t';
   for(const [i,row] of rows.entries()){const tr=put(table,'tr');let quote=false,value='';for(let j=0;j<=row.length;j++){const c=row[j];if(c==='"'&&quote&&row[j+1]==='"'){value+='"';j++}else if(c==='"')quote=!quote;else if(c===undefined||c===delim&&!quote){put(tr,i?'td':'th',value);value=''}else value+=c}}
   registerBlocks(page,table.rows)
  }else{
   mode='line';page.className='dv-code';const cm=await import('/dv/code.mjs');if(n!==docRev)return;
   const wrap=['txt','log','ris','bib'].includes(ext);editor=cm.editor(page,text,ext,wrap,()=>moved());editor.view.scrollDOM.addEventListener('scroll',moved,{passive:true});const v=editor.view;total=v.state.doc.lines;
   for(let i=1;i<=total;i+=Math.max(1,Math.ceil(total/70))){const n=i;outline.append(btn('第 '+n+' 行  '+v.state.doc.line(n).text.trim().slice(0,32),()=>go(n)))}
   let toggle=$('dv-wrap');if(!toggle){toggle=btn('换行',()=>{const next=toggle.getAttribute('aria-pressed')!=='true';toggle.setAttribute('aria-pressed',String(next));editor.wrap(next)},'切换自动换行');toggle.id='dv-wrap';tools.append(toggle)}toggle.setAttribute('aria-pressed',String(wrap));restore()
  }
  if(r.truncated)say('已显示可预览部分，完整内容请另存原件。');
 }
 function getText(){if(editor){const s=editor.view.state.selection.main;if(!s.empty)return editor.view.state.sliceDoc(s.from,s.to).slice(0,6000)}const sel=page.shadowRoot?.getSelection?.()||window.getSelection();if(!sel?.rangeCount)return '';const node=sel.getRangeAt(0).commonAncestorContainer;if(!page.contains(node)&&!page.shadowRoot?.contains(node))return '';return sel.toString().trim().slice(0,6000)}
 function select(){const s=getText();if(!s||!loaded){pick.hidden=true;return}const sel=page.shadowRoot?.getSelection?.()||window.getSelection();if(!sel||!sel.rangeCount)return;
  const range=sel.getRangeAt(0);if(!page.contains(range.commonAncestorContainer)&&!page.shadowRoot?.contains(range.commonAncestorContainer))return;
  selected=s;const r=range.getBoundingClientRect();pick.hidden=false;pick.style.left=clip(r.left+r.width*.5-pick.offsetWidth*.5,6,innerWidth-pick.offsetWidth-6)+'px';pick.style.setProperty('top',clip(r.top>92?r.top-pick.offsetHeight-7:r.bottom+7,2,innerHeight-pick.offsetHeight-6)+'px')
 }
 let handled,saveTimer,answerController;
 async function saveDraft(){
  clearTimeout(saveTimer);
  if(handled===undefined)return;
  const value=handled;
  pendingDraft=fetch('/api/docview',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},keepalive:true,body:JSON.stringify({...payload,action:'draft',body:value})}).then(good);
  await pendingDraft;if(handled===value){docstate.draft=value;handled=undefined}
 }
 window.flushReader36=async()=>{await Promise.all([flush(),saveDraft()])};
 function sidebar(name){answerController?.abort();pick.hidden=true;if(innerWidth<1200)window.Evidence37?.close('pdf');side.hidden=false;side.replaceChildren();const head=put(side,'header');head.append(el('strong',name),btn('×',()=>{answerController?.abort();side.hidden=true;reflow()},'关闭面板'));reflow()}
 function notes(){selected=getText()||selected;sidebar('文档笔记');const anchor=position().anchor,saved=selected;const items=put(side,'div');
  if(saved)put(items,'blockquote',saved);const memo=put(items,'textarea');memo.rows=4;memo.placeholder='写下理解或疑问';memo.setAttribute('aria-label','我的笔记');memo.value=handled??docstate.draft??'';memo.maxLength=12000;memo.oninput=()=>{handled=memo.value;clearTimeout(saveTimer);saveTimer=setTimeout(()=>saveDraft().catch(e=>say(e.message,true)),350)};
  items.append(btn('保存笔记',async e=>{const b=e.currentTarget;b.disabled=true;try{clearTimeout(saveTimer);if(pendingDraft)await pendingDraft.catch(()=>{});docstate=await api('note',{anchor,quote:saved,body:memo.value});postHost('studio-doc-note',{...payload,anchor});handled='';selected='';getSelection()?.removeAllRanges();notes()}finally{b.disabled=false}},'保存笔记','dv-primary'));
  for(const row of docstate.notes){const item=put(side,'article');item.append(btn(row.anchor.replace('page=','第 ').replace('line=','行 ').replace('block=','段 '),()=>go(row.anchor)));if(row.quote)put(item,'blockquote',row.quote);put(item,'p',row.body)}memo.focus()
 }
 function ask(){const quote=getText()||selected;if(meta.secret)return;const anchor=position().anchor;sidebar(quote?'结合选区理解':'问读');postHost('studio-doc-ask',{...payload,anchor,text:quote,title:meta.name});
  if(quote){const material=put(side,'details');material.open=true;put(material,'summary','当前选区');put(material,'blockquote',quote)}
  answerController=selectionComposer(side,payload,quote,anchor)
 }
 async function start(){
  [meta,docstate]=await Promise.all([load('meta').then(x=>x.json()),api('state')]);title.textContent=meta.name;title.title=meta.name;document.title=meta.name;
  tools.append(btn('查找',find,'在文档中查找'),btn('笔记',notes,'文档笔记'));
  if(!meta.secret){tools.append(btn('问读',ask,'结合选区问读'),btn('网页',()=>web(),'打开侧边浏览器'));pick.append(btn('问读',ask))}
  pick.append(btn('笔记',notes),btn('复制',async()=>{await navigator.clipboard.writeText(selected);pick.hidden=true}));pick.onpointerdown=e=>e.preventDefault();
  if(meta.ext==='pdf')await pdfView();
  else if(['doc','docx'].includes(meta.ext))await word(meta.ext==='doc');
  else if(['png','jpg','jpeg','gif','bmp','webp','avif'].includes(meta.ext)){page.className='dv-image';const img=put(page,'img');img.src=fileUrl+'/image';img.alt=meta.name;nodes=[img];restore()}
  else await asText();
  new ResizeObserver(()=>{if(loaded&&scroller.clientWidth>100)reflow()}).observe(scroller);
 }
 scroller.addEventListener('scroll',()=>{pick.hidden=true;moved()},{passive:true});page.addEventListener('mouseup',()=>setTimeout(select,15));page.addEventListener('keyup',()=>setTimeout(select,15));
 document.addEventListener('pointerdown',e=>{if(!pick.contains(e.target))pick.hidden=true;if(page.contains(e.target))selected=''},true);
 let selecting;document.addEventListener('selectionchange',()=>{clearTimeout(selecting);selecting=setTimeout(()=>{if(getText())select()},230)});
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&['f','k'].includes(e.key.toLowerCase())){e.preventDefault();find()}else if(e.key==='Escape'){if(!pick.hidden)pick.hidden=true;else if(!finder.hidden)closeFind();else if(!side.hidden){answerController?.abort();side.hidden=true;}else if(!outline.hidden)outline.hidden=true;else return;e.preventDefault();reflow()}});
 addEventListener('pagehide',()=>{flush();answerController?.abort();clearTimeout(saveTimer);if(handled!==undefined)fetch('/api/docview',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},keepalive:true,body:JSON.stringify({...payload,action:'draft',body:handled})}).catch(()=>{})});document.addEventListener('visibilitychange',()=>{if(document.hidden)flush()});addEventListener('hashchange',()=>go(location.hash.slice(1)));
 start().catch(e=>{say(e.message||'无法读取此格式。',true);if(meta?.ext==='docx')tools.append(btn('仅看文字',()=>asText()))})
})();
