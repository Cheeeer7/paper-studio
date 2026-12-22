'use strict';
window.TokenWall=(()=>{
 const compact=new Intl.NumberFormat('en-US',{notation:'compact',maximumSignificantDigits:3});
 const fmt=n=>compact.format(n),exact=n=>Number(n).toLocaleString('zh-CN')+' tokens';
 function cacheRate(cached,input){
  if(!input)return '—';
  const p=100*cached/input;
  return p>0&&p<.1?'<0.1%':p<100&&p>99.9?'>99.9%':Number(p.toFixed(1))+'%'
 }
 const stamp=d=>d.toISOString().slice(0,10),asDate=s=>new Date(s+'T00:00:00Z');
 function shift(s,n){const d=asDate(s);d.setUTCDate(d.getUTCDate()+n);return stamp(d)}
 function make(root,tag,cls='',text=''){
  const el=document.createElement(tag);if(cls)el.className=cls;el.textContent=text;root.append(el);return el
 }
 function action(root,label,fn,cls=''){
  const b=make(root,'button',cls,label);b.type='button';b.onclick=fn;return b
 }
 function sum(items,field='total'){return items.reduce((a,v)=>a+v[field],0)}
 const share=(n,d)=>d?Math.round(100*n/d)+'%':'—';
 function wall(root,data){
  const map=new Map(data.days.map(d=>[d.day,d]));
  const day=data.today,start=shift(day,-364),offset=(asDate(start).getUTCDay()+6)%7;
  const columns=Math.ceil((offset+365)/7);
  const labels=make(root,'div','tw-years');
  let streak=0,best=0,last='';
  for(const d of data.days){streak=last&&shift(last,1)===d.day?streak+1:1;last=d.day;best=Math.max(best,streak)}
  const note=best<2?'':last===day&&streak>1?` · 连续${streak}天`:` · 最长连续${best}天`;
  make(labels,'strong','',`近一年 · ${fmt(data.days.length)}个活跃日`+note);
  const key=make(labels,'div','tw-key','少');key.setAttribute('aria-label','每天的用量越高，绿色越深');
  for(let i=0;i<5;i++)make(key,'i','tw-l'+i);key.append('多');
  const wrap=make(root,'div','tw-viewport'),grid=make(wrap,'div','tw-grid');
  grid.style.setProperty('--weeks',columns);grid.setAttribute('role','group');grid.setAttribute('aria-label','近365天用量，按方向键查看，左右切换周，上下切换日');
  for(const [row,txt] of [[2,'一'],[4,'三'],[6,'五'],[8,'日']]){
   const tick=make(grid,'span','tw-weekday',txt);tick.style.gridRow=row;tick.style.gridColumn=1
  }
  const read=make(root,'div','tw-read');read.setAttribute('role','status');read.setAttribute('aria-atomic','true');
  const sorted=data.days.map(d=>d.total).sort((a,b)=>a-b),steps=[.25,.5,.75].map(q=>sorted[Math.floor((sorted.length-1)*q)]||0);
  function level(value){return !value?0:value===sorted.at(-1)?4:1+steps.filter(s=>value>s).length}
  const buttons=[];let selected=-1,lastMonth=-4;
  function describe(i){
   const btn=buttons[i];read.textContent=btn.getAttribute('aria-label');
   if(selected!==i){const old=buttons[selected];if(old){old.tabIndex=-1;old.removeAttribute('aria-pressed')}
    btn.tabIndex=0;btn.setAttribute('aria-pressed','true');selected=i}
  }
  function select(i){
   if(i<0||i>=buttons.length)return;
   describe(i);const b=buttons[i];b.focus({preventScroll:true});b.scrollIntoView({block:'nearest',inline:'nearest'})
  }
  for(let i=0;i<365;i++){
   const key=shift(start,i),d=asDate(key),r=map.get(key),value=r?.total||0;
   const column=Math.floor((i+offset)/7)+2,row=(i+offset)%7+2;
   if(d.getUTCDate()===1&&column-lastMonth>=3&&column<=columns){
    const m=make(grid,'span','tw-month',`${d.getUTCMonth()+1}月`);m.style.gridRow=1;m.style.gridColumn=`${column} / span 2`;lastMonth=column
   }
   const b=action(grid,'',()=>describe(i),'tw-day tw-l'+level(value));
   b.tabIndex=-1;b.style.gridColumn=column;b.style.gridRow=row;b.dataset.day=key;
   const label=key+'　'+(r?`${fmt(value)} tokens · ${fmt(r.calls)}次 · 缓存命中率 ${cacheRate(r.cached,r.cache_input)}`:(key<data.since?'未开始记录':'未记录用量'));
   b.setAttribute('aria-label',label);b.title=r?label.replace(fmt(value)+' tokens',exact(value)):label;
   b.onpointerenter=e=>{if(e.pointerType==='mouse')read.textContent=label};
   b.onfocus=()=>describe(i);b.onkeydown=e=>{
    const target=({ArrowLeft:i-7,ArrowRight:i+7,ArrowUp:i-1,ArrowDown:i+1,Home:0,End:364})[e.key];
    if(target!==undefined){e.preventDefault();select(target)}
   };buttons.push(b)
  }
  grid.onpointerleave=()=>describe(selected);
  describe(data.days.length?buttons.findIndex(b=>b.dataset.day===data.days.at(-1).day):364);
  requestAnimationFrame(()=>{const active=buttons[selected];wrap.scrollLeft=Math.max(0,active.offsetLeft-wrap.clientWidth*.8)});
 }
 function details(host,data,n){
  const period=data.periods[n],rows=data.days.filter(d=>d.day>=shift(data.today,1-n)),volume=sum(rows),calls=sum(rows,'calls');
  const input=sum(rows,'input'),out=sum(rows,'output'),cached=sum(rows,'cached'),reason=sum(rows,'reasoning');
  const eligible=rows.reduce((n,r)=>n+(r.cache_input??(r.cached?r.input:0)),0);
  host.replaceChildren();
  if(!volume){make(host,'p','tw-empty',`最近${n}天还没有已报告的用量。完成一次收录、精读或问读后，绿墙会自动更新。`);return}
  const line=make(host,'div','tw-line'),value=make(line,'strong','tw-volume',fmt(volume)+' tokens');
  value.title=exact(volume);make(line,'span','tw-muted',`${fmt(calls)}次 · 活跃${fmt(rows.length)}天`);
  const peak=rows.reduce((a,b)=>a.total>b.total?a:b),top=period.purposes[0];
  const summary=[];
  if(top)summary.push(top.name+'占'+share(top.total,volume));
  if(period.previousDays===n&&period.previous){const diff=volume/period.previous-1;
   summary.push(Math.abs(diff)<.005?`与前${n}天基本持平`:`比前${n}天${diff>0?'多':'少'}${fmt(Math.round(Math.abs(diff)*100))}%`)}
  else if(rows.length>1){const d=asDate(peak.day);summary.push(`${d.getUTCMonth()+1}月${d.getUTCDate()}日用量最高（${fmt(peak.total)}）`)}
  if(summary.length)make(host,'p','tw-insight',summary.join('，')+'。');
  if(input||out){
   const split=make(host,'div','tw-parts');
   for(const [name,val,sub] of [['输入',input,cached?`含缓存 ${fmt(cached)}`:''],['输出',out,reason?`含推理 ${fmt(reason)}`:''],['每次平均',Math.round(volume/calls),'']]){
    const part=make(split,'div');make(part,'small','',name);make(part,'b','',val?fmt(val):'—').title=exact(val);if(sub)make(part,'small','',sub)
   }
   const rate=make(split,'div','tw-rate');
   make(rate,'small','','缓存命中率');make(rate,'b','',cacheRate(cached,eligible));
   rate.title=eligible?`缓存输入 ${exact(cached)} ÷ 已报告缓存明细的输入 ${exact(eligible)}`:'未报告缓存明细';
   if(eligible<input)make(rate,'small','',eligible?'部分记录':'未报告')
  }else make(host,'small','tw-unknown',`平均每次 ${fmt(Math.round(volume/calls))} tokens，模型未提供输入与输出明细。`);
  if(input+out&&volume>input+out)make(host,'small','tw-unknown',fmt(volume-input-out)+' tokens未报告输入输出明细。');
  const tables=make(host,'div','tw-tables');
  for(const [title,series] of [['用途',period.purposes],['模型',period.models]]){
   const table=make(tables,'section');make(table,'strong','',title);const group=series.slice(0,4),rest=volume-sum(group);
   if(rest>0)group.push({name:'其余',total:rest});
   for(const item of group){const row=make(table,'div','tw-entry'),h=make(row,'div','tw-line');
    const label=make(h,'span','',item.name);label.title=item.name;make(h,'span','',fmt(item.total)).title=exact(item.total);
    const meter=make(row,'div','tw-meter');make(meter,'i').style.width=(100*item.total/volume)+'%';meter.title=share(item.total,volume)
   }
  }
 }
 function render(root,data,period,change,refresh){
  const hero=make(root,'header','tw-hero'),kpi=make(hero,'div','tw-primary');make(kpi,'small','','累计用量');
  const total=make(kpi,'div','tw-total',fmt(data.lifetime));total.title=exact(data.lifetime);make(total,'span','','tokens');
  const tools=make(hero,'div','tw-actions');
  const update=action(tools,'',refresh,'tw-refresh');update.title='刷新本机统计';update.setAttribute('aria-label',update.title);
  update.innerHTML='<svg aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" width="17" height="17" viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2 6M20 4v7h-7"/></svg>';
  const kpis=make(root,'div','tw-kpis'),today=asDate(data.today);
  for(const [name,start] of [['今天',data.today],['本周',shift(data.today,-((today.getUTCDay()+6)%7))],['本月',data.today.slice(0,7)+'-01']]){
   const cell=make(kpis,'span'),count=sum(data.days.filter(d=>d.day>=start));make(cell,'small','',name);make(cell,'b','',fmt(count)).title=exact(count)
  }
  const chart=make(root,'section','tw-chart');wall(chart,data);
  const toolbar=make(root,'div','tw-line tw-heading');make(toolbar,'strong','','用量分析');
  const tabs=make(toolbar,'div','tw-tabs');tabs.setAttribute('role','group');tabs.setAttribute('aria-label','分析周期');
  const body=make(root,'section','tw-breakdown');
  function switchTo(n){change(n);for(const b of tabs.children)b.setAttribute('aria-pressed',String(+b.dataset.days===n));details(body,data,n)}
  for(const [count,label] of [[7,'7天'],[30,'30天'],[365,'一年']])action(tabs,label,()=>switchTo(count)).dataset.days=count;
  switchTo(period);
  const foot=make(root,'footer','tw-note');
  if(data.legacy)make(foot,'p','',`${fmt(data.legacy)} tokens来自旧版任务，仅计入累计用量，没有逐日数据。`);
  make(foot,'p','',`自${data.since}起按本机日期统计模型报告的用量。缓存和推理已包含在总数中。未报告用量的请求不估算。`)
 }
 function mount(host,load){
  const root=document.createElement('div');root.className='token-wall';host.replaceChildren(root);
  let period=30,disposed=false,loading=false,last='',timer;
  const observer=new ResizeObserver(()=>{
   const wrap=root.querySelector('.tw-viewport'),day=wrap?.querySelector('[aria-pressed=true]');
   if(day&&(day.offsetLeft<wrap.scrollLeft||day.offsetLeft+day.offsetWidth>wrap.scrollLeft+wrap.clientWidth))
    wrap.scrollLeft=Math.max(0,day.offsetLeft-wrap.clientWidth*.8)
  });observer.observe(root);
  async function refresh(){
   if(loading||disposed||!root.isConnected)return;loading=true;root.setAttribute('aria-busy','true');
   try{const data=await load();if(disposed||!root.isConnected)return;const key=JSON.stringify(data);
    if(last!==key){const focused=document.activeElement,day=focused?.dataset?.day,reload=focused?.classList.contains('tw-refresh');
     const prior=host.scrollTop;root.replaceChildren();render(root,data,period,n=>period=n,refresh);last=key;
     if(day)root.querySelector(`[data-day="${day}"]`)?.focus({preventScroll:true});if(reload)root.querySelector('.tw-refresh')?.focus({preventScroll:true});host.scrollTop=prior
    }root.querySelector('.tw-error')?.remove()
   }catch{
    if(!disposed&&root.isConnected&&!root.querySelector('.tw-error')){if(!last)root.replaceChildren();const notice=make(root,'p','tw-error','暂时无法读取本机统计。');action(notice,'重试',refresh)}
   }finally{loading=false;root.removeAttribute('aria-busy')}
  }
  make(root,'small','','正在读取用量…');refresh();timer=setInterval(()=>{if(!root.isConnected){observer.disconnect();clearInterval(timer);return}if(!document.hidden)refresh()},30000);
  return ()=>{disposed=true;observer.disconnect();clearInterval(timer)}
 }
 return {mount}
})();
