/* Local appearance. Only the desk gets a wallpaper; child readers receive colour tokens, not the image. */
(()=>{'use strict';
 const palettes=[['松石','#11685c'],['湖蓝','#2567a8'],['靛青','#5256ad'],['紫藤','#8354a0'],['山茶','#a24367'],['陶土','#ab5036'],['橄榄','#657338']];
 const DEFAULT={mode:'auto',color:palettes[0][1],opacity:32,blur:2,x:50,y:50,image:'',revision:0};
 const SYSTEM=matchMedia('(prefers-color-scheme:dark)'),key='paperstudio.appearance.1';
 const clamp=(n,lo,hi,fallback)=>Number.isFinite(n)?Math.round(Math.max(lo,Math.min(hi,n))):fallback;
 function clean(v){return {mode:['auto','light','dark'].includes(v?.mode)?v.mode:'auto',
  color:/^#[a-fA-F0-9]{6}$/.test(v?.color)?v.color.toLowerCase():DEFAULT.color,
  opacity:clamp(v?.opacity,0,100,32),blur:clamp(v?.blur,0,18,2),x:clamp(v?.x,0,100,50),y:clamp(v?.y,0,100,50),
  image:typeof v?.image==='string'&&v.image.length<=13500000&&/^data:image\/(?:webp|png);base64,[A-Za-z0-9+/]+=*$/.test(v.image)?v.image:'',
  revision:Number.isSafeInteger(v?.revision)?v.revision:0}}
 function rgb(h){return h.slice(1).match(/../g).map(v=>parseInt(v,16))}
 function luma(a){const lin=a.map(c=>{c/=255;return c<=.04045?c/12.92:((c+.055)/1.055)**2.4});return .2126*lin[0]+.7152*lin[1]+.0722*lin[2]}
 function tone(hex,dark){
  const a=rgb(hex);let b=a;const target=dark?255:0;
  for(let i=1;i<=100&&(dark?luma(b)<.58:luma(b)>.125);i++)b=a.map(c=>Math.round(c+(target-c)*i/100));
  return '#'+b.map(c=>c.toString(16).padStart(2,'0')).join('')
 }
 // Store a single transactionally replaced record. The small copy in localStorage only prevents a palette flash.
 let database,channel,saved=DEFAULT,active=DEFAULT,editor=null,fault=false,generation=0;
 try{saved=active=clean(JSON.parse(localStorage.getItem(key)))}catch{}
 function open(){return database??=new Promise((resolve,reject)=>{
  const req=indexedDB.open('PaperStudio.Appearance',1);
  req.onupgradeneeded=()=>req.result.createObjectStore('local');
  req.onblocked=req.onerror=()=>reject(Error('无法打开本机外观设置。请关闭其他工作台窗口并重试。'));
  req.onsuccess=()=>{req.result.onversionchange=()=>{req.result.close();database=null};resolve(req.result)}
 })}
 async function transaction(next){
  const db=await open();return new Promise((resolve,reject)=>{
   const tx=db.transaction('local',next?'readwrite':'readonly'),store=tx.objectStore('local'),req=store.get('appearance');let result,conflict=false;
   req.onsuccess=()=>{
    const old=clean(req.result||saved);result=old;if(!next)return;
    if(old.revision!==next.revision){conflict=true;tx.abort();return}
    result={...next,revision:old.revision+1};store.put(result,'appearance')
   };
   tx.oncomplete=()=>resolve(result);tx.onabort=()=>reject(Error(conflict?'其他窗口已更改外观。请关闭此页后重新设置。':'本机存储不可用或空间不足，请换用较小的图片。'))
  })
 }
 function snapshot(v){try{const {image,...colors}=v;localStorage.setItem(key,JSON.stringify(colors))}catch{}}
 function frame(doc){
  if(!doc?.documentElement||!doc.body||doc.location.origin!==location.origin)return;
  const kind=doc.getElementById('dv-root')?'doc':doc.getElementById('paper-data')?'reader':doc.getElementById('rows')?'home':doc.getElementById('shelf-rail')?'desk':'';
  if(!kind)return;const root=doc.documentElement;
  if(kind!=='desk'&&!doc.getElementById('ps-appearance-style')){
   const l=doc.createElement('link');l.id='ps-appearance-style';l.rel='stylesheet';l.href='/static/appearance.css';doc.head.append(l)
  }
  root.dataset.psLook=kind;root.dataset.psScheme=active.mode==='auto'?(SYSTEM.matches?'dark':'light'):active.mode;
  root.style.setProperty('--aw-bright',tone(active.color,true));root.style.setProperty('--aw-deep',tone(active.color,false));root.style.setProperty('--aw-color',active.color);
  if(kind==='reader'){
   const theme=doc.defaultView.PaperLayout?.value?.theme||'auto';
   if(theme==='auto'&&doc.body.dataset.skin!==root.dataset.psScheme)doc.body.dataset.skin=root.dataset.psScheme
  }
 }
 // A hosted reader can also be opened directly, outside the desk. Use only the
 // small palette snapshot in that case: never open the wallpaper store here.
 if(!document.getElementById('shelf-rail')){
  const apply=()=>{
   if(parent!==window)try{if(parent.PaperAppearance){parent.PaperAppearance.frame(document);return}}catch{}
   try{active=clean(JSON.parse(localStorage.getItem(key)))}catch{}
   frame(document)
  };
  apply();SYSTEM.addEventListener('change',apply);
  addEventListener('storage',e=>{if(e.key===key||e.key==='paper-studio.reading.3')apply()});
  // Already published readers embed an older layout.js that derives auto mode
  // from the OS. Restore the desk palette on its skin changes, without reflow.
  if(document.getElementById('paper-data')&&!window.PaperLayout?.schemeAware){
   new MutationObserver(apply).observe(document.body,{attributes:true,attributeFilter:['data-skin']})
  }
  return
 }
 function paint(v){
  const previous=active;active=v;
  if(previous.color!==v.color||previous.mode!==v.mode||!document.documentElement.dataset.psScheme||v.mode==='auto'&&(SYSTEM.matches?'dark':'light')!==document.documentElement.dataset.psScheme){frame(document);for(const f of document.querySelectorAll('iframe')){try{frame(f.contentDocument)}catch{}}}
  const root=document.documentElement;root.toggleAttribute('data-ps-wall',!!v.image&&v.opacity>0);
  if(!v.image){for(const k of ['--aw-image','--aw-blur','--aw-opacity','--aw-pos'])root.style.removeProperty(k);return}
  if(previous.image!==v.image||!root.style.getPropertyValue('--aw-image'))root.style.setProperty('--aw-image','url("'+v.image+'")');
  root.style.setProperty('--aw-blur',v.blur+'px');root.style.setProperty('--aw-opacity',v.opacity/100);root.style.setProperty('--aw-pos',v.x+'% '+v.y+'%')
 }
 async function refresh(){
  const id=++generation;
  try{const item=await transaction();if(id!==generation)return;saved=item;fault=false;snapshot(saved);
   if(editor?.changed){editor.conflict();return}paint(saved);editor?.refresh(saved)
  }catch{fault=true}
 }
 document.addEventListener('load',e=>{if(e.target instanceof HTMLIFrameElement)try{frame(e.target.contentDocument)}catch{}},true);
 SYSTEM.addEventListener('change',()=>paint(active));
 try{channel=new BroadcastChannel(key);channel.onmessage=refresh}catch{addEventListener('storage',e=>{if(e.key===key)refresh()})}
 paint(active);const ready=refresh();
 async function prepare(file){
  if(!file?.size||file.size>25*1024*1024)throw Error('请选择不超过25 MB的JPEG、PNG或WebP图片。');
  const bytes=new Uint8Array(await file.slice(0,16).arrayBuffer());
  const magic=(i,...expected)=>expected.every((v,n)=>bytes[i+n]===v);
  if(!magic(0,255,216,255)&&!magic(0,137,80,78,71,13,10,26,10)&&!(magic(0,82,73,70,70)&&magic(8,87,69,66,80)))throw Error('仅支持JPEG、PNG和WebP图片。');
  let img;
  try{img=await createImageBitmap(file,{imageOrientation:'from-image'})}catch{throw Error('图片无法解码，请更换文件。')}
  try{
   const {width:w,height:h}=img;if(!w||!h||w*h>64000000)throw Error('图片分辨率过大，请使用6400万像素以内的图片。');
   const factor=Math.min(1,2560/Math.max(w,h)),canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(w*factor));canvas.height=Math.max(1,Math.round(h*factor));
   const ctx=canvas.getContext('2d');ctx.imageSmoothingQuality='high';ctx.drawImage(img,0,0,canvas.width,canvas.height);
   const blob=await new Promise(r=>canvas.toBlob(r,'image/webp',.88));if(!blob||blob.size>10000000)throw Error('压缩后的图片仍过大，请换用较小的图片。');
   const reader=new FileReader();return await new Promise((ok,no)=>{reader.onload=()=>ok(reader.result);reader.onerror=()=>no(Error('图片无法保存。'));reader.readAsDataURL(blob)})
  }finally{img.close()}
 }
 function mount({body,make,perform,say,dirty,stale}){
  const host=make('section',body,'','aw-editor');host.setAttribute('aria-label','工作台外观');
  const state=editor={changed:false};let draft=saved,loading=true;
  const add=(parent,tag,text='',cls='')=>make(tag,parent,text,cls);
  const button=(where,label,fn,cls='')=>{const b=add(where,'button',label,cls);b.type='button';b.onclick=fn;return b};
  function update(patch){if(loading||stale())return;draft={...draft,...patch};say('');sync()}
  const modes=add(host,'div','','aw-header');add(modes,'strong','界面明暗');const pills=add(modes,'div','','aw-pills');pills.setAttribute('role','group');pills.setAttribute('aria-label','界面明暗');
  for(const [mode,label] of [['auto','跟随系统'],['light','明亮'],['dark','深色']])button(pills,label,()=>update({mode})).dataset.mode=mode;
  const tones=add(host,'div','','aw-tones');tones.setAttribute('role','group');tones.setAttribute('aria-label','主题颜色');
  for(const [name,color] of palettes){const b=button(tones,'',()=>update({color}));b.dataset.tone=color;b.setAttribute('aria-label',name);b.title=name;add(b,'i').style.background=color;add(b,'span',name)}
  const custom=add(tones,'label','','aw-custom');const chip=add(custom,'i');const picker=add(chip,'input');picker.type='color';picker.setAttribute('aria-label','自定义主题色');picker.oninput=()=>update({color:picker.value});add(custom,'span','自定义');
  const wall=add(host,'div','','aw-header');add(wall,'strong','工作台背景');const actions=add(wall,'div','','aw-pick');
  const upload=add(actions,'input');upload.type='file';upload.hidden=true;upload.accept='image/jpeg,image/png,image/webp';upload.setAttribute('aria-label','背景图片文件');
  const remove=button(actions,'移除',()=>update({image:'',x:50,y:50})),choose=button(actions,'选择图片',()=>upload.click(),'pref-link');
  const load=file=>perform(async()=>{say('正在本机处理图片…');const image=await prepare(file);if(!stale())update({image,x:50,y:50,opacity:draft.opacity||DEFAULT.opacity})}).finally(()=>{if(!stale())sync()});
  upload.onchange=()=>{const f=upload.files[0];upload.value='';if(f)load(f)};
  const scene=add(host,'div','','aw-scene');scene.setAttribute('role','img');scene.setAttribute('aria-label','工作台背景与主题色预览');
  const sample=add(scene,'div','','aw-sample');add(sample,'i');add(sample,'strong','Paper Studio');const sampleText=add(sample,'span');
  const tip=add(scene,'span','将图片拖到这里，或选择本机图片','aw-drop');
  scene.ondragover=e=>{if(e.dataTransfer?.types.includes('Files')){e.preventDefault();e.stopPropagation();scene.classList.add('aw-drag')}};
  scene.ondragleave=()=>scene.classList.remove('aw-drag');scene.ondrop=e=>{e.preventDefault();e.stopPropagation();scene.classList.remove('aw-drag');if(e.dataTransfer.files.length===1)load(e.dataTransfer.files[0]);else say('请一次选择一张背景图。',true)};
  const params=add(host,'div','','aw-controls');const sliders={};
  for(const [k,title,max,suffix] of [['opacity','不透明度',100,'%'],['blur','模糊',18,' px']]){
   const row=add(params,'label');add(row,'span',title);const input=add(row,'input'),out=add(row,'output');Object.assign(input,{type:'range',min:0,max,step:1});input.setAttribute('aria-label','背景'+title);
   input.oninput=()=>update({[k]:Number(input.value)});sliders[k]={input,out,suffix}
  }
  const focus=add(params,'div','','aw-focus');add(focus,'span','取景位置');const grid=add(focus,'div','','aw-grid');grid.setAttribute('role','group');grid.setAttribute('aria-label','背景取景位置');
  for(const [y,row] of [[0,'上'],[50,'中'],[100,'下']])for(const [x,col] of [[0,'左'],[50,'中'],[100,'右']]){
   const text=x===50&&y===50?'居中':col+(y===50?'侧':row);const b=button(grid,'',()=>update({x,y}));b.title=text;b.setAttribute('aria-label',text);b.dataset.x=x;b.dataset.y=y;add(b,'i')
  }
  add(host,'p','背景图仅保存在本机；正文默认跟随界面，也可在阅读布局中单独选纸色。','pref-hint');
  const footer=add(host,'footer','','aw-foot');const reset=button(footer,'恢复默认',()=>update({...DEFAULT,revision:draft.revision}));
  const undo=button(footer,'撤销',()=>{draft=saved;say('');sync()});const save=button(footer,'保存外观',()=>perform(async()=>{
   const value=clean(draft);if(state.conflicted){say('其他窗口已更改外观。请撤销后重试。',true);return}
   const item=await transaction(value);generation++;saved=item;snapshot(saved);const {image,...colors}=item;window.ReadingState36?.pref(key,JSON.stringify(colors));channel?.postMessage(item.revision);if(!stale()){draft=saved;sync();say('外观已保存在本机。')}else paint(saved)
  }).finally(()=>{if(!stale())sync()}),'pref-main');
  function sync(){
   state.changed=Object.keys(DEFAULT).some(k=>k!=='revision'&&draft[k]!==saved[k]);if(!state.changed){state.conflicted=false;draft=saved}dirty(state.changed);paint(draft);
   for(const b of pills.children)b.setAttribute('aria-pressed',String(b.dataset.mode===draft.mode));
   for(const b of tones.querySelectorAll('[data-tone]'))b.setAttribute('aria-pressed',String(b.dataset.tone===draft.color));
   const name=palettes.find(v=>v[1]===draft.color)?.[0];custom.classList.toggle('aw-current',!name);chip.style.setProperty('--chosen',draft.color);picker.value=draft.color;sampleText.textContent=name||draft.color.toUpperCase();
   const pic=!!draft.image;scene.classList.toggle('aw-photo',pic);tip.hidden=pic;params.hidden=!pic;remove.hidden=!pic;choose.textContent=pic?'更换图片':'选择图片';
   for(const [k,{input,out,suffix}] of Object.entries(sliders)){input.value=draft[k];out.value=draft[k]+suffix;input.setAttribute('aria-valuetext',out.value)}
   for(const b of grid.children)b.setAttribute('aria-pressed',String(+b.dataset.x===draft.x&&+b.dataset.y===draft.y));
   reset.disabled=Object.keys(DEFAULT).every(k=>k==='revision'||draft[k]===DEFAULT[k]);undo.disabled=!state.changed;save.disabled=!state.changed||fault
  }
  state.refresh=item=>{draft=item;sync()};state.conflict=()=>{state.conflicted=true;say('其他窗口已保存新的外观。撤销可载入新版本。',true)};
  host.inert=true;ready.then(()=>{if(stale())return;loading=false;host.inert=false;sync();if(fault)say('本机浏览器存储不可用，只能预览外观。',true)});
  return ()=>{if(editor===state)editor=null;paint(saved)}
 }
 async function restorePreferences(value){
  await ready;if(editor?.changed||fault||!value)return;
  try{
   const settings=clean(JSON.parse(value));
   if(settings.revision<=saved.revision)return;
   const prior=saved;const next={...settings,revision:prior.revision,image:prior.image};
   saved=await transaction(next);snapshot(saved);paint(saved)
  }catch{}
 }
 window.PaperAppearance={mount,frame,restorePreferences};
})();
