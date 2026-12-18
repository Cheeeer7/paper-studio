'use strict';
// One view of an archive, shared by the desktop and the local browser shelf.
window.PaperProgress=(()=>{
 function ranges(list){
  const numbers=[...new Set(list)].sort((a,b)=>a-b),out=[];
  for(let i=0;i<numbers.length;){const from=numbers[i++];let to=from;while(numbers[i]===to+1)to=numbers[i++];out.push(from===to?String(from):from+'–'+to)}
  return out.join('、')
 }
 function describe(job){
  const total=Math.max(1,job.total||1),done=Math.max(0,Math.min(total,job.done||0));
  const current=job.current_page||job.activity?.page||0;
  const active=job.current_pages?.length?job.current_pages:[current];const gaps=(job.review_pages||[]).filter(n=>!active.includes(n));
  const percent=done===total?100:Math.floor(100*done/total);
  const count=(job.mode==='catalog'?'已收录 ':'已通过 ')+done+'/'+total+(job.mode==='catalog'?'篇':'页');
  const focus=current&&job.mode!=='catalog'?(job.revisiting?'回补':'当前')+'第'+current+'页':'';
  const waiting=gaps.length?'待回补 '+gaps.length+' 页（第'+ranges(gaps)+'页）':'';
  return {done,total,current,active,gaps,percent,count,focus,waiting,saved:job.saved_pages,aria:[count,percent+'%',focus,waiting].filter(Boolean).join('，')}
 }
 function paint(bar,info){
  if(bar.max!==info.total)bar.max=info.total;if(bar.value!==info.done)bar.value=info.done;
  bar.setAttribute('aria-valuetext',info.aria);bar.title=info.aria;
  const track=bar.parentElement;if(!track?.classList.contains('page-track'))return;
  const segmented=info.saved?.length===info.done&&info.total>1&&info.total<=(track.closest('.entry-progress')?28:80);
  const key=JSON.stringify([segmented,info.total,info.saved,info.active,info.gaps]);if(track.pattern===key)return;
  track.pattern=key;track.classList.toggle('segmented',segmented);track.querySelector('.page-bands')?.remove();
  if(!segmented)return;
  const strip=document.createElement('span');strip.className='page-bands';strip.setAttribute('aria-hidden','true');
  const saved=new Set(info.saved),gaps=new Set(info.gaps);
  for(let n=1;n<=info.total;n++){
   const cell=document.createElement('i');cell.dataset.page=n;
   cell.className=saved.has(n)?'passed':info.active.includes(n)?'active-page':gaps.has(n)?'deferred':'unread';
   cell.title='第'+n+'页 · '+({passed:'已通过','active-page':'处理中',deferred:'待回补',unread:'尚未处理'})[cell.className];strip.append(cell)
  }
  track.append(strip)
 }
 return {describe,paint}
})();
window.setupEntries=({api,read,report,changed,notify,deck})=>{
 const el=(tag,text='',cls='')=>{const a=document.createElement(tag);a.className=cls;a.textContent=text;return a};
 const btn=(label,fn,cls='')=>{const b=el('button',label,cls);b.type='button';b.onclick=fn;return b};
 const fields={zh:'中文题名',en:'原文题名',authors:'作者',journal:'期刊 / 出版物',year:'年份',doi:'DOI',keywords:'关键词',lead:'摘要'};
 const status={running:'处理中',waiting:'等待中',paused:'已暂停',failed:'待处理',review:'待核对',done:'已完成'};
 const caption=p=>p.published?(p.slides?'精读 · PPT':'全文精读'):p.completed==='catalog'?'已收录':p.job?.state==='done'&&p.job?.report?'研读稿':'文献';
 function progress(p){
  const box=el('div','','entry-progress');box.dataset.entryProgress=p.id;
  const bar=el('progress'),label=el('span'),peek=btn('查看研读稿',()=>report(p));
  const track=el('span','','page-track');bar.setAttribute('aria-label','处理进度');track.append(bar);box.append(track,label,peek);
  box.paint=job=>{
   const j=job||{},show=!!job&&j.state!=='done'&&!p.published;
   box.hidden=!show;if(!show)return;
   const checked=j.mode!=='catalog',info=PaperProgress.describe(j),{done:n,total}=info;
   const stage=j.retry_at?'自动恢复中':j.state==='running'&&n===total?'整理成果':j.state==='running'&&checked?'精读中':status[j.state]||'处理中';
   const text=j.state==='running'&&checked&&n<total?info.count:stage;
   if(label.textContent!==text)label.textContent=text;
   PaperProgress.paint(bar,info);
   peek.hidden=!j.report;box.title=[j.live||j.stage,info.aria].filter(Boolean).join(' · ')
  };box.paint(p.job);return box
 }
 function sync(p){
  for(const box of document.querySelectorAll(`[data-entry-progress="${CSS.escape(p.id)}"]`))box.paint?.(p.job);
  document.querySelector('.entry-info[open]')?.updateFromShelf?.(p)
 }
 function matches(p,q){const norm=s=>String(s||'').normalize('NFKC').toLowerCase().replace(/\s+/g,'');return norm([p.title,p.en,p.authors,p.journal,p.year,p.doi,p.keywords,p.original_name,p.code,p.lead].join(' ')).includes(norm(q))}
 function hits(items,papers,q){
  const exact=papers.filter(p=>matches(p,q)),ids=new Set(exact.map(x=>x.id));
  return [...exact.map(p=>({paper:p.id,kind:'题录',code:p.code,caption:p.title,content:[p.authors,p.journal,p.year,p.doi].filter(Boolean).join(' · ')})),...items.filter(x=>!ids.has(x.paper)||!['导读','题录'].includes(x.kind))]
 }
 function dialog(cls,title){
  const d=el('dialog','','entry-dialog '+cls);d.setAttribute('aria-label',title);document.body.append(d);
  const origin=document.activeElement;
  d.addEventListener('close',()=>{d.remove();if(origin?.isConnected)origin.focus({preventScroll:true})},{once:true});
  d.onpointerdown=e=>{if(e.target!==d)return;const r=d.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)d.requestClose?d.requestClose():d.close()};
  return d
 }
 function viewer(kind,id,name){
  const d=dialog('entry-viewer',name),h=el('div','','entry-head'),frame=el('iframe');h.append(el('strong',name),btn('返回',()=>d.close()));frame.title=name;frame.src='/viewer/'+kind+'/'+encodeURIComponent(id);d.append(h,frame);d.showModal()
 }
 const download=(url,name)=>{const a=el('a','另存');a.href=url;a.download=name;a.setAttribute('aria-label','另存 '+name);return a};
 const display=v=>Array.isArray(v)?v.join('；'):String(v||'');
 async function open(base){
  const call=(action,more={})=>api('entries',{paper:base.id,action,...more});
  let p;
  try{p=await call('get')}catch(e){notify(e.message);return}
  const d=dialog('entry-info','文献信息与附件'),head=el('div','','entry-head'),body=el('div','','entry-body'),msg=el('div','','entry-message');
  let saving=false,dirty=false;
  msg.setAttribute('role','status');const closer=btn('×',()=>{if(!saving&&(!dirty||confirm('放弃尚未保存的题录修改？')))d.close()});closer.setAttribute('aria-label','关闭文献信息');
  d.oncancel=e=>{if(saving||dirty&&!confirm('放弃尚未保存的题录修改？'))e.preventDefault()};
  head.append(el('strong','文献信息'),el('small',p.code),closer);d.append(head,body,msg);
  async function mutate(fn){
   if(saving)return;saving=true;body.inert=true;closer.disabled=true;msg.textContent='';const y=body.scrollTop;
   try{const note=await fn();p=await call('get');await changed(p.id);dirty=false;render();body.scrollTop=y;msg.textContent=note||''}
   catch(e){msg.textContent=e.message}finally{saving=false;closer.disabled=false;body.inert=false}
  }
  function edit(){
   const form=el('div','','entry-edit'),inputs={};msg.textContent='';body.replaceChildren(form);body.scrollTop=0;
   for(const [key,title] of Object.entries(fields)){
    const label=el('label',title),input=el(['lead','authors','zh','en','keywords'].includes(key)?'textarea':'input');
    input.value=display(p[key]);input.name=key;input.rows=key==='lead'?6:2;input.oninput=()=>dirty=true;
    if(key==='year'){input.inputMode='numeric';input.maxLength=4}inputs[key]=input;label.append(input);form.append(label)
   }
   const actions=el('div','','entry-tools');actions.append(btn('取消',()=>{dirty=false;render()}),btn('保存题录',()=>mutate(async()=>{
    const delta={};for(const [k,input] of Object.entries(inputs))if(input.value!==display(p[k]))delta[k]=input.value;
    if(!inputs.zh.value.trim()&&!inputs.en.value.trim())throw Error('请至少保留一个题名');
    if(Object.keys(delta).length)await call('edit',{fields:delta,rev:p.rev});return '已保存到本机，论文原文不变。'
   }),'entry-primary'));form.append(actions);inputs.zh.focus({preventScroll:true})
  }
  function render(){
   msg.textContent='';body.replaceChildren();const title=el('div','','entry-title');title.append(el('h2',p.title),btn('编辑',edit));body.append(title);
   if(p.en&&p.en!==p.title)body.append(el('div',p.en,'entry-en'));
   const dl=el('dl');for(const k of ['authors','journal','year','doi','keywords'])if(display(p[k]))dl.append(el('dt',fields[k]),el('dd',display(p[k])));
   if(dl.children.length)body.append(dl);
   if(p.lead){const more=el('details');more.append(el('summary',p.lead_source||'摘要与导读'),el('div',p.lead,'entry-lead'));body.append(more)}
   const header=el('div','','entry-files-title');header.append(el('strong','原文与附件'),el('small',caption(p)));body.append(header);
   const live=progress(p);live.querySelector('button').onclick=()=>{d.close();report(p)};body.append(live);
   const files=el('div','','entry-files');body.append(files);
   function file(type,name,info,show,save,unlink){
    const line=el('div','','entry-file'),label=el('div'),badge=el('span',type,'entry-badge');
    label.append(el('strong',name));if(info)label.append(el('small',info));line.append(badge,label);
    const tools=el('div','','entry-tools');if(show)tools.append(show);if(save)tools.append(save);
    if(unlink){const b=btn('解除',unlink);b.setAttribute('aria-label','解除关联 '+name);tools.append(b)}line.append(tools);files.append(line)
   }
   const go=raw=>()=>{d.close();read(p,raw)};
   if(!p.published&&p.job?.state==='done'&&p.job.report)file('研读','分页研读稿','',btn('阅读',()=>{d.close();report(p)}));
   if(p.published)file('精读','双语精读',p.units+'个句段 · 默认打开',btn('阅读',go(false)));
   if(p.has_pdf||p.source_type==='abstract')file(p.has_pdf?'PDF':'摘要',p.original_name||p.en||p.title,p.pages+'页 · '+(p.published?'原件':'默认打开'),btn('阅读',go(true)),p.has_pdf?download('/source/'+p.id,p.original_name||p.id+'.pdf'):null);
   if(p.slides)file('PPT','自学课件',p.slides+'页',btn('导出',async()=>{try{await deck(p)}catch(e){msg.textContent=e.message}}));
   for(const a of p.attachments){
    const link=a.kind==='url',ext=a.name.split('.').pop().toLowerCase(),kind=a.kind==='material'?'file':'entry',id=a.doc||a.id;
    let view,save;
    if(link){
     view=el('a','访问');view.href=a.url;view.rel='noopener noreferrer';view.target='_blank';
     if(window.chrome?.webview&&window.PaperDocs){view.onclick=e=>{e.preventDefault();try{PaperDocs.browser(a.url);d.close()}catch(error){msg.textContent=error.message+' 可复制下方地址。'}}}
    }else if(!a.unavailable){
     save=download((kind==='file'?'/api/imports/files/':'/entry-file/')+id,a.name);
     if(/^(pdf|txt|md|markdown|docx|pptx|xlsx|png|gif|webp|jpeg|jpg|avif|bmp|csv|tsv|py|json|tex|bib|ris|html?|js|css|r|m|cpp|xml|yaml|log|ipynb)$/.test(ext))view=btn('预览',()=>viewer(kind,id,a.name))
    }
    const info=[a.origin,link?a.url:a.bytes?(a.bytes<1048576?Math.ceil(a.bytes/1024)+' KB':(a.bytes/1048576).toFixed(1)+' MB'):''].filter(Boolean).join(' · ');
    file(link?'网页':a.unavailable?'失效':ext.toUpperCase().slice(0,5),a.name,info,view,save,a.removable?()=>{if(confirm('解除与“'+a.name+'”的关联？不删除原文件。'))mutate(()=>call('unlink',{id:a.id}).then(()=>''))}:null)
   }
   const tools=el('div','','entry-tools entry-add'),fileInput=el('input'),extra=el('div','','entry-extra');fileInput.type='file';fileInput.multiple=true;fileInput.hidden=true;
   async function attach(files){
    if(!files.length)return;
    await mutate(async()=>{const problems=[];let added=0,existing=0;for(const [i,f] of Array.from(files).entries()){
     msg.textContent='正在添加 '+(i+1)+' / '+files.length+' · '+f.name;
     try{if(!f.size||f.size>250*1024*1024)throw Error('请选择非空且不超过250 MB的文件');
      const r=await fetch('/api/entry-upload',{method:'POST',headers:{'X-Studio':'2','X-Paper':p.id,'X-Filename':encodeURIComponent(f.name),'Content-Type':'application/octet-stream'},body:f});const x=await r.json();if(!r.ok)throw Error(x.error||'添加失败');if(x.reused)existing++;else added++
     }catch(e){problems.push(f.name+'：'+e.message)}
    }return ['已添加 '+added+' 项',existing?'已关联 '+existing+' 项':'',...problems].filter(Boolean).join(' · ')})
   }
   fileInput.onchange=()=>attach(fileInput.files);
   tools.append(btn('＋ 添加文件',()=>fileInput.click()),fileInput,btn('关联网页',()=>{
    const url=el('input'),name=el('input');url.type='url';url.placeholder='https://…';url.setAttribute('aria-label','网页地址');name.placeholder='网页名称（选填）';name.setAttribute('aria-label','网页名称');extra.replaceChildren(url,name,btn('添加网页',()=>mutate(async()=>{const v=await call('link',{url:url.value.trim(),name:name.value});return v.reused?'此网页已关联':'已添加网页'}),'entry-primary'));url.focus()
   }));
   if(!p.secret)tools.append(btn('从资料库选择',async()=>{try{
    const items=(await api('materials')).items,select=el('select');select.setAttribute('aria-label','选择已有资料');
    if(!items.length){extra.replaceChildren(el('small','还没有可关联的独立资料。'));return}
    for(const item of items)select.add(new Option(item.name,item.id));extra.replaceChildren(select,btn('关联资料',()=>mutate(async()=>{const v=await call('associate',{doc:select.value});return v.reused?'此资料已关联':'已关联资料'}),'entry-primary'))
   }catch(e){msg.textContent=e.message}}));
   body.append(tools,extra);d.ondragover=e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()};d.ondrop=e=>{e.preventDefault();e.stopPropagation();if(!body.querySelector('.entry-edit'))attach(e.dataTransfer.files)}
  }
  d.updateFromShelf=card=>{
   if(saving||card.id!==p.id||body.querySelector('.entry-edit,.entry-extra:not(:empty)'))return;
   if(card.title===p.title&&card.published===p.published&&card.slides===p.slides&&card.job?.state===p.job?.state)return;
   const y=body.scrollTop,expanded=body.querySelector('details')?.open;
   Object.assign(p,card);render();if(expanded&&body.querySelector('details'))body.querySelector('details').open=true;body.scrollTop=y
  };
  render();d.showModal()
 }
 return {open,progress,sync,hits,caption}
};
