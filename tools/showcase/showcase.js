// Copyright (C) 2026 cheer · SPDX-License-Identifier: AGPL-3.0-only
// Integration for the public lesson. No server, worker, remote assets or model.
addEventListener('DOMContentLoaded',()=>{
'use strict';
const q=s=>document.querySelector(s), id=k=>document.getElementById(k), all=s=>Array.from(document.querySelectorAll(s));
const node=(tag,text='',cls='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=text;return el};
const button=(name,fn,cls='')=>{const b=node('button',name,cls);b.type='button';b.onclick=fn;return b};
const format=(where,s)=>PaperTypeset.render(where,s,true);
const icons={nav:'M4 5h16M4 12h16M4 19h16',find:'M18 10A7.5 7.5 0 1 1 3 10a7.5 7.5 0 0 1 15 0Zm-2 6 5 5',book:'M12 6Q6 3 2 5v14q4-2 10 1 6-3 10-1V5q-5-2-10 1Zm0 0v14',side:'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2Zm9 0v16',moon:'M20 14A8.5 8.5 0 0 1 10 4a8.6 8.6 0 1 0 10 10Z',sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',map:'M3 4h7v5H3zM14 15h7v5h-7zM14 4h7v5h-7zM10 6.5h4M6.5 9v8.5H14',lab:'M9 3h6M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15l4-1 6 1',sigma:'M19 6V4H5l8 8-8 8h14v-2',link:'M9 5h10v10M19 5 5 19'};
function icon(k){const s=document.createElementNS('http://www.w3.org/2000/svg','svg'),p=document.createElementNS(s.namespaceURI,'path');for(const [a,b] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.7,'stroke-linecap':'round','stroke-linejoin':'round',width:17,height:17,'aria-hidden':'true'}))s.setAttribute(a,b);p.setAttribute('d',icons[k]);s.append(p);return s}
function tool(b,k,label,show=true){b.replaceChildren(icon(k));if(show)b.append(node('span',label));b.title=label;b.setAttribute('aria-label',label);return b}
const repo='https://github.com/Cheeeer7/paper-studio';
function external(label,path=''){const a=node('a',label);a.href=repo+path;a.target='_blank';a.rel='noopener noreferrer';return a}
for(const [k,sym,label,shown] of [['navBtn','nav','目录',false],['find','find','搜索',true],['notesBtn','side','释读',true],['glossary','book','概念',true]])tool(id(k),sym,label,shown);
id('find').append(node('kbd','Ctrl K'));id('mode').before(node('span','','vline'));id('notesBtn').before(node('span','','vline'));id('skin').before(node('span','','vline'));
id('larger').setAttribute('aria-label','增大字号');id('smaller').setAttribute('aria-label','减小字号');
const mapBtn=tool(button('',()=>openMap()),'map','论文脉络',false);mapBtn.id='mobile-map';id('notesBtn').before(mapBtn);
const mode=id('mode');function setTheme(dark){document.documentElement.dataset.theme=dark?'night':'light';tool(id('skin'),dark?'sun':'moon',dark?'切换浅色':'切换深色',false);put('theme',dark?'night':'light')}
setTheme(get('theme',matchMedia('(prefers-color-scheme:dark)').matches?'night':'light')==='night');id('skin').onclick=()=>setTheme(document.documentElement.dataset.theme!=='night');
const mainPairs=all('main .pair'),number=k=>String(+k.slice(1)+1).padStart(2,'0');
all('.chapter .legend').forEach((el,i)=>el.textContent=String(i+1).padStart(2,'0'));
function syncNote(){const item=PAPER.units[current.id];id('insight').textContent=item.title;id('unit-tag').textContent='§ '+number(current.id);format(id('meaning'),item.body);format(id('syntax'),item.syntax);id('related').replaceChildren(...item.terms.map(key=>button(PAPER.terms[key][0],()=>term(key))));id('grammar').open=false;id('margin').scrollTop=0;put('unit',current.id)}
const before=get('unit','');if(id(before)?.matches('.pair'))select(id(before));syncNote();
const observer=new MutationObserver(()=>{if(id('unit-tag').textContent!=='§ '+number(current.id))syncNote()});observer.observe(q('main'),{subtree:true,attributes:true,attributeFilter:['class']});
const reveal=()=>{if(mode.value==='focus'){mode.value='both';mode.dispatchEvent(new Event('change'))}notes(true)};
for(const el of mainPairs){el.addEventListener('click',e=>{if(!e.target.closest('a,button')&&!getSelection()?.toString()&&mode.value!=='focus')reveal()});el.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' ')reveal()})}
q('.dismiss-note').onclick=()=>notes(false);id('notesBtn').onclick=()=>{if(mode.value==='focus'||id('notesBtn').getAttribute('aria-pressed')!=='true')reveal();else notes(false)};
function sample(){const deg=+id('slope').value,d=+id('shift').value,m=Math.tan(deg*Math.PI/180),e=d*m;
 const signed=(x,fixed=false)=>(x<0?'−':x>0?'+':'')+(fixed?Math.abs(x).toFixed(2):Math.abs(x))+' m';
 id('angle').value=deg+'°';id('metres').value=signed(d);id('height').value=signed(e,true);
 for(const slider of [id('slope'),id('shift')]){slider.style.setProperty('--at',(100*(+slider.value-slider.min)/(slider.max-slider.min))+'%');slider.setAttribute('aria-valuetext',slider===id('slope')?deg+'度':d+'米')}
 const X=155+d*8,Y=87-e*8,segment=`M0 ${87+155*m}L310 ${87-155*m}`;id('slope-line').setAttribute('d',segment);id('shade-ice').setAttribute('d',segment+'V176H0Z');
 id('triangle').setAttribute('d',`M155 87H${X}V${Y}Z`);id('rise').setAttribute('d',`M${X} 87V${Y}`);id('sample').setAttribute('cx',X);id('sample').setAttribute('cy',Y);
 const a=id('label-a'),b=id('label-b');a.setAttribute('x',d>0?139:162);a.setAttribute('y',d>0?78:104);b.setAttribute('x',d>0?X+7:X-16);b.setAttribute('y',d>0?Y+15:Y-7);b.textContent=d===0?'':'B';a.textContent=d===0?'A = B':'A';q('.plot svg').setAttribute('aria-label',`坡角${deg}度，水平采样偏移${d}米，表观高差${e.toFixed(2)}米。`);
}
for(const k of ['slope','shift'])id(k).oninput=sample;id('reset-lab').onclick=()=>{id('slope').value=30;id('shift').value=-4;sample()};sample();
const panel=id('demo-panel'),body=id('panel-body');function show(title){id('panel-title').textContent=title;body.replaceChildren();if(!panel.open)panel.showModal();panel.scrollTop=0}
function glossary(){show('概念索引');for(const [key,[cn,en]] of Object.entries(PAPER.terms)){const b=button(cn,()=>term(key),'field-term');b.append(node('span',en));body.append(b)}}
function term(key){show('概念释读');const [cn,en,definition,related,next]=PAPER.terms[key];body.append(node('h3',cn),node('span',en,'detail-en'));for(const [name,value] of [['定义',definition],['从哪里来 · 怎样区分',related]]){const p=node('p');format(p,value);body.append(node('h4',name),p)}
 const relatedRow=node('div','','term-toc');for(const [k,v] of Object.entries(PAPER.units))if(v.terms.includes(key))relatedRow.append(button('§ '+number(k),()=>{panel.close();notes(!small());locate(k)}));body.append(node('h4','文中位置'),relatedRow);const foot=node('footer');foot.append(button('‹ 概念索引',glossary),button(PAPER.terms[next][0]+' ›',()=>term(next),'term-link'));body.append(foot)}
