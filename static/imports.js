/* Locally mounted source browser. External strings are only assigned with textContent. */
'use strict';
window.setupImports=({api,node,button,icon,host,native,refresh,notify,workspace,read})=>{
 const labels={local:'本地',zotero:'Zotero',ima:'腾讯ima',extension:'扩展'};
 const stateNames={saved:'已保存',reused:'重复复用',missing:'缺少附件',metadata:'仅题录',denied:'权限受限',failed:'迁移失败',ready:'可迁移',remote:'待取原件'};
 const format=n=>n==null?'大小未知':n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KB':n<1073741824?(n/1048576).toFixed(1)+' MB':(n/1073741824).toFixed(2)+' GB';
 const make=(parent,tag,text='',cls='')=>{const el=node(tag,text,cls);parent.append(el);return el};
 const dialog=make(document.body,'dialog','','v3-import');dialog.id='import-studio';dialog.setAttribute('aria-label','资料迁移');
 const head=make(dialog,'header'),heading=make(head,'h2','导入资料'),nav=make(head,'div','','in-acts');
 const body=make(dialog,'div','','in-body'),status=make(dialog,'p','','in-status');status.setAttribute('role','status');
 const foot=make(dialog,'footer'),call=(action,d={})=>api('imports',{action,...d});
 const text=(where,s)=>make(where,'p',s,'in-muted');
 let serial=0,polling,ticket='',busy=false,kind='',pathsBox=null,credentials=null,lastState=null;
 function say(s='',bad=false){status.textContent=s;status.classList.toggle('bad',bad)}
 async function safely(f){
  if(busy&&kind!=='home')return;const op=++safely.seq;busy=true;dialog.setAttribute('aria-busy','true');say();
  try{await f()}catch(e){if(dialog.open)say(e.message||'操作未完成，请稍后重试。',true)}finally{if(op===safely.seq){busy=false;dialog.removeAttribute('aria-busy')}}
 }
 safely.seq=0;
 function act(parent,label,fn,sym='',css=''){
  const b=button(label,()=>safely(fn),sym);b.className=css;parent.append(b);return b
 }
 function field(parent,label,placeholder,type='text'){
  const l=make(parent,'label',label,'in-field'),input=make(l,'input');input.type=type;
  input.placeholder=placeholder;input.autocomplete=type==='password'?'new-password':'off';input.spellcheck=false;return input
 }
 function reset(title,view){
  serial++;clearTimeout(polling);heading.textContent=title;kind=view;pathsBox=null;body.replaceChildren();body.scrollTop=0;foot.replaceChildren();say();nav.replaceChildren();
  if(view!=='home')act(nav,'来源',home,'prev');
  if(view!=='library')act(nav,'全部资料',()=>library(),'book');
  if(view!=='history')act(nav,'迁移记录',history,'down');
  const close=button('',()=>dialog.close(),'close');close.setAttribute('aria-label','关闭资料迁移');nav.append(close)
 }
 function bottom(s,label,fn){
  text(foot,s);return act(foot,label,fn,'','in-primary')
 }
 function release(){
  if(ticket)call('discard',{id:ticket}).catch(()=>{});ticket='';
  if(credentials){credentials.key='';credentials.client='';credentials=null}
 }
 function checkRow(parent,label,checked=false){
  const l=make(parent,'label','','in-check'),c=make(l,'input');c.type='checkbox';c.checked=checked;make(l,'span',label);
  return c
 }
 function selectRow(parent,iconId,title,desc,fn){
  const b=act(parent,'',fn,iconId,'in-option'),col=make(b,'div');make(col,'strong',title);make(col,'small',desc);b.append(icon('next'));return b
 }
 async function home(){
  release();reset('导入资料','home');const local=serial;
  text(body,'先扫描并核对，再保存独立副本。不会改动来源。导入PDF时再选择处理方式。');
  const choices=make(body,'div','','in-choices');
  selectRow(choices,'shelf','本机文件与文件夹','PDF、Office、Markdown、图片等，保留子目录。',()=>localForm());
  const zo=selectRow(choices,'book','Zotero','本机个人库、群组、标签、批注与附件。',()=>connect('zotero'));
  const im=selectRow(choices,'sync','腾讯ima','使用官方授权，读取所选知识库及笔记。',()=>connect('ima'));
  selectRow(choices,'plus','导入题录清单','读取本地JSON或扩展生成的题录，不运行脚本。',()=>manifest());
  act(foot,'直接上传、秘文或DOI',()=>{dialog.close();workspace('书架','import')},'book');
  const x=await call('status');if(serial!==local)return;
  for(const [k,b] of [['ima',im],['zotero',zo]])if(!x.enabled[k]){b.disabled=true;b.querySelector('small').textContent='连接器已停用 · 请到扩展设置中启用'}
  const pending=x.items.filter(v=>v.state!=='done'||v.problems).length;
  if(pending)act(foot,pending+'个批次待处理',history,'down','in-primary')
 }
 function localForm(){
  reset('本机文件与文件夹','local');text(body,'选择非秘资料。扫描仅列出支持的文件并计算校验值，不会自动复制或上传。');
  const picker=make(body,'div','','in-acts');
  if(host){act(picker,'选择文件',()=>native('pick-documents'),'plus');act(picker,'选择文件夹',()=>native('pick-folder'),'shelf')}
  const label=make(body,'label','本机绝对路径 · 每行一个','in-field');
  pathsBox=make(label,'textarea');pathsBox.placeholder='D:\\Research\\论文\nD:\\Work\\补充资料.pdf';pathsBox.rows=6;
  bottom('再次扫描相同目录可检查新增和变动。','扫描资料',async()=>{
   const paths=pathsBox.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
   if(!paths.length)throw Error('请选择文件或填写路径。');
   await scan('scan',{source:'local',paths})
  })
 }
 host?.addEventListener('message',e=>{
  if(!dialog.open||kind!=='local'||!pathsBox)return;
  const paths=typeof e.data==='string'&&e.data.startsWith('folder:')?[e.data.slice(7)]:e.data?.type==='picked-documents'?e.data.paths:[];
  if(Array.isArray(paths))pathsBox.value=[...new Set([...pathsBox.value.split(/\r?\n/),...paths].filter(Boolean))].join('\n')
 });
 function manifest(){
  reset('导入题录清单','extension');text(body,'仅读取title、authors、doi、year。支持JSON数组或包含items数组的JSON文档。');
  const f=make(body,'input');f.type='file';f.accept='.json,application/json';
  bottom('本入口不读取清单中的路径或网址。','预览题录',async()=>{
   const file=f.files[0];if(!file||file.size>3000000)throw Error('请选择小于3 MB的JSON清单');
   let data;try{data=JSON.parse(await file.text())}catch{throw Error('清单不是有效JSON')}
   await scan('extension',{name:file.name,items:Array.isArray(data)?data:data.items})
  })
 }
 function connect(source,resume){
  reset(labels[source],source);
  const local=serial,form=make(body,'div','','in-form');
  let client,key;
  if(source==='zotero')text(form,'请打开本机Zotero，在「设置 → 高级」允许其他应用与Zotero通信。只读本机API，不写回原库。');
  else{
   text(form,'从ima官方授权页取得凭据。仅用于本次读取，不保存密钥；重启后继续迁移需重新填写。');
   const a=make(form,'a','打开腾讯ima授权页 ↗');a.href='https://ima.qq.com/agent-interface';a.target='_blank';a.rel='noopener noreferrer';
   client=field(form,'Client ID','填写Client ID');key=field(form,'API Key','填写API Key','password')
  }
  const box=make(body,'div','','in-list');
  bottom('只读取你有权迁移的资料。',resume?'继续批次':'读取资料库',async()=>{
   if(source==='ima')credentials={client:client.value.trim(),key:key.value.trim()};
   if(resume){await call(resume.method,{id:resume.id,...credentials});release();return history()}
   say('正在读取资料库列表…');const result=await call('libraries',{source,...credentials});
   if(serial!==local)return;
   form.remove();foot.replaceChildren();say();text(box,'勾选资料库后再读取条目。共享库及权属不明的库默认不勾选。');
   const checks=[];
   for(const lib of result.items){
    const c=checkRow(box,lib.name+(lib.shared?'  ·  共享或权属未确认':''),source==='zotero'&&!lib.shared);checks.push([c,lib.id])
   }
   bottom(result.items.length+'个资料库','扫描所选资料',()=>scan('scan',{source,...credentials,libraries:checks.filter(([c])=>c.checked).map(x=>x[1])}))
  })
 }
 async function scan(method,data){
  const local=serial;say('正在读取目录和校验文件，原件尚未复制…');
  const x=await call(method,data);
  if(!dialog.open||local!==serial){call('discard',{id:x.id}).catch(()=>{});return}
  ticket=x.id;preview(x)
 }
 function preview(x){
  reset('确认迁移 · '+labels[x.source],'preview');
  const search=field(body,'筛选文件','文件名、题名或目录','search');
  const op=make(body,'div','','in-acts'),all=checkRow(op,'全选筛选结果');
  const summary=make(body,'p','','in-info');
  const useFolders=checkRow(op,'沿用来源文件夹',false),documents=new Set(),maps=new Map();
  const overrides=new Map(),mode=PaperModes.mount(body,()=>update());
  mode.secret(false);
  const tree=make(body,'section','','in-tree');
  const check=new Set(x.items.filter(e=>!e.shared&&!['denied','failed'].includes(e.state)).map(e=>e.idx));
  let shown=[],boxes=[],branches=[];
  const primary=bottom(x.items.length?'原库删除的条目只标记来源状态，保留本机副本。':'未发现条目；仅在确认后标记原来源缺失。','开始迁移',async()=>{
   if(!check.size&&x.items.length)throw Error('请选择需迁入的条目');
   if(x.items.some(v=>v.shared&&check.has(v.idx))&&!confirm('所选包含共享或权属不明的资料。请确认有权保存这些内容。'))return;
   if(!mode.box.hidden&&!mode.value())throw Error('请选择本批PDF的处理方式');
   const d=await call('start',{id:x.id,selected:[...check],mode:mode.value(),story_map:mode.story(),story_overrides:Object.fromEntries([...maps].filter(([i])=>check.has(i)&&!documents.has(i))),documents:[...documents].filter(i=>check.has(i)),use_folders:useFolders.checked,overrides:Object.fromEntries([...overrides].filter(([key])=>check.has(key)&&!documents.has(key))),...credentials});ticket='';release();
   await history(d.id)
  });
  const update=()=>{
   const counts={},visible=new Set(shown.map(e=>e.idx));let size=0,unknown=0;
   for(const i of check){const e=x.items[i];counts[e.state]=(counts[e.state]||0)+1;
    if(e.state==='ready'||e.state==='remote'){size+=e.bytes||0;if(e.bytes==null)unknown++}
   }
   for(const [b,index] of boxes)b.checked=check.has(index);
   for(const [b,ids] of [[all,visible],...branches]){
    const count=[...ids].filter(i=>check.has(i)).length;b.checked=!!count&&count===ids.size;b.indeterminate=count>0&&count<ids.size
   }
   summary.textContent='已选 '+check.size+' / '+x.items.length+'  ·  '+Object.entries(counts).map(([k,v])=>stateNames[k]+' '+v).join('  ·  ')+'  ·  '+format(size)+(unknown?' + '+unknown+'件大小未知':'')+'（可用 '+format(x.free)+'）';
   const count=x.items.filter(e=>e.is_pdf&&check.has(e.idx)&&!documents.has(e.idx)).length;
   mode.box.hidden=!count;
   for(const select of tree.querySelectorAll('.per-file')){const i=+select.dataset.idx;select.disabled=!check.has(i);if(select.dataset.map){select.hidden=documents.has(i);select.value=maps.has(i)?String(maps.get(i)):''}else{select.options[0].text=x.items.length===1?'作为论文':'随本批'+(mode.value()?' · '+PaperModes.names[mode.value()]:'');select.value=documents.has(i)?'document':overrides.get(i)||''}}
   primary.disabled=(!check.size&&x.items.length>0)||size>x.free||!!count&&!mode.value();
   primary.textContent=count?'确认导入并处理':'开始迁移'
  };
  const branch=(ids,on)=>{for(const i of ids){if(on)check.add(i);else check.delete(i)}update()};
  all.onchange=()=>branch(shown.map(e=>e.idx),all.checked);
  const rebuild=()=>{
   const q=search.value.trim().toLowerCase();boxes=[];branches=[];tree.replaceChildren();
   shown=x.items.filter(e=>!q||[e.title,e.name,e.folders.flat().join(' ')].join(' ').toLowerCase().includes(q));
   const root={kids:new Map(),rows:[],ids:new Set()};
   for(const e of shown)for(const path of (e.folders.length?e.folders:[['未分类']])){
    let part=root;
    for(const dir of path){
     if(!part.kids.has(dir))part.kids.set(dir,{kids:new Map(),rows:[],ids:new Set()});
     part=part.kids.get(dir);part.ids.add(e.idx)
    }
    part.rows.push(e)
   }
   function draw(p,parent,level){
    for(const [title,group] of p.kids){
     const details=make(parent,'details'),head=make(details,'summary');
     const c=checkRow(head,title+'  ·  '+group.ids.size);c.onchange=()=>branch(group.ids,c.checked);branches.push([c,group.ids]);
     c.parentElement.addEventListener('click',e=>e.stopPropagation());
     const fill=()=>{if(details.childElementCount===1){const next=make(details,'div');draw(group,next,level+1);update()}};
     details.ontoggle=()=>{if(details.open)fill()};
     if(level<2&&(shown.length<300||q)){details.open=true;fill()}
    }
    for(const r of p.rows){
     const row=make(parent,'div','','in-entry');
     const c=checkRow(row,r.title,check.has(r.idx));boxes.push([c,r.idx]);c.onchange=()=>branch([r.idx],c.checked);
     c.parentElement.title=[r.name,r.info].filter(Boolean).join('\n');
     if(r.is_pdf){
      const sel=make(row,'select','','per-file');sel.dataset.idx=r.idx;sel.setAttribute('aria-label',(x.items.length===1?'资料类型':'单篇处理方式')+' · '+r.title);
      sel.add(new Option('随本批',''));if(x.items.length>1)for(const [v,label] of Object.entries(PaperModes.names))sel.add(new Option(label,v));
      sel.add(new Option('普通资料','document'));sel.onchange=()=>{documents.delete(r.idx);overrides.delete(r.idx);if(sel.value==='document')documents.add(r.idx);else if(sel.value)overrides.set(r.idx,sel.value);update()};
      if(x.items.length>1){const map=make(row,'select','','per-file');map.dataset.idx=r.idx;map.dataset.map='1';map.setAttribute('aria-label','脉络图 · '+r.title);for(const [v,s] of [['','脉络图随批'],['true','生成脉络图'],['false','不生成']])map.add(new Option(s,v));map.onchange=()=>{if(map.value)maps.set(r.idx,map.value==='true');else maps.delete(r.idx);update()}}
     }
     make(row,'small',(r.change==='changed'?'已变动 · ':r.change==='known'?'已收录 · ':'')+stateNames[r.state]+(r.bytes?' · '+format(r.bytes):''))
    }
   }
   draw(root,tree,0);update()
  };
  act(op,'只选新增与变更',()=>{check.clear();for(const e of shown)if(e.change!=='known'&&!e.shared)check.add(e.idx);update()});
  search.oninput=rebuild;rebuild()
 }
 function exportFile(x){
  const blob=new Blob([JSON.stringify(x,null,2)],{type:'application/json'}),a=node('a');
  a.href=URL.createObjectURL(blob);a.download='PaperStudio-迁移记录-'+new Date().toISOString().slice(0,10)+'.json';
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
 }
 async function history(highlight){
  release();reset('迁移记录','history');
  const v=serial,rows=new Map();
  async function poll(){
   const data=await call('status');if(serial!==v||!dialog.open)return;
   if(!data.items.length)text(body,'还没有已确认的迁移任务。');
   let running=false;
   for(const x of data.items){
    const live=x.state==='running';running||=live;
    let s=rows.get(x.id);
    if(!s){s=make(body,'section','','in-batch');rows.set(x.id,s)}
    const key=x.done+'/'+x.state;if(s.dataset.key===key)continue;
    s.dataset.key=key;s.replaceChildren();
    make(s,'strong',labels[x.source]+' · '+({running:'正在迁移',paused:'已暂停',done:'已完成'})[x.state]+'   '+x.done+' / '+x.total);
    make(s,'small',new Date(x.created).toLocaleString());
    const meter=make(s,'progress');meter.value=x.done;meter.max=x.total||1;
    text(s,Object.entries(x.counts).map(([k,n])=>stateNames[k]+' '+n).join('  ·  '));
    const actions=make(s,'div','','in-acts');
    for(const [label,method] of live?[['暂停','pause']]:x.state==='paused'?[['继续','resume']]:x.problems?[['重试未完成','retry']]:[]){
     act(actions,label,async()=>{
      if(method!=='pause'&&x.source==='ima')return connect('ima',{method,id:x.id});
      await call(method,{id:x.id});await history()
     })
    }
    if(x.done)act(actions,'导出对账清单',async()=>{
     const r=(await call('report',{id:x.id})).items[0];
     exportFile({...r,incomplete:r.report.filter(u=>['仅题录','权限受限','缺少附件','迁移失败'].includes(u.status))})
    },'down');
    if(!live&&x.id===highlight){await refresh();highlight=''}
   }
   if(lastState==='running'&&!running)await refresh();lastState=running?'running':'idle';
   if(running)polling=setTimeout(()=>poll().catch(e=>say(e.message,true)),900)
  }
  await poll();bottom('暂停保留已完成记录；未完成的单个文件重新复制。','查看资料',()=>library())
 }
 async function library(q='',offset=0){
  release();reset('全部迁入资料','library');
  const view=serial;
  const box=field(body,'搜索已迁入的资料','题名、期刊、作者、笔记或标签','search');box.value=q;
  const area=make(body,'div','','in-results');let latest=0,debounce;
  async function fetchItems(start){
   const req=++latest,res=await call('documents',{q:box.value,limit:60,offset:start});
   if(!dialog.open||serial!==view||req!==latest)return;
   area.replaceChildren();foot.replaceChildren();const groups=new Map();
   if(!res.total)text(area,'没有符合条件的资料。');
   for(const item of res.items){
    let el=groups.get(item.family);
    if(!el){el=make(area,'section','','in-document');groups.set(item.family,el);make(el,'strong',item.title)}
    const div=make(el,'div','','in-version');
    make(div,'small',[labels[item.source],item.name,item.year,item.doi,item.removed?'来源已移除':stateNames[item.state],item.bytes?format(item.bytes):''].filter(Boolean).join(' · '));
    const row=make(div,'div','','in-acts');
    if(!item.paper&&item.sha256)act(row,'打开',()=>{dialog.close();PaperDocs.open(item,{onClose:refresh})},'book');
    if(item.paper)act(row,'阅读PDF',async()=>{
     await refresh();dialog.close();const papers=await api('catalog'),p=papers.papers.find(v=>v.id===item.paper);
     if(!p||p.secret){notify('此论文不可用');return}read(p,'',true)
    },'book');
    if(item.sha256&&/\.(docx|pptx|xlsx|txt|md|bib|ris|csv|tsv|tex|json)$/i.test(item.name||'')){
     act(row,'预览正文',async()=>{
      const existing=div.querySelector('.in-preview');if(existing){existing.remove();return}
      const data=await call('preview-file',{id:item.id});if(serial!==view)return;
      const pre=make(div,'pre',data.text+(data.truncated?'\n…仅预览部分内容':''),'in-preview');
      pre.tabIndex=0;pre.focus({preventScroll:true});pre.scrollIntoView({block:'nearest'})
     },'book')
    }
    if(item.sha256){const link=make(row,'a','另存原件');link.href='/api/imports/files/'+encodeURIComponent(item.id);link.download=''}
    const info=make(div,'details');make(info,'summary','来源、题录与批注');
    if(item.info)text(info,item.info);
    for(const path of item.folders||[])text(info,path.join(' / '));
    if(item.authors)text(info,item.authors);
    if(item.tags?.length)text(info,item.tags.map(t=>t.name||t.title||t).join(' · '));
    if(item.meta?.publicationTitle)text(info,item.meta.publicationTitle);
    if(item.meta?.abstractNote)text(info,item.meta.abstractNote);
    if(item.url&&/^https:\/\//.test(item.url)){const a=make(info,'a','原始来源 ↗');a.target='_blank';a.rel='noopener noreferrer';a.href=item.url}
    if(item.source==='ima'){const a=make(info,'a','在ima查找 ↗');a.target='_blank';a.rel='noopener noreferrer';a.href='https://ima.qq.com/'}
    for(const note of item.notes||[]){
     const p=make(info,'p',[note.annotationPageLabel?'第'+note.annotationPageLabel+'页':'',note.annotationText,note.annotationComment,note.note?.replace(/<[^>]*>/g,' ')].filter(Boolean).join('\n'),'in-note');
     if(/^#[\da-f]{6}$/i.test(note.annotationColor||''))p.style.borderColor=note.annotationColor
    }
   }
   text(foot,'共 '+res.total+' 条来源记录');
   if(start>0)act(foot,'上一页',()=>fetchItems(Math.max(0,start-60)),'prev');
   if(start+res.items.length<res.total)act(foot,'下一页',()=>fetchItems(start+60),'next')
  }
  box.oninput=()=>{clearTimeout(debounce);debounce=setTimeout(()=>fetchItems(0).catch(e=>say(e.message,true)),220)};await fetchItems(offset)
 }
 dialog.addEventListener('close',()=>{serial++;clearTimeout(polling);release();pathsBox=null;body.replaceChildren();refresh().catch(()=>{})});
 dialog.onpointerdown=e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close()}};
 return async seed=>{
  if(!dialog.open)dialog.showModal();
  if(seed?.items){reset('检查扩展题录','extension');await safely(()=>scan('extension',{name:seed.name,items:seed.items}))}
  else if(seed?.documents)await safely(()=>library(seed.q||''));
  else await safely(home)
 }
};
