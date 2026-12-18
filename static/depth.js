(()=>{
'use strict';
const el=(tag,cls='',txt='')=>{let n=document.createElement(tag);n.className=cls;n.textContent=txt;return n};
const btn=(label,fn,icon='',text='')=>{
 const b=el('button','dp-btn');b.type='button';b.title=label;b.setAttribute('aria-label',label);
 if(icon)b.innerHTML='<svg class="c-icon" aria-hidden="true"><use href="#study-icon-'+icon+'"/></svg>';
 if(text||!icon)b.append(text||label);
 b.onclick=e=>{e.stopPropagation();fn(b)};return b
};
const signature=s=>{let h=2166136261;for(const ch of s){h^=ch.codePointAt(0);h=Math.imul(h,16777619)}return (h>>>0).toString(36)};
const mark=(scope,anchor,key)=>'detail-'+scope+'-'+anchor+'-'+signature(key);
const get=id=>PS.get('personal',id,null);
const save=(id,value)=>PS.commit('personal',id,value);
const tray=el('div','dp-tray');tray.hidden=true;tray.setAttribute('role','toolbar');tray.onpointerdown=e=>e.preventDefault();
const visible=new Set(),runs=new Map();
let choice=null,lock=0;
const panel=()=>document.getElementById('termPanel');
const hide=()=>{tray.hidden=true;choice=null};
function pop(rect,buttons){
 const parent=document.querySelector('#course-dialog[open]')||document.body;
 if(tray.parentElement!==parent)parent.append(tray);
 tray.replaceChildren(...buttons);tray.hidden=false;
 const w=tray.offsetWidth,h=tray.offsetHeight;
 tray.style.left=Math.max(6,Math.min(innerWidth-w-8,rect.left))+'px';
 tray.style.top=Math.max(6,Math.min(innerHeight-h-8,rect.top>h+12?rect.top-h-6:rect.bottom+6))+'px'
}
async function request(anchor,task,host){
 if(SESSION.secret)throw Error('秘文仅使用本地解释');
 if(runs.size)throw Error('已有一项讲解正在生成。');
 const ctl=new AbortController(),timer=setTimeout(()=>ctl.abort('timeout'),180000);
 runs.set(host,ctl);host.classList.add('depth-busy');host.setAttribute('aria-busy','true');
 const status=el('span','dp-status','正在补充…');status.setAttribute('role','status');
 const stop=btn('停止生成',()=>ctl.abort(),'x');status.append(stop);host.after(status);
 const cancel=()=>ctl.abort();
 window.addEventListener('shelf-forgotten',cancel);
 try{
  const r=await FortyAsk.explain(anchor,task,ctl.signal,s=>{status.firstChild.nodeValue='正在讲解 · '+s.length+'字'});
  if(!r.text||ctl.signal.aborted)throw Error('未完成');
  return r
 }catch(e){throw Error(ctl.signal.aborted?ctl.signal.reason==='timeout'?'请求超时，原解释已保留。':'已停止生成。':e.message)}
 finally{clearTimeout(timer);window.removeEventListener('shelf-forgotten',cancel);runs.delete(host);host.classList.remove('depth-busy');host.removeAttribute('aria-busy');status.remove()}
}
function notice(host,msg){
 const hint=el('div','dp-failure',msg);hint.setAttribute('role','status');
 if(!SESSION.secret&&/Key|连接|问读|401|403/.test(msg))hint.append(btn('连接设置',()=>{
  if(!panel().hidden)panel().querySelector('.ps-head button:last-child').click();
  document.querySelector('#course-dialog[open]')?.close();
  document.querySelector('[data-tab=ai]')?.click();notes(true);
  const m=document.getElementById('margin');if(m)m.classList.add('floatOpen');
  const d=document.getElementById('remoteSettings');if(d){d.open=true;d.scrollIntoView({block:'nearest'})}
 }));
 hint.append(btn('关闭提示',()=>hint.remove(),'x'));host.parentElement?.querySelector(':scope>.dp-failure')?.remove();host.after(hint)
}
function keepPosition(host,action){
 const box=host.closest('.ps-panel,#margin,.c-guide'),top=host.getBoundingClientRect().top;
 action();if(box&&host.isConnected)box.scrollTop+=host.getBoundingClientRect().top-top
}
function summary(host,scope,anchor,sense='',prepared=''){
 if(host.dataset.dp||host.children.length||!host.textContent.trim()||!document.getElementById(anchor))return;
 const original=host.textContent,base=[sense,original,document.getElementById(anchor)?.dataset.n,FortyAsk.doc?.(anchor)?.text].join('|');
 const id=mark(scope,anchor,base),lasting=scope==='paragraph';
 host.dataset.dp=id;
 const body=el('span','dp-body',original),actions=el('span','dp-controls');host.replaceChildren(body,actions);
 function draw(open){
  const row=get(id),record=row?.base===signature(base)?row:null;
  body.replaceChildren();body.classList.remove('ps-doc');actions.replaceChildren();
  body._source=open&&record?original.slice(0,record.a)+record.text+original.slice(record.b):original;
  if(open&&record){
   body.append(original.slice(0,record.a),el('span','dp-insert',record.text),original.slice(record.b));
   actions.append(el('small','',''+(record.model?'AI详解':'详解')),btn('恢复原解释',()=>toggle(false),'rotate-ccw'));
   actions.append(btn('加入笔记草稿',()=>{
    if(!panel().hidden)panel().querySelector('.ps-head button:last-child').click();
    document.querySelector('#course-dialog[open]')?.close();study.open('notes',document.getElementById(anchor),body._source);
    document.getElementById('margin')?.classList.add('floatOpen')
   },'bookmark'));
  }else{
   body.textContent=original;
   if(record||prepared||!SESSION.secret)actions.append(btn(record?'展开已有详解':prepared?'展开详细解释':'AI补充解释',()=>record?toggle(true):explain(0,original.length),'chevrons-right',record?'详解':''))
  }
  host.classList.toggle('dp-open',!!(open&&record));
 }
 function toggle(on){
  if(lasting&&get(id))save(id,{...get(id),show:on});
  if(on)visible.add(id);else visible.delete(id);
  keepPosition(host,()=>draw(on))
 }
 async function explain(a,b){
  hide();getSelection()?.removeAllRanges();
  if(!original.slice(a,b).trim())return;
  const key=mark(scope,anchor,base+'|'+a+':'+b),old=get(key);
  let result=old&&old.base===signature(base)&&old.a===a&&old.b===b?old:null;
  try{
   if(!result){
    if(prepared&&a===0&&b===original.length)result={text:prepared};
    else{
     if(SESSION.secret)return;
     result=await request(anchor,{类型:lasting?'段落释读':'解释片段',讲解对象:sense,完整解释:original,所选解释:original.slice(a,b)},body)
    }
    result={...result,base:signature(base),a,b,anchor,source:'随文详解',show:lasting};
    await save(key,result)
   }
   await save(id,{...result,show:lasting});if(host.isConnected)toggle(true)
  }catch(e){notice(host,e.message)}
 }
 body._expand=explain;body._original=original;body.title='选中解释可局部展开，三击展开整段';
 draw(lasting&&get(id)?.show===true)
}
function bind(){
 const workspace=document.getElementById('workspace'),k=study.ctx.id;
 for(const part of workspace.querySelectorAll('.lesson-fold>p,.lesson-limit'))summary(part,'side',k,'推理与句法');
 const paragraph=workspace.querySelector('.sp-pane>h3+p:not(.smalltext)');
 if(paragraph&&study.tab==='evidence')summary(paragraph,'paragraph',k,'段落释读',PAPER.depth?.[k]);
 for(const n of workspace.querySelectorAll('.rel>p,.refcard>p:not([lang]),.sp-concept>span')){
  if(n.matches('.sp-concept>span')&&!n.dataset.checked){
   n.dataset.checked=1;const textNode=n.lastChild;
   if(textNode?.nodeType===3){const inner=el('span','dp-concept',textNode.textContent);textNode.replaceWith(inner);summary(inner,'concept',k,n.previousElementSibling?.textContent)}
  }else if(n.matches('p'))summary(n,'side',k,n.parentElement.querySelector('h4,summary')?.textContent)
 }
 const p=panel();if(!p||p.hidden)return;
 const t=PAPER.terms.find(t=>t.id===p.dataset.sense);
 const a=[p.dataset.anchor,...(t?.sources||[]),k].find(id=>document.getElementById(id)?.matches('.pair,.plate,.tablebox,.bib'));
 for(const n of p.querySelectorAll(':scope>p,:scope>details>p,.dp-reason,.ps-cross-term>p')){
  if(!a||n.classList.contains('ps-equation')||n.closest('.ps-cross-term')||n.parentElement.querySelector(':scope>summary')?.textContent.startsWith('结合本句')&&!n.matches('.ps-use'))continue;
  summary(n,'concept',a,t?.name||p.querySelector('h2')?.textContent,n.matches('.ps-brief')?t?.detail:'')
 }
}
function selection(){
 const s=getSelection();if(!s?.rangeCount||s.isCollapsed)return;
 const range=s.getRangeAt(0),start=range.startContainer.parentElement,end=range.endContainer.parentElement;
 const line=start?.closest('.dp-line'),last=end?.closest('.dp-line');
 if(line&&last&&line.parentElement===last.parentElement&&(!start.closest('.dp-body')||line!==last)){
  const from=+line.dataset.step,to=+last.dataset.step;
  const plan=line.parentElement._explain;if(plan){choice=()=>plan(from,to);pop(range.getBoundingClientRect(),[btn('补全所选推导',()=>choice?.(),'layers','补全推导')])}return
 }
 const body=start?.closest('.dp-body');
 if(!body||!body.contains(range.endContainer)||body._source!==body._original||SESSION.secret)return;
 const bounds=PaperTypeset.offset(body,range,body._original);if(!bounds)return;
 const [a,b]=bounds;
 choice=()=>body._expand(a,b);pop(range.getBoundingClientRect(),[btn('解释这句话',()=>choice?.(),'chevrons-right','展开解释'),btn('复制所选文字',()=>{navigator.clipboard?.writeText(PaperTypeset.selected(range));hide()},'book-open')])
}
document.addEventListener('pointerdown',e=>{if(!tray.contains(e.target))hide()},true);
document.addEventListener('pointerup',e=>{if(!tray.contains(e.target))setTimeout(()=>{if(performance.now()>lock)selection()},25)});
document.addEventListener('contextmenu',e=>{
 if(e.target.closest('.dp-body,.dp-line')){e.preventDefault();selection();if(!choice){const n=e.target.closest('.dp-body');if(n&&!SESSION.secret&&n._original===n._source)pop({left:e.clientX,top:e.clientY,bottom:e.clientY},[btn('展开解释',()=>n._expand(0,n._source.length))])}}
});
document.addEventListener('click',e=>{
 const n=e.target.closest('.dp-body');if(!n||e.detail!==3||SESSION.secret)return;
 lock=performance.now()+150;getSelection()?.removeAllRanges();if(n._source===n._original)n._expand(0,n._source.length)
});
document.addEventListener('scroll',hide,true);
document.addEventListener('keyup',e=>{if(e.shiftKey)selection()});
document.addEventListener('keydown',e=>{
 if(e.key!=='Escape')return;
 if(!tray.hidden){hide();e.preventDefault();e.stopImmediatePropagation();return}
 if(runs.size){runs.values().next().value.abort();e.preventDefault();e.stopImmediatePropagation()}
},true);
const observe=new MutationObserver(bind);
observe.observe(document.getElementById('workspace'),{childList:true,subtree:true});
addEventListener('DOMContentLoaded',()=>{observe.observe(panel(),{childList:true,subtree:true});bind()});
function formula(f,t,k,preview){
 const base=t.formula,defs=base.lemmas||{},anchor=base.anchor||[k,...t.sources].find(a=>document.getElementById(a)),parents=[];
 f.classList.add('dp-formula');
 const wrap=el('div','dp-proof');f.append(wrap);
 function show(key='',restore=0){
  const g=key?defs[key]:base;if(!g)return;
  const steps=key?g.steps:t.derivation||[];
  const list=el('div','dp-lines'),display=el('div','dp-proof-content');
  if(key)display.append(btn('返回上一层推导',()=>{const back=parents.pop();wrap.replaceChildren(back.display);panel().scrollTop=back.y;back.trigger?.focus({preventScroll:true})},'arrow-left','上一级'),el('h4','',g.name));
  if(g.start)display.append(el('small','','从这里出发'),el('div','dp-math',g.start));
  let first=null;
  function range(a,b){
   first=a;for(const l of list.children)l.classList.toggle('dp-chosen',+l.dataset.step>=Math.min(a,b)&&+l.dataset.step<=Math.max(a,b))
  }
  async function explain(a,b,online=false){
   hide();getSelection()?.removeAllRanges();if(a>b)[a,b]=[b,a];
   const from=a?steps[a-1].equation:g.start,to=steps[b].equation;
   const slice=steps.slice(a,b+1),source=JSON.stringify([t.id,key,from,slice,g.variables]);
   const id=mark('proof',anchor,source),target=list.children[b],existing=target.querySelector(':scope>.dp-extra');
   if(existing&&existing.dataset.key===id&&!online){existing.remove();range(-1,-1);first=null;return}
   range(a,b);existing?.remove();
   const extra=el('div','dp-extra');extra.dataset.key=id;
   const body=el('div','dp-working');extra.append(body);
   const close=btn('收起补充推导',()=>{runs.get(body)?.abort();extra.remove();range(-1,-1);first=null},'x');
   extra.prepend(close);target.append(extra);
   const stored=get(id);
   if(!online)for(const step of slice)for(const line of step.between||[]){
    body.append(el('div','dp-math',line.equation),el('p','dp-reason',line.reason))
   }
   if(stored?.text&&!online){body.append(el('small','','AI补充'),el('p','dp-reason',stored.text));return}
   if(!online&&body.hasChildNodes()){
    if(!SESSION.secret)body.append(btn('继续细化这段推导',()=>explain(a,b,true),'layers','继续细化'));return
   }
   if(SESSION.secret){body.append(el('p','',slice.map(v=>v.reason).join('\n')));return}
   try{
    const result=await request(anchor,{类型:'推导',起式:from,目标式:to,依次经过:slice.map(s=>[s.equation,s.reason]),辅助关系:slice.flatMap(s=>(s.uses||[]).map(id=>defs[id]?.expression)),符号:g.variables||base.variables},body);
    body.append(el('small','','AI补充'),el('p','dp-reason',result.text));await save(id,{...result,anchor,from,to})
   }catch(e){notice(body,e.message)}
   if(extra.isConnected)extra.scrollIntoView({block:'nearest'})
  }
  list._explain=explain;
  steps.forEach((s,i)=>{
   const line=el('div','dp-line'),eq=el('div','dp-math',s.equation||s.expression),num=btn('展开第'+(i+1)+'步',()=>explain(i,i),'',''+(i+1));
   line.dataset.step=i;num.classList.add('dp-num');line.append(num,eq);
   eq.title='单击补全这一步，Shift单击连续多步';eq.tabIndex=0;eq.setAttribute('role','button');
   eq.onclick=e=>{if(getSelection()?.toString()&&!e.shiftKey)return;explain(e.shiftKey&&first!==null?first:i,i)};
   eq.onmousedown=e=>{if(e.shiftKey)e.preventDefault()};
   eq.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();explain(e.shiftKey&&first!==null?first:i,i)}};
   line.append(el('p','dp-reason',s.reason||s.explanation||''));
   const links=el('div','dp-refs');if(s.origin)links.append(el('small','',s.origin));
   for(const ref of s.sources||[])preview(links,ref);
   for(const other of s.uses||[])if(defs[other])links.append(btn('展开依据：'+defs[other].name,trigger=>{parents.push({display,trigger,y:panel().scrollTop});show(other);openFormula(panel())},'layers',defs[other].name));
   line.append(links);list.append(line)
  });
  display.append(list);
  if(!steps.length||steps.at(-1)?.equation!==g.expression)display.append(el('div','dp-math',g.expression||g.equation||g));
  if(g.variables?.length){const terms=el('details','dp-vars');terms.append(el('summary','','符号和单位'));for(const v of g.variables)terms.append(el('p','',[v.symbol,v.meaning,v.unit].join(' · ')));display.append(terms)}
  wrap.replaceChildren(display);if(restore)panel().scrollTop=restore
 }
 show()
}
function openFormula(p){
 const f=p.querySelector('.dp-formula');if(!f)return;
 f.open=true;p.scrollTop+=f.getBoundingClientRect().top-p.getBoundingClientRect().top-60
}
window.PaperDepth={request,formula,openFormula};
})();