id('glossary').onclick=glossary;
function proof(){show('高差公式 · 逐步推导');const intro=node('p');format(intro,'取最陡上坡为正向。比较的是同一静止表面在两个水平位置上的高程。');body.append(intro);
 let shown=1;const list=node('div');for(const [i,[tex,desc]] of PAPER.steps.entries()){
  const step=node('div','','step'),text=node('div'),eq=node('div');PaperTypeset.equation(eq,tex);text.append(eq,node('div',desc));step.append(node('small','0'+(i+1)),text);step.dataset.step=i;list.append(step)
 }
 const nav=node('footer'),prev=button('上一步',()=>{shown--;paint()}),next=button('下一步',()=>{if(shown===PAPER.steps.length){panel.close();lab()}else{shown++;paint()}}),counter=node('span');nav.append(prev,counter,next);body.append(list,nav);
 function paint(){Array.from(list.children).forEach((n,i)=>n.hidden=i>=shown);counter.textContent=shown+' / '+PAPER.steps.length;prev.disabled=shown===1;next.textContent=shown===PAPER.steps.length?'回到实验':'下一步';if(shown>1)nav.scrollIntoView({block:'nearest'})}paint()
}
function lab(){reveal();requestAnimationFrame(()=>{id('margin').scrollTop=id('experiment').offsetTop-48;id('slope').focus({preventScroll:true})})}
q('[data-action=proof]').onclick=proof;
function tools(where){where.append(node('div','研读工具','action-head'));for(const [key,label,fn] of [['map','论文脉络',()=>openMap()],['lab','坡面实验',lab],['sigma','公式推导',proof],['book','概念索引',glossary]]){const b=button('',()=>{id('drawer').close();fn()},'rail-tool');tool(b,key,label);where.append(b)}const refs=node('div','','repo-links');refs.append(external('GitHub 仓库 ↗'),external('Windows 下载 ↗','/releases/latest'));where.append(refs)}
for(const el of [id('links'),id('mobileLinks')])tools(el);
const story=id('story'),frame=id('scene'),nodes=id('nodes');let z=1,x=0,y=0,baseW=0,f=1,drag,lock=false;
function reposition(){const width=nodes.offsetWidth*f,height=nodes.offsetHeight*f,bw=frame.clientWidth,bh=frame.clientHeight;
 x=width<=bw?(bw-width)/2:Math.min(14,Math.max(bw-width-14,x));y=height<=bh?(bh-height)/2:Math.min(16,Math.max(bh-height-16,y));nodes.style.transform=`translate(${x}px,${y}px) scale(${f})`}
