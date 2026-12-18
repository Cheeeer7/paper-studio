'use strict';
// One clock for the whole desktop, not one clock per frame. Only intervals leave the page.
window.Learning36=(()=>{
 const $=id=>document.getElementById(id),bound=new WeakSet(),host=window.chrome?.webview;
 let config={enabled:false,idle:5},sceneName='shelf',work='',paper='',foreground=document.hasFocus(),external=false,prior=null,lastAction=0,lastTick=0,wall=0,batch=[],writing=null,clock,ready,stopping=false,pointed=null;
 const call=async(action,values={})=>{const r=await fetch('/api/activity',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify({action,...values}),keepalive:true});const v=await r.json();if(!r.ok)throw Error(v.error||'记录暂不可用');return v};
 const active=()=>config.enabled&&!stopping&&!document.hidden&&foreground;
 const ctx=(kind,pid='')=>({kind,paper:pid||''});
 function current(){
  if(!active()||$('settings')?.open||$('welcome')?.open)return null;
  if($('report')?.open)return ctx('read',$('report').dataset.paper);
  if(external)return ctx('web');
  if(document.querySelector('dialog[open]:not(.ps-atlas,.entry-viewer)')&&!document.querySelector('.entry-viewer[open]'))return null;
  if(document.querySelector('.ps-atlas[open]'))return ctx('concept',sceneName==='read'?paper:'');
  if(document.querySelector('.dv-document,.entry-viewer[open]'))return ctx('doc');
  if(sceneName==='read'){
   const pane=(paper&&document.querySelector('.pane[data-id="'+CSS.escape(paper)+'"]'))||document.querySelector('.pane.current')||document.querySelector('.pane'),f=pane?.querySelector('iframe'),d=f?.contentDocument;
   if(!d?.body||!f.src)return null;
   const pid=paper||pane.dataset.id;
   if(d.getElementById('course-dialog')?.open)return ctx('course',pid);
   if(d.querySelector('#termPanel:not([hidden]),.ps-atlas[open],.zoom-overlay[open]'))return ctx('concept',pid);
   if(pointed?.paper===pid&&pointed.kind)return pointed;
   return ctx(f.src.includes('/viewer/paper/')?'pdf':'read',pid)
  }
  if(sceneName==='work')return work==='笔记'?ctx('notes'):work==='概念'?ctx('concept'):null;
  if(sceneName==='知识库'){
   if(!$('lab-preview')?.hidden){const text=$('lab-caption')?.textContent||'';if(/实验|代码|Python/.test(text))return ctx('lab');if(/Word|写作|文稿/.test(text))return ctx('write')}
   return $('lab-messages')?.querySelector('article,.message,.lab-message,.lab-turn')||$('lab-input')?.value.trim()?ctx('ask'):null
  }
  return null
 }
 function tick(input=false){
  const now=performance.now(),time=Date.now(),end=Math.min(now,lastAction+config.idle*60000);
  const elapsed=Math.round(end-lastTick);
  if(prior&&elapsed>0&&now-lastTick<=24000&&Math.abs((time-wall)-(now-lastTick))<1500){
   const stop=wall+elapsed,prev=batch.at(-1);
   if(prev&&prev.stop===wall&&stop-prev.begin<=24000&&prev.paper===prior.paper&&prev.kind===prior.kind)prev.stop=stop;
   else batch.push({...prior,begin:wall,stop})
  }
  if(input&&active())lastAction=now;
  lastTick=now;wall=time;prior=now-lastAction<config.idle*60000?current():null;
  if(batch.length>=50)void send()
 }
 async function send(){
  if(writing)return writing;
  if(!batch.length||!config.enabled)return;
  const pending=batch.splice(0,100),epoch=config.epoch;
  writing=call('log',{epoch,library:config.library,spans:pending}).then(res=>{if(res.skipped){batch=[];config=res;prior=null}}).catch(()=>{
   if(epoch===config.epoch)batch=pending.concat(batch).filter(x=>Date.now()-x.begin<86300000).slice(-600)
  }).finally(()=>{writing=null});return writing
 }
 async function flush(close=false){if(close)stopping=true;tick();if(writing)await writing;await send();if(close)stopping=false}
 function scene(name,tab,id){const changed=sceneName!==name||work!==tab||id!==paper;sceneName=name;work=tab;paper=id||'';if(changed){pointed=null;tick(true);void send()}}
 function user(e){
  if(!e.isTrusted||e.type==='keydown'&&(e.repeat||['Control','Alt','Shift','Meta'].includes(e.key)))return;
  const target=e.target?.closest?e.target:null,d=target?.ownerDocument;
  if(d&&d!==document){const pane=d.defaultView?.frameElement?.closest('.pane');
   if(pane){paper=pane.dataset.id;pointed=ctx(target.closest('#termPanel,.ps-panel,.ps-atlas,.science,.ps-experiment')?'concept':target.closest('#nbBody,.journal-entry,.note-editor')?'notes':target.closest('#answer,.composer,#question,.chat')?'ask':null,paper)}
  }
  if(e.type==='wheel'||e.type==='touchmove'){if(performance.now()-lastAction<250)return}
  tick(true)
 }
 function attach(d){if(!d||bound.has(d))return;bound.add(d);for(const n of ['wheel','touchmove','pointerdown','keydown','input','selectstart'])d.addEventListener(n,user,{capture:true,passive:true})}
 function front(value,web=false){const was=foreground;foreground=!!value;document.documentElement.toggleAttribute('data-away',!foreground);const changed=web!==external;external=web;tick((!was&&foreground)||changed);if(!foreground)void send()}
 function apply(v){if(v.epoch!==config.epoch){batch=[];prior=null}config=v;clearInterval(clock);if(config.enabled){tick(true);clock=setInterval(()=>{tick();void send()},15000)}else{prior=null;batch=[]}}
 async function init(){if(ready)return ready;return ready=call('status').then(v=>{apply(v);host?.postMessage('study-focus');return v}).catch(()=>{ready=null;return config})}
 attach(document);document.addEventListener('load',e=>{if(e.target instanceof HTMLIFrameElement){try{attach(e.target.contentDocument);tick()}catch{}}},true);
 host?.addEventListener('message',e=>{if(e.data?.type==='study-focus')front(e.data.active,e.data.external);if(e.data?.type==='study-input'&&external)tick(true)});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)front(false);else if(host)host.postMessage('study-focus');else front(document.hasFocus())});
 if(!host){addEventListener('blur',()=>queueMicrotask(()=>front(document.hasFocus())));addEventListener('focus',()=>front(true))}
 addEventListener('pagehide',()=>flush(true));
 new MutationObserver(()=>{tick();if(!prior)void send()}).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
 async function change(values){await flush();const v=await call('set',values);apply(v);return v}
 return {init,call,change,apply,flush,attach,scene,get config(){return config}}
})();

