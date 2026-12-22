'use strict';
window.setupSettings=({node,button,icon,host,native,closeMenu,remember})=>{
 const $=id=>document.getElementById(id),dlg=$('settings'),body=$('pref-body'),msg=$('pref-msg');
 const widths={fluid:'铺满窗口',balanced:'均衡',compact:'紧凑'};
 const titles={activity:'学习时间',process:'处理与恢复',routing:'模型分工',diagnostics:'运行诊断',cache:'本机缓存',usage:'Token绿墙',appearance:'个性化',teaching:'教学助手',plugins:'扩展',sync:'副本与同步',ai:'AI服务',data:'资料存储',reading:'阅读布局',dev:'开发者'};
 titles.labels='颜色标签';titles.about='关于 Paper Studio';
 let tab='ai',revision=0,busy=false,dirty=false,layout='fluid',motion='system';
 try{layout=localStorage.getItem('ps.layout')||'fluid';motion=localStorage.getItem('ps.motion')||'system'}catch{}
 function fit(d){
  if(!d?.documentElement)return;
  const root=d.documentElement;
  root.dataset.width=Object.hasOwn(widths,layout)?layout:'fluid';root.dataset.motion=motion;
  if(d!==document&&d.getElementById('rows'))d.querySelector('main').style.maxWidth=root.dataset.width==='fluid'?'none':'';
 }
 function apply(){
  fit(document);for(const f of document.querySelectorAll('iframe'))fit(f.contentDocument);
  try{localStorage.setItem('ps.layout',layout);localStorage.setItem('ps.motion',motion)}catch{}
 }
 apply();
 window.addEventListener('reading-preferences-ready',()=>{layout=localStorage.getItem('ps.layout')||'fluid';motion=localStorage.getItem('ps.motion')||'system';document.documentElement.dataset.fx=localStorage.getItem('ps.fx36')||'auto';apply()});
 function say(text,bad=false){msg.textContent=text;msg.classList.toggle('bad',bad)}
 function make(tag,parent,txt='',cls=''){const e=node(tag,txt,cls);parent.append(e);return e}
 function note(txt,parent=body){return make('p',parent,txt,'pref-hint')}
 function line(parent=body,cls='pref-line'){return make('div',parent,'',cls)}
 function pending(value){
  busy=value;dlg.toggleAttribute('aria-busy',value);
  for(const field of dlg.querySelectorAll('button,input,select')){
   if(value){if(!field.disabled){field.dataset.lock='1';field.disabled=true}}
   else if(field.dataset.lock){field.disabled=false;delete field.dataset.lock}
  }
 }
 async function perform(fn){
  if(busy)return;pending(true);say('');
  try{await fn()}catch(e){say(e.message||'操作未完成',true)}finally{pending(false)}
 }
 function act(parent,title,fn,cls='',sym){
  const b=button(title,()=>perform(fn),sym);b.className=cls;parent.append(b);return b
 }
 function field(parent,text,value,placeholder='',type='text'){
  const l=make('label',parent,text,'pref-field'),e=make('input',l);e.type=type;e.value=value||'';
  e.placeholder=placeholder;e.autocomplete='off';e.spellcheck=false;return e
 }
 function group(parent=body){return line(parent,'pref-group')}
 function toggle(parent,title,checked,fn){
  const l=make('label',parent,'','pref-line pref-switch');make('span',l,title);const e=make('input',l);e.type='checkbox';e.checked=checked;
  e.onchange=()=>perform(async()=>{try{await fn(e.checked)}catch(err){e.checked=!e.checked;throw err}});return e
 }
 async function call(op,action,params={}){
  const r=await fetch('/api/'+op,{method:'POST',cache:'no-store',credentials:'same-origin',
   headers:{'Content-Type':'application/json','X-Studio':'2','X-PaperStudio-Settings':'desk'},body:JSON.stringify({action,...params})});
  const d=await r.json();if(!r.ok)throw Error(d.error||'本机服务不可用');return d
 }
 function broadcast(){
  for(const frame of document.querySelectorAll('#stage iframe'))frame.contentWindow?.postMessage('studio-provider-updated',location.origin)
 }
 const discard=()=>!dirty||confirm('放弃尚未保存的修改？');
 let releaseView=null;
 function clear(){
  releaseView?.();releaseView=null;
  const secret=$('provider-key');if(secret)secret.value='';
  body.replaceChildren();body.scrollTop=0;dirty=false;say('')
 }
 function aiList(data){
  clear();
  const top=line();make('strong',top,'全局模型服务');
  act(top,'添加服务',()=>aiForm(null,data),'pref-main','plus');
  const items=group();
  if(!data.items.length){note('可添加兼容Responses的文本服务，或在下方单独配置绘图模型。',items)}
  for(const profile of data.items.sort((a,b)=>Number(b.id===data.active)-Number(a.id===data.active))){
   const active=profile.id===data.active,row=line(items,'pref-provider'),head=line(row);
   const name=make('strong',head,profile.name);
   const cover=profile.id===data.routes?.cover;
   if(active||cover)make('small',head,active?(cover?'全局 · 封面':'全局使用中'):'封面绘图','pref-badge');
   name.title=profile.name;
   make('div',row,profile.model+'  ·  '+profile.effort,'pref-model');
   make('small',row,profile.url);
   const controls=line(row,'pref-actions');
   act(controls,active?'停用':'设为全局',async()=>{
    aiList(await call('providers','select',{id:active?'':profile.id}));broadcast();say(active?'已停用，论文处理恢复内置登录。':'已切换全局服务，新请求生效。')
   },active?'':'pref-on');
   act(controls,'测试文字',async()=>{
    say('正在请求已保存的模型…');const x=await call('providers','test',{id:profile.id});
    say('文字测试通过 · '+x.model+' · '+(x.streamed?'已收到流式文字':'已收到完整文字')+' · '+(x.ms/1000).toFixed(1)+'秒'+(x.tokens?' · '+x.tokens.toLocaleString()+' tokens':''))
   }).title='发出真实短请求，可能计费';
   act(controls,'编辑',()=>aiForm(profile,data,false,cover&&!active));
   if(!cover||active)act(controls,'另选模型',()=>aiForm(profile,data,true,false));
  }
  note('全局服务用于内置Codex处理论文、知识库、问读与扩写。问读时可在聊天框旁切换模型和推理强度。测试文字不发送论文。');
  const info=group();make('strong',info,'精读封面');
  const l=make('label',info,'绘制方式','pref-line'),pick=make('select',l);pick.dataset.route='cover';
  pick.add(new Option('助手 · SVG插画',''));pick.add(new Option('不绘制','off'));
  for(const p of data.items)pick.add(new Option('Images · '+p.name+' · '+p.model,p.id));
  const v=data.routes?.cover;
  if(v===null){pick.add(new Option('服务已移除，请重新选择','missing'));pick.lastChild.disabled=true}
  pick.value=v===null?'missing':v||'';
  pick.onchange=()=>perform(async()=>{
   const top=body.scrollTop;
   try{aiList(await call('providers','route',{id:pick.value,purpose:'cover'}));say('已更新，下一次绘制生效。')}
   catch(e){aiList(data);throw e}
   finally{body.scrollTop=top;body.querySelector('[data-route="cover"]')?.focus({preventScroll:true})}
  });
  note('默认由助手生成SVG。选用Images服务时可能另计费。',info);
  act(info,'添加绘图模型',()=>aiForm(null,data,false,true),'pref-link','plus')
 }
 function aiForm(p,data,clone=false,forCover=false){
  clear();
  const heading=line();act(heading,'服务列表',()=>{if(discard())aiList(data)},'','prev');make('strong',heading,forCover?(p&&!clone?'编辑绘图模型':'添加绘图模型'):clone?'使用相同地址和密钥':p?'编辑服务':'添加服务');
  if(!forCover)note('保存新服务后全局使用。默认模型与推理强度用于论文处理，问读时可临时切换。');
  if(forCover)note('填写地址和密钥后自动获取模型列表。请选择支持Images接口并直接返回图片（b64_json）的模型。保存后仅更新封面绘图，不改变问读模型，不立即绘图。');
  const form=make('form',body,'','pref-form');form.autocomplete='off';
  const name=field(form,'显示名称',p?.name,'默认使用服务域名');
  const url=field(form,'基础地址',p?.url,'https://api.example.com/v1','url');
  const key=field(form,'API Key','',p?'已保存。如不更换，请留空':'仅保存在这台电脑','password');
  key.id='provider-key';key.autocomplete='new-password';key.maxLength=4096;
  url.required=true;
  name.maxLength=80;url.maxLength=512;key.required=!p;
  if(clone){url.readOnly=true;key.readOnly=true;name.value=p.name+' · 其他模型'}
  const model=field(form,forCover?'图像模型':'默认模型',clone?'':p?.model,'填写地址和密钥后自动获取');model.required=true;model.maxLength=180;
  const opts=make('datalist',form);opts.id='provider-models';model.setAttribute('list',opts.id);
  const models=make('select',form);models.hidden=true;models.setAttribute('aria-label','可用模型');models.onchange=()=>{model.value=models.value;dirty=true};
  const hint=make('small',form,'仅向所填地址请求模型列表，不发送论文。','pref-hint');hint.setAttribute('role','status');
  let seq=0,wait,lastUrl=url.value,automatic='';
  async function discover(){
   clearTimeout(wait);const n=++seq,base=url.value.trim();
   if(!form.isConnected||!dlg.open)return;
   if(!base.startsWith('https://')||!url.validity.valid||(!key.value.trim()&&(!p||base!==p.url))){hint.textContent='请填写 HTTPS 地址及对应的密钥。';return}
   hint.textContent='正在获取模型…';
   try{
    const r=await call('providers','discover',{id:p?.id,revision:p?.revision,url:base,key:key.value.trim()});
    if(n!==seq||!form.isConnected||!dlg.open)return;
    if(!r.models.length)throw Error('列表为空');
    opts.replaceChildren(...r.models.map(x=>new Option(x,x)));
    models.replaceChildren(new Option('选择可用模型（'+r.models.length+'）',''),...r.models.map(x=>new Option(x,x)));
    models.hidden=false;
    if(!model.value&&r.models.length===1)model.value=automatic=r.models[0];
    if(r.models.includes(model.value))models.value=model.value;
    hint.textContent='可从列表选择，或在模型栏输入关键词筛选。列表不代表已通过推理测试。';
   }catch(e){if(n===seq&&form.isConnected)hint.textContent=e.message+'。可重试或手动输入模型名。'}
  }
  function changed(e){
   if(e.target===url&&lastUrl!==url.value){if(/^https:\/\/[^/]+\.[^/]+/.test(lastUrl)&&key.value)key.value='';lastUrl=url.value;model.value=''}
   if(automatic===model.value)model.value='';
   seq++;models.hidden=true;models.replaceChildren();opts.replaceChildren();clearTimeout(wait);wait=setTimeout(discover,600)
  }
  model.oninput=()=>{models.value=model.value};url.oninput=key.oninput=changed;
  const retry=button('重新获取模型',discover);retry.className='pref-link';form.append(retry);
  let effort;
  if(!forCover){
   const l=make('label',form,'推理强度','pref-field');effort=make('select',l);
   for(const value of ['auto','none','minimal','low','medium','high','xhigh'])effort.add(new Option(value==='auto'?'跟随模型':value,value));
   effort.value=p?.effort||'auto';
  }
  form.oninput=()=>dirty=true;
  const actions=line(form,'pref-actions');
  if(clone)wait=setTimeout(discover,10);
  if(p&&!clone)act(actions,'删除',async()=>{
   if(!confirm('删除「'+p.name+'」及本机保存的对应密钥？'))return;
   aiList(await call('providers','delete',{id:p.id}));broadcast();say('已删除。')
  },'pref-danger');
  const submit=make('button',actions,'保存','pref-main');submit.type='submit';
  form.onsubmit=e=>{
   e.preventDefault();perform(async()=>{
    const d=await call('providers','save',{id:clone?'':p?.id,clone:clone?p.id:'',revision:p?.revision,name:name.value.trim()||new URL(url.value.trim()).hostname,url:url.value.trim(),model:model.value.trim(),effort:effort?.value||'auto',key:key.value.trim(),activate:!forCover&&(clone||!p||p.id===data.active),use_for_cover:forCover});
    key.value='';aiList(d);broadcast();say(forCover||d.routes?.cover===p?.id&&p?'已保存封面绘图模型。未发出绘图请求。':d.active&&(!p||clone||p.id===d.active)?'已设为全局服务。可用「测试文字」检查连接。':'已保存，未更改全局服务。')
   })
  };
  name.focus({preventScroll:true})
 }
 function dataView(d){
  clear();
  if(d.restart){
   make('strong',body,'新目录将在重启后生效');make('code',body,d.pending,'pref-code');
   note('原目录仍然保留。请重启本机服务，并重新打开已经连接旧资料库的Codex会话。');
   if(host)act(body,'重启本机服务',()=>{native('restart-shelf');say('正在重启…')},'pref-main');
   else note('运行 paperstudio-cli service restart 后刷新页面。');
   return
  }
  make('strong',body,'当前资料库');make('code',body,d.root,'pref-code');
  const paths=group();
  for(const [key,name] of [['library','论文原件、HTML与课件'],['database','研究记录、进度与压缩摘要'],['conversations','问读原始对话'],['exports','导出目录']]){
   const v=make('div',paths,'','pref-location');make('span',v,name);make('small',v,d[key])
  }
  const toggleBox=group();
  toggle(toggleBox,'保留完整问读对话',d.save_chat,async enabled=>{await call('storage','preferences',{save_chat:enabled});say('已更新对话偏好。')});
  note('仅保存此后非秘论文的提问、可见回答、模型和出处。关闭后不删除旧文件。',toggleBox);
  const manage=line(body,'pref-actions');
  act(manage,'备份与恢复',()=>{dlg.close();window.psWork36('管理')},'pref-link');
  act(manage,'文献密级',()=>{dlg.close();window.psWork36('书架')},'pref-link');
  window.mountStorageAudit(body,{call,make,note,line,group,act,say});
  const target=field(body,'新资料目录','','如 D:\\Research\\Papers');target.id='pref-path';
  const row=line(body,'pref-actions');
  if(host)act(row,'选择文件夹',()=>native('pick-folder'),'','shelf');
  const plan=make('div',body,'','pref-plan');
  target.oninput=()=>{dirty=!!target.value;plan.replaceChildren()};
  act(row,'预览变更',async()=>{
   plan.replaceChildren();const preview=await call('storage','preview',{target:target.value.trim()});
   const copy=preview.mode==='copy';
   make('strong',plan,copy?'复制到新目录':'切换至已有资料库');
   note(preview.papers+' 篇 · '+preview.files.toLocaleString()+' 个文件 · '+(preview.bytes/1048576).toFixed(1)+' MB',plan);
   note(copy?'复制并校验后切换，旧资料保留。':'只打开你信任的资料库。当前资料不会合并或删除。',plan);
   act(plan,copy?'确认复制并切换':'确认切换',async()=>{
    if(!confirm('切换到 '+preview.target+' ？请先保存修改，关闭其他阅读窗口，并确认这是可信文件夹。'))return;
    say('正在校验资料，请勿关闭工作台…');remember();
    dataView(await call('storage','apply',{target:preview.target,token:preview.token}))
   },'pref-main');plan.scrollIntoView({block:'nearest'})
  },'pref-main')
 }
 function layoutView(){
  clear();
  make('strong',body,'页面宽度');
  const widthsRow=line(body,'pref-width');
  for(const [key,label] of Object.entries(widths)){
   const b=act(widthsRow,'',()=>{remember();layout=key;apply();layoutView()});
   b.setAttribute('aria-pressed',String(layout===key));
   const preview=make('span',b,'','pref-sample '+key);
   for(let i=0;i<3;i++)make('i',preview);
   make('span',b,label)
  }
  note('铺满窗口会让目录、正文和侧栏共同利用宽屏空间。课件保留原始比例，不裁切图表。');
  toggle(group(),'减少动态效果',motion==='reduce',async on=>{motion=on?'reduce':'system';apply()});
  PaperLayout.mount(body);
  Preferences36.effects({make,group});
  const shortcuts=group();for(const [caption,k] of [['全屏或还原','F11'],['并排对读','Ctrl+Shift+D'],['专注阅读','Ctrl+Shift+F'],['打开设置','Ctrl+,']]){
   const row=line(shortcuts);make('span',row,caption);make('kbd',row,k)
  }
 }
 function devView(d,version='v1'){
  clear();const options=line(body,'pref-actions');
  for(const [v,title] of [['v1','v1 只读'],['v2','v2 资料'],['control','v2 操作']]){
   const b=act(options,title,async()=>devView(await call('developer','status',{version:v}),v),v===version?'pref-on':'');
   b.setAttribute('aria-pressed',v===version)
  }
  const row=line();make('strong',row,version==='control'?'本机操作授权':'本机只读API');make('span',row,d.enabled?'已启用':'未启用','pref-badge');
  make('code',body,location.origin+'/api/'+(version==='v1'?'v1':'v2'),'pref-code');
  note(version==='control'?'授权本机程序修改进度、控制任务与扩展、处理题录和加密副本。仅交给你信任的工具。':'此令牌仅可读取所选版本的非秘资料。无权读取密钥、原始对话或修改内容。');
  const bar=line(body,'pref-actions');
  act(bar,d.enabled?'重新生成令牌':'启用并生成令牌',async()=>{
   if(d.enabled&&!confirm('原令牌会立即失效，继续？'))return;
   const v=await call('developer','rotate',{version});devView(v,version)
  },'pref-main');
  if(d.enabled)act(bar,'停用',async()=>{if(confirm('停用接口并撤销令牌？'))devView(await call('developer','disable',{version}),version)},'pref-danger');
  if(d.token){
   const secret=group();note('只显示这一次。请保管好令牌，不要写入论文或共享脚本。',secret);
   const input=field(secret,'本机访问令牌',d.token,'','password');input.readOnly=true;
   act(secret,'复制令牌',async()=>{await navigator.clipboard.writeText(input.value);say('已复制，请妥善保管。')})
  }
  const tools=group();make('strong',tools,'命令行');make('code',tools,d.cli,'pref-code');
  act(tools,'复制检查命令',async()=>{await navigator.clipboard.writeText("& '"+d.cli.replaceAll("'","''")+"' service status");say('已复制PowerShell命令。')});
  note('开发指南：'+d.docs,body);
  act(body,'导出OpenAPI描述',async()=>{
    const r=await fetch('/api/'+(version==='v1'?'v1':'v2')+'/openapi.json');if(!r.ok)throw Error('读取失败');
    const a=make('a',body);a.href=URL.createObjectURL(await r.blob());a.download='PaperStudio-openapi.json';a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  },'pref-link','down')
 }
 function aboutView(){
  const project='https://github.com/Cheeeer7/paper-studio';
  const intro=line(body,'about-intro'),sign=make('span',intro,'P.','about-mark');
  sign.setAttribute('aria-hidden','true');
  const credit=make('div',intro);
  make('strong',credit,'Paper Studio');
  make('span',credit,'3.6.1','pref-badge');
  note('Created by cheer, with AI-assisted design, engineering and testing using OpenAI Codex.',credit);
  const links=group();
  for(const [name,path] of [['源代码','/tree/v3.6.1'],['版本更新','/releases'],['反馈问题','/issues']]){
   const a=make('a',links,name,'about-link');
   a.href=project+path;a.target='_blank';a.rel='noopener noreferrer';
   make('span',a,'↗').setAttribute('aria-hidden','true')
  }
  const texts=group();
  for(const [name,file] of [['开源许可 · AGPL-3.0-only','LICENSE'],['第三方致谢','THIRD-PARTY-NOTICES.txt']]){
   const details=make('details',texts,'','about-text');
   make('summary',details,name);
   const pre=make('pre',details);pre.tabIndex=0;
   details.ontoggle=async()=>{
    if(!details.open||pre.dataset.loaded)return;
    pre.dataset.loaded='1';
    try{
     const r=await fetch('/static/'+file,{credentials:'omit',redirect:'error'});
     if(!r.ok)throw Error();
     pre.textContent=await r.text()
    }catch{delete pre.dataset.loaded;pre.textContent='请查阅安装目录中的 '+file}
   }
  }
  note('Copyright © 2026 cheer · 本项目独立开发，不代表任何服务商。')
 }
 async function open(key='ai'){
  if(busy||!discard())return;
  resetSearch();closeMenu();clear();tab=key;const ticket=++revision;
  $('pref-name').textContent=titles[key];
  for(const b of dlg.querySelectorAll('[data-pane]'))b.setAttribute('aria-pressed',String(key===b.dataset.pane));
  if(!dlg.open)dlg.showModal();
  dlg.querySelector('[data-pane][aria-pressed=true]')?.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
  if(key==='about'){aboutView();return}
  if(['activity','process','routing','cache','diagnostics'].includes(key)){
   try{await Preferences36.mount(key,{body,make,group,line,call,say,act,note,toggle,perform,open,button,stale:()=>ticket!==revision||!dlg.open})}catch(e){if(ticket===revision)say(e.message,true)}return
  }
  if(key==='usage'){releaseView=TokenWall.mount(body,()=>call('usage','summary'));return}
  if(key==='labels'){
   try{await window.PaperLabels.mount({body,call,make,perform,say,dirty:v=>dirty=v,stale:()=>ticket!==revision||!dlg.open})}
   catch(e){if(ticket===revision)say(e.message,true)}return
  }
  if(key==='appearance'){
   try{releaseView=PaperAppearance.mount({body,make,act,perform,say,dirty:v=>dirty=v,stale:()=>ticket!==revision||!dlg.open})}
   catch(e){say(e.message,true)}return
  }
  if(key==='reading'){layoutView();return}
  if(key==='teaching'){try{await window.PaperTeaching.settings({body,call,make,note,line,group,act,say,dirty:v=>dirty=v,stale:()=>ticket!==revision||!dlg.open})}catch(e){say(e.message,true)}return}
  if(['plugins','sync'].includes(key)){
   return StudioExtras.show(key,{body,call,make,note,line,group,field,toggle,act,say,host,native,broadcast,perform,clear,close,stale:()=>ticket!==revision||!dlg.open})
  }
  const [api,render]=({ai:['providers',aiList],data:['storage',dataView],dev:['developer',devView]})[key];
  try{const result=await call(api,key==='ai'?'list':'status');if(ticket===revision&&dlg.open)render(result)}
  catch(e){if(ticket===revision)say(e.message,true)}
 }
 function close(){if(!busy&&discard())dlg.close()}
 $('preferences').onclick=()=>open();$('pref-x').onclick=close;
 dlg.oncancel=e=>{e.preventDefault();close()};
 dlg.onclose=()=>{revision++;clear()};
 dlg.onpointerdown=e=>{if(e.target===dlg){const r=dlg.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()}};
 const resetSearch=Preferences36.nav({node,icon,titles,open});
 for(const b of dlg.querySelectorAll('[data-pane]'))b.onclick=()=>{resetSearch();if(tab!==b.dataset.pane)open(b.dataset.pane)};
 function hotkey(e){if((e.ctrlKey||e.metaKey)&&e.key===','&&!e.isComposing){e.preventDefault();if(dlg.open)close();else if(!document.querySelector('dialog[open]'))open()}}
 document.addEventListener('keydown',hotkey);
 window.addEventListener('message',e=>{if(e.origin===location.origin&&e.data==='studio-open-settings'&&[...document.querySelectorAll('#stage iframe')].some(f=>f.contentWindow===e.source))open()});
 host?.addEventListener('message',e=>{const target=$('pref-path')||$('replica-path');if(typeof e.data==='string'&&e.data.startsWith('folder:')&&dlg.open&&target){target.value=e.data.slice(7);target.dispatchEvent(new Event('input'))}});
 return {open,fit,hotkey}
};
