/* Optional, local-only reading comparison. No telemetry, timers or event log until opt-in. */
(()=>{
 'use strict';
 if(typeof SESSION==='undefined'||SESSION.secret||!window.PaperLayout||!document.getElementById('skin'))return;
 const by=id=>document.getElementById(id),key='paper-studio.study-trials.1:'+PAPER.id;
 const panel=by('workspace'),lang=by('mode');
 if(!panel||!lang||!Object.keys(PAPER.lessons||{}).length)return;
 const make=(parent,tag,text='',cls='')=>{
  const e=document.createElement(tag);e.className=cls;e.textContent=text;parent.append(e);return e
 };
 const css=make(document.head,'style');
 css.textContent=[
  '#reading-eval{color:var(--muted);padding:3px 6px;font-size:14px;min-width:30px;display:inline-flex;align-items:center;justify-content:center}',
  '#reading-eval[aria-pressed=true]{color:var(--green);background:var(--tint)}',
  '#trial-view{width:min(484px,94vw);max-height:85dvh;overflow:auto;border:1px solid var(--line);border-radius:17px;padding:20px;background:var(--paper);color:var(--ink);box-shadow:0 10px 60px #112d3425;line-height:1.6;font:14px/1.65 var(--sans)}',
  '#trial-view::backdrop{background:#122d3438;backdrop-filter:blur(3px)}',
  '#trial-view .tr-row{display:flex;gap:10px;justify-content:space-between;align-items:center;flex-wrap:wrap;margin-bottom:12px}',
  '#trial-view h2{font:650 19px/1.6 var(--sans);margin:0;color:inherit}',
  '#trial-view :is(select,input,button){border:1px solid var(--line);border-radius:9px;padding:6px 9px;min-height:34px;color:var(--ink);background:var(--paper);font:inherit;max-width:100%}',
  '#trial-view input{width:135px}#trial-view button:is(:hover,:focus-visible){background:var(--tint)}',
  '#trial-view .tr-main{background:var(--green);color:var(--paper);margin-left:auto;border-color:transparent}',
  '#trial-view small,#trial-view .tr-note{font:13px/1.65 var(--sans);display:block;color:var(--muted);margin:6px 0 12px}',
  '#trial-view details{border-top:1px solid var(--line);margin-top:15px;padding-top:10px}',
  '#trial-view .tr-saved{padding:10px 0;border-bottom:1px solid var(--line);font-size:13px;line-height:1.7}',
  '#trial-view .tr-saved button{padding:3px 8px;min-height:28px;margin-top:6px}',
  '#trial-view .tr-saved small{margin:4px 0}#trial-view summary{cursor:pointer;color:var(--green)}',
  '#trial-view output{display:block;color:var(--accent);font-size:13px}',
  '#workspace .sp-pane.tr-brief>.science,#workspace .sp-pane.tr-brief>.lesson-limit,#workspace .sp-pane.tr-brief>ol{display:none!important}',
  '#workspace .tr-show{font:13px/1.55 var(--sans);color:var(--green);border:none;border-radius:6px;background:var(--tint);padding:4px 10px;margin:7px 0 13px}',
  '@media(max-width:455px){.toolbar .tools #smaller,.toolbar .tools #larger{display:none}#reading-eval{padding:3px 4px;min-width:27px}}',
  '@media print{#reading-eval,#trial-view,#workspace .tr-show{display:none!important}}'
 ].join('\n');
 const trigger=document.createElement('button');
 trigger.id='reading-eval';trigger.type='button';
 trigger.title='阅读对照 · Alt+Shift+R';trigger.setAttribute('aria-label','阅读对照');
 trigger.setAttribute('aria-haspopup','dialog');trigger.setAttribute('aria-pressed','false');
 trigger.innerHTML='<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="13" r="8"/><path d="M9 2h6M12 2v3m0 4v4l3 1M18 7l2-2"/></svg>';
 by('skin').after(trigger);
 const dlg=make(document.body,'dialog');dlg.id='trial-view';dlg.setAttribute('aria-label','阅读对照记录');
 const row=parent=>make(parent||dlg,'div','','tr-row');
 const btn=(parent,label,fn,cls='')=>{const b=make(parent,'button',label,cls);b.type='button';b.onclick=fn;return b};
 const activeLabel=x=>x==='parallel'?'并排':'上下';
 const kind=x=>x==='brief'?'简略提要':'详细讲解';
 const fmt=ms=>Math.floor(ms/60000)+'分'+String(Math.floor(ms/1000)%60).padStart(2,'0')+'秒';
 let trial=null,before=null,clock=0,timer,watch,expanded=null,storageIssue=false,volatile=[],preferred={minutes:15,style:'full',layout:'stack'};
 const history=()=>{
  try{const rows=JSON.parse(localStorage.getItem(key)||'[]');return Array.isArray(rows)?rows.filter(x=>x&&typeof x==='object').slice(0,50):[]}
  catch{return []}
 };
 function records(){
  const kept=history(),ids=new Set(volatile.map(x=>x.id));
  return [...volatile,...kept.filter(x=>!ids.has(x.id))].slice(0,50)
 }
 function save(v){
  if(SESSION.secret)return;
  const rows=[{...v},...records().filter(x=>x.id!==v.id)].slice(0,50);
  try{localStorage.setItem(key,JSON.stringify(rows));storageIssue=false;volatile=[]}
  catch{volatile=rows;storageIssue=true}
 }
 function pick(parent,label,items,v){
  const l=make(parent,'label','','tr-row');make(l,'span',label);const s=make(l,'select');s.setAttribute('aria-label',label);
  for(const [k,t] of items)s.add(new Option(t,k));s.value=String(v);return s
 }
 function rating(parent,label,v){
  return pick(parent,label,[['','不填写'],...Array.from({length:11},(_,i)=>[i,i===0?'0 · 无疲劳':i===10?'10 · 很疲劳':String(i)])],v??'')
 }
 function fields(parent,v){
  const l=make(parent,'label','','tr-row');make(l,'span','丢行次数');
  const loss=make(l,'input');loss.type='number';loss.placeholder='可不填';loss.min='0';loss.max='9999';loss.step='1';loss.value=v.lost??'';
  const tired=rating(parent,'结束时疲劳程度',v.after);
  return ()=>{if(!loss.reportValidity())return false;v.lost=loss.value===''?null:Number(loss.value);v.after=tired.value===''?null:Number(tired.value);return true}
 }
 function present(){
  if(!trial||trial.style!=='brief')return;
  const scene=panel.querySelector('.sp-pane'),text=scene?.querySelector(':scope>.science'),title=scene?.querySelector(':scope>h3');
  if(!text||!title||scene.querySelector('.tr-show')||!PAPER.lessons[window.study?.ctx?.id]?.gist)return;
  const anchor=study.ctx.id;
  const visible=expanded===anchor;scene.classList.toggle('tr-brief',!visible);
  const show=btn(scene,visible?'收起完整讲解':'查看完整讲解',()=>{
   const hiding=scene.classList.toggle('tr-brief');
   expanded=hiding?null:anchor;
   if(!hiding&&trial)trial.more++;
   show.textContent=hiding?'查看完整讲解':'收起完整讲解';show.setAttribute('aria-expanded',String(!hiding))
  },'tr-show');
  show.setAttribute('aria-expanded',String(visible));text.after(show)
 }
 function count(e){
  if(!trial||trial.paused||dlg.open||document.hidden||SESSION.secret)return;
  const t=e.target;
  if(t.closest('#resume-reading'))trial.returns++;
  else if(t.closest('#find'))trial.searches++;
  else if(t.closest('[data-peek]')&&t.closest('[data-peek]').getAttribute('aria-expanded')!=='true')trial.previews++;
  else if(t.closest('[data-term],[data-concept]'))trial.lookups++
 }
 function changed(e){
  if(trial&&e.target===lang&&!dlg.open)trial.languageChanges++
 }
 function actual(){
  const selected=document.querySelector('main .pair.selected')||document.querySelector('main .pair');
  return lang.value==='both'&&selected&&getComputedStyle(selected).display==='grid'?'parallel':lang.value==='both'?'stack':'single'
 }
 function tick(){
  if(!trial)return;
  if(SESSION.secret){stop(false);return}
  const now=performance.now(),delta=clock?Math.max(0,now-clock):0;
  if(clock){
   const added=Math.min(delta,trial.minutes*60000-trial.elapsed);
   trial.elapsed+=added;trial[actual()+'Ms']+=added
  }
  clock=(!trial.paused&&!dlg.open&&!document.hidden&&document.visibilityState==='visible')?now:0;
  if(trial.elapsed>=trial.minutes*60000)stop(true,'达到时长')
 }
 function stop(keep,reason='手动结束'){
  if(!trial)return;
  const current=trial;trial=null;clock=0;clearInterval(timer);watch?.disconnect();
  document.removeEventListener('click',count,true);document.removeEventListener('change',changed,true);
  document.removeEventListener('visibilitychange',tick);window.removeEventListener('pagehide',leaving);
  panel.querySelector('.tr-brief')?.classList.remove('tr-brief');panel.querySelector('.tr-show')?.remove();
  trigger.setAttribute('aria-pressed','false');trigger.title='阅读对照 · Alt+Shift+R';
  if(keep&&!SESSION.secret){current.reason=reason;current.finished=new Date().toISOString();save(current)}
  if(before){
   const m=PaperLayout.capture();
   if(lang.value==='both'&&before.lang!==lang.value){lang.value=before.lang;lang.dispatchEvent(new Event('change',{bubbles:true}))}
   PaperLayout.update({...PaperLayout.value,mode:before.mode},false);PaperLayout.restore(m);before=null
  }
  if(dlg.open)draw()
 }
 function leaving(){if(trial){tick();stop(true,'离开页面')}}
 function begin(minutes,layout,style,fatigue){
  if(SESSION.secret)return;
  preferred={minutes,layout,style};before={mode:PaperLayout.value.mode,lang:lang.value};
  const m=PaperLayout.capture();
  if(lang.value!=='both'){lang.value='both';lang.dispatchEvent(new Event('change',{bubbles:true}))}
  PaperLayout.update({...PaperLayout.value,mode:layout},false);PaperLayout.restore(m);
  trial={id:crypto.randomUUID(),started:new Date().toISOString(),minutes,layout,style,before:fatigue===''?null:Number(fatigue),after:null,lost:null,
    elapsed:0,parallelMs:0,stackMs:0,singleMs:0,paused:false,returns:0,searches:0,previews:0,lookups:0,languageChanges:0,more:0};
  expanded=null;watch=new MutationObserver(present);watch.observe(panel,{childList:true,subtree:true});present();
  trigger.setAttribute('aria-pressed','true');trigger.title='阅读对照中 · 暂停或结束';
  document.addEventListener('click',count,true);document.addEventListener('change',changed,true);
  document.addEventListener('visibilitychange',tick);window.addEventListener('pagehide',leaving);
  timer=setInterval(tick,1000);dlg.close();tick()
 }
 function library(){
  const saved=records();if(!saved.length)return;
  const list=make(dlg,'details');make(list,'summary','本篇记录 · '+saved.length);
  if(!trial)list.open=true;
  for(const v of saved){
   const card=make(list,'div','','tr-saved');
   make(card,'strong',activeLabel(v.layout)+' · '+kind(v.style)+' · '+fmt(v.elapsed));
   make(card,'small',new Date(v.started).toLocaleString()+' · 目标'+v.minutes+'分钟 · '+v.reason);
   make(card,'div','返回 '+v.returns+'　搜索 '+v.searches+'　预览 '+v.previews+'　查词 '+v.lookups+'　展开 '+v.more);
   make(card,'div','实际并排 '+fmt(v.parallelMs)+' · 上下 '+fmt(v.stackMs)+' · 单语或其他 '+fmt(v.singleMs));
   make(card,'div','丢行 '+(v.lost??'—')+' 次　疲劳 '+(v.before??'—')+' → '+(v.after??'—'));
   const edit=btn(card,'补记感受',()=>{
    edit.remove();const read=fields(card,v);
    btn(card,'保存记录',()=>{if(read()){save(v);draw()}})
   })
  }
  const controls=row(list);
  btn(controls,'导出JSON',()=>{
   const a=document.createElement('a'),u=URL.createObjectURL(new Blob([JSON.stringify(saved,null,2)],{type:'application/json'}));
   a.href=u;a.download='PaperStudio-reading-trials.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),30000)
  });
  btn(controls,'清空本篇记录',()=>{
   if(!confirm('删除本篇在当前浏览器中的对照记录？笔记和论文不受影响。'))return;
   try{localStorage.removeItem(key);volatile=[];storageIssue=false;draw()}catch{make(dlg,'output','当前浏览器不允许清除本地存储。')}
  })
 }
 function draw(){
  dlg.replaceChildren();const head=row();make(head,'h2','阅读对照');
  btn(head,'关闭',()=>dlg.close());
  if(storageIssue)make(dlg,'output','浏览器未允许本机保存。离开前请导出记录。');
  if(trial){
   const v=trial;
   make(dlg,'strong',activeLabel(v.layout)+' · '+kind(v.style)+' · '+fmt(v.elapsed)+' / '+v.minutes+'分钟');
   make(dlg,'small','返回 '+v.returns+'　搜索 '+v.searches+'　预览 '+v.previews+'　查词 '+v.lookups+'　语言切换 '+v.languageChanges);
   const read=fields(dlg,v),actions=row();
   btn(actions,v.paused?'继续阅读':'暂停记录',()=>{if(!read())return;v.paused=!v.paused;dlg.close();tick()});
   btn(actions,'放弃本次',()=>stop(false));
   btn(actions,'结束并保存',()=>{if(read())stop(true)},'tr-main')
  }else{
   const minutes=pick(dlg,'阅读时长',[[15,'15分钟'],[45,'45分钟'],[90,'90分钟']],preferred.minutes);
   const layout=pick(dlg,'双语排列',[['stack','上下逐句'],['parallel','优先并排']],preferred.layout);
   const style=pick(dlg,'释读深度',[['full','详细讲解'],['brief','简略提要']],preferred.style);
   const fatigue=rating(dlg,'开始时疲劳程度',null);
   make(dlg,'small','仅在主动开始后记录。简略模式展示本句要点，可随时展开。窄窗自动上下排列，实际时长单独统计。');
   const controls=row();
   btn(controls,'开始对照',()=>begin(+minutes.value,layout.value,style.value,fatigue.value),'tr-main')
  }
  make(dlg,'small','仅保存本机操作计数、布局、时间和自评，不记正文或选词。隐藏页面及本面板打开时暂停计时；到时静默结束，可回来补记丢行和疲劳。最多保留50条。');
  library()
 }
 function open(){
  if(SESSION.secret||document.querySelector('dialog[open]'))return;
  tick();clock=0;draw();dlg.showModal()
 }
 dlg.addEventListener('close',()=>{tick();trigger.focus({preventScroll:true})});
 dlg.addEventListener('pointerdown',e=>{if(e.target===dlg){const r=dlg.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dlg.close()}});
 trigger.addEventListener('click',open);
 document.addEventListener('keydown',e=>{if(e.altKey&&e.shiftKey&&e.code==='KeyR'&&!e.repeat&&!e.target.closest('input,select,textarea,[contenteditable]')){e.preventDefault();open()}})
})();