window.mountLearning36=async({body,say,stale})=>{
 const create=(p,t,text='',cl='')=>{const e=document.createElement(t);e.textContent=text;e.className=cl;p.append(e);return e};
 const click=(p,text,fn,cl='')=>{const b=create(p,'button',text,cl);b.type='button';b.onclick=async()=>{try{await fn(b)}catch(e){say(e.message,true)}};return b};
 const stamp=d=>d.toISOString().slice(0,10),date=s=>new Date(s+'T00:00:00Z'),shift=(s,i)=>{const a=date(s);a.setUTCDate(a.getUTCDate()+i);return stamp(a)};
 const total=x=>Object.values(x||{}).reduce((a,b)=>a+b,0);
 const time=ms=>{const mins=Math.floor(ms/60000);return mins>=60?Math.floor(mins/60)+'时'+(mins%60?mins%60+'分':''):mins?mins+'分':ms>0?Math.max(1,Math.floor(ms/1000))+'秒':'0分'};
 const band=ms=>ms<=0?0:ms<900000?1:ms<1800000?2:ms<3600000?3:ms<7200000?4:5;
 let year=0,period=30,ticket=0,selected='',current;
 const owner=create(body,'section','','token-wall learn-wall');
 async function render(){
  const id=++ticket,d=await Learning36.call('summary',{year});if(stale()||ticket!==id)return;current=d;owner.replaceChildren();
  const head=create(owner,'div','','tw-line');create(head,'strong','有效学习时间');const pick=create(head,'select');pick.setAttribute('aria-label','统计年份');pick.add(new Option('近12个月',0));for(const y of d.years)pick.add(new Option(y+'年',y));pick.value=year;pick.onchange=()=>{year=+pick.value;selected='';render().catch(e=>say(e.message,true))};
  const kpis=create(owner,'div','','tw-kpis');for(const [k,v] of [['本周',time(d.week)],['连续学习',d.streak+'天'],['累计',time(d.total)]]){const e=create(kpis,'div');create(e,'small',k);create(e,'b',v)}
  const chart=create(owner,'div','','tw-chart'),line=create(chart,'div','','tw-years'),read=create(line,'small','', 'learn-tip'),key=create(line,'div','少','tw-key');
  for(let n=0;n<6;n++)create(key,'i','','tw-l'+n).title=['0','不足15分钟','15–29分钟','30–59分钟','60–119分钟','至少2小时'][n];create(key,'span','多');
  const wrap=create(chart,'div','','tw-viewport'),grid=create(wrap,'div','','tw-grid');let index=0,month=-1,col=0;const offset=(date(d.start).getUTCDay()+6)%7,days=[];
  for(const [text,row] of [['一',2],['三',4],['五',6],['日',8]]){const t=create(grid,'span',text,'tw-weekday');t.style.gridRow=row;t.style.gridColumn=1}
  const peek=create(chart,'div','','learn-detail');
  async function inspect(day){
   selected=day;const tok=++ticket,x=await Learning36.call('summary',{year,day});if(stale()||tok!==ticket)return;
   peek.replaceChildren();const l=create(peek,'div','','tw-line');create(l,'strong',day+' · '+time(total(d.days[day])));click(l,'收起',()=>{selected='';peek.replaceChildren()});
   const papers=new Map((window.psLibrary36?.()||[]).map(p=>[p.id,p]));const summary={};for(const item of x.details){const k=item.paper||item.kind;summary[k]=(summary[k]||0)+item.ms}
   for(const [k,v] of Object.entries(summary).sort((a,b)=>b[1]-a[1])){const el=create(peek,'div','','tw-line'),p=papers.get(k);if(p&&!p.secret){const b=click(el,p.title,()=>window.psOpen36(k));b.title='累计 '+time(d.per_paper[k])+' · 返回上次阅读位置'}else create(el,'span',x.categories[k]||'学习记录');create(el,'small',time(v))}
  }
  for(let day=d.start;day<=d.end;day=shift(day,1),index++){
   const n=offset+index;col=2+Math.floor(n/7);const m=date(day).getUTCMonth();if(m!==month&&(n%7===0||index===0)){if(col<52){const t=create(grid,'span',(m+1)+'月','tw-month');t.style.gridColumn=col+' / span 2';t.style.gridRow=1}month=m}
   const key=day,ms=total(d.days[key]);const b=click(grid,'',()=>inspect(key),'tw-day tw-l'+band(ms));b.style.gridColumn=col;b.style.gridRow=n%7+2;b.dataset.day=key;b.disabled=key>d.today;b.tabIndex=-1;
   const main=Object.entries(d.days[key]||{}).sort((a,b)=>b[1]-a[1])[0];const hint=key+' · '+time(ms)+(main?' · '+d.categories[main[0]]:'');b.title=hint;b.setAttribute('aria-label',hint);
   const i=index;b.onpointerenter=b.onfocus=()=>{read.textContent=hint};b.onkeydown=e=>{const j={ArrowDown:i+1,ArrowUp:i-1,ArrowLeft:i-7,ArrowRight:i+7,Home:0,End:days.length-1}[e.key];if(j!=null&&days[j]&&!days[j].disabled){e.preventDefault();b.tabIndex=-1;days[j].tabIndex=0;days[j].focus()}};days.push(b)
  }
  grid.style.setProperty('--weeks',col-1);const last=days.filter(b=>!b.disabled).at(-1);if(last){last.tabIndex=0;read.textContent=last.title;wrap.onpointerleave=()=>read.textContent=last.title;requestAnimationFrame(()=>{wrap.scrollLeft=wrap.scrollWidth})}
  const tools=create(owner,'div','','tw-line tw-heading'),tabs=create(tools,'div','','tw-tabs'),trend=create(owner,'div','','tw-breakdown');
  function stats(n){period=n;trend.replaceChildren();const end=d.end>d.today?d.today:d.end,from=n===365?d.start:shift(end,1-n),kinds={};let sum=0,count=0;
   for(const [day,row] of Object.entries(d.days)){if(day<from||day>end)continue;count++;for(const [k,v] of Object.entries(row)){kinds[k]=(kinds[k]||0)+v;sum+=v}}
   for(const b of tabs.children)b.setAttribute('aria-pressed',String(+b.dataset.n===n));text.textContent=time(sum)+' · '+count+'天';
   const list=create(trend,'div','','tw-tables');for(const [k,ms] of Object.entries(kinds).sort((a,b)=>b[1]-a[1])){const item=create(list,'div','','tw-entry'),line=create(item,'div','','tw-line');create(line,'span',d.categories[k]);create(line,'span',time(ms)+' · '+Math.round(ms/sum*100)+'%');create(create(item,'div','','tw-meter'),'i').style.width=100*ms/sum+'%'}
  }
  for(const [v,label] of [[7,'7天'],[30,'30天'],[365,'全年']])click(tabs,label,()=>stats(v)).dataset.n=v;const text=create(tools,'strong');stats(period);
  const prefs=create(owner,'div','','pref-group'),l=create(prefs,'label','','pref-line pref-switch');create(l,'span','记录学习时间');const on=create(l,'input');on.type='checkbox';on.checked=d.enabled;on.onchange=async()=>{try{await Learning36.change({enabled:on.checked});await render()}catch(e){on.checked=!on.checked;say(e.message,true)}};
  const r=create(prefs,'label','','pref-line');create(r,'span','静读时限');const input=create(r,'input'),out=create(r,'output',d.idle+'分钟');input.type='range';input.min=1;input.max=30;input.value=d.idle;input.disabled=!d.enabled;input.oninput=()=>out.textContent=input.value+'分钟';input.onchange=()=>Learning36.change({idle:+input.value}).catch(e=>say(e.message,true));
  const controls=create(prefs,'div','','pref-actions');click(controls,'导出统计',async()=>{const v=await Learning36.call('export');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({days:v.days,unit:'ms',categories:v.categories},null,2)],{type:'application/json'}));a.download='学习记录-'+d.today+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)});click(controls,'清除记录',async()=>{if(confirm('清除所有学习时间记录？不会删除论文与笔记。')){Learning36.apply(await Learning36.call('clear',{confirm:true}));await render()}},'pref-danger');
  create(prefs,'small','只在前台计时。超出静读时限自动停表，切回后继续。')
 }
 await Learning36.flush();await render()
};
