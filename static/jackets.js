'use strict';
window.Jackets=(()=>{
 const watchers=new Map(),busy=s=>['waiting','drawing'].includes(s?.state);
 const byId=id=>window.studioJacketPaper?.(id);
 const waiting=new Set();
 document.addEventListener('visibilitychange',()=>{if(!document.hidden){for(const id of [...waiting]){const p=byId(id);if(p&&!p.secret)watch(id,p.jacket);else waiting.delete(id)}}});
 const url=(p,format,key='')=>`/jacket/${encodeURIComponent(p.id)}/${format}?v=${encodeURIComponent(p.jacket?.version||'base')}&key=${encodeURIComponent(key)}`;
 const headers=()=>({'X-Studio':'2','X-Studio-Lab':document.querySelector('meta[name=studio-lab]').content});
 async function send(pid,action='status',d={},file){
  const r=await fetch(file?'/api/jacket-upload':'/api/jackets',{method:'POST',headers:{...headers(),...(file?{'X-Paper':pid,'X-Version':d.version,'X-X':d.x,'X-Y':d.y}:{'Content-Type':'application/json'})},body:file||JSON.stringify({paper:pid,action,...d})});
  const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(data.error||'封面操作未完成');return data
 }
 let panel=null;
 function sync(id,state){
  const p=byId(id);if(!p||p.secret)return;
  const changed=state.version!==p.jacket?.version||state.state!==p.jacket?.state||state.message!==p.jacket?.message;
  if(changed)window.updateStudioJacket(id,state);
  if(panel?.id===id)panel.status(state);
  watch(id,state)
 }
 function watch(id,state){
  if(!busy(state)){waiting.delete(id);clearTimeout(watchers.get(id));watchers.delete(id);return}
  waiting.add(id);if(watchers.has(id)||document.hidden)return;
  const timer=setTimeout(async()=>{
   if(document.hidden){watchers.delete(id);return}
   if(byId(id)?.secret||!byId(id)){watchers.delete(id);waiting.delete(id);return}
   try{const next=await send(id);if(watchers.get(id)!==timer)return;watchers.delete(id);sync(id,next)}
   catch(e){watchers.delete(id);if(panel?.id===id)panel.error(e.message);if(busy(byId(id)?.jacket))watch(id,state)}
  },document.hidden?6000:1600);watchers.set(id,timer)
 }
 function open(id){
  const p=byId(id);if(!p||p.secret||panel)return;
  const dlg=document.createElement('dialog');dlg.id='jacket-editor';dlg.setAttribute('aria-labelledby','jacket-title');
  dlg.innerHTML=`<header><h2 id="jacket-title">更换封面</h2><button type="button" aria-label="关闭封面设置" data-close><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-width="1.6"><path d="M6 6l12 12M6 18 18 6"/></svg></button></header>
   <main><figure><div class="j-frame"><img alt="竖版封面预览" draggable="false"></div><div class="j-banner"><img alt="续读横幅预览" draggable="false"></div><figcaption></figcaption></figure>
   <section><h3></h3><div class="j-options"><button data-do="draw"><svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.5" stroke-linejoin="round"><path d="M9 3c0 6 3 9 8 9-5 0-8 3-8 9 0-6-3-9-8-9C6 12 9 9 9 3zM19 2c0 3 1 4 4 4-3 0-4 1-4 4 0-3-1-4-4-4 3 0 4-1 4-4z"/></svg><span>AI绘制</span></button><button data-do="figure">原文图</button><button data-do="custom">选图片</button><button data-do="local">本地插画</button></div>
   <input hidden type="file" accept="image/jpeg,image/png,image/webp"><div class="j-source" hidden><select aria-label="原文图与页码"></select><label hidden>原页<input type="number" min="1" aria-label="原文页码"></label></div>
   <div class="j-crop" hidden><label>左右<input type="range" min="0" max="100" value="50" aria-label="左右取景"></label><label>上下<input type="range" min="0" max="100" value="50" aria-label="上下取景"></label></div>
   <p class="j-hint"></p><div class="j-history"><button data-svg hidden>导出SVG</button><button data-do="restore-ai">用已存AI封面</button><button data-do="undo">恢复上一张</button></div>
   <output aria-live="polite"></output></section></main><footer><button data-stop hidden>停止绘制</button><button data-back>取消</button><button class="j-apply" disabled>应用封面</button></footer>`;
  const q=s=>dlg.querySelector(s),qa=s=>[...dlg.querySelectorAll(s)],preview=q('figure img'),banner=q('.j-banner img'),hint=q('.j-hint'),out=q('output'),apply=q('.j-apply'),stop=q('[data-stop]'),back=q('[data-back]'),source=q('.j-source'),select=q('select'),num=q('[type=number]'),file=q('[type=file]'),[x,y]=qa('[type=range]');
  const names={local:'本地插画',custom:'自选图片',figure:'原文图',ai:'AI绘制'};
  let state,mode='',key='',pending=false,upload=null,objectUrl='',seq=0,loaded=false;
  const valid=()=>dlg.open&&panel?.id===id;
  const error=t=>{out.textContent=t;out.classList.add('error')};
  const tell=t=>{out.textContent=t;out.classList.remove('error')};
  const toggle=()=>{
   const locked=pending||!state||busy(state);dlg.classList.toggle('j-busy',!!state&&busy(state));
   for(const b of qa('section button,select,input'))b.disabled=locked;
   for(const b of qa('[data-do]'))b.setAttribute('aria-pressed',String(mode===b.dataset.do));
   stop.hidden=!busy(state);stop.disabled=pending;apply.hidden=busy(state);apply.disabled=locked||!mode||(!loaded&&!['draw','undo'].includes(mode));
   back.textContent=busy(state)?'后台绘制':'取消';apply.textContent=mode==='draw'?'开始绘制':mode==='undo'?'确认恢复':'应用封面';
   q('[data-do=draw] span').textContent=state?.ai?'重新绘制':'AI绘制';
   q('[data-svg]').hidden=!state?.svg||busy(state);
   q('[data-do=restore-ai]').hidden=!state?.ai||state.kind==='ai';q('[data-do=undo]').hidden=!state?.history;
  };
  function position(){for(const img of [preview,banner])img.style.objectPosition=x.value+'% '+y.value+'%'}
  function show(src,wide=src){
   loaded=false;toggle();preview.onload=()=>{loaded=true;toggle()};preview.onerror=()=>{loaded=false;toggle();error('无法读取这张图片，请重新选择。')};preview.src=src;banner.src=wide;
   if(preview.complete&&preview.naturalWidth){loaded=true;toggle()}position()
  }
  function current(){
   seq++;mode='';upload=null;key='';source.hidden=true;x.value=state.x;y.value=state.y;
   q('.j-crop').hidden=state.kind==='local'||busy(state);q('figcaption').textContent=names[state.kind]+(state.medium==='vector'?' · 矢量插画':'');
   if(state.kind==='local'||state.state==='failed')show(url(p,'cover'),url(p,'wide'));else show(url(p,'master'));
   hint.textContent=busy(state)?'绘好后自动更新书架，可以关闭此窗口继续阅读。':state.kind==='ai'?'封面已保存在本机。调整取景或重新打开书架，不会再次调用模型。':'默认由文本助手绘制SVG，也可选择专用图像模型。';
   if(state.state==='failed')error(state.message);else tell(busy(state)?state.state==='waiting'?'等待绘制…':'正在绘制封面…':'');toggle()
  }
  function status(s){if(!valid())return;const old=state;state=s;p.jacket=s;if(!old||old.state!==s.state||old.version!==s.version||old.message!==s.message)current()}
  function figure(){
   const page=select.value==='page';num.parentElement.hidden=!page;
   if(page&&!num.checkValidity()||page&&!num.value){loaded=false;toggle();return}
   key=page?'page:'+num.value:select.value;tell('');show(url(p,'figure',key))
  }
  async function choose(action){
   if(action==='custom'){file.value='';file.click();return}
   current();mode=action;const n=seq;tell('');
   if(action==='draw')hint.textContent='按题名、摘要、研究主线与图注绘制，可能计费。';
   if(action==='local'){show(url(p,'cover','local'),url(p,'wide','local'));hint.textContent='使用本机生成的插画，不联网。已绘制的AI封面仍可恢复。'}
   if(action==='restore-ai'){show(url(p,'cover','ai'),url(p,'wide','ai'));hint.textContent='复用上一次保存的AI封面，不产生新请求。'}
   if(action==='undo')hint.textContent='恢复上一次保存的封面和取景，不会调用模型。';
   if(action==='figure'){
    x.value=y.value=50;pending=true;toggle();tell('正在查找原文图…');hint.textContent='选一幅原文图或指定原页，调整封面和横幅的取景。';
    try{const r=await send(id,'figures');pending=false;if(!valid()||seq!==n){toggle();return}
     select.replaceChildren(...r.items.map(f=>new Option(f.title,f.id)),new Option('指定原页…','page'));source.hidden=false;figure()
    }catch(e){pending=false;if(valid()&&n===seq){current();error(e.message)}else toggle();return}
   }
   q('.j-crop').hidden=action!=='figure';q('figcaption').textContent=action==='draw'||action==='undo'?'当前封面':action==='restore-ai'?'已存AI封面':names[action];toggle()
  }
  file.onchange=()=>{
   const f=file.files[0];if(!f)return;if(f.size>12*1024**2||!['image/jpeg','image/png','image/webp'].includes(f.type))return error('请选择12 MB以内的PNG、JPEG或WebP图片。');
   current();mode='custom';upload=f;if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=URL.createObjectURL(f);
   x.value=y.value=50;show(objectUrl);q('.j-crop').hidden=false;q('figcaption').textContent=names.custom;hint.textContent='图片在本机处理。拖动滑杆调整取景，原始文件不会被改动。';tell('');toggle()
  };
  for(const input of [x,y])input.oninput=()=>{if(!mode)mode='crop';position();toggle()};
  async function save(action){
   if(pending||!state||!action)return;pending=true;toggle();tell(action==='stop'?'正在停止…':'');
   try{const next=await send(id,action,{x:+x.value,y:+y.value,key,version:state.version},upload);sync(id,next);if(!valid())return;
    if(!['draw','stop'].includes(action))dlg.close();else if(action==='stop')tell('已请求停止，原封面保留。')
   }catch(e){if(valid())error(e.message)}finally{pending=false;toggle()}
  }
  select.onchange=figure;num.oninput=figure;num.max=p.pages;num.value=1;
  q('h3').textContent=p.title||p.en||p.id;q('h3').title=q('h3').textContent;
  for(const b of qa('[data-do]'))b.onclick=()=>choose(b.dataset.do);
  q('[data-do=figure]').hidden=p.source_type==='abstract';apply.onclick=()=>save(mode);stop.onclick=()=>save('stop');
  q('[data-svg]').onclick=async()=>{
   if(!state?.svg||pending)return;
   try{
    const result=await send(id,'svg',{version:state.version});if(!valid())return;
    const href=URL.createObjectURL(new Blob([result.svg],{type:'image/svg+xml;charset=utf-8'}));
    const a=document.createElement('a');a.href=href;a.download=result.name;a.click();setTimeout(()=>URL.revokeObjectURL(href),30000)
   }catch(e){if(valid())error(e.message)}
  };
  q('[data-close]').onclick=back.onclick=()=>dlg.close();dlg.onpointerdown=e=>{if(e.target!==dlg)return;const r=dlg.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dlg.close()};
  dlg.onclose=()=>{seq++;if(objectUrl)URL.revokeObjectURL(objectUrl);if(panel?.dlg===dlg)panel=null;dlg.remove()};
  panel={id,dlg,status,error};document.body.append(dlg);toggle();dlg.showModal();
  send(id).then(s=>{if(valid())sync(id,s)}).catch(e=>error(e.message))
 }
 return {open,url,sync,watch}
})();
