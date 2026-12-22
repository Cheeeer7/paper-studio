'use strict';
window.setupOrganizer=({api,node,button,icon,read,papers,refresh,repaint,notify,menu,setupMenuButton,openImports})=>{
 const $=id=>document.getElementById(id),rail=$('shelf-rail'),shelf=$('shelf');
 const send=(action,params={})=>api('folders',{action,...params});
 let state={items:[],links:[],positions:{}},docs=[],topics={items:[],related:{}},screen='papers',active='',facet='',topic='',chosen=new Set(),pending=0,moreObs,opened=false,epoch=0;
 let byItem=new Map(),progress=new Map(),pids=new Map(),storedQuery='',refreshTimer;
 const glyph={folder:'M3 6a2 2 0 012-2h5l2 3h7a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2z',file:'M6 3h8l5 5v13H6z M14 3v6h5 M9 13h7 M9 17h5',tree:'M4 5h6v5H4z M14 14h6v5h-6z M7 10v7h7',layers:'M12 3 2 8l10 5 10-5z M2 12l10 5 10-5 M2 16l10 5 10-5',inbox:'M4 5h16l2 11v3H2v-3z M2 14h6l1 2h6l1-2h6',eye:'M2 12Q12 -3 22 12Q12 27 2 12Z M15 12a3 3 0 11-6 0 3 3 0 116 0',slides:'M3 4h18v13H3z M8 21l4-4 4 4 M7 9h6 M7 12h10',topics:'M6 5a2.5 2.5 0 110 5 2.5 2.5 0 010-5 M17 3a2.5 2.5 0 110 5 2.5 2.5 0 010-5 M14 15a3 3 0 110 6 3 3 0 010-6 M8 7l6-1 M7 10l5 6 M16 8l-1 7'};
 function graphic(name){const el=icon(glyph[name]?'book':name);if(glyph[name])el.firstChild.setAttribute('d',glyph[name]);return el}
 const act=(title,fn,sym)=>{const b=button(title,async e=>{try{await fn(e)}catch(x){notify(x.message)}});if(sym)b.prepend(graphic(sym));return b};
 function small(title,fn,sym){const b=act('',fn,sym);b.title=title;b.setAttribute('aria-label',title);return b}
 const list=()=>screen==='files'?docs:papers(),key=p=>p.key||p.id;
 const fName=id=>state.items.find(i=>i.id===id)?.name;
 // Color labels stay independent of the workspace theme and paper revisions.
 const colorNames=['红','橙','黄','绿','青','蓝','紫','粉','灰'];
 const colors=['#ed454b','#ef8526','#dfb119','#31a564','#0ba6ad','#377df0','#8459d6','#de5698','#778492'];
 const customName=n=>state.labels?.names?.[n-1]||'',colorName=n=>colorNames[n-1]+'色',displayName=n=>customName(n)||colorName(n);
 let colorFilter=0,mutations=Promise.resolve(),version=0,visibleIds=new Set();
 const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('ps.paper-colors.1'):null;
 const mask=id=>Number(state.colors?.[id])||0,bit=n=>1<<(n-1);
 const status=node('span','','color-announce');status.setAttribute('role','status');status.setAttribute('aria-live','polite');shelf.append(status);
 function dot(n){const d=node('i','','paper-dot');d.style.setProperty('--dot',colors[n-1]);d.dataset.slot=n;d.title=`${n} · ${displayName(n)}`;d.setAttribute('aria-hidden','true');return d}
 function chips(box,id){const value=mask(id);const stamp=String(state.labels?.revision||0);if(box.dataset.mask===String(value)&&box.dataset.names===stamp)return;box.dataset.mask=String(value);box.dataset.names=stamp;box.replaceChildren();const alt=[];
  for(let i=1;i<=9;i++)if(value&bit(i)){box.append(dot(i));alt.push(i+'号'+displayName(i))}
  box.hidden=!alt.length;box.setAttribute('aria-label',alt.join('、'))
 }
 function decorateColors(meta,id){const slots=node('span','','paper-colors');slots.dataset.paper=id;slots.setAttribute('role','img');meta.prepend(slots);chips(slots,id)}
 function drawTags(){for(const box of shelf.querySelectorAll('.paper-colors'))chips(box,box.dataset.paper);updatePalette()}
 function updatePalette(){const ids=[...chosen];for(const b of shelf.querySelectorAll('.color-tools [data-color]')){const n=+b.dataset.color,matched=ids.filter(k=>mask(k)&bit(n)).length;
   const full=ids.length>0&&matched===ids.length;const name=`${displayName(n)}标签 · ${n}`;b.title=(full?'移除':'添加')+name;b.setAttribute('aria-label',b.title);b.setAttribute('aria-pressed',full?'true':matched?'mixed':'false')}
  for(const b of rail.querySelectorAll('.color-filters [data-color]')){const n=+b.dataset.color;const amount=papers().reduce((a,p)=>a+!!(mask(p.id)&bit(n)),0);b.title=`${displayName(n)} · ${amount} 篇`;b.setAttribute('aria-label','筛选'+b.title);b.setAttribute('aria-pressed',String(n===colorFilter))}
 }
 function palette(filter=false){const box=node('div','',filter?'color-filters':'color-tools');box.setAttribute('role','group');box.setAttribute('aria-label',filter?'按标签颜色筛选':'颜色标签，快捷键1至9');
  if(filter)box.classList.toggle('has-names',!!state.labels?.names.some(Boolean));
  for(let n=1;n<=9;n++){const b=act('',()=>filter?filterColor(n):tag(n));b.dataset.color=n;b.append(dot(n));if(filter&&customName(n))b.append(node('span',customName(n)));if(!filter){b.setAttribute('aria-keyshortcuts',String(n));b.append(node('span',String(n)))}box.append(b)}return box
 }
 function filterColor(n){colorFilter=colorFilter===n?0:n;chosen.clear();shelf.classList.remove('organize-open');$('shelf-inner').scrollTop=0;railUI();repaint()}
 function selection(){for(const el of $('list').querySelectorAll('.row[data-pid]')){const marked=chosen.has(el.dataset.pid);el.classList.toggle('org-selected',marked);el.querySelector('.org-check').checked=marked}batch()}
 function single(el,event){if(event.target.closest('button,a,input,select,textarea,[contenteditable]')||getSelection()?.toString())return;
  const id=el.dataset.pid,remove=chosen.has(id)&&(chosen.size===1||event.ctrlKey||event.metaKey);if(!event.ctrlKey&&!event.metaKey)chosen.clear();if(remove)chosen.delete(id);else chosen.add(id);el.focus({preventScroll:true});selection()
 }
 function syncColors(values){state.colors=values;drawTags();if(colorFilter&&screen==='papers')repaint()}
 function tag(slot){const ids=[...chosen].filter(id=>visibleIds.has(id));if(!ids.length||screen!=='papers')return;
  mutations=mutations.then(async()=>{const result=await send('color',{slot,items:ids});version++;syncColors({...state.colors,...result.colors});status.textContent=`${ids.length} 篇论文已${result.enabled?'添加':'移除'}${displayName(slot)}标签`;channel?.postMessage('updated')}).catch(e=>notify(e.message));return mutations
 }
 function namesUpdated(next){
  if(!next||next.revision===(state.labels?.revision||0))return;
  state.labels=next;version++;railUI();drawTags()
 }
 if(channel)channel.onmessage=()=>{mutations=mutations.then(async()=>{const next=await send('colors');version++;namesUpdated(next.labels);syncColors(next.colors)}).catch(e=>notify(e.message))};
 window.PaperLabels={async mount({body,call,make,perform,say,dirty,stale}){
  let saved=await call('folders','color-names');if(stale())return;
  const form=make('form',body,'','label-editor'),fields=[];
  const grid=make('div',form,'','label-grid');
  for(let n=1;n<=9;n++){
   const row=make('label',grid);row.append(dot(n));make('kbd',row,String(n));
   const field=make('input',row);fields.push(field);field.type='text';field.autocomplete='off';field.spellcheck=false;field.maxLength=24;
   field.setAttribute('aria-label',`${n}号${colorName(n)}标签名称`);field.placeholder=colorName(n);field.value=saved.names[n-1];field.oninput=()=>{say('');sync()}
  }
  const foot=make('footer',form,'','aw-foot'),reset=make('button',foot,'恢复默认'),undo=make('button',foot,'撤销'),save=make('button',foot,'保存标签','pref-main');
  reset.type=undo.type='button';save.type='submit';
  const values=()=>fields.map(f=>f.value.trim());
  function sync(){const names=values(),changed=names.some((v,i)=>v!==saved.names[i]);dirty(changed);save.disabled=undo.disabled=!changed;reset.disabled=!names.some(Boolean)}
  function fill(names){fields.forEach((f,i)=>f.value=names[i]||'');say('');sync()}
  reset.onclick=()=>fill([]);undo.onclick=()=>fill(saved.names);sync();
  form.onsubmit=e=>{e.preventDefault();if(save.disabled)return;perform(async()=>{
   saved=await call('folders','set-color-names',{library:saved.library,revision:saved.revision,names:values()});
   namesUpdated(saved);channel?.postMessage('updated');if(!stale()){fill(saved.names);say('标签已保存。')}
  }).finally(()=>{if(!stale())sync()})}
 }};
 document.addEventListener('keydown',e=>{
  if(e.defaultPrevented||shelf.hidden||screen!=='papers'||!chosen.size||e.isComposing||e.repeat||e.shiftKey||e.ctrlKey||e.metaKey||e.altKey)return;
  if(e.target.isContentEditable||e.target.closest?.('textarea,select,input:not([type=checkbox]),[role=textbox],.cm-editor')||document.querySelector('dialog[open],#menu:not([hidden]),.dv-document,.dv-browser:not([hidden])'))return;
  if(e.key==='Escape'){chosen.clear();selection();return}if(!/^[1-9]$/.test(e.key))return;e.preventDefault();tag(Number(e.key))
 });
 function choose(kind,folder='',filter='',group=''){
  colorFilter=0;screen=kind;active=folder;facet=filter;topic=group;chosen.clear();$('q').value='';shelf.classList.remove('organize-open');railUI();repaint();$('shelf-inner').scrollTop=0
 }
 function ancestors(id){const path=[];while(id&&!path.includes(id)){path.unshift(id);id=state.items.find(x=>x.id===id)?.parent}return path}
 function allowed(p,folder=active,filter=facet,group=topic){const paths=byItem.get(key(p))||[];
  if(arguments.length===1&&colorFilter&&!(mask(key(p))&bit(colorFilter)))return false;
  if(folder&&!paths.some(id=>ancestors(id).includes(folder)))return false;
  const busy=['running','waiting'].includes(p.job?.state);
  if(filter==='inbox'&&paths.length||filter==='study'&&(p.published||busy&&p.job.mode!=='catalog')||filter==='deck'&&(!p.published||p.slides||busy&&p.job.mode==='study_deck'))return false;
  if(filter&&screen==='files'&&filter!=='inbox'&&p.kind!==filter)return false;
  if(group&&((topics.related[p.id]?.main||'other')!==group||p.secret))return false;return true
 }
 function link(name,number,sym,chosen,fn){const b=act('',fn,sym);b.append(node('span',name),node('small',number==null?'':String(number)));b.title=name;b.className='org-link';b.setAttribute('aria-pressed',String(!!chosen));return b}
 async function mutate(action,d){const result=await send(action,d);chosen.clear();await load();if(active&&!fName(active))active='';railUI();repaint();return result}
 function dialog(title,build){const d=node('dialog','','org-dialog');const head=node('header','','dialoghead');head.append(node('h2',title),small('关闭',()=>d.close(),'close'));d.append(head);document.body.append(d);d.onclose=()=>d.remove();build(d);d.showModal();return d}
 function changeFolder(item,parent='',ids=[]){
  const d=dialog(item?'重命名':'新建文件夹',d=>{
   const form=node('form'),input=node('input');input.placeholder='文件夹名称';input.required=true;input.maxLength=100;input.value=item?.name||'';input.setAttribute('aria-label','文件夹名称');
   const submit=node('button','保存','primary');form.append(input,submit);d.append(form);form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;
    try{const v=await mutate(item?'rename':'create',{id:item?.id||'',kind:screen,name:input.value,parent});if(ids.length)await mutate('add',{id:v.id,items:ids});d.close();if(!item)choose(screen,v.id)}catch(err){submit.disabled=false;notify(err.message)}
   }
  });d.querySelector('input').select()
 }
 function assign(ids,transfer=false){dialog(transfer?'移动到':'加入文件夹',d=>{
  d.append(act('新建文件夹',()=>{d.close();changeFolder(null,'',ids)},'plus'));
  for(const item of state.items.filter(x=>x.kind===screen)){
   const already=ids.every(id=>byItem.get(id)?.includes(item.id));const b=act(ancestors(item.id).map(fName).join(' / ')+(already?'　✓':''),async()=>{await mutate(!transfer&&already?'remove':transfer?'transfer':'add',{id:item.id,items:ids,from:active});d.close()},'folder');d.append(b)
  }
  if(transfer&&!active)d.append(node('small','移动将替换原有手动归属。不改变原始文件。'))
 })}
 function bindDrop(el,item){el.ondragover=e=>{if(!e.dataTransfer.types.includes('application/x-paperstudio'))return;e.preventDefault();e.stopPropagation();el.classList.add('org-drop');e.dataTransfer.dropEffect=e.shiftKey?'move':'copy'};el.ondragleave=()=>el.classList.remove('org-drop');
  el.ondrop=async e=>{el.classList.remove('org-drop');const payload=e.dataTransfer.getData('application/x-paperstudio');if(!payload)return;e.preventDefault();e.stopPropagation();
   try{const v=JSON.parse(payload);if(v.folder){const r=el.getBoundingClientRect();const before=item.id&&e.clientY-r.top<r.height*.28;await mutate('move',{id:v.folder,parent:before?item.parent:item.id,before:before?item.id:''})}
    else if(item.id){await mutate(e.shiftKey?'transfer':'add',{id:item.id,from:active,items:v.items});notify(e.shiftKey?'已移动':'已加入文件夹')}}catch(err){notify(err.message)}}
 }
 function railUI(){const scroll=rail.scrollTop;rail.replaceChildren();const head=node('div','','org-head');head.append(node('strong','资料库'),small('收起目录',()=>{shelf.classList.remove('organize-open');shelf.classList.add('org-collapsed')},'prev'));rail.append(head);
  for(const [k,name,sym,n] of [['papers','全部论文','shelf',papers().length],['files','其他资料','file',docs.length]]){
   const b=link(name,n,sym,screen===k&&!active&&!facet&&!topic,()=>choose(k));rail.append(b);if(k===screen)bindDrop(b,{id:''})
  }
  const folders=node('div','','org-head');folders.append(node('strong','我的文件夹'),small('新建文件夹',()=>changeFolder(null),'plus'));rail.append(folders);
  const items=state.items.filter(x=>x.kind===screen),tree=node('div','','org-tree');rail.append(tree);
  if(!items.length)tree.append(act('新建文件夹',()=>changeFolder(null),'folder'));
  const children=new Map();for(const f of items){if(!children.has(f.parent))children.set(f.parent,[]);children.get(f.parent).push(f)}
  const nums=new Map();for(const p of list()){const unique=new Set((byItem.get(key(p))||[]).flatMap(ancestors));for(const id of unique)nums.set(id,(nums.get(id)||0)+1)}
  const draw=(parent,depth)=>{for(const item of children.get(parent)||[]){const wrap=node('div','','org-branch');wrap.style.setProperty('--level',Math.min(depth,7));const expanded=localStorage.getItem('ps.dir.'+item.id)!=='0';
    if(children.has(item.id)){const toggle=small(expanded?'收起':'展开',()=>{localStorage.setItem('ps.dir.'+item.id,expanded?'0':'1');railUI()},'next');toggle.className='org-expand';toggle.setAttribute('aria-expanded',String(expanded));wrap.append(toggle)}
    const b=link(item.name,nums.get(item.id)||0,'folder',active===item.id&&!facet&&!topic,()=>choose(screen,item.id));b.draggable=true;b.ondragstart=e=>e.dataTransfer.setData('application/x-paperstudio',JSON.stringify({folder:item.id}));bindDrop(b,item);
    const opt=small('文件夹操作',()=>menu(opt,[['新建子文件夹','plus',()=>{localStorage.removeItem('ps.dir.'+item.id);changeFolder(null,item.id)}],['重命名','book',()=>changeFolder(item)],['移到顶层','arrow',()=>mutate('move',{id:item.id,parent:''})],[item.shared?'停止共享名称':'向开发接口公开名称','sync',()=>mutate('share',{id:item.id,enabled:!item.shared})],['删除文件夹','close',()=>{if(confirm('仅删除「'+item.name+'」的归属，子文件夹提升一级。文件不会删除。'))return mutate('delete',{id:item.id})}]]),'more');setupMenuButton(opt);opt.className='org-opt';wrap.append(b,opt);tree.append(wrap);if(expanded)draw(item.id,depth+1)
  }};draw('',0);
  const detail=node('details'),sum=node('summary',screen==='files'?'文件类型':'快捷筛选');detail.open=true;detail.append(sum);rail.append(detail);
  for(const [k,n,s] of screen==='files'?[['inbox','未归档','inbox'],...['文档','代码','数据','图片','其他'].map(x=>[x,x,'file'])]:[['inbox','未归档','inbox'],['study','待精读','eye'],['deck','待制课件','slides']])detail.append(link(n,list().filter(p=>allowed(p,'',k,'')).length,s,facet===k,()=>choose(screen,'',k)));
  if(screen==='papers'){
   const filterBox=node('section','','org-colors'),label=node('div','','org-head');label.append(node('strong','颜色标签'));if(colorFilter)label.append(act('清除筛选',()=>filterColor(colorFilter)));filterBox.append(label,palette(true));rail.append(filterBox);updatePalette();
   const auto=node('details');auto.open=opened;const sum=node('summary','智能主题');auto.append(sum);auto.ontoggle=()=>{if(!auto.isConnected)return;if(opened===auto.open)return;opened=auto.open;if(opened)queryTopics()};rail.append(auto);
   for(const g of topics.items)auto.append(link(g.name,g.papers.length,'topics',topic===g.id,()=>choose('papers','','',g.id)));
   if(!topics.items.length)auto.append(node('small',topics.message||(topics.busy?'正在本机整理…':'暂时没有足够相似的论文。')));
   else auto.append(link('未分组',papers().filter(p=>allowed(p,'','','other')).length,'inbox',topic==='other',()=>choose('papers','','','other')));
   auto.append(act(topics.busy?'正在整理…':'重新整理',()=>queryTopics(true),'sync'))
  }
  rail.scrollTop=scroll;const labels={inbox:'未归档',study:'待精读',deck:'待制课件'};
  $('shelf-heading').textContent=fName(active)||labels[facet]||facet||topics.items.find(x=>x.id===topic)?.name||(topic?'未分组':screen==='papers'?'我的书架':'其他资料');$('q').placeholder=screen==='papers'?'搜索论文、概念或原文':'搜索文件名或内容';batch()
 }
 async function queryTopics(refresh=false){clearTimeout(refreshTimer);const request=++pending;const x=await api('topics',{refresh});if(request!==pending)return;topics=x;railUI();if(x.busy&&opened)refreshTimer=setTimeout(()=>queryTopics().catch(()=>{}),950);else if(topic)repaint()}
 function batch(){const bar=$('shelf-batch');bar.hidden=!chosen.size;bar.replaceChildren();if(!chosen.size)return;const ids=[...chosen];bar.append(node('span','已选 '+ids.length+' 项'));if(screen==='papers'){bar.append(palette());updatePalette()}bar.append(act('加入文件夹',()=>assign(ids)),act('移动',()=>assign(ids,true)));if(active)bar.append(act('移出当前文件夹',()=>mutate('remove',{id:active,items:ids})));bar.append(small('取消选择',()=>{chosen.clear();repaint();batch()},'close'))}
 function position(p){
  const id=p.id,saved=window.ReadingState36;
  // Once bound, never reattach a legacy marker from a replaced original.
  const candidates=(saved?.library&&(p.source_sha256||pids.has(id))
   ?['html','pdf'].map(format=>saved.get(id,format))
   :[progress.get(id),state.positions[id]]).filter(Boolean);
  return candidates.reduce((best,row)=>(!best||(row.time||0)>(best.time||0)?row:best),null)
 }
 function readingMark(el,p,desc){
  const render=()=>{
   let track=desc.querySelector('.org-mark'),mark=position(p);
   if(!mark||!Number.isFinite(mark.percent)){track?.remove();return}
   if(!track){track=node('div','','org-mark');desc.append(track)}
   const value=Math.max(0,Math.min(1,mark.percent)),pdf=mark.format==='pdf'||mark.anchor?.startsWith('page=');
   const where=pdf?'PDF · 第'+mark.anchor.split('=')[1]+'页':(mark.title||mark.anchor||'').slice(0,30);
   const percent=value===1?100:Math.min(99,Math.round(value*100));
   let meter=track.querySelector('progress'),label=track.querySelector('span');
   if(!meter){meter=node('progress');track.append(meter)}
   if(!label){label=node('span');track.append(label)}
   meter.value=value;meter.max=1;meter.setAttribute('aria-label','阅读位置');meter.setAttribute('aria-valuetext',percent+'%');
   label.textContent=[pdf?where:'阅读',percent+'%'].join(' · ');track.title=[where,percent+'%'].filter(Boolean).join(' · ');
   track.setAttribute('aria-label',['阅读位置',where,percent+'%'].filter(Boolean).join(' · '))
  };
  render();el.updateReadingMark=render
 }
 function decorate(el,p,desc){const id=key(p),c=node('input','','org-check');c.type='checkbox';c.checked=chosen.has(id);c.setAttribute('aria-label','选择 '+p.title);c.onchange=()=>{if(c.checked)chosen.add(id);else chosen.delete(id);selection()};el.prepend(c);
  if(screen==='papers'){
   el.dataset.pid=id;el.classList.toggle('org-selected',chosen.has(id));el.tabIndex=0;
   el.setAttribute('aria-label',(p.title||p.en||p.id)+'，空格选择，数字1至9标记颜色，回车打开');
   el.addEventListener('click',e=>single(el,e));el.addEventListener('keydown',e=>{if(e.target!==el)return;if(e.key===' '){e.preventDefault();c.click()}else if(e.key==='Enter'){e.preventDefault();desc.querySelector('button')?.click()}});
   decorateColors(desc.querySelector('small'),id)
  }
  el.draggable=true;el.ondragstart=e=>{e.dataTransfer.effectAllowed='copyMove';e.dataTransfer.setData('application/x-paperstudio',JSON.stringify({items:chosen.has(id)?[...chosen]:[id]}))};
  readingMark(el,p,desc);
  const rel=topics.related[p.id];if(rel&&topic){const g=topics.items.filter(x=>[rel.main,...rel.also].includes(x.id)).map(g=>g.name);const info=act(g.join(' / ')+'  ·  归类依据',()=>dialog('为什么归在这里',d=>{for(const r of rel.why){const other=pids.get(r.paper);if(other)d.append(act(other.title,()=>{d.close();read(other)}),node('p',(r.concepts.length?'共同概念：'+r.concepts.join('、'):'共同关键词：'+r.words.join('、'))))}}));info.className='org-reason';desc.append(info)}
 }
 async function load(){const cycle=++epoch,at=version;const [directory,files,positions]=await Promise.all([send('list'),api('materials'),api('docview',{action:'positions'})]);if(cycle!==epoch)return;
  if(at!==version)Object.assign(directory,await send('colors'));if(cycle!==epoch)return;state=directory;docs=files.items;byItem.clear();pids=new Map(papers().map(p=>[p.id,p]));for(const [f,id] of directory.links){if(!byItem.has(id))byItem.set(id,[]);byItem.get(id).push(f)}
  progress=new Map(positions.items.map(v=>[v.id,v]));railUI();if(opened)queryTopics().catch(()=>{})
 }
 function paint(items,render,empty){visibleIds=new Set(items.map(p=>p.paper||key(p)));for(const id of chosen)if(!visibleIds.has(id))chosen.delete(id);moreObs?.disconnect();const host=$('list');host.replaceChildren();$('count').textContent=items.length;batch();if(!items.length){host.append(node('p',empty,'empty'));return}
  let offset=0;const next=()=>{const page=items.slice(offset,offset+48);for(const p of page)render(p);offset+=page.length;if(offset<items.length){const sentinel=node('div','','org-load');host.append(sentinel);moreObs=new IntersectionObserver(x=>{if(x[0].isIntersecting&&sentinel.isConnected){moreObs.disconnect();sentinel.remove();next()}},{root:$('shelf-inner'),rootMargin:'500px'});moreObs.observe(sentinel)}};next()
 }
 function docRow(item){const row=node('article','','row'),box=node('div','','desc'),actions=node('div','','buttons'),show=()=>PaperDocs.open(item,{onClose:()=>{repaint();if(!$('q').value)$('shelf-inner').scrollTop=0}});box.append(node('small',item.kind+' · '+(item.name.split('.').pop()||'').toUpperCase()),act(item.name,show));box.lastChild.className='title';const more=small('文件操作',()=>menu(more,[['加入文件夹','plus',()=>assign([key(item)])],['另存文件','down',()=>{const a=node('a');a.href='/api/imports/files/'+item.id;a.download=item.name;a.click()}]]),'more');setupMenuButton(more);actions.append(act('打开',show),more);row.append(graphic('file'),box,actions);decorate(row,item,box);$('list').append(row)}
 $('rail-switch').onclick=()=>{shelf.classList.remove('org-collapsed');shelf.classList.toggle('organize-open')};$('shelf-inner').addEventListener('pointerdown',e=>{if(!e.target.closest('#rail-switch'))shelf.classList.remove('organize-open')});
 window.addEventListener('studio-doc-progress',e=>{progress.set(e.detail.id,{...e.detail,time:Date.now()})});
 window.addEventListener('paper-position-changed',e=>{
  if(shelf.hidden)return;
  const restore=window.Flow36?.markShelf();
  for(const row of $('list').querySelectorAll('.row[data-pid="'+CSS.escape(e.detail)+'"]'))row.updateEntry?.();
  restore?.()
 });
 return {load,paint,decorate,decorateColors,allowed,position,assign,refresh:railUI,select:choose,send,get tracking(){return ['study','deck'].includes(facet)},get folder(){return active},get files(){return screen==='files'},get general(){return !active&&!facet&&!topic&&!colorFilter},async documents(q){
  const rows=(q?(await api('materials',{q})).items:docs).filter(p=>allowed(p));
  if(!q)rows.sort((a,b)=>ReadingState36.lastOpen(b,'file')-ReadingState36.lastOpen(a,'file'));
  return rows
 },docRow,
 mark(pid,v){state.positions[pid]={...v,time:v.time||Date.now()}}}
};
