/* Copyright (C) 2026 cheer
 * SPDX-License-Identifier: AGPL-3.0-only
 * Offline, source-linked evidence UI for the 3.7 reader.
 */
(()=>{'use strict';
if(window.Evidence37)return;
const DATA_ID='paper-evidence-37',TYPE_LABELS={direct:'原句直接引用',context:'上下文依赖',citation:'原始文献'};
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>Array.from(r.querySelectorAll(s));
const node=(tag,text='',cls='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
const button=(text,fn,cls='')=>{const b=node('button',text,'ev37-btn'+(cls?' '+cls:''));b.type='button';b.onclick=fn;return b};
const reduced=()=>document.documentElement.dataset.motion==='reduce'||matchMedia('(prefers-reduced-motion: reduce)').matches;
const glyphs={pin:'M8 3h8l-1 6 4 4v2H5v-2l4-4z M12 15v6',close:'M6 6l12 12M18 6L6 18',expand:'M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6',minus:'M5 12h14',plus:'M5 12h14M12 5v14'};
function control(key,label,fn,cls){
 const b=button('',fn,'ev37-icon '+cls),ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
 b.title=label;b.setAttribute('aria-label',label);svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');path.setAttribute('d',glyphs[key]);svg.append(path);b.append(svg);return b
}
const safeText=x=>typeof x==='string'?x:'',safeList=x=>Array.isArray(x)?x:[];
const pageOf=x=>Number.isInteger(+x)&&+x>0?+x:null,finiteBox=x=>Array.isArray(x)&&x.length===4&&x.every(v=>Number.isFinite(v)&&v>=0&&v<=1)&&x[0]<x[2]&&x[1]<x[3];
const relation=x=>TYPE_LABELS[x]||'相关语境',relKey=x=>TYPE_LABELS[x]?x:'context';

function safeImage(raw){
 if(typeof raw!=='string'||!raw.trim()||raw.length>30000000)return '';if(/^data:image\/(?:png|jpeg|webp|gif);base64,[a-z0-9+/=]+$/i.test(raw))return raw;
 try{const u=new URL(raw,location.href);return !u.username&&!u.password&&u.origin===location.origin&&['http:','https:'].includes(u.protocol)?u.href:''}catch{return ''}
}
function payload(){
 const s=$( '#'+DATA_ID);if(!s)return null;
 try{return JSON.parse(s.textContent||'{}')}catch{return null}
}
function normalizeData(d){
 if(!d||typeof d!=='object')throw Error('图文索引格式无效。');
 const targets=d.targets;
 if(!targets||typeof targets!=='object'||Array.isArray(targets)||!Array.isArray(d.units)||!Array.isArray(d.spans))throw Error('图文索引缺少目标、句段或版面跨度。');
 const entries=Object.entries(targets);
 if(entries.length>50000||d.units.length>100000||d.spans.length>150000)throw Error('图文索引超过本地展示上限。');
 const targetMap=new Map;
 for(const [key,value]of entries){
  if(!/^[A-Za-z0-9_.:-]{1,160}$/.test(key)||!value||typeof value!=='object')continue;
  const kind=String(value.kind||''),box=finiteBox(value.box)?value.box:null;
  if(!['figure','table','section','equation','reference'].includes(kind))continue;
  const panels=value.panels&&typeof value.panels==='object'&&!Array.isArray(value.panels)
   ?Object.fromEntries(Object.entries(value.panels).filter(([k,v])=>/^[A-Za-z0-9_-]{1,16}$/.test(k)&&finiteBox(v))):{};
  const imageValue=value.image;
  targetMap.set(key,{id:key,kind,label:safeText(value.label)||key,title:safeText(value.title)||safeText(value.label)||key,
   caption:safeText(value.caption),page:pageOf(value.page),box,panels,rows:kind==='table'&&Array.isArray(value.rows)?value.rows.slice(0,400):[],
   image:safeImage(imageValue),anchor:safeText(value.anchor)});
 }
 const links=new Map;
 for(const [unit,records]of Object.entries(d.links||{})){
  if(!Array.isArray(records))continue;
  links.set(unit,records.slice(0,160).filter(v=>v&&targetMap.has(String(v.target))).map(v=>({
   target:String(v.target),label:safeText(v.label)||targetMap.get(String(v.target)).label,
   kind:safeText(v.kind)||targetMap.get(String(v.target)).kind,relation:relKey(v.relation),
   why:safeText(v.why),panel:safeText(v.panel),text:safeText(v.text),page:pageOf(v.page),box:finiteBox(v.box)?v.box:null
  })));
 }
 const joins=safeList(d.joins).slice(0,120000).filter(x=>x&&typeof x==='object'&&safeText(x.left)&&safeText(x.right))
  .map(x=>({left:safeText(x.left),right:safeText(x.right),kind:x.kind==='paragraph'?'paragraph':'sentence',
   confidence:x.confidence==='high'?'high':'review',reason:safeText(x.reason)}));
 const spans=new Map;
 for(const x of d.spans){
  if(!x||typeof x!=='object'||!safeText(x.id))continue;
  spans.set(x.id,{id:x.id,page:pageOf(x.page),box:finiteBox(x.box)?x.box:null,text:safeText(x.text),kind:safeText(x.kind)});
 }
 const units=d.units.filter(x=>x&&typeof x==='object'&&safeText(x.id)).map(x=>({
  id:safeText(x.id),page:pageOf(x.page),pages:safeList(x.pages).map(pageOf).filter(Boolean),
  paragraph:safeText(x.paragraph),section:safeText(x.section),text:safeText(x.text),
  spanIds:safeList(x.spans).filter(k=>spans.has(k))
 }));
 const reverse=new Map;
 const rev=d.reverse&&typeof d.reverse==='object'?d.reverse:{};
 for(const [target,sources] of Object.entries(rev))if(targetMap.has(target)&&Array.isArray(sources))reverse.set(target,sources.filter(x=>typeof x==='string'));
 return {targets:targetMap,links,joins,spans,units,byId:new Map(units.map(v=>[v.id,v])),reverse,review:safeList(d.review),stats:d.stats||{}};
}

const sessions=new Map(),clamp=(v,lo,hi)=>Math.max(lo,Math.min(v,hi));
const pagesOf=x=>x?.pages?.length?x.pages:x?.page?[x.page]:[];
function rotatedBox([x,y,r,b],rotation){
 switch((rotation%360+360)%360){case 90:return[1-b,x,1-y,r];case 180:return[1-r,1-b,1-x,1-y];case 270:return[y,1-r,b,1-x];default:return[x,y,r,b]}
}
async function load(config){
 if(config?.targets)return config;
 const url=new URL(config.endpoint,location.href);
 if(!['http:','https:'].includes(url.protocol)||url.origin!==location.origin||url.pathname!=='/api/evidence37'||url.search||url.hash||url.username||url.password)throw Error('图文索引仅从当前文档服务读取。');
 const {paper,raw,kind,version}=config;
 const res=await fetch(url.href,{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify({paper,raw:!!raw,kind,version}),credentials:'omit',cache:'no-store',redirect:'error',referrerPolicy:'no-referrer'});
 if(!res.ok)throw Error('图文索引暂不可用。');return res.json()
}
function movePane(s,open){
 if(s.pane.hidden===!open)return;
 const focus=s.mode==='html'&&s.origin?.closest('main .pair'),rect=focus&&focus.getBoundingClientRect();
 const keep=rect&&scrollY>0&&rect.bottom>0&&rect.top<innerHeight?[focus,rect.top]:s.mode==='html'&&window.PaperLayout?.capture?.(),pdfMarker=s.pdf?.capture?.();
 s.pane.hidden=!open;s.toggle?.setAttribute('aria-expanded',String(open));
 if(s.mode==='pdf'){s.host.hidden=!open;s.pdf.onPaneChange?.(open,pdfMarker)}
 else{
  s.host.toggleAttribute('data-ev37-open',open);
  if(keep){window.PaperLayout.restore(keep);requestAnimationFrame(()=>{window.PaperLayout.restore(keep);requestAnimationFrame(()=>window.PaperLayout.restore(keep))})}
 }
 if(!open){setFixed(s,false);s.mediaObserver?.disconnect();s.media=null;s.body.replaceChildren();s.current=null;
  s.origin?.isConnected&&s.origin.focus({preventScroll:true});s.origin=null;
  for(const b of $$('[data-ev37-target][aria-current]'))b.removeAttribute('aria-current');
 }
}
function setFixed(s,fixed){
 if(s.fixed===fixed&&s.pin.hasAttribute('aria-pressed'))return;
 s.fixed=fixed;s.pin.setAttribute('aria-pressed',String(fixed));s.pin.title=fixed?'取消固定，跟随正文':'固定当前图表';s.pin.setAttribute('aria-label',s.pin.title)
}
function follow(s,row=null){
 if(s.pane.hidden||s.fixed||!s.data)return;
 const id=row?.id||window.study?.ctx?.id;if(!id||s.current?.from===id)return;
 const link=s.data.links.get(id)?.[0];if(link)show(s,link.target,id,link.relation)
}
function createPane(s){
 const pane=node('aside','','ev37-pane');pane.hidden=true;pane.tabIndex=-1;pane.id='ev37-'+s.mode;pane.setAttribute('aria-label','随文图表与出处');
 const head=node('header','','ev37-head'),title=node('strong','图文证据'),badge=node('span','','ev37-label');
 const pin=control('pin','固定当前图表',()=>{setFixed(s,!s.fixed);if(!s.fixed)follow(s)},'ev37-pin');
 const dismiss=control('close','关闭图文证据',()=>movePane(s,false),'ev37-close');
 head.append(title,badge,pin,dismiss);const body=node('div','','ev37-content');pane.append(head,body);s.host.append(pane);
 Object.assign(s,{pane,body,pin,title,badge});setFixed(s,false);
 const toolbar=s.pdf?.toolbar||$('.toolbar .tools');
 if(toolbar){const toggle=button('图文',()=>{if(!pane.hidden){movePane(s,false);return}index(s,toggle)},'ev37-toggle');toggle.setAttribute('aria-label','图表与出处');toggle.setAttribute('aria-controls',pane.id);toggle.setAttribute('aria-expanded','false');toolbar.append(toggle);s.toggle=toggle}
 document.addEventListener('keydown',e=>{
  if(e.key!=='Escape'||e.defaultPrevented||pane.hidden||$('dialog[open],#termPanel:not([hidden])')||e.target.closest('input,textarea,select,[contenteditable=true]'))return;
  e.stopImmediatePropagation();e.preventDefault();if(s.media?.zoom>1)s.media.reset();else movePane(s,false)
 },true);
}
function index(s,origin){
 s.origin=origin;movePane(s,true);setFixed(s,true);s.current=null;s.mediaObserver?.disconnect();s.media=null;s.title.textContent='图表与出处';s.badge.textContent='';s.body.replaceChildren();
 if(!s.data){s.body.append(node('p',s.error||'正在整理图表…','ev37-status'));return}
 const list=node('div','','ev37-sources');s.body.append(list);
 const targets=Array.from(s.data.targets.values()).sort((a,b)=>(a.page||0)-(b.page||0));
 let count=0;function more(){for(const t of targets.slice(count,count+60)){
  const row=button('',()=>show(s,t.id,s.data.reverse.get(t.id)?.[0]||'',null),'ev37-source-btn');row.append(node('span',t.label,'ev37-rel-pill'),node('span',t.title===t.label?'原页 '+(t.page||'—'):t.title));list.append(row)
 }count+=60;if(count<targets.length){const next=button('更多',()=>{next.remove();more()});list.append(next)}}more();
 if(!targets.length)list.append(node('p','没有可定位的图表或引文。','ev37-status'));
 if(s.data.review.length){const d=node('details');d.append(node('summary','待复核 · '+s.data.review.length));for(const r of s.data.review.slice(0,100))d.append(node('p',[r?.page?'P. '+r.page:'',safeText(r?.reason)||safeText(r?.message)||safeText(r?.text)||'原文边界待复核'].filter(Boolean).join(' · ')));s.body.append(d)}
}
function imageView(s,t,src,link){
 const frame=node('div','','ev37-frame'),img=node('img','','ev37-media'),map=node('div','','ev37-minimap'),mini=node('img'),win=node('span','','ev37-mini-window');
 frame.tabIndex=0;frame.setAttribute('role','group');frame.setAttribute('aria-label','滚轮缩放图表，拖动或方向键平移，0复原');img.alt=t.caption||t.title;mini.alt='';img.draggable=mini.draggable=false;
 frame.dataset.ready='false';map.hidden=true;map.append(mini,win);frame.append(img,map);
 const wrap=node('section','','ev37-media-wrap'),nav=node('div','','ev37-panel-nav'),group=node('div','','ev37-zoom-tools'),panels=node('div','','ev37-panels');
 const scale=button('100%',()=>transition(reset),'ev37-reset');scale.title='还原全图（0）';scale.setAttribute('aria-label','还原全图');
 const dec=control('minus','缩小图表',()=>transition(()=>zoomAt(m.zoom/1.25)),'ev37-minus'),inc=control('plus','放大图表',()=>transition(()=>zoomAt(m.zoom*1.25)),'ev37-plus');
 const expand=control('expand','查看大图',()=>window.PaperLens?.open({image:img,title:t.label+' · '+(t.caption||t.title),origin:expand}),'ev37-expand');
 group.setAttribute('role','group');group.setAttribute('aria-label','缩放图表');group.append(dec,scale,inc);nav.append(group);if(window.PaperLens)nav.append(expand);
 for(const b of [dec,inc,expand,scale])b.disabled=true;
 wrap.append(frame,nav,panels);s.body.append(wrap);
 const m=s.media={frame,img,map,zoom:1,x:0,y:0,reset};let activePanel='',motion;
 function transition(change){
  if(reduced()||!img.animate){change();return}
  const before=getComputedStyle(img).transform;motion?.cancel();change();
  motion=img.animate([{transform:before},{transform:img.style.transform}],{duration:165,easing:'cubic-bezier(.2,.8,.2,1)'})
 }
 function draw(){
  if(s.media!==m||!img.naturalWidth||frame.clientWidth<1)return;
  const w=frame.clientWidth,h=frame.clientHeight,fit=Math.min(w/img.naturalWidth,h/img.naturalHeight),iw=fit*img.naturalWidth,ih=fit*img.naturalHeight;
  const aw=iw*m.zoom,ah=ih*m.zoom,mx=Math.max(0,(aw-w)/2),my=Math.max(0,(ah-h)/2);m.iw=iw;m.ih=ih;m.x=clamp(m.x,-mx,mx);m.y=clamp(m.y,-my,my);
  Object.assign(img.style,{width:iw+'px',height:ih+'px',transform:`translate(-50%,-50%) translate(${m.x}px,${m.y}px) scale(${m.zoom})`});
  frame.dataset.zoomed=String(m.zoom>1.001);scale.textContent=Math.round(m.zoom*100)+'%';map.hidden=m.zoom<=1.001;
  map.style.width=Math.min(110,w*.29,Math.max(1,h*.32*iw/ih))+'px';map.style.aspectRatio=String(iw/ih);
  const dx=Math.min(1,w/aw),dy=Math.min(1,h/ah);
  Object.assign(win.style,{width:100*dx+'%',height:100*dy+'%',left:100*clamp(.5-m.x/aw-dx/2,0,1-dx)+'%',top:100*clamp(.5-m.y/ah-dy/2,0,1-dy)+'%'});
  dec.disabled=m.zoom<=1;inc.disabled=m.zoom>=12;scale.disabled=expand.disabled=false;
  for(const b of $$('[data-panel]',panels))b.setAttribute('aria-pressed',String(b.dataset.panel===activePanel));
 }
 function reset(){activePanel='';m.zoom=1;m.x=m.y=0;draw()}
 function zoomAt(next,x=0,y=0){const z=clamp(next,1,12),ratio=z/m.zoom;activePanel='';m.x=x-(x-m.x)*ratio;m.y=y-(y-m.y)*ratio;m.zoom=z;setFixed(s,true);draw()}
 function focusPanel(k,box){
  if(!m.iw||!t.box)return;const [x,y,r,b]=t.box,w=r-x,h=b-y;
  const u=(box[0]-x)/w,v=(box[1]-y)/h,dx=(box[2]-box[0])/w,dy=(box[3]-box[1])/h;
  if(u<-.015||v<-.015||u+dx>1.015||v+dy>1.015)return;
  // Always use coordinates in the original target crop, never crop a previous crop.
  // A selected panel is an inspection target, not a crop preview. Use the
  // larger scale so the panel fills one viewport axis even when the full
  // panel is intentionally taller than the viewport; its edges remain pan-able.
  activePanel=k;m.zoom=clamp(Math.max(frame.clientWidth/(m.iw*dx),frame.clientHeight/(m.ih*dy)),1,12);
  m.x=(.5-u-dx/2)*m.iw*m.zoom;m.y=(.5-v-dy/2)*m.ih*m.zoom;setFixed(s,true);draw()
 }
 if(t.box)for(const [key,box]of Object.entries(t.panels)){
  if(box[0]<t.box[0]-.001||box[1]<t.box[1]-.001||box[2]>t.box[2]+.001||box[3]>t.box[3]+.001)continue;
  const b=button(key,()=>transition(()=>focusPanel(key,box)));b.dataset.panel=key;b.title='放大区域 '+key;b.setAttribute('aria-label',b.title);if(link?.panel===key)b.dataset.referenced='true';panels.append(b)
 }
 frame.addEventListener('wheel',e=>{e.preventDefault();e.stopPropagation();if(!m.iw)return;motion?.cancel();const r=frame.getBoundingClientRect(),dy=e.deltaY*(e.deltaMode===1?17:e.deltaMode===2?r.height:1);zoomAt(m.zoom*Math.exp(-clamp(dy,-490,490)*.0017),e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2)},{passive:false});
 let startedAtFit=false;
 frame.onclick=e=>{
  if(!m.iw||map.contains(e.target))return;
  if(e.detail<2){
   startedAtFit=m.zoom<=1;
   if(startedAtFit){const r=frame.getBoundingClientRect();transition(()=>zoomAt(2,e.clientX-r.left-r.width/2,e.clientY-r.top-r.height/2))}
  }else if(e.detail===2&&!startedAtFit)transition(reset)
 };
 let drag=null;function move(e){if(!drag||drag.id!==e.pointerId)return;
  if(drag.map){const r=map.getBoundingClientRect();m.x=(.5-(e.clientX-r.left)/r.width)*m.iw*m.zoom;m.y=(.5-(e.clientY-r.top)/r.height)*m.ih*m.zoom}
  else{m.x=drag.x+e.clientX-drag.cx;m.y=drag.y+e.clientY-drag.cy}setFixed(s,true);draw()
 }
 frame.onpointerdown=e=>{if(e.button!==0||m.zoom<=1||drag)return;e.preventDefault();motion?.cancel();frame.focus({preventScroll:true});drag={id:e.pointerId,x:m.x,y:m.y,cx:e.clientX,cy:e.clientY,map:map.contains(e.target)};frame.setPointerCapture(e.pointerId);if(drag.map)move(e)};
 frame.onpointermove=move;frame.onlostpointercapture=frame.onpointercancel=frame.onpointerup=()=>{drag=null};
 frame.onkeydown=e=>{if(!['+','=','-','0','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();e.stopPropagation();if(e.key==='0')reset();else if(e.key.length===1)zoomAt(m.zoom*(e.key==='-'?.8:1.25));else{m.x+=e.key==='ArrowLeft'?32:e.key==='ArrowRight'?-32:0;m.y+=e.key==='ArrowUp'?32:e.key==='ArrowDown'?-32:0;setFixed(s,true);draw()}};
 img.onload=()=>{if(s.media!==m)return;frame.style.aspectRatio=String(img.naturalWidth/img.naturalHeight);frame.dataset.ready='true';draw()};
 img.onerror=()=>{if(s.media!==m)return;s.mediaObserver?.disconnect();wrap.replaceChildren(node('p','图像暂不可用，可核对下方题注与原页。','ev37-status'))};
 s.mediaObserver=new ResizeObserver(draw);s.mediaObserver.observe(frame);img.src=mini.src=src;
}
function table(s,t){
 const box=node('div','','ev37-table-scroll'),el=node('table','','ev37-table');el.setAttribute('aria-label',t.label);
 for(const [index,row]of t.rows.entries()){
  if(!Array.isArray(row)||row.length>100)continue;const tr=node('tr');for(const value of row){const td=node(index?'td':'th',String(value??''));if(!index)td.scope='col';tr.append(td)}el.append(tr)
 }box.append(el);s.body.append(box)
}
function nearSource(s,id){
 const u=s.data.byId.get(id);if(!u)return;
 if(s.pdf){const span=u.spanIds.map(k=>s.data.spans.get(k)).find(k=>k?.box);s.pdf.locate(u.page,span?.box);return}
 const row=s.elements.get(id);if(!row)return;
 row.scrollIntoView({block:'center',behavior:'instant'});row.focus({preventScroll:true});window.study?.sync?.(row)
}
function joined(s,id){
 const group=s.groups?.get(id)||[id];return group.map(k=>s.data.byId.get(k)).filter(Boolean)
}
function show(s,id,from='',rel='',origin=null){
 const t=s.data.targets.get(id);if(!t)return;
 if(origin&&!s.pane.contains(origin))s.origin=origin;
 if(origin)setFixed(s,false);movePane(s,true);s.current={id,from};s.mediaObserver?.disconnect();s.media=null;s.body.replaceChildren();s.pane.scrollTop=0;
 const links=s.data.links.get(from)||[],link=links.find(l=>l.target===id);s.badge.textContent=rel?relation(rel):t.page?'P. '+t.page:'';
 s.title.textContent=t.label;s.title.title=t.title;s.pane.dataset.target=t.id;s.pane.dataset.source=from;
 for(const b of $$('[data-ev37-target][aria-current]'))b.removeAttribute('aria-current');
 if(origin?.dataset.ev37Target)origin.setAttribute('aria-current','true');
 const targetEl=document.getElementById(t.id)||document.getElementById(t.anchor),old=targetEl?.matches('.plate,.tablebox')&&targetEl.querySelector('img');
 const src=t.image||safeImage(old?.currentSrc||old?.src);
 if(src)imageView(s,t,src,link);
 if(t.kind==='table'&&t.rows.length)table(s,t);
 const caption=t.caption||t.title;
 if(t.kind==='equation'){const el=node('div','','ev37-equation');if(window.PaperTypeset?.render)PaperTypeset.render(el,caption);else el.textContent=caption;s.body.append(el)}
 else if(caption)s.body.append(node('p',caption,'ev37-caption'));
 if(s.pdf&&t.page){const goto=button('定位原页 '+t.page,()=>s.pdf.locate(t.page,t.box),'ev37-origin');s.body.append(goto)}
 else if(targetEl?.matches('.plate,.tablebox,.bib,.pair,.chapter'))s.body.append(button('定位原文',()=>{if(targetEl.matches('details'))targetEl.open=true;targetEl.scrollIntoView({block:'center',behavior:'instant'});window.study?.sync?.(targetEl)},'ev37-origin'));
 const parts=joined(s,from),pages=[...new Set(parts.flatMap(pagesOf))];
 if(parts.length){const context=node('section','','ev37-context');context.append(node('small',pages.length?'原页 '+pages.join('–'):'原文'),node('blockquote',parts.map(u=>u.text).reduce((a,b)=>a+(/[-\u00ad]$/.test(a)?'':' ')+b)));
  const zh=parts.map(u=>s.elements.get(u.id)?.querySelector('.chinese')?.textContent||'').join('');if(zh)context.append(node('div',zh,'ev37-translation'));
  const explanation=s.elements.get(from)?.dataset.n;if(explanation&&explanation!==zh)context.append(node('p',explanation,'ev37-explanation'));s.body.append(context)
 }
 for(const j of s.data.joins.filter(j=>j.confidence==='review'&&(j.left===from||j.right===from))){s.body.append(node('p','待复核 · '+(j.reason||'跨页衔接'),'ev37-status'))}
 if(s.data.review.some(r=>r&&(r.target===id||r.id===id)))s.body.append(node('p','待复核 · 此处的来源定位仍需核对。','ev37-status'));
 const related=parts.flatMap(u=>s.data.links.get(u.id)||[]).filter(l=>l.target!==id);
 if(related.length){s.body.append(node('div','同句关联','ev37-kicker'));for(const l of related){const b=button('',()=>show(s,l.target,from,l.relation,b),'ev37-link');b.append(node('span',relation(l.relation),'ev37-rel-pill'),node('span',l.label));s.body.append(b)}}
 const sources=s.data.reverse.get(id)||[];if(sources.length){const list=node('section','','ev37-sources');list.append(node('div','引用此处 · '+sources.length,'ev37-kicker'));
  for(const source of sources.slice(0,60)){const u=s.data.byId.get(source);if(!u)continue;const r=(s.data.links.get(source)||[]).find(x=>x.target===id)?.relation;
   const b=button('',()=>{nearSource(s,source);show(s,id,source,r,b)},'ev37-source-btn');b.append(node('span',relation(r),'ev37-rel-pill'),node('span',u.text||source));list.append(b)
  }s.body.append(list)
 }
 if(origin&&!origin.isConnected)s.pane.focus({preventScroll:true});
}
function installHtml(s){
 for(const u of s.data.units){
  const el=document.getElementById(u.id);
  if(el?.matches('main .pair,main .plate,main .tablebox,main .bib')){s.elements.set(u.id,el);s.groups.set(u.id,[u.id])}
 }
 for(const j of s.data.joins){
  if(!s.groups.has(j.left)||!s.groups.has(j.right))continue;
  const left=s.elements.get(j.left),right=s.elements.get(j.right);
  if(j.confidence!=='high'){
   const label=node('span','待复核','ev37-review');label.title=j.reason||'原文边界待复核';right.querySelector('.idline')?.append(label);continue
  }
  if(j.kind==='paragraph'){right.classList.add('ev37-continuation');continue}
  const group=[...new Set([...(s.groups.get(j.left)||[]),...(s.groups.get(j.right)||[])])];
  for(const id of group)s.groups.set(id,group);
 }
 // Display ordered fragments as one bilingual paragraph. The original pair nodes
 // and their text stay intact for precise keyboard navigation, notes and search.
 for(const group of new Set(s.groups.values())){
  if(group.length<2)continue;
  const rows=group.map(k=>s.elements.get(k));if(!rows.every((r,i)=>r.matches('main .pair')&&(!i||rows[i-1].nextElementSibling===r)))continue;
  const wrapper=node('div','','ev37-flow');rows[0].before(wrapper);
  const combined=node('div','','ev37-joined-text');wrapper.append(combined);
  for(const language of ['english','chinese']){
   const line=node('div','','ev37-'+language);line.lang=language==='english'?'en':'zh';
   for(const [i,row]of rows.entries()){
    const original=row.querySelector('.'+language);if(!original)continue;
    if(i&&language==='english'&&!/[-\u00ad]$/.test(line.textContent))line.append(' ');
    const fragment=node('span','','ev37-fragment');fragment.dataset.anchor=row.id;
    for(const child of original.childNodes)fragment.append(child.cloneNode(true));
    for(const child of $$('[id]',fragment))child.removeAttribute('id');
    fragment.onclick=e=>{if(e.target.closest('a,button,.ps-term')||getSelection()?.toString())return;row.click()};line.append(fragment)
   }
   combined.append(line)
  }
  for(const row of rows){row.classList.add('ev37-join-anchor');wrapper.append(row)}
 }
 const observer=new MutationObserver(entries=>{
  for(const {target}of entries)if(target.matches('.pair.selected'))follow(s,target)
 });observer.observe($('main')||s.host,{attributes:true,attributeFilter:['class'],subtree:true});
 for(const [source,records] of s.data.links){
  const el=s.elements.get(source);if(!el)continue;
  const line=el.querySelector('.idline');if(!line)continue;
  const rail=line.querySelector('.ev37-sentence-rail')||node('span','','ev37-sentence-rail');
  if(!rail.parentElement)line.append(rail);
  for(const link of records){
   const b=button(link.label,()=>{if(!window.study?.locked?.()&&el.matches('.pair')&&window.study?.ctx!==el)el.click();show(s,link.target,source,link.relation,b)},'ev37-inline');
   b.dataset.ev37Target=link.target;b.dataset.relation=link.relation;b.title=relation(link.relation)+(link.why?' · '+link.why:'');rail.append(b)
  }
 }
}
function installPdf(s){
 const {viewer,root,events}=s.pdf||{};if(!viewer||!root)return;
 const records=new Map();function add(page,row){if(!page||!row.box)return;if(!records.has(page))records.set(page,[]);records.get(page).push(row)}
 for(const [from,links]of s.data.links)for(const l of links)add(l.page,{...l,from});
 for(const t of s.data.targets.values())add(t.page,{target:t.id,from:t.anchor,label:t.label,relation:'',box:t.box});
 function draw(page){
  if(!page)return;const n=Number(page.dataset.pageNumber),items=records.get(n);if(!items)return;
  const rot=viewer.getPageView(n-1)?.viewport?.rotation??viewer.pagesRotation??0;
  let layer=page.querySelector(':scope > .ev37-page-layer');if(layer?.dataset.rotation===String(rot))return;
  if(!layer){layer=node('div','','ev37-page-layer');layer.setAttribute('aria-label','图表与出处');page.append(layer)}
  layer.dataset.rotation=String(rot);layer.replaceChildren();const taken=new Map();
  for(const row of items){
   const [x,y,r,bottom]=rotatedBox(row.box,rot),key=x+':'+y,overlap=taken.get(key)||0;taken.set(key,overlap+1);
   const area=node('span','','ev37-page-region');Object.assign(area.style,{left:x*100+'%',top:y*100+'%',width:(r-x)*100+'%',height:(bottom-y)*100+'%'});
   const b=button('↗',()=>show(s,row.target,row.from,row.relation,b),'ev37-page-mark');b.dataset.ev37Target=row.target;b.dataset.source=row.from||'';
   b.dataset.relation=row.relation;b.title=[row.label,row.relation?relation(row.relation):'原页图表',row.why].filter(Boolean).join(' · ');b.setAttribute('aria-label',b.title);
   Object.assign(b.style,{left:`clamp(0px, calc(${x*100}% - 25px + ${overlap*24}px), 100% - 24px)`,top:`clamp(0px, ${y*100}%, 100% - 24px)`});
   layer.append(area,b)
  }
 }
 const bus=events||viewer.eventBus;
 bus?.on('pagerendered',x=>draw(viewer.getPageView(x.pageNumber-1)?.div));
 const refreshRotation=()=>{
  // PDF.js emits rotationchanging before all page viewports have been rebuilt.
  // Wait until the viewport reflects the page rotation; repeated render events
  // alone are not guaranteed for every page at the same time.
  requestAnimationFrame(()=>setTimeout(()=>{
   for(const n of records.keys()){
    const page=viewer.getPageView(n-1)?.div;if(!page)continue;
    const layer=page.querySelector(':scope > .ev37-page-layer');if(layer)delete layer.dataset.rotation;
    draw(page)
   }
  },80))
 };
 bus?.on('rotationchanging',refreshRotation);bus?.on('scalechanging',refreshRotation);
 window.addEventListener('resize',refreshRotation,{passive:true});
 for(const n of records.keys())draw(viewer.getPageView(n-1)?.div)
}
async function attach(options={}){
 const config=options.config||payload();if(!config)return null;
 const mode=options.mode||'html',host=options.side||document.querySelector('.shell#top,.shell')||document.body;
 let s=[...sessions.values()].find(x=>x.mode===mode&&x.host===host);
 if(s)return s;
 s={mode,host,root:options.root||document,data:null,error:'',pdf:options.pdf||null,elements:new Map,groups:new Map,media:null,origin:null,fixed:false};
 sessions.set(mode,s);createPane(s);
 try{
  s.data=normalizeData(await load(config));
  if(mode==='html')installHtml(s);else installPdf(s);
  if(s.toggle)s.toggle.hidden=!s.data.targets.size&&!s.data.review.length;
  if(!s.pane.hidden)index(s,s.toggle);return s
 }
 catch(e){s.error=e?.message||'图文索引不可用';return s}
}
const Public={
 attach,
 open:(id,from='',rel='direct',mode='')=>{const s=[...sessions.values()].find(x=>x.data&&(!mode||x.mode===mode));if(s)show(s,id,from,rel)},
 relationsFor:anchor=>sessions.get('html')?.data?.links.get(anchor)||[],
 close:mode=>{for(const s of sessions.values())if(!mode||s.mode===mode)movePane(s,false)},
 get sessions(){return sessions.size}
};
window.Evidence37=Public;
document.addEventListener('evidence37:pdf-ready',e=>e.detail&&attach({...e.detail,mode:'pdf'}));
function boot(){const c=payload();if(c&&!c.pdf)attach({config:c,mode:'html'}).catch(()=>{});else if(window.__paperEvidence37Pdf)attach({...window.__paperEvidence37Pdf,mode:'pdf'})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot,{once:true});else boot();
})();

