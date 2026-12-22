(()=>{
'use strict';
const $=id=>document.getElementById(id),node=(tag,text='',cls='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
const icons={settings:'M10 3h4l.5 2 2 1 2-.6 2 3.5-1.6 1.5v3.2l1.6 1.5-2 3.5-2-.6-2 1-.5 2h-4l-.5-2-2-1-2 .6-2-3.5 1.6-1.5v-3.2L3.5 8.9l2-3.5 2 .6 2-1z M15.2 12a3.2 3.2 0 1 1-6.4 0 3.2 3.2 0 1 1 6.4 0',prev:'M15 18l-6-6 6-6',next:'M9 18l6-6-6-6',pause:'M9 5v14M15 5v14',play:'M6 4l13 8-13 8z',down:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',arrow:'M4 12h16m-6-6 6 6-6 6',shelf:'M3 4v16h4V4zm7 0v16h4V4zm7 1 4 14',search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM15 15l6 6',split:'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2Zm7 0v16',swap:'M3 8h17l-4-4m5 12H4l4 4',sync:'M10 14a4 4 0 0 0 6 0l4-4a4 4 0 0 0-6-6l-2 2m2 4a4 4 0 0 0-6 0l-4 4a4 4 0 0 0 6 6l2-2',focus:'M9 4H5Q4 4 4 5v4m11-5h4q1 0 1 1v4M4 15v4q0 1 1 1h4m6 0h4q1 0 1-1v-4',more:'M4 12h.5m7.25 0h.5m7.25 0h.5',minus:'M5 12h14',window:'M6 5h12q1 0 1 1v12q0 1-1 1H6q-1 0-1-1V6q0-1 1-1Z',close:'M6 6l12 12M6 18 18 6',plus:'M4 12h16M12 4v16',sort:'M3 6h13M3 11h10M3 16h6M18 10v10m-3-3 3 3 3-3',book:'M12 6Q8 3 2 4v15q6-1 10 2 4-3 10-2V4q-6-1-10 2Zm0 0v15'};
function icon(id){const s=document.createElementNS('http://www.w3.org/2000/svg','svg');for(const [k,v] of Object.entries({viewBox:'0 0 24 24',width:18,height:18,fill:'none',stroke:'currentColor','stroke-width':id==='more'?3.5:1.7,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'}))s.setAttribute(k,v);const p=document.createElementNS(s.namespaceURI,'path');p.setAttribute('d',icons[id]);s.append(p);return s}
icons.jacket='M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2Z M3 17l6-6 4 4 3-3 5 5 M16 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0Z';
document.querySelectorAll('[data-icon]').forEach(n=>n.prepend(icon(n.dataset.icon)));
const button=(text,fn,sym)=>{const b=node('button',text);b.type='button';if(sym)b.prepend(icon(sym));b.onclick=fn;return b};
const host=window.chrome?.webview,native=m=>host?.postMessage(m);
const api=async(op,data={},binary=false)=>{const r=await fetch('/api/'+op,{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'2'},body:JSON.stringify(data)});if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'本机服务未响应');return binary?r.blob():r.json()};
let catalog=[],records=[],scene='shelf',left=null,right=null,active=null,quiet=false,linked=false,workFrame,sort=0,searchVersion=0,delay,notifyTimer,menuOrigin,ratio=.5,chooser;
const opened=new Map(),stage=$('stage'),divider=$('divider');
const notify=s=>{clearTimeout(notifyTimer);$('toast').textContent=s;$('toast').hidden=false;notifyTimer=setTimeout(()=>$('toast').hidden=true,3300)};
if(host){document.querySelector('.win').hidden=false;document.querySelectorAll('[data-native]').forEach(b=>b.onclick=()=>native(b.dataset.native));host.addEventListener('message',e=>{if(typeof e.data==='string'&&e.data.startsWith('open:'))route(e.data.slice(5))})}
const paper=id=>catalog.find(p=>p.id===id),last=id=>records.find(r=>r.paper===id&&r.kind==='last'&&!r.deleted),tag=s=>String(s||'').replace(/^u(\d+)$/,(_,i)=>'§'+String(+i+1).padStart(3,'0')).replace(/^f(\d+)$/,'图$1').replace(/^t(\d+)$/,'表$1'),code=p=>p.secret?'秘 · '+p.code:p.code;
const text=v=>String(v??'').trim(),keyText=v=>text(v).replace(/\s+/g,' ').toLowerCase();
const title=p=>text(p.title)||text(p.en)||p.id,anchorFor=p=>{
 const record=ReadingState36.get(p.id,p.published?'html':'pdf');if(record?.anchor)return record.anchor;
 const mark=organizer.position(p)?.anchor||'';
 if(!p.published)return mark.startsWith('page=')?mark:'';
 // A PDF bookmark is not an instruction to bypass a newly published reader.
 return [mark,loadPos(p.id)?.anchor,last(p.id)?.value?.anchor].find(k=>k&&!k.startsWith('page='))||''
};
const uniqueMeta=values=>[...new Map(values.map(text).filter(v=>v&&v!=='0').map(v=>[keyText(v),v])).values()].join('　·　');
const countLabel=(v,unit)=>Number(v)>0?`${v}${unit}`:'';
function shelfImage(p,format='thumb'){
 const img=node('img');img.alt='';img.draggable=false;img.decoding='async';
 img.dataset.jacket=p.id;img.dataset.format=format;
 if(format==='thumb'){img.loading='lazy';img.width=192;img.height=256}else img.fetchPriority='high';
 img.onload=()=>{img.hidden=false};img.onerror=()=>{img.hidden=true};
 setImage(img,p);return img
}
function jacketBase(el,p){
 // A deterministic local fallback also keeps restricted papers entirely off the image route.
 let hash=2166136261;
 for(const c of p.id)hash=Math.imul(hash^c.charCodeAt(0),16777619);
 el.style.setProperty('--cover-hue',String((hash>>>0)%360));
 el.style.setProperty('--cover-x',(hash>>>8)%101+'%')
}
function setImage(img,p){
 // Retain the previous image until the browser has decoded the new edition.
 let url='';
 if(!p.secret&&window.Jackets?.url){
  try{url=window.Jackets.url(p,img.dataset.format)}catch{}
 }
 if(!url){img.hidden=true;img.removeAttribute('src');return}
 if(img.getAttribute('src')!==url){img.hidden=false;img.src=url}
}
function jacketState(p){
 const state=node('span','','cover-status');state.dataset.jacketStatus=p.id;
 state.setAttribute('role','status');updateState(state,p);return state
}
function updateState(el,p){
 const state=p.secret?'idle':p.jacket?.state;
 const label=({waiting:'封面待生成',drawing:'正在绘制封面'})[state]||'';
 el.hidden=!label;el.dataset.state=state||'idle';el.textContent=label
}
window.studioJacketPaper=paper;
window.updateStudioJacket=(pid,jacket)=>{
 const p=paper(pid);if(!p||p.secret)return;
 p.jacket=jacket;
 const id=CSS.escape(pid);
 for(const img of document.querySelectorAll(`:is(#feature,#list,#matches) img[data-jacket="${id}"]`))setImage(img,p);
 for(const el of document.querySelectorAll(`#shelf [data-jacket-status="${id}"]`))updateState(el,p)
};
function sceneTo(v){if(scene!==v&&scene==='read')remember();if(v!=='work'){cancelSwitch();workFrame?.contentWindow?.studioWorkspace?.leave?.()}scene=v;$('lab').hidden=v!=='知识库';$('shelf').hidden=v!=='shelf';stage.hidden=v!=='read';$('work').hidden=v!=='work';$('home').hidden=v!=='read';$('nav').hidden=v==='read';$('tabs').hidden=v!=='read';$('swap').hidden=v!=='read'||!right;$('linkscroll').hidden=v!=='read'||!right;$('focus').hidden=v!=='read';$('compare').hidden=v==='知识库';document.querySelectorAll('[data-section]').forEach(b=>b.classList.toggle('on',b.dataset.section===(v==='shelf'?'书架':v==='work'?workTab:v)));closeMenu();window.Learning36?.scene(v,workTab,active)}
let catalogEpoch=0;
async function refresh(){const epoch=++catalogEpoch,data=await api('catalog',{desk:true});if(epoch!==catalogEpoch)return;
 if(data.offline){Flow36.offline(data.papers,notify);return}ReadingState36.bind(data.papers);
 const previous=new Map(catalog.map(p=>[p.id,p]));catalog=data.papers.map(p=>Object.assign(previous.get(p.id)||{},p));records=data.records;for(const p of catalog)if(p.jacket)window.Jackets?.watch(p.id,p.jacket);await organizer.load();for(const t of opened.values()){const p=paper(t.paper.id);if(p)t.paper=p}if(scene==='shelf')list()}
function recent(a,b){
 // A cursor may be saved by a hidden pane long after another document opened.
 const x=ReadingState36.lastOpen(a),y=ReadingState36.lastOpen(b);
 if(x||y)return y-x;
 return (organizer.position(b)?.time||last(b.id)?.time||0)-(organizer.position(a)?.time||last(a.id)?.time||0)
}
const ordered=()=>[...catalog].sort((a,b)=>sort===1?(+b.year||0)-(+a.year||0):sort===2?title(a).localeCompare(title(b),'zh'):recent(a,b));
function hero(p){
 const a=node('article','','hero'),anchor=anchorFor(p);
 const small=node('small',uniqueMeta([code(p),tag(anchor)]));small.prepend(icon('book'));organizer.decorateColors(small,p.id);
 const actions=node('div','','hero-actions');
 actions.append(button(anchor?'继续阅读':p.published?'打开研读':'打开原文',()=>read(p,anchorFor(p)),'arrow'));
 if(p.published&&catalog.some(x=>x.published&&x.id!==p.id))actions.append(button('并排对读',()=>pick(p),'split'));
 const heading=title(p),summary=[p.lead,p.en].map(text).find(v=>v&&keyText(v)!==keyText(heading));
 jacketBase($('feature'),p);a.append(shelfImage(p,'wide'),small,node('h2',heading));
 if(summary)a.append(node('p',summary));
 a.append(actions);$('feature').append(a)
}
const infoLine=p=>uniqueMeta([code(p),p.year,p.journal,p.source_type==='abstract'?'摘要':countLabel(p.pages,'页'),p.published||p.completed?entries.caption(p):'',countLabel(p.terms,'个概念'),countLabel(p.slides,'页课件')]);
function row(p,hit){
 const el=node('article','','row'),book=node('div','','book'),desc=node('div','','desc'),actions=node('div','','buttons');
 jacketBase(book,p);book.append(shelfImage(p));book.title='单击选择论文，按 1–9 标记颜色';book.setAttribute('aria-hidden','true');
 const hitCode=text(hit?.code),hasPrefix=hitCode===p.code||hitCode.startsWith(p.code+'-'),overview=hit?.kind==='导读';
 const heading=text(hit?.caption)||title(p);
 let excerpt=text(hit?.content)||text(p.en);
 // The overview projection concatenates English title, authors, year and abstract.
 // Strip a repeated leading title only for that projection, never from a quotation.
 if(overview&&excerpt.startsWith(heading+' ')){
  excerpt=excerpt.slice(heading.length).trim();
  if(excerpt===text(p.year))excerpt=''
 }
 const values=hit?[hasPrefix&&p.secret?'秘 · '+hitCode:hitCode,hit.kind,hasPrefix?'':code(p),overview&&!excerpt.includes(text(p.year))?p.year:'']:
  [];
 const meta=node('small'),line=node('span',hit?uniqueMeta(values):infoLine(p));meta.append(line,jacketState(p));
 const open=button(heading,()=>read(p,hit?.anchor||anchorFor(p)));open.className='title';desc.append(meta,open);
 const subtitle=node('p',excerpt);subtitle.hidden=!excerpt||keyText(excerpt)===keyText(heading);desc.append(subtitle);
 const enter=button('',()=>read(p,hit?.anchor||anchorFor(p))),compare=button('对读',()=>pick(p,hit?.anchor||''),'split');
 const info=button('条目',()=>entries.open(p));info.title='文献信息与附件';info.setAttribute('aria-label','文献信息与附件 · '+p.code);
 actions.append(enter,compare,info);
 el.updateEntry=()=>{
  if(!hit){line.textContent=infoLine(p);open.textContent=title(p);subtitle.textContent=p.en||'';subtitle.hidden=!p.en||keyText(p.en)===keyText(title(p));
   el.setAttribute('aria-label',title(p)+'，空格选择，数字1至9标记颜色，回车打开');const check=el.querySelector('.org-check');if(check)check.setAttribute('aria-label','选择 '+title(p))}
  enter.textContent=hit?'查看出处':anchorFor(p)?'续读':p.published?'读精读稿':p.has_pdf?'读原文':'读摘要';
  compare.hidden=!p.published||!multi;el.updateReadingMark?.()
 };el.updateEntry();if(!hit)desc.append(entries.progress(p));
 const m=button('',()=>paperMenu(m,p),'more');setupMenuButton(m);m.title='论文操作';m.setAttribute('aria-label','论文操作 · '+(p.code||title(p)));
 actions.append(m);el.append(book,desc,actions);organizer.decorate(el,p,desc);$('list').append(el)
}
let multi=false;
async function list(){
 closeMenu();const seq=++searchVersion,q=$('q').value.trim();multi=catalog.filter(p=>p.published).length>1;
 $('sort').hidden=!!q||organizer.files;$('subtitle').textContent=q?'检索结果':organizer.files?'资料':'论文';
 const empty=q?'没有匹配项。换个关键词试试。':organizer.general?'从右上角导入资料，或拖入文件。':'这里还没有内容。';
 try{
  if(organizer.files){const items=await organizer.documents(q);if(seq!==searchVersion)return;$('feature').replaceChildren();organizer.paint(items,organizer.docRow,empty);return}
  if(!q){const items=ordered().filter(p=>organizer.allowed(p));$('feature').replaceChildren();const p=!sort&&ReadingState36.lastOpen(items[0])?items[0]:items.find(p=>p.published&&anchorFor(p));if(p&&organizer.general)hero(p);organizer.paint(items,p=>row(p),empty);return}
  $('count').textContent='正在查找…';const result=await api('search',{q});if(seq!==searchVersion)return;
  $('feature').replaceChildren();const hits=entries.hits(result.items,catalog,q).filter(r=>paper(r.paper)&&organizer.allowed(paper(r.paper)));organizer.paint(hits,h=>row(paper(h.paper),h),empty)
 }catch(e){if(seq===searchVersion)notify(e.message)}
}
function route(href){const u=new URL(href,location.origin);if(u.origin!==location.origin)return false;let m=u.pathname.match(/^\/library\/([a-z0-9_-]+)\/published\/reader\.html$/);if(m&&paper(m[1])){read(paper(m[1]),decodeURIComponent(u.hash.slice(1)));return true}m=u.pathname.match(/^\/source\/([a-z0-9_-]+)$/);if(m&&paper(m[1])){read(paper(m[1]),u.hash.slice(1),true);return true}if(u.pathname==='/'){if(u.hash.startsWith('#q='))$('q').value=decodeURIComponent(u.hash.slice(3));showShelf();return true}return false}
function intercept(d){Learning36.attach(d);d.addEventListener('keydown',StudioSettings.hotkey);d.addEventListener('pointerdown',()=>closeMenu(),true);d.addEventListener('scroll',()=>closeMenu(),true);d.addEventListener('keydown',e=>{if(e.key==='Escape'&&!floating.hidden){e.preventDefault();e.stopImmediatePropagation();closeMenu(true)}},true);d.addEventListener('click',e=>{const b=e.target.closest('#notesBtn,#navBtn,#glossary');if(b&&d.documentElement.clientWidth<=1040){e.preventDefault();e.stopImmediatePropagation();if(b.id==='navBtn'){d.getElementById('drawer')?.showModal();return}const m=d.querySelector('.margin');if(m){const on=!m.classList.contains('floatOpen');m.classList.toggle('floatOpen',on);m.dataset.studioOpen=on?'1':'0'}return}},true);d.addEventListener('click',e=>{const a=e.target.closest('a[href]');if(!a||a.hasAttribute('download')||a.getAttribute('href').startsWith('#'))return;if(route(a.href)){e.preventDefault();e.stopImmediatePropagation()}},true);d.addEventListener('keydown',shortcut,true)}
let workReady=null,workRequest=null,workTab='';
function cancelSwitch(){
 workRequest?.abort();workRequest=null;$('nav').removeAttribute('aria-busy')
}
function workspaceFrame(){
 if(workReady)return workReady;
 const f=node('iframe');workFrame=f;f.title='研究资料';
 workReady=new Promise((resolve,reject)=>{
  f.onload=()=>{
   const d=f.contentDocument,api=f.contentWindow?.studioWorkspace;
   if(!d||!api){reject(Error('研读界面未加载，请重试。'));return}
   intercept(d);StudioSettings.fit(d);resolve(api)
  };
  f.onerror=()=>reject(Error('研读界面未加载，请重试。'));
  f.src='/?view=desk';$('work').replaceChildren(f)
 }).catch(e=>{workReady=null;f.remove();throw e});
 return workReady
}
async function workspace(tab,op){
 closeMenu();cancelSwitch();
 if(tab==='知识库'){
  if(scene==='read')remember();sceneTo('知识库');await lab.open();return
 }
 if(scene==='work'&&workTab===tab&&!op)return;
 const ctl=workRequest=new AbortController();
 // Keep the current surface visible until the embedded view has committed
 // its own title, controls and content. Never expose the iframe's initial page.
 const {signal}=ctl;
 $('nav').setAttribute('aria-busy','true');
 const timeout=setTimeout(()=>{if(workRequest===ctl){cancelSwitch();notify('读取时间较长，请重试。')}},30000);
 try{
  const api=await workspaceFrame();
  if(signal.aborted)return;
  if(op==='import'){
   // Keep the current desk behind the dialog. No second, differently laid out shelf.
   const d=workFrame.contentDocument,modal=d.getElementById('modal'),work=$('work');
   if(modal.open)return;
   const wasHidden=work.hidden,previous=document.activeElement,returnFocus=previous===document.body?$('import'):previous;
   const covered=Array.from(document.body.children).filter(el=>el!==work&&!el.inert&&!el.hidden&&!el.matches('script,link,dialog'));
   covered.forEach(el=>el.inert=true);
   work.hidden=false;work.classList.add('direct-import');d.documentElement.classList.add('import-only');
   modal.addEventListener('close',async()=>{
    const id=modal.returnValue.startsWith('job:')?modal.returnValue.slice(4):'';
    work.hidden=wasHidden;work.classList.remove('direct-import');d.documentElement.classList.remove('import-only');
    covered.forEach(el=>el.inert=false);if(returnFocus?.isConnected)returnFocus.focus({preventScroll:true});
    try{
     if(!modal.returnValue)return;
     await refresh();
     if(id&&paper(id)&&!paper(id).secret&&!document.querySelector('dialog[open]'))await openJobs();
     else if(modal.returnValue==='local')notify('秘文已在本机收录。')
    }catch(err){notify(err.message)}
   },{once:true});
   d.getElementById('import').click();return
  }
  const commit=await api.prepare(tab,signal,catalog.map(({id,code,title,en,secret,published,source_type,pages})=>({id,code,title,en,secret,published,source_type,pages})));
  if(signal.aborted)return;
  if(scene==='read')remember();
  await commit();
  if(signal.aborted)return;
  workTab=tab;workFrame.title=tab;
  sceneTo('work');
 }catch(e){if(!signal.aborted)notify(e.message||'读取失败，请重试。')}
 finally{clearTimeout(timeout);if(workRequest===ctl){workRequest=null;$('nav').removeAttribute('aria-busy')}}
}
function getFrame(p,anchor='',raw=false){let t=opened.get(p.id);if(!t){t={paper:p,anchor:'',raw:false,pos:loadPos(p.id),cursor:'',f:null,quiet:false,generation:0};opened.set(p.id,t)}t.paper=p;if(anchor){t.anchor=anchor;t.pos={...t.pos,anchor,offset:65}}if(raw)t.raw=true;const f=node('iframe');t.f=f;const seq=++t.generation;f.title=p.code+' · '+title(p);t.raw=raw||t.raw||!p.published;f.src=(t.raw?(p.source_type==='pdf'?'/viewer/paper/':'/source/')+p.id:'/library/'+p.id+'/published/reader.html')+(t.pos.anchor&&t.raw===t.pos.anchor.startsWith('page=')?'#'+encodeURIComponent(t.pos.anchor).replace('%3D','='):'');f.addEventListener('load',()=>{if(t.f!==f||t.generation!==seq)return;const d=f.contentDocument;if(!d?.body)return;if(f.src.includes('/viewer/')){intercept(d);return}window.StudioSettings?.fit(d);const css=d.createElement('link');css.rel='stylesheet';css.href='/static/pane.css';d.head.append(css);d.body.classList.toggle('quiet',!!t.quiet);intercept(d);d.addEventListener('pointerdown',()=>{if(active!==p.id&&scene==='read'){active=p.id;for(const pane of stage.querySelectorAll('.pane'))pane.classList.toggle('current',pane.dataset.id===active);tabs()}},true);applyResponsive(d,innerWidth/(right?2:1));observeRead(t);restore(t);const w=f.contentWindow;let clock,syncing=false;w.addEventListener('scroll',()=>{if(w.scrollY>4){clearTimeout(clock);clock=setTimeout(()=>saveCursor(t),180)}if(linked&&right&&!syncing){const other=opened.get(p.id===left.id?right.id:left.id);if(other?.f?.contentWindow&&other.f.contentDocument){syncing=true;other.f.contentWindow.scrollTo({top:w.scrollY/Math.max(1,d.documentElement.scrollHeight-w.innerHeight)*Math.max(0,other.f.contentDocument.documentElement.scrollHeight-other.f.contentWindow.innerHeight),behavior:'auto'});requestAnimationFrame(()=>syncing=false)}}},{passive:true});w.addEventListener('resize',()=>requestAnimationFrame(()=>restore(t)));if(active===p.id)cursor(p,d.querySelector('.pair.selected')?.id||t.anchor||t.pos.anchor)});return f}
function saveCursor(t){const w=t.f?.contentWindow,d=t.f?.contentDocument;if(!w||!d||d.documentElement.dataset.studyLayout)return;const el=d.elementFromPoint(Math.min(d.documentElement.clientWidth/2,w.innerWidth-2),62)?.closest('.pair,.plate,.tablebox,.bib')||d.querySelector('.pair');if(!el)return;const r=el.getBoundingClientRect();t.pos={anchor:el.id,offset:Math.round(r.top),percent:w.scrollY/Math.max(1,d.documentElement.scrollHeight-w.innerHeight)};t.cursor=el.id;savePos(t.paper.id,t.pos);if(active===t.paper.id)cursor(t.paper,el.id)}
function loadPos(id){const mark=ReadingState36.get(id,'html')||organizer.position({id});if(mark?.format==='html'&&mark.anchor)return mark;return {anchor:'',offset:0,percent:0}}
function savePos(id,p){if(!p?.anchor||p.anchor.startsWith('page='))return;ReadingState36.save(id,'html',p);organizer.mark(id,p)}
function remember(){ReadingState36.capture().catch(()=>{});for(const t of opened.values())if(t.f?.getClientRects().length)saveCursor(t)}
function restore(t){const f=t.f;if(!f?.contentWindow)return;requestAnimationFrame(()=>requestAnimationFrame(()=>{if(f!==t.f)return;const d=f.contentDocument,w=f.contentWindow;if(!d)return;const pos=t.pos||{};if(pos.anchor){const el=d.getElementById(pos.anchor)||d.querySelector('.pair');if(el){w.scrollBy({top:el.getBoundingClientRect().top-(pos.offset??65),behavior:'auto'});return}}if(pos.percent)w.scrollTo({top:pos.percent*Math.max(0,d.documentElement.scrollHeight-w.innerHeight),behavior:'auto'})}))}
function pane(p,side){if(!p)return;let el=stage.querySelector('.pane.'+side);if(!el){el=node('div','','pane '+side);stage.append(el)}if(el.dataset.id!==p.id)el.replaceChildren();el.dataset.id=p.id;if(!el.firstElementChild)el.append(opened.get(p.id)?.f||getFrame(p));el.classList.toggle('current',active===p.id)}
function render(){if(!left){sceneTo('shelf');return}const oldL=stage.querySelector('.side-left'),oldR=stage.querySelector('.side-right');if(oldL&&oldL.dataset.id!==left.id)oldL.remove();if(oldR&&(!right||oldR.dataset.id!==right.id))oldR.remove();pane(left,'side-left');pane(right,'side-right');stage.classList.toggle('paired',!!right);divider.hidden=!right;if(right){ratio=Math.max(.25,Math.min(.75,ratio));layoutWidth()}else{const p=stage.querySelector('.side-left');p.style.left='0';p.style.width='100%'}tabs();sceneTo('read')}
function tabs(){const row=$('tabs');row.replaceChildren();for(const [p,side] of [[left,'left'],[right,'right']])if(p){const it=node('div','','tab'+(p.id===active?' active':'')+(side==='right'?' paired':''));it.dataset.id=p.id;it.title=p.title;const b=button(p.code,()=>activate(p.id));b.append(node('span',opened.get(p.id)?.pos.anchor?' · '+tag(opened.get(p.id).pos.anchor):'' ,'pointer'));const c=button('×',()=>removePane(p.id));c.setAttribute('aria-label','关闭 '+p.code);it.append(b,c);row.append(it)}$('swap').hidden=!right;$('linkscroll').hidden=!right;$('compare').setAttribute('aria-pressed',String(!!right));$('compare').lastChild.textContent=right?'单篇':'对读';$('compare').title=right?'收起另一侧 · Ctrl+Shift+D':'并排对读 · Ctrl+Shift+D';$('focus').setAttribute('aria-pressed',String(!!opened.get(active)?.quiet))}
function activate(id){if(!opened.has(id))return;if(active!==id)ReadingState36.opened(id);active=id;render();restore(opened.get(id))}
function read(p,k='',raw=false){if(!p)return;p=paper(p.id)||p;ReadingState36.opened(p.id,'paper',p.source_sha256);raw=raw||!p.published||k.startsWith('page=');if(scene==='read')remember();let t=opened.get(p.id);if(!t){t={paper:p,anchor:'',raw:false,pos:loadPos(p.id),cursor:'',f:null,quiet:false,generation:0};opened.set(p.id,t)}t.paper=p;if(left?.id===p.id)left=p;if(right?.id===p.id)right=p;if(!k&&t.raw!==raw){t.pos=raw?{anchor:'',offset:0,percent:0}:loadPos(p.id);t.anchor=t.pos.anchor}if(k){t.anchor=k;const saved=ReadingState36.get(p.id,raw?'pdf':'html')||organizer.position(p);t.pos=saved?.anchor===k&&Number.isFinite(saved.offset)?{...saved}:t.pos.anchor===k?t.pos:{...t.pos,anchor:k,offset:65}}if(!!t.raw!==raw){t.raw=raw;t.f=null;for(const pane of stage.querySelectorAll('.pane'))if(pane.dataset.id===p.id)pane.replaceChildren()}if(right?.id===p.id){active=p.id;sceneTo('read');render();restore(t);return}if(!left||(!right&&left.id!==p.id)){left=p;right=null}else if(right&&left.id!==p.id&&right.id!==p.id)left=p;active=p.id;sceneTo('read');render();if(k&&t.f?.contentDocument?.getElementById(k))restore(t)}
function pair(a,b,k=''){if(!a||!b||a.id===b.id)return;ReadingState36.opened(a.id);ReadingState36.opened(b.id);for(const p of [a,b]){const t=opened.get(p.id);if(t?.raw&&p.published){t.f=null;t.raw=false;t.pos=loadPos(p.id);for(const el of stage.querySelectorAll('.pane'))if(el.dataset.id===p.id)el.replaceChildren()}}for(const p of [a,b])if(!opened.has(p.id))opened.set(p.id,{paper:p,anchor:'',raw:false,pos:loadPos(p.id),cursor:'',f:null,quiet:false,generation:0});if(k){const t=opened.get(a.id);if(t.pos.anchor!==k)t.pos={...t.pos,anchor:k,offset:65}}left=a;right=b;active=a.id;sceneTo('read');render()}
function removePane(id){remember();if(left?.id===id&&right){opened.delete(id);stage.querySelector('.side-left')?.remove();stage.querySelector('.side-right')?.classList.replace('side-right','side-left');left=right;right=null;active=left.id;render();return}if(right?.id===id){opened.delete(id);right=null;active=left.id;render();return}if(left?.id===id){opened.delete(id);left=right=null;stage.querySelector('.side-left')?.remove();showShelf();return}}
function showShelf(reset=false){
 const alreadyHome=scene==='shelf';
 if(scene==='read')remember();
 sceneTo('shelf');
 if(Flow36.isOffline)return;
 const cleared=reset&&$('q').value;if(cleared)$('q').value='';
 if(cleared||!alreadyHome&&!sort&&!organizer.files&&!$('q').value.trim()){
  list();if(!sort)$('shelf-inner').scrollTop=0;return
 }
 if(!alreadyHome){for(const row of $('list').querySelectorAll('[data-pid]'))row.updateEntry?.();if(organizer.files)organizer.load().then(list).catch(e=>notify(e.message))}
}
function toggleSplit(){if(scene!=='read'){pick(ordered().find(x=>x.published));return}if(right){removePane(active===left.id?right.id:left.id);return}pick(paper(active)||left,opened.get(active)?.pos.anchor||'')}
function swap(){
 if(!right)return;
 remember();
 const a=stage.querySelector('.side-left'),b=stage.querySelector('.side-right');
 [left,right]=[right,left];
 a.classList.replace('side-left','side-right');b.classList.replace('side-right','side-left');
 b.style.left='0';active=left.id;
 render();
 if(document.documentElement.dataset.motion!=='reduce'&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
  for(const [panel,sign] of [[a,-1],[b,1]])panel.animate([{opacity:.65,transform:'translateX('+sign*13+'px)'},{opacity:1,transform:'none'}],{duration:200,easing:'ease-out'})
 }
}
function quietToggle(){const t=opened.get(active);if(!t)return;t.quiet=!t.quiet;try{localStorage.setItem('paperstudio.deskmode.'+t.paper.id,t.quiet?'quiet':'normal')}catch{}t.f?.contentDocument?.body.classList.toggle('quiet',t.quiet);tabs()}
function cursor(p,k){const e=document.querySelector('.tab[data-id="'+CSS.escape(p.id)+'"] .pointer');if(e)e.textContent=k?' · '+tag(k):''}
function applyResponsive(d,w){d.documentElement.classList.toggle('desk-compact',w<1040);if(w<1040)d.querySelectorAll('.margin').forEach(m=>m.classList.toggle('floatOpen',m.dataset.studioOpen==='1'))}
function observeRead(t){const d=t.f?.contentDocument;if(!d)return;d.querySelectorAll('#notesBtn,#navBtn,#glossary').forEach(b=>{if(b.dataset.deskBound)return;b.dataset.deskBound='1';b.addEventListener('click',()=>{if(d.documentElement.clientWidth>1040)return;const m=d.querySelector('.margin');if(m){const show=!m.classList.contains('floatOpen');m.classList.toggle('floatOpen',show);m.dataset.studioOpen=show?'1':'0'}})})}
async function download(p,format){if(p.secret&&!confirm('文件将包含秘文。确认导出供离线使用？'))return;const blob=await api('export',{paper:p.id,format,confirm:p.secret},true),a=node('a');a.href=URL.createObjectURL(blob);a.download=(p.secret?'秘_':'')+p.id+'.'+format;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),45000)}
let dismissal=0,menuByKeys=false,menuRect;
const floating=$('menu');
function closeMenu(returnFocus=false){
 clearTimeout(dismissal);
 if(floating.hidden)return;
 floating.hidden=true;const previous=menuOrigin;menuOrigin=null;
 previous?.setAttribute('aria-expanded','false');
 if(returnFocus&&previous?.isConnected)previous.focus({preventScroll:true})
}
function unhover(e){
 if(floating.hidden||menuByKeys||e.pointerType!=='mouse')return;
 clearTimeout(dismissal);
 dismissal=setTimeout(()=>{if(!floating.matches(':hover')&&!menuOrigin?.matches(':hover'))closeMenu()},220)
}
function setupMenuButton(b){
 b.setAttribute('aria-controls','menu');b.setAttribute('aria-haspopup','menu');b.setAttribute('aria-expanded','false');
 b.addEventListener('pointerleave',e=>{if(b===menuOrigin)unhover(e)});
 b.addEventListener('pointerenter',()=>{if(b===menuOrigin)clearTimeout(dismissal)});
 b.addEventListener('keydown',e=>{if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(b!==menuOrigin)b.click();(e.key==='ArrowUp'?floating.lastElementChild:floating.firstElementChild)?.focus({preventScroll:true});menuByKeys=true}})
}
function menu(b,items){
 const same=b===menuOrigin&&!floating.hidden;closeMenu();if(same)return;
 menuOrigin=b;menuByKeys=b.matches(':focus-visible');b.setAttribute('aria-expanded','true');
 floating.setAttribute('role','menu');floating.setAttribute('aria-label',b.getAttribute('aria-label')||'更多操作');
 floating.replaceChildren();
 for(const [n,i,f] of items.filter(Boolean)){
  const item=button(n,async()=>{closeMenu(true);try{await f()}catch(e){notify(e.message)}},i);
  item.setAttribute('role','menuitem');item.tabIndex=-1;floating.append(item)
 }
 floating.hidden=false;const r=b.getBoundingClientRect(),w=floating.offsetWidth,h=floating.offsetHeight;
 menuRect=r;
 const above=r.bottom+6+h>innerHeight-8&&r.top>h+8;
 floating.style.left=Math.max(8,Math.min(innerWidth-w-8,r.right-w))+'px';
 floating.style.top=Math.max(8,Math.min(innerHeight-8-h,above?r.top-h-6:r.bottom+6))+'px';
 floating.style.transformOrigin=above?'bottom right':'top right';
 if(menuByKeys)floating.firstChild.focus({preventScroll:true})
}
setupMenuButton($('more'));
floating.addEventListener('pointerenter',e=>{clearTimeout(dismissal);if(e.pointerType==='mouse')menuByKeys=false});
floating.addEventListener('pointerleave',unhover);
document.addEventListener('pointerdown',e=>{if(!floating.contains(e.target)&&!menuOrigin?.contains(e.target))closeMenu()},true);
document.addEventListener('focusin',e=>{if(!floating.contains(e.target)&&!menuOrigin?.contains(e.target))closeMenu()},true);
document.addEventListener('keydown',e=>{
 if(floating.hidden)return;
 if(e.key==='Tab'){closeMenu(true);return}
 if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();closeMenu(true);return}
 const items=Array.from(floating.children),index=items.indexOf(document.activeElement);
 const next={ArrowDown:(index+1)%items.length,ArrowUp:index<=0?items.length-1:index-1,Home:0,End:items.length-1}[e.key];
 if(typeof next==='number'){e.preventDefault();e.stopImmediatePropagation();menuByKeys=true;items[next].focus({preventScroll:true})}
},true);
document.addEventListener('scroll',e=>{
 if(!menuOrigin||e.target===floating)return;
 // Ignore delayed scroll notifications from revealing the action button itself.
 const r=menuOrigin.getBoundingClientRect();if(!menuOrigin.isConnected||Math.abs(r.top-menuRect.top)>1||Math.abs(r.left-menuRect.left)>1)closeMenu()
},true);
addEventListener('blur',()=>closeMenu());addEventListener('resize',()=>closeMenu());
document.addEventListener('visibilitychange',()=>closeMenu());
document.addEventListener('pointerdown',e=>{const dlg=e.target;if(!dlg.matches('dialog[open]')||!['jobs','pick','report'].includes(dlg.id))return;
 const r=dlg.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dlg.close()
});
function paperMenu(b,p){menu(b,[['文献信息与附件','book',()=>entries.open(p)],p.job?.report&&!p.published&&['查看研读稿','book',()=>openJobs.report(p)],['打开原件','book',()=>read(p,'',true)],['加入文件夹','plus',()=>organizer.assign([p.id])],!p.secret&&window.Jackets?.open&&['更换封面','jacket',()=>window.Jackets.open(p.id)],!p.secret&&p.completed&&['论文脉络图','split',()=>PaperAtlas.open({paper:p.id,build:true,anchor:anchorFor(p),navigate:(id,k)=>read(paper(id),k)})],!p.secret&&['处理方式','plus',()=>openJobs(p)],p.published&&['导出HTML','down',()=>download(p,'html')],p.published&&p.slides&&['导出PowerPoint','down',()=>download(p,'pptx')],['档案与密级管理','book',()=>workspace('书架')]])}
function pick(base,k=''){const available=catalog.filter(p=>p.published);if(!base||!base.published)base=available[0];if(!base||available.length<2){notify('请先准备两篇已发布的论文。');return}chooser={base,k};$('filter').value='';$('pick').querySelector('h2').textContent='与 '+base.code+' 对读';matches();$('pick').showModal();$('filter').focus()}
function matches(){
 const q=keyText($('filter').value),box=$('matches');box.replaceChildren();
 for(const p of ordered().filter(p=>p.published&&p.id!==chooser.base.id&&keyText([p.code,p.title,p.en].join(' ')).includes(q))){
  const b=button('',()=>{$('pick').close();pair(chooser.base,p,chooser.k)});
  const cover=node('span','','match-cover'),info=node('span','','match-text'),meta=node('small',uniqueMeta([code(p),p.year]));
  jacketBase(cover,p);cover.append(shelfImage(p));organizer.decorateColors(meta,p.id);
  info.append(meta,node('span',title(p)));b.append(cover,info);box.append(b)
 }
 if(!box.children.length)box.append(node('p','没有符合条件的论文','empty'))
}
function layoutWidth(){if(!right)return;const l=stage.querySelector('.side-left'),r=stage.querySelector('.side-right');if(!l||!r)return;const w=stage.clientWidth,x=w*ratio;l.style.width=x+'px';r.style.left=x+'px';r.style.width=(w-x)+'px';divider.style.left=x+'px';divider.setAttribute('aria-valuenow',String(Math.round(ratio*100)));for(const t of opened.values())if(t.f?.contentDocument)applyResponsive(t.f.contentDocument,t.paper.id===left.id?w*ratio:w*(1-ratio))}
function connectDivider(){let start=0,base=.5;divider.addEventListener('pointerdown',e=>{start=e.clientX;base=ratio;divider.setPointerCapture(e.pointerId);document.body.classList.add('drag')});divider.addEventListener('pointermove',e=>{if(!divider.hasPointerCapture(e.pointerId))return;ratio=Math.max(.25,Math.min(.75,base+(e.clientX-start)/Math.max(1,stage.clientWidth)));layoutWidth()});const stop=e=>{if(divider.hasPointerCapture(e.pointerId)){divider.releasePointerCapture(e.pointerId);document.body.classList.remove('drag');ReadingState36.pref('compare',ratio);for(const t of opened.values())restore(t)}};divider.addEventListener('pointerup',stop);divider.addEventListener('pointercancel',stop);divider.addEventListener('dblclick',()=>{ratio=.5;ReadingState36.pref('compare',ratio);layoutWidth()});divider.addEventListener('keydown',e=>{if(e.key==='ArrowLeft')ratio=Math.max(.25,ratio-.03);else if(e.key==='ArrowRight')ratio=Math.min(.75,ratio+.03);else if(e.key==='Home')ratio=.5;else return;e.preventDefault();ReadingState36.pref('compare',ratio);layoutWidth()})}
function shortcut(e){if($('work').classList.contains('direct-import'))return;if(e.key==='F11'){if(host){e.preventDefault();if(!e.repeat)native('full')}return}if(document.querySelector('dialog[open]'))return;if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='d'){e.preventDefault();toggleSplit()}if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='x'){e.preventDefault();swap()}if((e.ctrlKey||e.metaKey)&&e.shiftKey&&e.key.toLowerCase()==='f'){e.preventDefault();quietToggle()}if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();if(scene==='read')opened.get(active)?.f?.contentDocument?.getElementById('find')?.click();else if(scene==='知识库')$('thread-filter').focus();else if(scene==='work')workFrame.contentDocument?.getElementById('q')?.focus();else $('q').focus()}if(e.key==='Escape'&&opened.get(active)?.quiet)quietToggle()}
$('brand').onclick=()=>showShelf();$('home').onclick=()=>showShelf(true);$('compare').onclick=()=>toggleSplit();$('swap').onclick=swap;$('focus').onclick=quietToggle;$('linkscroll').onclick=()=>{linked=!linked;$('linkscroll').setAttribute('aria-pressed',String(linked));notify(linked?'已按全文进度同步滚动':'已解除滚动同步')};
$('more').onclick=e=>{const b=e.currentTarget;if(scene!=='read')menu(b,[['侧边浏览器','book',()=>PaperDocs.toggleBrowser('right')],['工作台设置','settings',()=>StudioSettings.open()],fullAction,['全部资料','book',()=>openImports({documents:true})],['检查书架','shelf',()=>refresh()],['桌面阅读提示','book',()=>notify('点击“对读”并选择另一篇；两侧阅读位置独立保存。')]]);else menu(b,[['侧边浏览器','book',()=>PaperDocs.toggleBrowser('right')],['网页放左侧','split',()=>PaperDocs.toggleBrowser('left')],['工作台设置','settings',()=>StudioSettings.open()],fullAction,['书架','shelf',()=>showShelf()],['刷新当前页',null,()=>opened.get(active)?.f?.contentWindow?.location.reload()],['当前论文专注阅读','focus',quietToggle],['分栏比例 1:1','split',()=>{ratio=.5;ReadingState36.pref('compare',ratio);layoutWidth()}],['同步全文阅读进度','sync',()=>{linked=!linked;$('linkscroll').setAttribute('aria-pressed',String(linked))}],['问读与连接设置',null,()=>opened.get(active)?.f?.contentDocument?.getElementById('notesBtn')?.click()]])};
document.querySelectorAll('[data-section]').forEach(b=>b.onclick=()=>b.dataset.section==='书架'?showShelf():workspace(b.dataset.section));$('q').oninput=()=>{clearTimeout(delay);delay=setTimeout(()=>list().catch(e=>notify(e.message)),170)};$('search').onsubmit=e=>{e.preventDefault();list().catch(x=>notify(x.message))};$('sort').onclick=()=>{sort=(sort+1)%3;$('sort').lastChild.textContent=['最近阅读','发表年份','论文名称'][sort];list()};const openImports=window.setupImports({api,node,button,icon,host,native,refresh,notify,workspace,read});$('import').onclick=()=>openImports();
const organizer=setupOrganizer({api,node,button,icon,read,papers:()=>catalog,refresh,repaint:list,notify,menu,setupMenuButton,openImports});
window.openStudioImports=openImports;window.refreshStudioShelf=refresh;
addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault()});
addEventListener('drop',async e=>{
 if(!e.dataTransfer.files.length)return;e.preventDefault();if(document.querySelector('dialog[open]'))return;
 const files=[...e.dataTransfer.files];if(files.length!==1){notify('请选择本机文件与文件夹以批量导入。');return openImports()}if(!files[0].name.toLowerCase().endsWith('.pdf')){try{const item=await PaperModes.uploadFile(files[0]);await refresh();organizer.select('files');PaperDocs.open(item,{onClose:()=>refresh()})}catch(x){notify(x.message)}return}
 const transfer=new DataTransfer();transfer.items.add(files[0]);await workspace('书架','import');const input=workFrame?.contentDocument?.getElementById('file');if(input){input.files=transfer.files;input.dispatchEvent(new Event('change'))}
});
$('pick').querySelector('[data-icon=close]').onclick=()=>$('pick').close();$('filter').oninput=matches;$('pick').onkeydown=e=>{if(e.key==='Enter'){$('matches').querySelector('button')?.click();e.preventDefault()}};
connectDivider();addEventListener('resize',()=>{layoutWidth();for(const t of opened.values()){if(t.f?.contentDocument){applyResponsive(t.f.contentDocument,stage.clientWidth/(right?2:1));restore(t)}}});addEventListener('keydown',shortcut,true);
window.addEventListener('studio-experiment',e=>{PaperDocs.hideBrowser();const ready=scene==='知识库'?Promise.resolve():workspace('知识库');ready.then(()=>lab.experiment(e.detail.code)).catch(err=>notify(err.message))});
function experimentQuestion(data){const p=paper(data.paper);if(!p||p.secret)return;const anchor=String(data.anchor||'');read(p,anchor);let attempts=0;const ask=()=>{const f=opened.get(p.id)?.f?.contentWindow;if(f?.study&&f.document.getElementById(anchor)){const draft=f.document.getElementById('question')?.value||'';if(draft.trim()&&!confirm('保留当前文字并追加实验问题？'))return;f.study.open('ai',f.document.getElementById(anchor),[draft,data.text].filter(Boolean).join('\n'));f.document.getElementById('question')?.focus();return}if(++attempts<70)setTimeout(ask,100);else notify('请先打开对应的研读稿。')};ask()}
window.addEventListener('studio-experiment-question',e=>{document.querySelector('.ps-atlas[open]')?.close();experimentQuestion(e.detail)});
window.addEventListener('message',e=>{
 if(e.origin!==location.origin||!e.data||typeof e.data!=='object')return;
 const t=[...opened.values()].find(t=>t.f?.contentWindow===e.source);
 if(!t&&workFrame?.contentWindow!==e.source)return;
 if(e.data.type==='reading-position'&&t&&t.paper.id===e.data.pid&&scene==='read'){const v=e.data.position;t.pos=v;savePos(t.paper.id,v)}
 if(e.data.type==='experiment-question')experimentQuestion(e.data);
 if(e.data.type==='open-web'&&(!t||!t.paper.secret))PaperDocs.browser(e.data.url||'',e.data.side==='left'?'left':'right');
 if(e.data.type==='open-experiment'&&(!t||!t.paper.secret)&&typeof e.data.code==='string'){workspace('知识库').then(()=>lab.experiment(e.data.code)).catch(x=>notify(x.message))}
 if(e.data.type==='open-file'&&e.source===workFrame?.contentWindow){showShelf();organizer.select('files');PaperDocs.open(e.data.item,{onClose:()=>refresh()})}
});
window.finishDesk=()=>{remember();Promise.all([ReadingState36.flush(),Learning36.flush(true)]).then(()=>native('ready-to-close')).catch(e=>{notify(e.message);native('save-failed')});return true};addEventListener('pagehide',remember);
window.addEventListener('message',e=>{if(e.source===workFrame?.contentWindow&&e.origin===location.origin&&typeof e.data==='string'&&e.data.startsWith('route:'))route(e.data.slice(6))});
addEventListener('unhandledrejection',e=>notify(e.reason?.message||'本机操作失败'));
window.StudioSettings=setupSettings({api,node,button,icon,notify,host,native,closeMenu,remember});
const lab=setupLab({node,button,icon,read,papers:()=>catalog,notify});
const fullAction=['切换全屏 · F11','focus',async()=>{if(host)native('full');else if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}];
const entries=setupEntries({api,read:(p,raw)=>{const current=paper(p.id)||p;read(current,raw?'':anchorFor(current),raw)},report:p=>openJobs.report(p),changed:id=>updateCards([id]),notify,deck:p=>download(p,'pptx')});
let patchEpoch=0;
async function updateCards(ids){
 if(!ids.length)return;
 const epoch=catalogEpoch,ticket=++patchEpoch;
 const updates=[];
 for(let at=0;at<ids.length;at+=400)updates.push(...(await api('entries',{action:'cards',ids:ids.slice(at,at+400)})).papers);
 if(epoch!==catalogEpoch||ticket!==patchEpoch)return;
 if(updates.some(p=>!paper(p.id))||updates.length!==ids.length){await refresh();return}
 const scroll=Flow36.markShelf();ReadingState36.bind(updates);
 for(const card of updates){const p=paper(card.id);Object.assign(p,card);if(p.jacket)window.updateStudioJacket(p.id,p.jacket);entries.sync(p)}
 organizer.refresh();if(organizer.tracking&&scene==='shelf'){await list();return}
 const was=multi;multi=catalog.filter(x=>x.published).length>1;
 const idsSet=new Set(ids);for(const row of $('list').querySelectorAll('[data-pid]'))if(was!==multi||idsSet.has(row.dataset.pid))row.updateEntry?.();
 const feature=$('feature').querySelector('[data-jacket]');if(feature&&idsSet.has(feature.dataset.jacket)){const p=paper(feature.dataset.jacket);$('feature').replaceChildren();hero(p)}
 scroll()
}
async function syncJobs(items){
 if(!catalog.length&&catalogEpoch===1&&$('list').childElementCount===0)return;
 const byId=new Map(items.map(j=>[j.pid,j])),ids=[];
 if(items.some(j=>!paper(j.pid))){await refresh();return}
 for(const p of catalog){
  const j=byId.get(p.id);if(!j&&!p.job)continue;
  if(!j||!p.job||j.mode!==p.job.mode||j.done!==p.job.done||j.completed!==p.completed||j.state!==p.job.state||!!j.report!==!!p.job.report){ids.push(p.id);continue}
  p.job=j;entries.sync(p)
 }
 if(ids.length){await updateCards(ids);for(const id of ids){const p=paper(id),j=byId.get(id);if(j&&p?.job&&p.job.done===j.done){p.job=j;entries.sync(p)}}}
}
const openJobs=window.setupJobs({api,node,button,icon,read,papers:()=>catalog,refresh,notify,syncJobs});
window.psLibrary36=()=>catalog;window.psWork36=workspace;
window.psOpen36=id=>{const p=paper(id);if(p){$('settings').close();read(p,anchorFor(p))}};
async function load(){sceneTo('shelf');try{
 Flow36.idle(()=>workspaceFrame().catch(()=>{}));const init=ReadingState36.init().catch(()=>null);await refresh();const late=!ReadingState36.library;await init;
 ratio=ReadingState36.pref('compare')||.5;
 if(!Flow36.isOffline){
  Learning36.init();
  if(late&&scene==='shelf'&&!sort&&!$('q').value.trim())list();
  else for(const row of $('list').querySelectorAll('[data-pid]'))row.updateEntry?.()
 }
 }catch(e){$('count').textContent=e.message}}
document.documentElement.dataset.studioReady='1';
window.addEventListener('message',e=>{if(e.origin===location.origin&&e.source===workFrame?.contentWindow&&e.data?.type==='library-changed')refresh().catch(e=>notify(e.message))});
window.addEventListener('message',e=>{if(e.origin===location.origin&&e.source===workFrame?.contentWindow&&paper(e.data?.id)){if(e.data.type==='process')openJobs(paper(e.data.id));if(e.data.type==='report')openJobs.report(paper(e.data.id))}});
load().then(async()=>{await setupTour({api,node,button,showShelf});if(location.hash.startsWith('#report=')&&paper(location.hash.slice(8)))openJobs.report(paper(location.hash.slice(8)));else if(location.hash==='#knowledge')workspace('知识库');else if(location.hash.startsWith('#process=')&&paper(location.hash.slice(9)))openJobs(paper(location.hash.slice(9)))})
})();
