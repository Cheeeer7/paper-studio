(()=>{
'use strict';
const D=JSON.parse(document.getElementById('forty-course-data').textContent),S=D.slides,all=S.map(s=>s.i),key=`paperstudio.${PAPER.id}.course.v1`;
if(!S.length)return;
const mk=(tag,cls='',t='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=t;return n};
const num=i=>String(i).padStart(2,'0'),last=i=>S[i-1].frames.length-1;
const icon=n=>{const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),use=document.createElementNS(svg.namespaceURI,'use');svg.setAttribute('class','c-icon');svg.setAttribute('aria-hidden','true');use.setAttribute('href','#study-icon-'+n);svg.append(use);return svg};
function cap(b,ic,t){b.replaceChildren();if(ic)b.append(icon(ic));if(t)b.append(document.createTextNode(t))}
function button(ic,t,h,fn,cls=''){const b=mk('button',cls);b.type='button';b.title=h;b.setAttribute('aria-label',h);cap(b,ic,t);b.onclick=e=>{e.stopPropagation();fn(b)};return b}
let memory={};try{memory=PS.read(key,null)||{}}catch{}if(typeof memory!=='object'||Array.isArray(memory))memory={};
if(!all.includes(memory.page))Object.assign(memory,{page:1,last:false});if(!memory.marks||typeof memory.marks!=='object'||Array.isArray(memory.marks))memory.marks={};
function store(){try{PS.write(key,memory)}catch{}}
const home=mk('section','course-top'),name=mk('div','course-home-name'),acts=mk('div','course-actions');
name.append(mk('strong','','图解论文'),mk('small','',`${new Set(S.map(s=>s.module)).size}讲 · ${S.length}页`));home.append(name,acts);document.getElementById('fieldlab').after(home);
function download(which){const a=D.files[which];if(!a)return;if(SESSION.secret&&!SESSION.exported){study.toast("请在书架选择显式离线导出");return}if(a.href){const l=mk('a');l.href=a.href;l.download=a.name;l.click();return}const u=URL.createObjectURL(new Blob([Uint8Array.from(atob(a.b),c=>c.charCodeAt(0))],{type:'application/vnd.openxmlformats-officedocument.presentationml.presentation'}));const link=mk('a');link.href=u;link.download=a.name;link.click();setTimeout(()=>URL.revokeObjectURL(u),30000)}
let inline=null,active=null,origin=null,originY=0,instance=0;
const dialog=mk('dialog');dialog.id='course-dialog';dialog.setAttribute('aria-label','论文图解放映');const stage=mk('div','course-pane-body');dialog.append(stage);document.body.append(dialog);
const start=button('play','看完整课件','从第一页开始放映',b=>openCourse(1,b),'start'),resume=button('bookmark','','继续上次阅读的课件页',b=>openCourse(memory.page,b,true),'resume');
acts.append(start,resume,button('download','PPTX','下载完整可编辑PowerPoint',()=>download('full')));
function refreshHome(){resume.hidden=!memory.last;cap(resume,'bookmark',`续读第${memory.page}页`);resume.title=S[memory.page-1].title}refreshHome();
function elevate(p,b){if(dialog.open)return;active=p;origin=b;originY=scrollY;stage.replaceChildren(p.root);p.present(true);dialog.showModal();p.controls.close.focus({preventScroll:true})}
function openCourse(n,b,resuming=false){const prior=resuming?{...memory}:null;if(inline)inline.dismiss(false);elevate(make(n,null,prior),b)}
dialog.addEventListener('close',()=>{let p=active;if(!p)return;active=null;p.clear();if(inline?.player===p){inline.wrap.append(p.root);p.present(false)}else stage.replaceChildren();origin?.isConnected&&origin.focus({preventScroll:true});window.scrollTo(0,originY);origin=null});
dialog.addEventListener('cancel',e=>{if(active?.collapse())e.preventDefault()});
function make(n,inlineClose,prior=null){
 const id=++instance;let cur=n,step=last(cur),full=false,lens=false,seq=all,mode='closed',openSource=null,timer=0,leaveTimer=0;
 const root=mk('section','course-page'),bar=mk('div','c-bar'),left=mk('div','c-tools'),right=mk('div','c-tools'),folio=mk('span','c-folio'),modLabel=mk('span','c-module');
 const toc=button('list','目录','课件目录',()=>toggleMenu(mode==='pinned'?'closed':'pinned',true),'c-toc-btn');
 const expand=button('expand','','放大段旁课件',b=>elevate(api,b)),close=button('x','','收起段旁课件',()=>full?dialog.close():inlineClose?.(true));
 const parallel=button('book-open','原文并读','将相关论文原文与本页课件并排显示',()=>setParallel(!root.classList.contains('c-parallel')),'c-parallel-toggle');
 left.append(toc,modLabel);right.append(folio,parallel,expand,close);bar.append(left,right);root.append(bar);
 const layout=mk('div','c-layout'),content=mk('div','c-content'),rail=mk('aside','c-guide'),paperPane=mk('aside','c-paper-pane'),wrap=mk('div','c-mat'),picture=mk('div','c-imageview'),img=mk('img','course-frame');
 picture.tabIndex=0;picture.setAttribute('aria-label','幻灯片');img.draggable=false;picture.append(img);wrap.append(picture);
 const hot=d=>{if(performance.now()>=preventHot)flip(d)};
 const hitL=button('chevron-left','','画面左半：上一页',()=>hot(-1),'c-hot c-hot-l'),hitR=button('chevron-right','','画面右半：下一页',()=>hot(1),'c-hot c-hot-r');
 for(const h of [hitL,hitR])h.tabIndex=-1;wrap.append(hitL,hitR);
 const edge=mk('div','c-edge');edge.setAttribute('aria-hidden','true');wrap.append(edge);
 const zoom=button('zoom-in','','放大画面',()=>setZoom(!lens),'c-zoom'),strip=mk('div','c-nav'),idx=mk('span','c-index'),back=button('chevron-left','','上一页',()=>flip(-1)),fwd=button('chevron-right','','下一页',()=>flip(1),'c-next');
 const book=button('bookmark','','收藏此页',()=>{if(memory.marks[cur]==='review')delete memory.marks[cur];else memory.marks[cur]='review';store();if(modules.value==='review'){relist(true)}else paintMark()},'c-book');
 const stepToggle=button('layers','分步图解','展开或收起分步图解',()=>showSteps(steps.hidden)),leftNav=mk('div','c-tools'),rightNav=mk('div','c-tools');
 leftNav.append(zoom,stepToggle);rightNav.append(book,back,idx,fwd);strip.append(leftNav,rightNav);
 const steps=mk('div','c-steps'),stepButtons=mk('div','c-step-btns'),stepDesc=mk('p','c-step-desc');steps.hidden=true;steps.id='step-set-'+id;stepToggle.setAttribute('aria-controls',steps.id);steps.append(stepButtons,stepDesc);
 content.append(wrap,strip,steps);
 const label=mk('div','c-label'),kicker=mk('small','','本页讲解'),paperPage=mk('small'),subtitle=mk('h3','c-lead'),narr=mk('p','c-narr');
 label.append(kicker,paperPage);
 const refFold=mk('details','c-evidence'),refHead=mk('summary','','对应原文'),refLinks=mk('div','c-ref-links'),refText=mk('div','c-source');refFold.append(refHead,refLinks,refText);
 const textFold=mk('details','c-transcript'),textHead=mk('summary','','图中文字'),lines=mk('ul','c-screen-lines');textFold.append(textHead,lines);
 rail.setAttribute('aria-label','本页讲解');rail.append(label,subtitle,narr,refFold,textFold);
 paperPane.setAttribute('aria-label','本页对应原文');layout.append(content,rail,paperPane);root.append(layout);
 const drawer=mk('aside','c-drawer'),dhead=mk('div','c-dirhead'),modules=mk('select'),list=mk('div','c-thumbs'),links=mk('div','c-downloads');
 drawer.hidden=true;drawer.id='course-contents-'+id;drawer.setAttribute('aria-label','课件目录');toc.setAttribute('aria-controls',drawer.id);toc.setAttribute('aria-expanded','false');
 dhead.append(mk('strong','','课件目录'),button('x','','收起课件目录',()=>toggleMenu('closed',true)));
 const moduleNames=[...new Set(S.map(s=>s.module))];modules.setAttribute('aria-label','目录范围');modules.append(new Option('全部讲次','all'),...moduleNames.map((t,i)=>new Option('第'+(i+1)+'讲 · '+t,''+(i+1))),new Option('已收藏的页','review'));
 links.append(button('download','本讲PPTX','下载当前页所属分讲',()=>download('m'+S[cur-1].mod)),button('download','完整PPTX','下载完整课件',()=>download('full')));
 drawer.append(dhead,modules,list,links);root.append(drawer);
 const announce=mk('span','c-sr');announce.setAttribute('role','status');root.append(announce);
 function timers(){clearTimeout(timer);clearTimeout(leaveTimer)}
 function toggleMenu(v,focus=false){timers();mode=v;drawer.hidden=v==='closed';toc.setAttribute('aria-expanded',!drawer.hidden);if(!drawer.hidden){paintMark();requestAnimationFrame(()=>{if(drawer.hidden)return;const b=list.querySelector('[aria-current=page]');if(b)list.scrollTop+=b.getBoundingClientRect().top-list.getBoundingClientRect().top-Math.max(0,(list.clientHeight-b.offsetHeight)/2);if(focus)b?.focus({preventScroll:true})})}else if(focus)toc.focus({preventScroll:true})}
 function canHover(){return !lens&&matchMedia('(hover:hover) and (pointer:fine)').matches}
 function arm(){if(!canHover()||mode!=='closed')return;clearTimeout(timer);timer=setTimeout(()=>{if(root.isConnected&&root.getClientRects().length&&(!dialog.open||full))toggleMenu('hover')},130)}
 edge.onpointerenter=arm;edge.onpointerleave=()=>clearTimeout(timer);
 root.onpointermove=e=>{if(!canHover()||mode!=='closed'||!full||e.pointerType==='touch')return;const r=dialog.getBoundingClientRect();if(e.clientX-r.left<18&&e.clientY>r.top+14)armOuter();else if(!edge.matches(':hover')&&!toc.matches(':hover')){clearTimeout(timer);outerArmed=false}};
 let outerArmed=false;function armOuter(){if(!outerArmed){outerArmed=true;arm()}}
 // The margin of the modal is also a target; the gutter has no effect on the article.
 const onDialogPointer=e=>{if(!full||!canHover()||mode!=='closed')return;const r=dialog.getBoundingClientRect();if(e.clientX-r.left<18)armOuter();else outerArmed=false};
 drawer.onpointerenter=()=>clearTimeout(leaveTimer);
 drawer.onpointerleave=()=>{if(mode==='hover')leaveTimer=setTimeout(()=>{if(mode==='hover'&&!drawer.matches(':hover')&&!drawer.contains(document.activeElement))toggleMenu('closed')},190)};
 root.onpointerleave=()=>{timers();outerArmed=false;if(mode==='hover'&&!drawer.contains(document.activeElement))toggleMenu('closed')};
 root.addEventListener('pointerdown',e=>{if(mode!=='closed'&&!drawer.contains(e.target)&&!toc.contains(e.target)){toggleMenu('closed');if(e.target.closest('.c-hot')){e.preventDefault();preventHot=performance.now()+340}}});
 function paintMark(){const marked=memory.marks[cur]==='review';book.setAttribute('aria-pressed',marked);book.title=marked?'取消收藏此页':'收藏此页';book.setAttribute('aria-label',book.title);modules.lastElementChild.disabled=!all.some(i=>memory.marks[i]==='review')}
 function sourcePane(s){
  paperPane.replaceChildren(mk('div','c-paper-heading','本页对应原文'));
  let count=0;
  for(const a of s.anchors){
   const x=document.getElementById('u'+a);if(!x)continue;count++;
   const item=mk('article','c-paper-excerpt'),loc=mk('small','','§'+num(a+1)+'　·　原文第'+x.dataset.p+'页');
   const en=mk('p','c-paper-en');en.lang='en';en.textContent=PaperTypeset.raw(x.querySelector('.english'))||'';
   const zh=mk('p','c-paper-zh');zh.textContent=PaperTypeset.raw(x.querySelector('.chinese'))||'';
   const go=button('arrow-up-right','回到阅读位置','关闭课件并在正文中定位本句',()=>{
    const anchor=x.id;dialog.close();setTimeout(()=>{location.hash=anchor;x.scrollIntoView({block:'center'});window.study?.sync(x)},50)
   },'c-source-return');
   item.append(loc,en,zh,go);paperPane.append(item)
  }
  if(!count)paperPane.append(mk('p','smalltext','本页没有关联的句段。'))
 }
 function setParallel(on){
  root.classList.toggle('c-parallel',on);parallel.setAttribute('aria-pressed',on);const label=on?'关闭原文并读':'将相关论文原文与本页课件并排显示';parallel.title=label;parallel.setAttribute('aria-label',label);cap(parallel,'book-open',on?'退出并读':'原文并读');
  if(on)sourcePane(S[cur-1])
 }
 function relist(choose=false){const v=modules.value;seq=v==='review'?all.filter(i=>memory.marks[i]==='review'):v==='all'?all:all.filter(i=>S[i-1].mod===+v);if(!seq.length){modules.value='all';seq=all}
  list.replaceChildren();let prior=0;for(const i of seq){const s=S[i-1];if(s.mod!==prior){list.append(mk('div','c-group-title',`${num(s.mod)}　${s.module}`));prior=s.mod}
   const b=button(null,'',`第${i}页：${s.title}`,()=>{go(i);toggleMenu('closed',true)},'c-thumb');b.dataset.slide=i;const t=mk('img');t.src=s.thumb;t.alt='';t.loading='lazy';t.width=80;t.height=45;
   const tx=mk('span');tx.append(mk('small','',num(i)),mk('span','',s.title));b.append(t,tx);list.append(b)}
  if(choose&&!seq.includes(cur))go(seq[0]);else updateCurrent()}
 modules.onchange=()=>relist(true);
 function updateCurrent(){for(const b of list.querySelectorAll('[data-slide]')){if(+b.dataset.slide===cur)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}}
 function setZoom(v){lens=v;wrap.classList.toggle('c-lens',v);cap(zoom,v?'zoom-out':'zoom-in','');zoom.setAttribute('aria-pressed',v);zoom.setAttribute('aria-label',zoom.title=v?'还原画面':'放大画面');for(const h of [hitL,hitR,edge])h.hidden=v;if(!v){picture.scrollTop=0;picture.scrollLeft=0}}
 function closeQuote(b){openSource=null;refText.replaceChildren();refLinks.querySelectorAll('button').forEach(t=>t.setAttribute('aria-expanded','false'));b?.focus({preventScroll:true})}
 function references(s){closeQuote();refLinks.replaceChildren();for(const a of s.anchors){const x=document.getElementById('u'+a);if(!x)continue;
   const b=button(null,'§'+num(a+1),`就地查看第${a+1}句段`,()=>{if(openSource===a){closeQuote(b);return}closeQuote();openSource=a;b.setAttribute('aria-expanded','true');
    refText.append(mk('small','',`论文第${x.dataset.p}页 · §${num(a+1)}`),button('x','','收起原文',()=>closeQuote(b)));for(const [lang,cls] of [['en','english'],['zh','chinese']]){const p=mk('p',lang==='en'?'c-en':'');p.lang=lang;const text=PaperTypeset.raw(x.querySelector('.'+cls));if(window.fortyEmphasize)p.innerHTML=window.fortyEmphasize(text,a,lang);else p.textContent=text;refText.append(p)}
   });b.setAttribute('aria-expanded','false');refLinks.append(b)}}
 function setFrame(j){const s=S[cur-1];step=j;img.src=s.frames[j];img.alt=s.title+'。'+(j>0&&!steps.hidden?s.stops[j-1]:s.sub);
  root.dataset.courseStep=j;stepDesc.textContent=j===0?s.sub:s.stops[j-1];stepButtons.querySelectorAll('button').forEach((b,i)=>b.setAttribute('aria-pressed',i===j));
  lines.replaceChildren(...s.screen[j].map(x=>mk('li','',x)));memory.step=j;memory.expanded=!steps.hidden}
 function showSteps(show){steps.hidden=!show;stepToggle.setAttribute('aria-expanded',show);setFrame(show?0:last(cur));store()}
 function go(i){if(!seq.includes(i))return;cur=i;const s=S[i-1],at=seq.indexOf(i);setZoom(false);modLabel.textContent=`${num(s.mod)}　${s.module}`;folio.textContent=PAPER.year||'论文图解';root.dataset.coursePage=i;
  const sentenceEnd=s.note.indexOf('。')+1;subtitle.textContent=sentenceEnd?s.note.slice(0,sentenceEnd):s.note;narr.textContent=sentenceEnd?s.note.slice(sentenceEnd):'';paperPage.textContent='原文 p.'+String(s.pages).split(' · ')[0];idx.textContent=`${num(i)} / ${num(S.length)}`;
  steps.hidden=true;stepToggle.hidden=last(i)===0;stepToggle.setAttribute('aria-expanded','false');stepButtons.replaceChildren();if(last(i)>0)for(let j=0;j<=last(i);j++){const b=button(null,j?String(j):'起点',j?`步骤${j}：${s.stops[j-1]}`:'查看初始画面',()=>{setFrame(j);store()});stepButtons.append(b)}
  if(root.classList.contains('c-parallel'))sourcePane(s);
  const focused=document.activeElement;if(prior?.page===i&&Number.isInteger(prior.step)&&prior.step>=0&&prior.step<=last(i)&&(prior.expanded||prior.step<last(i))){steps.hidden=false;stepToggle.setAttribute('aria-expanded','true');setFrame(prior.step)}else setFrame(last(i));prior=null;back.disabled=hitL.disabled=at===0;fwd.disabled=hitR.disabled=at===seq.length-1;
  if([back,hitL,fwd,hitR].includes(focused)&&focused.disabled)picture.focus({preventScroll:true});
  refFold.open=false;textFold.open=false;rail.scrollTop=0;references(s);updateCurrent();paintMark();
  announce.textContent=`第${cur}页，共${S.length}页。${s.title}`;Object.assign(memory,{page:cur,last:true});store();refreshHome();requestAnimationFrame(()=>window.studyCourse?.(root,s))}
 function flip(d){const idx=seq.indexOf(cur)+d;if(idx>=0&&idx<seq.length)go(seq[idx])}
 function collapse(){if(mode!=='closed'){toggleMenu('closed',true);return true}if(openSource!==null&&refFold.open){closeQuote(refLinks.querySelector('[aria-expanded=true]'));return true}if(lens){setZoom(false);zoom.focus({preventScroll:true});return true}return false}
 function clear(){toggleMenu('closed');timers();dialog.removeEventListener('pointermove',onDialogPointer)}
 function present(v){full=v;root.classList.toggle('c-large',v);expand.hidden=v;parallel.hidden=!v||matchMedia('(max-width:730px)').matches;close.setAttribute('aria-label',close.title=v?'关闭放映，返回原阅读位置':'收起段旁课件');dialog.removeEventListener('pointermove',onDialogPointer);if(v)dialog.addEventListener('pointermove',onDialogPointer)}
 root.addEventListener('keydown',e=>{if(e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
  if(e.key==='Escape'){if(collapse()){e.preventDefault();e.stopPropagation()}return}
  if(mode!=='closed'||lens||e.target.closest('select,input,textarea,details,.c-steps'))return;
  const d={ArrowRight:1,ArrowDown:1,PageDown:1,ArrowLeft:-1,ArrowUp:-1,PageUp:-1}[e.key];if(d){e.preventDefault();flip(d)}else if(e.key==='Home'||e.key==='End'){e.preventDefault();go(e.key==='Home'?seq[0]:seq.at(-1))}});
 // Consume a vertical gesture once, including its inertial tail. A reversed gesture can turn back immediately.
 let lastWheel=-Infinity,sum=0,sign=0,latched=false,preventHot=-Infinity;
 root.addEventListener('wheel',e=>{
  if(e.ctrlKey||e.metaKey||e.shiftKey||lens||mode!=='closed'||e.target.closest('.c-drawer,details,.c-steps,select,input,textarea')||(!full&&!wrap.contains(e.target)))return;
  if(e.target.closest('.c-guide')&&rail.scrollHeight>rail.clientHeight+2)return;
  if(e.target.closest('.c-paper-pane')&&paperPane.scrollHeight>paperPane.clientHeight+2)return;
  const dy=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?picture.clientHeight:1);if(!dy||Math.abs(e.deltaX)>Math.abs(e.deltaY))return;
  const now=performance.now(),sg=Math.sign(dy),gap=now-lastWheel;
  if(gap>185||sg!==sign){sum=0;latched=false}lastWheel=now;sign=sg;
  const boundary=sg<0?cur===seq[0]:cur===seq.at(-1);if(!full&&boundary&&!latched)return;
  e.preventDefault();if(latched)return;sum+=Math.abs(dy);if(sum>=32){latched=true;flip(sg)}
 },{passive:false});
 let touch=null;
 wrap.addEventListener('touchstart',e=>{touch=!lens&&mode==='closed'&&e.touches.length===1?[e.touches[0].clientX,e.touches[0].clientY]:null},{passive:true});
 wrap.addEventListener('touchcancel',()=>{touch=null});
 wrap.addEventListener('touchend',e=>{
  if(!touch||lens||e.touches.length){touch=null;return}
  const x=e.changedTouches[0].clientX,dx=x-touch[0],dy=e.changedTouches[0].clientY-touch[1];touch=null;
  const swipe=Math.abs(dx)>45&&Math.abs(dx)>Math.abs(dy)*1.35,tap=Math.abs(dx)<9&&Math.abs(dy)<9;
  if(!swipe&&!tap)return;if(e.cancelable)e.preventDefault();
  const rect=wrap.getBoundingClientRect();flip(swipe?(dx<0?1:-1):(x<rect.left+rect.width/2?-1:1));preventHot=performance.now()+320;
 },{passive:false});
 const api={root,controls:{close},present,clear,collapse};relist();go(n);present(false);return api
}
window.openStudySlide=openCourse;
const linked=new Map();for(const s of S)for(const a of s.anchors){if(!linked.has(a))linked.set(a,[]);linked.get(a).push(s)}
for(const [a,slides] of linked){const unit=document.getElementById('u'+a);if(!unit)continue;const main=slides.some(s=>s.anchors[0]===a),line=main?mk('div','course-entryline'):unit.querySelector('.idline'),wrap=mk('div','course-pane-body');wrap.hidden=true;wrap.id='inline-course-'+a;if(main)unit.after(line);(main?line:unit).after(wrap);
 for(const s of slides){const trigger=button('play',main?`课件 ${num(s.i)}　${s.title}`:'课件 '+s.i,`就地查看第${s.i}页：${s.title}`,()=>{
  if(inline?.trigger===trigger){inline.dismiss(true);return}const top=unit.getBoundingClientRect().top;if(inline)inline.dismiss(false);
  const dismiss=restore=>{inline?.player.clear();wrap.hidden=true;wrap.replaceChildren();trigger.setAttribute('aria-expanded','false');inline=null;if(restore){trigger.focus({preventScroll:true});window.scrollBy(0,unit.getBoundingClientRect().top-top)}};
  wrap.hidden=false;const p=make(s.i,dismiss);wrap.append(p.root);inline={wrap,trigger,player:p,dismiss};trigger.setAttribute('aria-expanded','true');window.scrollBy(0,unit.getBoundingClientRect().top-top);
 },'slide-entry');trigger.dataset.linkedPage=s.i;trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-controls',wrap.id);line.append(trigger)}
}
})();
