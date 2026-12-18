'use strict';
window.setupJobs=({api,node,button,icon,read,papers,refresh,notify,syncJobs})=>{
 const $=id=>document.getElementById(id),box=$('jobs'),report=$('report'),toggle=$('tasks');
 const list=$('job-list'),picker=$('job-pick'),choices=$('job-choices'),mode=$('job-mode'),message=$('job-message');
 const story=PaperModes.story($('job-map'));
 const status={running:'研读中',waiting:'等待中',paused:'已暂停',failed:'未完成',review:'待核对',done:'已完成'};
 let current={items:[]},seq=0,timer,reading,doc,source='',pos=0,changing=false;
 const paper=id=>papers().find(p=>p.id===id),isBusy=r=>['running','waiting'].includes(r.state);
 function control(b,label,symbol){
  b.setAttribute('aria-label',label);b.title=label;b.replaceChildren(icon(symbol));return b
 }
 function small(label,sym,action){return control(button('',action),label,sym)}
 function activityText(a){
  const seconds=Number(a.seconds)||0;
  const clock=seconds<60?seconds+'秒':Math.floor(seconds/60)+'分'+String(seconds%60).padStart(2,'0')+'秒';
  return a.engine+' · 本次请求 '+clock+(a.chars?' · 已接收'+a.chars.toLocaleString()+'字符':'')+(a.event_age>=45?' · 上次响应距今'+a.event_age+'秒':'')
 }
 function retryText(r){
  const seconds=Math.max(0,Math.ceil((r.retry_at-Date.now())/1000));
  return seconds?(seconds>=60?Math.floor(seconds/60)+'分':'')+seconds%60+'秒后自动继续':'准备自动继续'
 }
 const expanded=new Set();
 const history=button('',()=>{history.setAttribute('aria-expanded',String(history.getAttribute('aria-expanded')!=='true'));show(current)});
 history.className='job-history';history.setAttribute('aria-expanded','false');
 function shortStage(r,info){
  if(r.retry_at)return '自动恢复中';
  if(r.state!=='running')return status[r.state];
  if(r.current_pages?.length>1)return '研读第 '+r.current_pages.join('、')+' 页';
  if(info.focus)return (r.revisiting?'回补':'研读')+'第 '+info.current+' 页';
  if(r.mode==='catalog')return '整理题录';
  if(r.done===r.total)return /PPT|课件/.test(r.live)?'制作课件':/索引/.test(r.live)?'建立索引':'整理成果';
  return '准备中'
 }
 function detail(r,info){
  const a=r.state==='running'&&r.activity,section=node('div','','job-detail');
  const disclosure=node('details','','job-disclosure'),line=node('summary'),stage=node('span',shortStage(r,info),'job-stage');
  disclosure.open=expanded.has(r.pid);
  disclosure.ontoggle=()=>{if(disclosure.isConnected){if(disclosure.open)expanded.add(r.pid);else expanded.delete(r.pid)}};
  line.append(node('span',info.count,'job-count'),stage);
  if(info.gaps.length){const gaps=node('span',info.gaps.length+'页待补','job-pending');gaps.title=info.waiting;line.append(gaps)}
  const chevron=icon('next');chevron.classList.add('job-chevron');line.append(chevron);line.title='处理详情';disclosure.append(line);
  const body=node('div','','job-breakdown');
  const headline=[PaperModes.names[r.mode],info.percent+'%',r.tokens?r.tokens.toLocaleString()+' tokens':''].filter(Boolean).join(' · ');
  body.append(node('small',headline),node('small',r.state==='running'&&r.live||r.stage));
  if(a)body.append(node('small',activityText(a),'job-activity'));
  if(info.waiting)body.append(node('small',info.waiting,'job-gaps'));
  if(r.retry_at)body.append(node('small',retryText(r),'retry-clock'));
  disclosure.append(body);section.append(disclosure);
  if(r.state==='failed'&&!expanded.has(r.pid)){disclosure.open=true;expanded.add(r.pid)}
  if(a&&r.preview?.draft&&r.preview.text&&(r.mode==='catalog'||r.preview.page===info.current)){
   const preview=node('div',r.preview.text,'job-preview');preview.title=r.preview.text;preview.setAttribute('aria-label','本页摘要，生成中');section.append(preview)
  }
  return section
 }
 function show(x){
  syncJobs(x.items).catch(e=>notify(e.message));
  for(const r of x.items)if(r.jacket)window.Jackets?.sync(r.pid,r.jacket);
  current=x;
  const busy=x.items.filter(isBusy),badge=toggle.querySelector('span');
  badge.hidden=!busy.length;badge.textContent=busy.length;
  toggle.classList.toggle('has-error',x.items.some(r=>r.state==='failed'));
  toggle.title=busy.length?'论文处理 · '+busy.length+'篇进行中':'论文处理';
  $('job-limit').value=x.limit;
  clearTimeout(timer);timer=setTimeout(poll,busy.length?1250:box.open?5000:25000);
  if(!box.open)return;
  const focus=document.activeElement,focusId=focus.closest('[data-job]')?.dataset.job;
  const old=new Map([...list.querySelectorAll('[data-job]')].map(el=>[el.dataset.job,el]));
  const next=[],visible=x.items.filter(r=>paper(r.pid)&&!paper(r.pid).secret);
  const archived=visible.filter(r=>r.state==='done'&&!['waiting','drawing'].includes(r.jacket?.state));
  const ongoing=visible.filter(r=>!archived.includes(r));
  for(const r of [...ongoing,...(history.getAttribute('aria-expanded')==='true'?archived:[])]){
   const p=paper(r.pid);if(!p||p.secret)continue;
   const prev=old.get(r.pid),active=r.state==='running'&&!!r.activity;
   const key=JSON.stringify([r.state,r.report,r.completed,r.jacket?.state,r.jacket?.message,p.title,p.en,p.code,r.mode,r.done,r.total,r.tokens,r.live,r.stage,r.preview,r.review_pages,r.saved_pages,r.current_pages,r.current_page,r.activity?.page,r.revisiting,r.retry_at,active]);
   if(prev?.jobKey===key){
    if(r.retry_at)prev.querySelector('.retry-clock').textContent=retryText(r);
    if(active)prev.querySelector('.job-activity').textContent=activityText(r.activity);
    next.push(prev);continue
   }
   const item=node('section','','job-row'),top=node('div','','job-line');
   item.jobKey=key;item.classList.toggle('receiving',active);
   item.dataset.job=p.id;
   const name=node('strong',p.title||p.en||p.id);name.title=name.textContent;top.append(name);
   if(['study','study_deck'].includes(r.completed)&&r.state==='done')top.append(button('双语精读',async()=>{await refresh();box.close();read(paper(p.id))}));
   if(r.jacket)top.append(button(r.jacket.state==='failed'?'补绘封面':'查看封面',()=>window.Jackets.open(p.id)));
   if(r.report)top.append(small('查看研读稿','book',()=>openReport(p)));
   if(isBusy(r))top.append(small('暂停','pause',()=>change('pause',[p.id])));
   if(['paused','failed','review'].includes(r.state))top.append(small(r.review_pages?.length?'继续复核，仅修订未通过的部分':'继续','play',()=>change('resume',[p.id])));
   top.append(small('移除任务和研读稿','close',()=>{
    if(confirm('移除本篇任务、已生成的研读稿和问读摘要？原论文、课件与笔记不变。'))change('cancel',[p.id])
   }));
   item.classList.toggle('interrupted',['review','failed'].includes(r.state));
   item.append(top);
   if(r.state!=='done'){
    const info=PaperProgress.describe(r);
    if(!p.published||r.done<r.total){
     const track=node('div','','page-track'),progress=node('progress');progress.setAttribute('aria-label',p.code+'进度');
     track.append(progress);item.append(track);PaperProgress.paint(progress,info)
    }
    item.append(detail(r,info))
   }
   item.classList.toggle('job-complete',r.state==='done');

   next.push(item)
  }
  if(archived.length){
   const count='已完成 · '+archived.length;if(history.textContent!==count)history.textContent=count;
   next.splice(ongoing.length,0,history)
  }
  const keep=new Set(next);for(const el of [...list.children])if(!keep.has(el))el.remove();
  next.forEach((el,i)=>{if(list.children[i]!==el)list.insertBefore(el,list.children[i]||null)});
  if(focusId&&!focus.isConnected){
   const target=next.find(el=>el.dataset.job===focusId);
   if(target){const same=focus.matches('summary')?target.querySelector('summary'):[...target.querySelectorAll('button')].find(b=>b.title===focus.title&&b.textContent===focus.textContent);same?.focus({preventScroll:true})}else if(history.isConnected)history.focus({preventScroll:true})
  }
  if(!list.childElementCount&&picker.hidden)list.append(node('p','暂无处理任务','empty'));
 }
 async function poll(){
  const ticket=++seq;
  if(document.hidden||window.Flow36?.isOffline){clearTimeout(timer);timer=setTimeout(poll,30000);return}
  try{const x=await Flow36.events(api,box.open);if(seq===ticket){if(message.dataset.net){message.textContent='';delete message.dataset.net}show(x)}}
  catch(e){if(ticket!==seq)return;message.dataset.net=1;message.textContent=e.message;clearTimeout(timer);timer=setTimeout(poll,5000)}
 }
 async function change(action,ids=[],options={}){
  if(changing)return;
  changing=true;seq++;Flow36.resetJobs();message.textContent='';
  try{
   const x=await api('job-action',{action,papers:ids,preview:box.open,...options});
   if(action==='start')picker.hidden=true;
   show(x)
  }catch(e){message.textContent=e.message;await poll()}finally{changing=false}
 }
 function choose(pre){
  story.checked=localStorage.getItem('ps.story_map')==='1';choices.replaceChildren();picker.hidden=false;
  for(const p of papers()){
   if(p.secret)continue;
   const label=node('label'),c=node('input');c.type='checkbox';c.value=p.id;
   c.disabled=current.items.some(x=>x.pid===p.id&&x.state!=='done');c.checked=!c.disabled&&pre?.id===p.id;
   label.append(c,node('span',p.title||p.en||p.id),node('small',p.pages+'页'));choices.append(label)
  }
  if(!choices.children.length)choices.append(node('p','书架中暂无可处理的非秘论文。'));
  mode.value=localStorage.getItem('ps.defaultMode')||'';enable()
 }
 const selected=()=>[...choices.querySelectorAll(':checked')].map(c=>c.value);
 function enable(){
  const ids=selected();
  for(const opt of mode.options)if(opt.value)opt.disabled=!!ids.length&&ids.every(id=>PaperModes.rank(paper(id)?.completed)>=PaperModes.rank(opt.value));
  if(mode.selectedOptions[0]?.disabled)mode.value='';
  $('job-start').disabled=!ids.length||!mode.value;
  message.textContent=ids.length&&[...mode.options].every(o=>o.disabled)?'所选论文已完成全部内容。':mode.value==='catalog'?'仅发送必要题录片段，不制作全文。':mode.value?'新精读会发送原文和页图，默认按内容绘制封面，可能另计费。补做PPT不重绘。':''
 }
 async function open(pre){
  picker.hidden=true;message.textContent='';box.showModal();
  try{await refresh();await poll();if(pre||!current.items.length)choose(pre)}
  catch(e){message.textContent=e.message}
 }
 toggle.onclick=()=>open();box.querySelector('.job-close').onclick=()=>box.close();
 $('job-add').onclick=()=>{if(picker.hidden)choose();else{picker.hidden=true;message.textContent='';show(current)}};
 choices.onchange=mode.onchange=enable;
 $('job-limit').onchange=e=>change('limit',[],{limit:+e.target.value});
 $('job-start').onclick=async()=>{
  const ids=selected();if(!ids.length)return;
  if(!mode.value)return;
  $('job-start').disabled=true;
  await change('start',ids,{mode:mode.value,story_map:story.checked});$('job-start').disabled=false
 };
 box.addEventListener('close',()=>{list.replaceChildren();poll()});
 const article=report.querySelector('article'),img=report.querySelector('img'),nav=report.querySelector('select');
 function page(n){
  pos=Math.max(0,Math.min(doc.pages.length-1,n));nav.value=String(pos);
  const r=doc.pages[pos],pre=report.querySelector('pre');
  source=[r.n===1&&doc.memory?'## 研究主线\n\n'+doc.memory:'','## '+r.summary,r.lesson,r.terms&&'### 本页概念\n\n'+r.terms,r.math&&'### 公式与推导\n\n'+r.math].filter(Boolean).join('\n\n');
  PaperTypeset.render(article,source);article.scrollTop=0;
  if(r.pairs?.length){
   const section=node('details','','entry-pairs');section.append(node('summary','本页双语与讲解 · '+r.pairs.length+'个句段'));
   section.ontoggle=()=>{if(!section.open||section.childElementCount>1)return;
    for(const x of r.pairs){const group=node('div');group.append(node('p',x.en,'entry-quote'),node('p',x.zh));
     if(x.explanation&&x.explanation!==x.zh)group.append(node('small',x.explanation));section.append(group)}
   };article.append(section)
  }
  img.parentElement.scrollTop=0;
  pre.hidden=reading.source_type!=='abstract';img.hidden=!pre.hidden;
  if(!img.hidden)img.src='/page/'+reading.id+'/'+r.n;
  else{pre.textContent='';const p=reading;fetch('/source/'+p.id).then(r=>r.text()).then(t=>{if(p===reading)pre.textContent=new DOMParser().parseFromString(t,'text/html').querySelector('pre')?.textContent||''})}
  $('prev-page').disabled=pos===0;$('next-page').disabled=pos===doc.pages.length-1
 }
 async function openReport(p){
  try{doc=await api('job-results',{paper:p.id});if(!doc.pages.length)throw Error('暂无已通过校验的页面');reading=p;
   $('job-back').hidden=!box.open;
   report.querySelector('h2').textContent=p.title||p.en||p.id;
   nav.replaceChildren(...doc.pages.map((r,i)=>new Option('第 '+r.n+' 页',i)));
   page(0);report.dataset.paper=reading.id;report.showModal()
  }catch(e){if(box.open)message.textContent=e.message;else notify(e.message)}
 }
 nav.onchange=()=>page(+nav.value);
 control($('prev-page'),'上一页','prev').onclick=()=>page(pos-1);
 control($('next-page'),'下一页','next').onclick=()=>page(pos+1);
 control($('job-back'),'返回任务列表','prev').onclick=()=>report.close();
 $('report-close').onclick=()=>{report.close();box.close()};
 report.onkeydown=e=>{if(e.target===nav||getSelection()?.toString())return;if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();page(pos+(e.key==='ArrowLeft'?-1:1))}};
 $('job-copy').onclick=async e=>{const b=e.currentTarget;try{await navigator.clipboard.writeText(source);b.textContent='已复制'}catch{b.textContent='复制未成功'}setTimeout(()=>b.textContent='复制Markdown',1500)};
 $('job-read').onclick=()=>{report.close();box.close();read(paper(reading.id)||reading)};
 report.onclose=()=>{img.removeAttribute('src');article.replaceChildren();source='';doc=null};
 document.addEventListener('visibilitychange',()=>{if(document.hidden)clearTimeout(timer);else{clearTimeout(timer);timer=setTimeout(poll,350)}});open.report=openReport;queueMicrotask(poll);return open
};
