(()=>{
'use strict';
const spec={
 en:['英文字号',18,14,30,1,'px'],zh:['中文字号',17,14,30,1,'px'],side:['侧栏字号',16,14,24,1,'px'],
 enH:['英文行高',1.7,1.4,2.2,.05,''],zhH:['中文行高',1.85,1.45,2.3,.05,''],
 enW:['英文行长',70,45,90,1,'ch'],zhW:['中文行长',36,24,48,1,'em'],para:['段落间距',.9,.4,2,.1,'em']
};
const defaults={theme:'auto',mode:'auto',...Object.fromEntries(Object.entries(spec).map(([k,a])=>[k,a[1]]))};
const themes={auto:'跟随界面',light:'晨白',paper:'暖纸',dusk:'暮灰',dark:'深夜'};
const key='paper-studio.reading.3';
let settings={...defaults};
try{Object.assign(settings,JSON.parse(localStorage.getItem(key)||'{}'))}catch{}
const paper=document.getElementById('paper-data');
const pairs=paper?[...document.querySelectorAll('main .pair')]:[];
const dark=matchMedia('(prefers-color-scheme:dark)');
function skin(){return settings.theme==='auto'?(document.documentElement.dataset.psScheme||(dark.matches?'dark':'light')):settings.theme}
function capture(){
 const m=document.querySelector('main')?.getBoundingClientRect();
 if(!paper||!m||scrollY<1)return null;
 const el=document.querySelector('.pair.selected'),r=el?.getBoundingClientRect();
 const ref=r&&r.bottom>80&&r.top<innerHeight*.86?el:(document.elementFromPoint(m.left+m.width/2,112)?.closest('.pair,.plate,.tablebox')||pairs.find(x=>x.getBoundingClientRect().top>70));
 return ref?[ref,ref.getBoundingClientRect().top]:null
}
function restore(marker){
 if(!marker?.[0].isConnected)return;
 const dy=marker[0].getBoundingClientRect().top-marker[1];
 if(Math.abs(dy)>.6)scrollBy({top:dy,behavior:'instant'})
}
function arrange(){
 if(!paper||!pairs.length)return;
 const space=document.querySelector("main").clientWidth-40;
 const required=Math.max(26*settings.en*.54,Math.min(49,settings.enW)*settings.en*.5)+Math.min(25,settings.zhW)*settings.zh;
 const show=settings.mode!=='stack'&&space>=required*(settings.mode==='parallel'?.83:1);
 document.body.classList.toggle('parallel-text',show)
}
function update(next,keep=true){
 const anchor=capture();settings={...defaults,...next};
 for(const [k,[,value,min,max,,unit]] of Object.entries(spec)){
  const v=Number(settings[k]);settings[k]=Number.isFinite(v)?Math.min(max,Math.max(min,v)):value;
  document.documentElement.style.setProperty('--reading-'+k,settings[k]+unit)
 }
 if(!Object.hasOwn(themes,settings.theme))settings.theme='auto';
 if(paper){
  document.body.dataset.skin=skin();
  document.body.dataset.reading=settings.mode;
  arrange();restore(anchor)
 }
 if(keep)try{localStorage.setItem(key,JSON.stringify(settings))}catch{}
 for(const f of document.querySelectorAll('#stage iframe'))f.contentWindow?.PaperLayout?.update(settings,false)
}
function mount(parent){
 const start={...settings};
 const add=(tag,p,text='',cls='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=text;p.append(el);return el};
 const group=add('section',parent,'','pref-group type-panel');
 function draw(){
  group.replaceChildren();
  for(const [k,title,choices] of [['mode','双语排列',{auto:'自适应',parallel:'优先并排',stack:'上下逐句'}],['theme','纸张与背景',themes]]){
   const l=add('label',group,title,'pref-line'),list=add('select',l);
   for(const [name,label] of Object.entries(choices))list.add(new Option(label,name));
   list.value=settings[k];list.onchange=()=>{update({...settings,[k]:list.value});preview()}
  }
  const sample=add('div',group,'','type-example');
  add('p',sample,'The bias varies with terrain aspect.');add('p',sample,'高差偏差随坡向而变化。');
  function preview(){sample.dataset.skin=skin()}
  preview();
  for(const [k,[name,,min,max,step,unit]] of Object.entries(spec)){
   const row=add('label',group,'','type-param');
   add('span',row,name);const slide=add('input',row),readout=add('output',row,settings[k]+unit);
   Object.assign(slide,{type:'range',min,max,step,value:settings[k]});
   slide.setAttribute('aria-label',name);
   slide.oninput=()=>{readout.textContent=slide.value+unit;update({...settings,[k]:Number(slide.value)})}
  }
  const foot=add('div',group,'','pref-actions');
  add('button',foot,'撤销本次调整').onclick=()=>{update(start);draw()};
  add('button',foot,'恢复默认').onclick=()=>{update(defaults);draw()}
 }
 draw()
}
window.PaperLayout={schemeAware:true,mount,update,capture,restore,get value(){return {...settings}}};
if(paper){
 const lessons=PAPER.lessons||{};let prior=null;
 for(const el of pairs){
  const para=lessons[el.id]?.paragraph;
  if(para&&para!==prior)el.classList.add('para-start');prior=para;
  const en=el.querySelector('.english').textContent.length,zh=el.querySelector('.chinese').textContent.length;
  if(Math.max(en/2,zh)>64&&Math.max(en/2,zh)>2.35*Math.max(1,Math.min(en/2,zh)))el.classList.add('pair-asymmetric')
 }
 for(const [id,n] of [['smaller',-1],['larger',1]]){
  const b=document.getElementById(id);b.disabled=false;b.onclick=()=>update({...settings,en:settings.en+n,zh:settings.zh+n})
 }
 document.getElementById('skin').onclick=()=>{
  const keys=['light','paper','dusk','dark'];update({...settings,theme:keys[(keys.indexOf(document.body.dataset.skin)+1)%keys.length]})
 };
 let before=null;
 document.addEventListener('change',e=>{if(e.target.id==='mode'){before=capture();queueMicrotask(()=>{arrange();restore(before)})}},true);
 document.addEventListener('click',e=>{if(e.target.closest('#notesBtn')){const a=capture();queueMicrotask(()=>{arrange();restore(a)})}},true);
 document.addEventListener('keydown',e=>{
  if(e.target.closest('input,textarea,select,dialog,[contenteditable=true]')||!e.altKey||e.ctrlKey||e.metaKey)return;
  const code={KeyE:'en',KeyC:'zh',KeyB:'both'}[e.code];
  if(code){e.preventDefault();const mode=document.getElementById('mode');mode.value=code;mode.dispatchEvent(new Event('change',{bubbles:true}))}
 });
 const watcher=new ResizeObserver(()=>arrange());watcher.observe(document.querySelector('main'));
 dark.addEventListener('change',()=>{if(settings.theme==='auto')update(settings,false)})
}
window.addEventListener('storage',e=>{if(e.key===key)try{update(JSON.parse(e.newValue),false)}catch{}});
update(settings,false)
})();