function mapDraw(reset=false){if(!story.open)return;const ratio=Math.max(0,Math.min(1,(frame.clientHeight/2-y)/(nodes.offsetHeight*f||1)));baseW=Math.min(540,frame.clientWidth-34);nodes.style.width=baseW+'px';nodes.replaceChildren();const detail=z>=1.35,deep=z>=1.95;
 const jump=k=>{if(lock)return;story.close();notes(!small());locate(k)};
 for(const [i,s] of PAPER.sections.entries()){
  const section=node('div','','region'),content=node('div'),pairs=Object.entries(PAPER.units).filter(([,v])=>v.section===s.id),head=button('',()=>jump(pairs[0][0]),'map-topic');head.append(node('span',s.role),node('b',s.title));content.append(head);
  if(detail)for(const [k,item] of pairs){const b=button('',()=>jump(k),'map-detail');b.append(node('b','§ '+number(k)),document.createTextNode(deep?id(k).querySelector('.chinese').textContent:item.title));if(deep)format(b,'**§ '+number(k)+'**　'+PaperTypeset.raw(id(k).querySelector('.chinese')));content.append(b)}section.append(node('i','0'+(i+1)),content);nodes.append(section)
 }
 f=detail?Math.min(1.28,1+(z-1.35)*.24):Math.min(1,(frame.clientHeight-20)/nodes.offsetHeight)*z;
 x=(frame.clientWidth-baseW*f)/2;y=reset?14:frame.clientHeight/2-ratio*nodes.offsetHeight*f;reposition();id('fit-story').textContent=Math.round(z*100)+'%';id('level').textContent=deep?'句子':detail?'推理节点':'章节';id('zoom-more').disabled=z>=2.5;id('zoom-less').disabled=z<=.7;
}
function openMap(){story.showModal();z=1;lock=false;mapDraw(true);frame.focus({preventScroll:true})}
function zoom(dx){const old=z;z=Math.min(2.5,Math.max(.7,Math.round((z+dx)*100)/100));if(old!==z)mapDraw()}
id('zoom-less').onclick=()=>zoom(-.5);id('zoom-more').onclick=()=>zoom(.5);id('fit-story').onclick=()=>{z=1;mapDraw(true)};frame.addEventListener('wheel',e=>{e.preventDefault();zoom(e.deltaY<0?.25:-.25)},{passive:false});frame.onpointerdown=e=>{lock=false;drag={sx:e.clientX,sy:e.clientY,x,y,id:e.pointerId}};frame.onpointermove=e=>{if(!drag||drag.id!==e.pointerId)return;const dx=e.clientX-drag.sx,dy=e.clientY-drag.sy;if(Math.abs(dx)+Math.abs(dy)<5)return;lock=true;frame.setPointerCapture(e.pointerId);x=drag.x+dx;y=drag.y+dy;reposition()};frame.onpointercancel=frame.onpointerup=()=>{drag=undefined;setTimeout(()=>lock=false,120)};
frame.onkeydown=e=>{if(['+','=','-','0','ArrowLeft','ArrowRight','ArrowDown','ArrowUp'].includes(e.key))e.preventDefault();else return;if(e.key==='0')id('fit-story').click();else if(['+','=','-'].includes(e.key))zoom(e.key==='-'?-.5:.5);else{x+=({ArrowLeft:48,ArrowRight:-48})[e.key]||0;y+=({ArrowUp:48,ArrowDown:-48})[e.key]||0;reposition()}};
frame.addEventListener('focusin',e=>{if(e.target===frame)return;const r=e.target.getBoundingClientRect(),box=frame.getBoundingClientRect();if(r.bottom>box.bottom)y-=r.bottom-box.bottom+10;if(r.top<box.top)y+=box.top-r.top+10;frame.scrollTop=frame.scrollLeft=0;reposition()});
addEventListener('resize',()=>{if(story.open)mapDraw()});
const anchor=()=>{const el=mainPairs.find(u=>u.getBoundingClientRect().bottom>84);if(!el)return null;return {id:el.id,offset:el.getBoundingClientRect().top}};
function restore(mark){if(!mark||!id(mark.id)?.matches('.pair')||!Number.isFinite(mark.offset))return;window.scrollBy(0,id(mark.id).getBoundingClientRect().top-mark.offset)}
let keep,debounce;for(const el of [mode,id('smaller'),id('larger'),id('notesBtn')]){const event=el===mode?'change':'click';el.addEventListener(event,()=>{keep=anchor()},true);el.addEventListener(event,()=>{if(el===mode){if(mode.value==='focus')notes(false);else if(!small())notes(true)}requestAnimationFrame(()=>restore(keep))})}
const narrow=matchMedia('(max-width:730px)');narrow.addEventListener('change',()=>{id('margin').classList.remove('mobile');notes(!small()&&mode.value!=='focus')});
function savePos(){if(!q('dialog[open]'))put('demo-pos',scrollY<30?null:anchor())}
const saved=get('demo-pos',null);if('scrollRestoration' in history)history.scrollRestoration='manual';
addEventListener('scroll',()=>{clearTimeout(debounce);debounce=setTimeout(savePos,220)},{passive:true});addEventListener('pagehide',savePos);document.addEventListener('visibilitychange',()=>{if(document.hidden)savePos()});
if(saved&&(!location.hash||performance.getEntriesByType('navigation')[0]?.type==='reload'))document.fonts.ready.then(()=>requestAnimationFrame(()=>restore(saved)));
if(mode.value==='focus')notes(false);
});


