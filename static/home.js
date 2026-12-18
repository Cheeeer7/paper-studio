(()=>{
'use strict';
const $=id=>document.getElementById(id),el=(tag,s='',cls='')=>{const n=document.createElement(tag);n.textContent=s;n.className=cls;return n};
let data,tab='书架',timer,request=0,gloss=null,toastTimer;
const embedded=window!==parent&&new URLSearchParams(location.search).get('view')==='desk';
if(embedded)document.documentElement.classList.add('desk-embedded');
const toast=s=>{$('toast').textContent=s;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').textContent='',4200)};
async function call(op,arg={},binary=false){
 const file=arg instanceof File;
 const r=await fetch('/api/'+op,{method:'POST',headers:{'X-Studio':'2','Content-Type':file?'application/pdf':'application/json','X-Private':$('secret').checked?'1':'0','X-Filename':file?encodeURIComponent(arg.name):'','X-Paper-Mode':file?($('secret').checked?'catalog':upload.value()):'','X-Story-Map':file&&upload.story()?'1':'0'},body:file?arg:JSON.stringify(arg)});
 if(binary&&r.ok)return r.blob();const j=await r.json();if(!r.ok)throw Error(j.error||'服务未响应');return j
}
const act=(name,fn,cls='')=>{const b=el('button',name,cls);b.type='button';b.onclick=async()=>{b.disabled=true;try{await fn()}catch(e){toast(e.message)}finally{b.disabled=false}};return b};
const paperMap=new Map(),label=id=>paperMap.get(id);
function link(id,anchor='',title='打开'){
 const a=el('a',title);a.href=(label(id)?.published&&!anchor.startsWith('page=')?'/library/'+id+'/published/reader.html':'/source/'+id)+(anchor?'#'+encodeURIComponent(anchor).replace('%3D','='):'');return a
}
const allowed=p=>p&&(!$('scope').value||$('scope').value===p.id)&&(!$('privacy').value||($('privacy').value==='private')===p.secret);
function row(p,anchor,meta,title,text,cls=''){
 const article=el('article','',cls+(p?.secret?' secret':'')),h=el('h2'),actions=el('div','','actions');
 if(p)h.append(link(p.id,anchor,title));else h.textContent=title;
 article.append(el('small',(p?.secret?'秘　·　':'')+meta),h);if(text)article.append(el('p',text));article.append(actions);$('rows').append(article);return {article,actions}
}
function download(blob,name){let u=URL.createObjectURL(blob),a=el('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),45000)}
async function exportFile(p,format){
 if(p.secret&&!confirm('此文件含秘文的论文内容、图表及课件。导出后无法收回，确定离线导出？'))return;
 const b=await call('export',{paper:p.id,format,confirm:p.secret},true);download(b,(p.secret?'秘_':'')+p.id+'.'+format)
}
const entries=setupEntries({api:call,notify:toast,deck:p=>exportFile(p,'pptx'),changed:()=>refresh(),
 read:(p,raw)=>{const href=raw||!p.published?'/source/'+p.id:'/library/'+p.id+'/published/reader.html';if(embedded)parent.postMessage('route:'+href,location.origin);else location.href=href},
 report:p=>{if(embedded)parent.postMessage({type:'report',id:p.id},location.origin);else location.href='/desk#report='+p.id}});
function paper(p){
 const r=data.records.filter(x=>x.paper===p.id&&!x.deleted),last=r.find(x=>x.kind==='last'),book=r.find(x=>x.kind==='prefs'&&x.id==='reader.book');
 const {article,actions}=row(p,'',[p.code,p.year,p.source_type==='abstract'?'摘要':p.pages+'页',p.journal,p.published?[p.units+'句段',p.slides?p.slides+'页课件':''].filter(Boolean).join(' · '):entries.caption(p),p.changed?'源稿有修订':'',book?.value.length?book.value.length+'个书签':''].filter(Boolean).join('　/　'),p.title,p.lead);
 article.dataset.pid=p.id;actions.before(el('div',p.en===p.title?'':p.en,'en'),entries.progress(p));
 const saved=last?.value.anchor||'',anchor=p.published&&saved.startsWith('page=')?'':saved;
 const enter=link(p.id,anchor,anchor?'继续阅读 →':p.published?'进入研读 →':'打开原件 →');enter.className='primary';actions.append(enter,act('文献信息与附件',()=>entries.open(p)));
 if(p.published){
  const source=el('a','原件');source.href='/source/'+p.id;source.target='_blank';actions.append(source);
  for(const format of (p.slides?['html','pptx']:['html']))actions.append(act('导出 '+format.toUpperCase(),()=>exportFile(p,format)));
  if(!p.secret){let a=el('a','源稿');a.href='/library/'+p.id+'/published/analysis.json';actions.append(a)}
 }
 actions.append(act(p.secret?'秘 · 改为非秘':'非秘 · 标为秘',async()=>{
 if(!confirm(p.secret?'改为非秘后，问读、语义索引和Codex工具可以使用本文。':'标秘将排除AI、业务MCP和语义检索，已导出的外部副本不受此设置控制。'))return;
 await call('privacy',{paper:p.id,secret:!p.secret});try{const c=new BroadcastChannel('paperstudio.'+p.id+'.changes');c.postMessage({privacy:true});c.close()}catch{}gloss=null;cachedViews.clear();if(embedded)parent.postMessage({type:'library-changed'},location.origin);await refresh()
 }));
 if(!p.published)actions.append(act('记录原件笔记',async()=>{const body=prompt('写入原件笔记');if(!body?.trim())return;const number=Number(prompt('原件页码','1'));if(!Number.isInteger(number)||number<1||number>p.pages)throw Error('页码不在原件范围内');await call('save',{paper:p.id,kind:'personal',id:crypto.randomUUID(),value:{body,anchor:'page='+number,source:'原件笔记'}});toast('笔记已保存到本机')}));
 if(!p.secret)actions.append(act('处理方式',()=>{if(embedded)parent.postMessage({type:'process',id:p.id},location.origin);else location.href='/desk#process='+encodeURIComponent(p.id)}));
}
function records(kind){
 return data.records.filter(r=>kind.includes(r.kind)&&allowed(label(r.paper)))
}
function note(r){
 const p=label(r.paper),v=r.value,a=r.kind==='term'&&!r.id.startsWith('mine-')?'term-'+r.id:v.anchor||r.id,txt=v.body||v.memo||v.text||v.name||'';
 const {actions,article}=row(p,a,(r.orphan?'待重新关联 · ':'')+p.code+' · '+(v.source||v.topic||r.kind)+' · '+new Date(r.time).toLocaleString(),v.topic||v.name||p.title,txt);
 article.classList.add('journal-entry');
 if(r.kind==='note'&&v.conflictOf&&!r.deleted){
   const other=data.records.find(x=>x.kind==='note'&&x.paper===r.paper&&x.id===v.conflictOf&&!x.deleted);
   if(other){
    const comparison=el('details','','versions-merge'),entry=el('textarea');
    comparison.append(el('summary','对比并合并两个版本'),el('small','本机版本'),el('p',other.value.body),el('small','保留两份原笔记，另存合并稿'));
    entry.value=[other.value.body,v.body].join('\n\n');entry.rows=7;entry.setAttribute('aria-label','合并稿');
    comparison.append(entry,act('另存为新笔记',async()=>{
     if(!entry.value.trim())return;
     const id=crypto.randomUUID(),merged={...other.value,id,body:entry.value.trim(),time:Date.now(),source:'合并稿',tags:[...new Set([...(v.tags||[]),...(other.value.tags||[])])]};
     await call('save',{paper:r.paper,kind:'note',id,rev:0,value:merged});await refresh();toast('已保留两个原版并保存合并稿')
    }));article.insertBefore(comparison,actions)
   }
 }
 const more=el('details','','journal-more'),summary=el('summary','管理');
 more.append(summary);actions.append(link(r.paper,a,'定位原段'),more);
 const admin=el('div','','journal-actions');more.append(admin);
 const save=async(value,deleted=false)=>{const resp=await call('save',{...r,value,deleted});if(resp.conflict)toast('检测到其他窗口的版本，已保留原记录');await refresh()};
 if(!r.deleted&&['note','draft','personal','highlight'].includes(r.kind))admin.append(act('重新关联',async()=>{
 const next=prompt('输入目标句段编号，例如 §131，或图表编号，例如表5',a);
 if(!next)return;const k=next.trim().replace(/^§0*(\d+)$/,(_,n)=>'u'+(+n-1)).replace(/^表/,'t').replace(/^图/,'f');
 if(!/^[utf]\d+$/.test(k))throw Error('请输入有效的句段或图表编号');
 const result=await call('locate',{paper:p.id,anchor:k});if(!confirm('关联到 '+result.text.slice(0,150)+'？'))return;
 await save({...v,anchor:k,quote:result.text.slice(0,360),time:Date.now()})}));
 if(!r.deleted&&r.kind==='note')actions.append(act('编辑',async()=>{const body=prompt('修改笔记',v.body);if(body?.trim())await save({...v,body,time:Date.now()})}));
 admin.append(act(r.deleted?'恢复':'移入回收站',()=>save(v,!r.deleted)),act('历史版本',async()=>{
 let versions=(await call('history',{paper:r.paper})).filter(x=>x.kind===r.kind&&x.id===r.id);
 const box=el('section');for(const x of versions){const val=x.value;box.append(el('p','v'+x.rev+' · '+(val.body||val.memo||val.text||val.topic||'')),act('恢复 v'+x.rev,()=>save(val)))}
 admin.replaceChildren(box)
 }))
}
const faves=el('button','☆ 只看收藏','term-favorites');faves.type='button';faves.hidden=true;faves.setAttribute('aria-pressed','false');
$('filters').insertBefore(faves,$('status'));
const onlyFavorites=()=>faves.getAttribute('aria-pressed')==='true';
faves.onclick=()=>{const v=!onlyFavorites();faves.setAttribute('aria-pressed',String(v));faves.textContent=v?'★ 只看收藏':'☆ 只看收藏';loadConcepts().catch(e=>toast(e.message))};
document.addEventListener('atlas-favorite',()=>{if(tab==='概念')loadConcepts(gloss?.offset||0).catch(e=>toast(e.message))});
const line=el('div','','term-progress'),meter=el('progress'),caption=el('span');
meter.setAttribute('aria-label','概念整理进度');caption.setAttribute('role','status');
line.append(meter,caption);$('filters').after(line);
let waitTimer,pollTimer,termRequest,termTime=0;
function progress(info){
 if(!info){clearTimeout(waitTimer);waitTimer=null;line.classList.remove('working');termTime=0;caption.textContent='';return}
 if(info.total){meter.max=info.total;meter.value=info.done}else meter.removeAttribute('value');
 caption.textContent=info.total?'正在整理概念 · '+info.done+' / '+info.total+' 篇':'正在查找概念';
 if(!waitTimer&&!line.classList.contains('working')){
  waitTimer=setTimeout(()=>{waitTimer=null;line.classList.add('working')},Math.max(0,180-(performance.now()-termTime)))
 }
}
function leave(){termRequest?.abort();termRequest=null;clearTimeout(pollTimer);clearTimeout(timer);progress(null)}
async function concepts(body,signal){
 const r=await fetch('/api/concepts',{method:'POST',signal,headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify(body)});
 const x=await r.json();if(!r.ok)throw Error(x.error||'概念暂时不可用');return x
}
function conceptEntry(t){
 const a=el('article','',t.secret?'secret':''),h=el('h2'),head=el('div','','term-link');
 head.setAttribute('role','button');head.tabIndex=0;head.setAttribute('aria-label','查看概念 · '+t.name);
 const meta=el('small');meta.append(el('span',[(t.secret?'秘文 · ':'')+t.code,t.domain,t.sources_count>1?t.sources_count+' 篇来源':t.paper_title].filter(Boolean).join(' · ')),PaperAtlas.star(t,t.favorite));
 h.append(el('span',t.name),el('span',t.en||'','term-en'));head.append(h);
 const short=el('div','','term-short');
 if(/[$\\*`]/.test(t.brief||''))PaperTypeset.render(short,t.brief||'');else short.textContent=t.brief||'';
 head.append(short);a.append(meta,head);
 if(t.memo)head.append(el('p','我的理解　'+t.memo,'term-memo'));
 head.onclick=()=>{if(!getSelection()?.toString())PaperAtlas.concept(t)};
 head.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();PaperAtlas.concept(t)}};
 return a
}
function renderConcepts(x){
 const area=$('rows'),initial=!area.classList.contains('concept-list');faves.hidden=false;
 area.classList.add('concept-list');$('q').placeholder='查概念、别名、定位码或我的理解';
 const seen=new Map([...area.querySelectorAll('article')].map(e=>[e.dataset.key,e])),nodes=[];
 const reading=area.querySelector('details[open]')?.closest('article'),y=reading?.getBoundingClientRect().top;
 for(const t of x.items){
  const key=t.paper+':'+t.id,old=seen.get(key),signature=JSON.stringify(t);
  const node=old?.termSignature===signature?old:conceptEntry(t);
  node.dataset.key=key;node.termSignature=signature;nodes.push(node)
 }
 if(!nodes.length)nodes.push(el('p',x.progress.busy?'正在整理可用概念…':$('q').value.trim()||$('scope').value||$('privacy').value?'未找到匹配的概念。':onlyFavorites()?'还没有收藏。点击概念旁的星标即可收藏。':'精读论文后，可以在这里查找术语和公式。','term-empty'));
 if(!x.progress.busy&&x.progress.errors){
  const alert=el('p',x.progress.errors+' 篇概念索引未完成。');alert.append(act('重新整理',()=>loadConcepts(x.offset,true)));nodes.push(alert)
 }
 if(x.offset||x.total>x.limit){
  const nav=el('div','','term-pages');
  if(x.offset)nav.append(act('上一页',()=>loadConcepts(Math.max(0,x.offset-x.limit),false,true)));
  nav.append(el('span',`${x.offset+1}–${x.offset+x.items.length} / ${x.total}`));
  if(x.total>x.offset+x.limit)nav.append(act('下一页',()=>loadConcepts(x.offset+x.limit,false,true)));
  nodes.push(nav)
 }
 // Polling an active index never replaces an open definition or moves the reader.
 if(initial||nodes.some((v,i)=>v.matches('article')&&area.children[i]!==v)||!x.items.length||area.querySelectorAll('article').length!==x.items.length||x.progress.errors||x.total!==gloss?.total){
  const last=document.activeElement;if(last===document.body||!area.contains(last))area.replaceChildren(...nodes);
  else{area.replaceChildren(...nodes);if(last.isConnected)last.focus({preventScroll:true})}
  if(reading?.isConnected)window.scrollBy(0,reading.getBoundingClientRect().top-y)
 }
 $('status').textContent=x.total+' 个概念';gloss=x;
 if(x.progress.busy){progress(x.progress);clearTimeout(pollTimer);pollTimer=setTimeout(()=>loadConcepts(x.offset).catch(e=>toast(e.message)),320)}else progress(null)
}
async function loadConcepts(offset=0,retry=false,move=false){
 if(tab!=='概念')return;
 termRequest?.abort();clearTimeout(pollTimer);const ctl=termRequest=new AbortController();
 const {signal}=ctl;
 termTime=termTime||performance.now();progress(gloss?.progress?.busy?gloss.progress:{});
 try{
  const x=await concepts({offset,retry,grouped:true,favorites:onlyFavorites(),limit:48,q:$('q').value.trim(),paper:$('scope').value,privacy:$('privacy').value,include_papers:embedded&&!!gloss?.progress?.busy&&!$('privacy').value},signal);
  if(signal.aborted||tab!=='概念')return;
  if(embedded&&x.papers.length&&x.papers.length!==data.papers.length)setCatalog({papers:x.papers,records:[]},$('scope').value);
  if(offset&&x.total<=offset)return loadConcepts(0);
  renderConcepts(x);if(move)window.scrollTo(0,0)
 }catch(e){if(!signal.aborted){progress(null);throw e}}
}
async function draw(initial=null){
 const seq=++request,q=$('q').value.trim(),area=$('rows');
 let matches=null;
 if(tab!=='概念'){
  leave();faves.hidden=true;area.classList.remove('concept-list');$('q').placeholder=tab==='笔记'?'搜索笔记与摘录':'查术语、公式、图表、DOI，或输入记得的一句话'
 }
 if(tab==='书架'&&q){
  matches=await call('search',{q,paper:$('scope').value||null,kind:$('kind').value,semantic:$('privacy').value!=='private',privacy:$('privacy').value});
  if(seq!==request)return
 }
 if(tab!=='概念')area.replaceChildren();
 $('status').textContent='';document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab));$('kind').hidden=tab!=='书架';
 document.querySelector('h1').textContent=tab==='书架'?'研究书架':({概念:'概念与用法',笔记:'研究笔记',专题:'我的专题',管理:'本机与备份'})[tab];
 const contains=x=>!q||JSON.stringify(x).toLocaleLowerCase().includes(q.toLocaleLowerCase());
 if(tab==='管理'){
 const {actions}=row(null,'','只在本机保存','阅读记录与恢复','备份包含全库笔记、草稿、进度、专题和概念状态，包括秘文的个人记录。PDF和出版源稿请另行备份档案目录。');
 actions.append(act('立即备份',async()=>{await call('backup');await refresh();toast('已生成本机快照')}));
 if(data.model)actions.append(act('更新非秘语义索引',async()=>{toast('正在本机构建索引…');await call('index');toast('非秘索引已更新')}));
 row(null,'','检索方式','本地全文与短语检索',data.model?'已检测到E5文件，实际查询方式见结果栏。':'未安装E5权重。关键词、定位码和本机短语匹配可用。');
 for(const f of data.backups){const {actions}=row(null,'',Math.ceil(f.bytes/1024)+' KB',f.name);actions.append(act('预览恢复',async()=>{const v=await call('restore',{name:f.name});if(confirm('备份内容 '+JSON.stringify(v.counts)+'\n将首先备份当前记录，再恢复整个快照。请先关闭其他阅读页。')){await call('restore',{name:f.name,apply:true});await refresh()}}))}
 }else if(tab==='概念'){
  if(initial){renderConcepts(initial);return}
  return loadConcepts()
 }else if(tab==='笔记'||tab==='专题'){
 const xs=records(tab==='笔记'?['note','draft','personal','term','highlight']:['topic']).filter(r=>!(r.kind==='personal'&&r.id.startsWith('detail-'))&&contains(r.value)&&(r.kind!=='term'||r.value.memo));
 const visible=xs.filter(r=>!r.deleted),deleted=xs.filter(r=>r.deleted&&r.kind!=='draft');
 if(visible.length)area.append(act('导出当前列表为Markdown',()=>{if(visible.some(r=>label(r.paper).secret)&&!confirm('包含秘文笔记，仍要导出？'))return;download(new Blob([visible.map(r=>'## '+(r.value.topic||r.value.name||label(r.paper).title)+'\n\n'+(r.value.body||r.value.text||r.value.memo||'')+'\n\n'+(r.value.code||r.paper)+' · '+(r.value.anchor||r.id)).join('\n\n')],{type:'text/markdown'}),'PaperStudio-'+tab+'.md')}));
 if(tab==='专题')visible.sort((a,b)=>a.value.topic.localeCompare(b.value.topic));
 visible.forEach(note);if(deleted.length){const trash=el('details','','journal-trash');trash.append(el('summary','回收站 · '+deleted.length));area.append(trash);for(const r of deleted){note(r);trash.append(area.lastElementChild)}}
 }else if(q){
 const results=matches;
 for(const x of ($('kind').value?results.items:entries.hits(results.items,data.papers.filter(allowed),q))){const p=label(x.paper);if(!allowed(p))continue;
 const {actions}=row(p,x.anchor,[x.code,x.kind,x.reason].join('　·　'),x.caption,x.content);actions.append(link(p.id,x.anchor,'查看出处 →'),act('复制定位码',async()=>{await navigator.clipboard.writeText(x.code);toast('已复制')}))}
 $('status').textContent=results.mode+' · '+results.ms+' ms · '+area.children.length+'条'
 }else{
 const last=data.records.find(r=>r.kind==='last'&&!r.deleted&&allowed(label(r.paper)));
 data.papers.filter(allowed).sort((a,b)=>Number(b.id===last?.paper)-Number(a.id===last?.paper)).forEach(paper)
 }
 if(!area.children.length)area.append(el('p',tab==='专题'?'在正文选择文字，点击「专题」即可收录。':tab==='笔记'?'还没有笔记。':'没有符合条件的记录。可缩短关键词或更改筛选条件。'));
 if(!q||tab!=='书架')$('status').textContent=area.querySelectorAll('article').length+' 项'
}
function setCatalog(next,keep=''){
 data=next;paperMap.clear();for(const p of data.papers)paperMap.set(p.id,p);choices();$('scope').replaceChildren(new Option('全部论文',''));
 for(const p of data.papers)$('scope').add(new Option(p.code+' · '+p.title.slice(0,14),p.id));
 $('scope').value=keep||''
}
let directoryVersion=0,notesVersion='',cursor=null;
const cachedViews=new Map();
async function queryNotes(append=false,signal){
 const cycle=++directoryVersion;
 const result=await call('notes',{known:!!data?.papers?.length,offset:append?cursor||0:0,version:append?'':notesVersion,query:$('q').value.trim(),paper:$('scope').value,privacy:$('privacy').value});
 if(cycle!==directoryVersion||signal?.aborted||tab!=='笔记'||result.unchanged)return;
 if(append&&result.records.length===0){cursor=null;return}
 for(const row of result.papers){const p=label(row.id);if(p)p.secret=row.secret}
 if(!data?.papers?.length){setCatalog({papers:result.papers,records:[]})}
 notesVersion=append?'':result.version;cursor=result.next;
 const y=append?scrollY:0;data.records=append?data.records.concat(result.records):result.records;
 await draw();if(cursor!=null)$('rows').append(act('继续加载',()=>queryNotes(true),'next-notes'));
 if(append)scrollTo(0,y)
}
async function refresh(){
 if(tab==='笔记'){notesVersion='';return queryNotes()}
 const cycle=++directoryVersion,next=await call('catalog');
 if(cycle!==directoryVersion)return;
 setCatalog(next,$('scope').value);gloss=null;await draw()
}
if(embedded){
 let visible=false;
 function saveView(){
  if(!visible||!data||!['笔记','概念'].includes(tab))return;
  cachedViews.set(tab,{scroll:scrollY,q:$('q').value,privacy:$('privacy').value,scope:$('scope').value,html:[...$('rows').childNodes],status:$('status').textContent,data,gloss,notesVersion,cursor})
 }
 window.studioWorkspace={
  leave(){saveView();visible=false;leave();++directoryVersion},
  async prepare(target,signal,papers){
   const simple=['笔记','概念'].includes(target),next=simple?{papers,records:[]}:await call('catalog');
   return ()=>{
    if(signal.aborted)return;
    saveView();leave();visible=true;++directoryVersion;tab=target;const prev=cachedViews.get(tab);gloss=prev?.gloss||null;cursor=prev?.cursor??null;notesVersion=prev?.notesVersion||'';
    $('q').value=prev?.q||'';$('kind').value='';$('privacy').value=prev?.privacy||'';
    if(prev)next.records=prev.data.records;setCatalog(next,prev?.scope);
    if(!simple)return draw();
    const terms=target==='概念';document.querySelector('h1').textContent=terms?'概念与用法':'研究笔记';$('kind').hidden=true;faves.hidden=!terms;
    $('q').placeholder=terms?'查概念、别名、定位码或我的理解':'搜索笔记与摘录';$('rows').classList.toggle('concept-list',terms);
    const area=$('rows'),cached=prev?.html?.length&&!prev.html.some(n=>n.dataset?.pending);
    if(cached)area.replaceChildren(...prev.html);
    else{
     const pending=el('p',terms?'正在读取概念…':'正在读取笔记…','workspace-loading');
     pending.dataset.pending='1';pending.setAttribute('role','status');area.replaceChildren(pending);
     notesVersion='';gloss=null
    }
    $('status').textContent=cached?prev.status:'';
    requestAnimationFrame(()=>{if(!signal.aborted&&visible&&tab===target)window.scrollTo(0,prev?.scroll||0)});
    const fetchView=()=>{
     if(terms)termTime=performance.now();
     const result=terms?loadConcepts(gloss?.offset||0):queryNotes(false,signal);
     const cycle=directoryVersion;
     return result.catch(e=>{
      if(signal.aborted||!visible||target!==tab||cycle!==directoryVersion)return;
      const pending=area.querySelector('[data-pending]');
      if(pending){pending.classList.remove('workspace-loading');pending.replaceChildren(act('重新加载',fetchView))}
      toast(e.message)
     })
    };
    void fetchView()
   }
  }
 };
}
const redraw=()=>{if(tab==='笔记'){notesVersion='';return queryNotes().catch(e=>toast(e.message))}return draw().catch(e=>toast(e.message))};
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;$('q').value='';redraw()});
const modal=$('modal'),pdf=$('file'),secret=$('secret'),plain=$('plain-pdf'),doiForm=$('doiForm');
let usingDOI=false,importing=false;
const upload=PaperModes.mount($('upload-mode'),fileReady);
const pdfNote='快速收录只发送题录片段。精读会发送全文和页图，生成封面可能另计费。';
function fileReady(){
 const local=secret.checked||plain.checked,selected=pdf.files[0];
 $('pdf-panel').hidden=usingDOI;doiForm.hidden=!usingDOI;
 $('choose-pdf').setAttribute('aria-pressed',String(!usingDOI));$('choose-doi').setAttribute('aria-pressed',String(usingDOI));
 $('choose-doi').disabled=local||importing;$('choose-pdf').disabled=importing;
 secret.disabled=plain.checked||importing;plain.disabled=secret.checked||importing;
 $('local-info').hidden=!local;
 $('local-info').textContent=secret.checked?'秘文只在本机收录，不调用AI，也不向外部查询DOI。':'按普通文件保存，不进入论文处理队列。';
 upload.box.hidden=local;upload.box.disabled=importing;
 upload.note.textContent=usingDOI?'仅处理导入的摘要和题录。精读生成封面可能另计费。':pdfNote;
 $('upload-filename').textContent=selected?.name||'选择或拖入PDF';$('upload-filename').title=selected?.name||'';
 $('upload-size').textContent=selected?(selected.size/1048576).toFixed(2)+' MB · 点击重新选择':'单个文件，最大250MB';
 $('commit-upload').hidden=usingDOI;$('commit-doi').hidden=!usingDOI;
 $('commit-upload').disabled=importing||usingDOI||!selected||(!local&&!upload.value());
 const hasText=!!($('doi').value.trim()||$('abstract').value.trim());
 $('commit-doi').disabled=importing||!usingDOI||local||!hasText||!upload.value();
 pdf.disabled=importing;for(const input of doiForm.querySelectorAll('input,textarea'))input.disabled=importing;
 modal.querySelector('.x').disabled=importing;modal.setAttribute('aria-busy',String(importing));
 if(!importing){$('message').classList.remove('bad');$('message').textContent=usingDOI&&!hasText?'填写DOI或粘贴摘要':!usingDOI&&!selected?'请选择PDF文件':!local&&!upload.value()?'请选择处理方式':''}
}
function selectSource(doi){
 if(importing||(doi&&(secret.checked||plain.checked)))return;
 if(usingDOI!==doi){usingDOI=doi;upload.reset()}
 fileReady();modal.querySelector('.upload-scroll').scrollTop=0
}
$('import').onclick=()=>{if(!modal.open){modal.returnValue='';selectSource(false);modal.showModal()}};
$('choose-doi').onclick=()=>selectSource(true);$('choose-pdf').onclick=()=>selectSource(false);
modal.querySelector('.x').onclick=()=>{if(!importing)modal.close()};
modal.oncancel=e=>{if(importing)e.preventDefault()};
modal.addEventListener('close',()=>{
 usingDOI=false;importing=false;plain.checked=secret.checked=false;upload.secret(false);upload.reset();
 doiForm.reset();pdf.value='';fileReady();modal.querySelector('.upload-scroll').scrollTop=0
});
plain.onchange=()=>{upload.reset();fileReady()};secret.onchange=()=>{upload.secret(secret.checked);fileReady()};
upload.secret(false);fileReady();doiForm.oninput=fileReady;
$('search').onsubmit=e=>{e.preventDefault();clearTimeout(timer);redraw()};
$('q').oninput=()=>{leave();timer=setTimeout(redraw,180)};
for(const id of ['kind','scope','privacy'])$(id).onchange=redraw;
function choices(){
 $('choices').replaceChildren();
 for(const p of data.papers.filter(x=>x.published&&!x.secret).slice(0,4)){
 const choices=[p.code];
 for(const s of choices)$('choices').append(act(s,()=>{tab='书架';$('q').value=s;$('kind').value='';$('scope').value='';$('privacy').value='';redraw()}))
 }}
addEventListener('keydown',e=>{if(!modal.open&&(e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();$('q').focus();$('q').select()}});
function importError(text){$('message').textContent=text;$('message').classList.add('bad')}
async function ingest(op,arg){
 if(importing)return;
 const restricted=secret.checked,ordinary=plain.checked;
 if(op==='doi'&&(!usingDOI||restricted||ordinary||$('commit-doi').disabled))return;
 if(op==='upload'&&(usingDOI||!arg||$('commit-upload').disabled))return;
 importing=true;fileReady();$('message').classList.remove('bad');$('message').textContent='正在导入…';
 try{
  if(ordinary){
   const item=await PaperModes.uploadFile(arg);modal.close();
   if(embedded)parent.postMessage({type:'open-file',item},location.origin);else location.href='/viewer/file/'+item.id;
   return
  }
  const r=await call(op,arg);modal.close(restricted?'local':r.id?'job:'+r.id:'');
  if(!embedded){gloss=null;tab='书架';$('q').value='';await refresh();toast((r.reused?'已有档案 · ':'已导入 · ')+r.id)}
 }catch(e){importing=false;fileReady();importError(e.message)}
}
pdf.onchange=()=>{
 const f=pdf.files[0];let error='';
 if(f&&(!/\.pdf$/i.test(f.name)||!f.size||f.size>250*1024**2)){pdf.value='';error='请选择有效的PDF文件，大小不超过250MB。'}
 fileReady();if(error)importError(error)
};
$('commit-upload').onclick=()=>ingest('upload',pdf.files[0]);
doiForm.onsubmit=e=>{e.preventDefault();ingest('doi',{mode:upload.value(),story_map:upload.story(),doi:$('doi').value.trim(),title:$('title').value.trim(),text:$('abstract').value.trim()})};
addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()});
addEventListener('drop',e=>{
 if(!e.dataTransfer.files.length)return;e.preventDefault();if(importing)return;
 if(!modal.open)$('import').click();
 if(e.dataTransfer.files.length!==1)return importError('批量导入请使用本机文件与文件夹入口。');
 selectSource(false);pdf.files=e.dataTransfer.files;pdf.onchange()
});
if(location.hash.startsWith('#q='))$('q').value=decodeURIComponent(location.hash.slice(3));
async function pollShelf(){
 let delay=18000;
 try{
  if(embedded||tab!=='书架'||!data||document.hidden||$('q').value.trim()||document.querySelector('dialog[open]')||embedded&&parent.document.getElementById('work')?.hidden)return;
  const cycle=directoryVersion,items=(await call('jobs')).items;
  if(cycle!==directoryVersion||tab!=='书架'||$('q').value.trim())return;
  if(items.some(j=>!label(j.pid)))return await refresh();
  const byId=new Map(items.map(j=>[j.pid,j])),ids=[];
  for(const p of data.papers){const j=byId.get(p.id);if(!j&&!p.job)continue;
   if(!j||!p.job||p.completed!==j.completed||p.job.done!==j.done||p.job.state!==j.state)ids.push(p.id);
   else{p.job=j;entries.sync(p)}
  }
  if(items.some(j=>['running','waiting'].includes(j.state)))delay=2500;
  if(ids.length){
   if(ids.length>500)return await refresh();
   const changes=await call('entries',{action:'cards',ids});
   if(cycle!==directoryVersion||tab!=='书架'||$('q').value.trim()||document.querySelector('dialog[open]'))return;
   for(const fresh of changes.papers){const p=label(fresh.id);Object.assign(p,fresh);
    const old=$('rows').querySelector(`[data-pid="${CSS.escape(p.id)}"]`);if(old){paper(p);old.replaceWith($('rows').lastElementChild)}
   }
  }
 }catch{delay=5000}finally{setTimeout(pollShelf,delay)}
}
setTimeout(pollShelf,2500);
if(!embedded)refresh().catch(e=>toast(e.message));addEventListener('pageshow',e=>{if(e.persisted){gloss=null;refresh()}})
})();
