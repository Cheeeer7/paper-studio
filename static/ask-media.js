/* Shared, in-memory attachments for the reader, document viewer and web selections. */
(()=>{'use strict';
if(window.PaperAskMedia)return;
const allowed=/^image\/(?:png|jpeg|webp)$/i, maxImages=3;
const clean=s=>String(s||'').trim().replace(/^\s*(?:[-*•]|\d+[.)、])\s*/,'').replace(/^\*+|\*+$/g,'').trim();
const unique=items=>[...new Set(items.map(clean).filter(s=>s&&s.length<=100))];
function terms(text){
 const matches=String(text||'').slice(0,16000).matchAll(/\*\*([^*\n]{1,60})\*\*|[“「《]([^”」》\n]{1,48})[”」》]|\b([A-Z][A-Z0-9-]{1,12})\b/g);
 return unique(Array.from(matches,m=>m[1]||m[2]||m[3])).slice(0,24)
}
async function encode(file){
 if(!allowed.test(file.type)||!file.size||file.size>16*1024**2)throw Error('请选择16 MB以内的PNG、JPEG或WebP图片');
 const bitmap=await createImageBitmap(file).catch(()=>{throw Error('图片无法读取，请换一张图片')});
 try{
  if(bitmap.width*bitmap.height>48000000)throw Error('图片像素过大，请先裁剪');
  const c=document.createElement('canvas'),g=c.getContext('2d',{alpha:false});
  for(const [edge,quality] of [[1800,.9],[1600,.83],[1280,.77],[1024,.7]]){
   const k=Math.min(1,edge/Math.max(bitmap.width,bitmap.height));
   c.width=Math.max(1,Math.round(bitmap.width*k));c.height=Math.max(1,Math.round(bitmap.height*k));
   g.fillStyle='white';g.fillRect(0,0,c.width,c.height);g.imageSmoothingQuality='high';
   g.drawImage(bitmap,0,0,c.width,c.height);
   const url=c.toDataURL('image/jpeg',quality);
   if(url.startsWith('data:image/jpeg;base64,')&&url.length<=1000000)return url
  }
  throw Error('图片过大，请裁剪后再试')
 }finally{bitmap.close()}
}
function create(){
 let host,zone,opts={},events,locked=false,pending=false,epoch=0,expanded=false,notice='',search='';
 let images=[],found=[],selected=new Set(),previewIndex=-1;
 const busy=()=>locked||pending;
 function button(parent,title,fn){
  const b=document.createElement('button');b.type='button';b.textContent=title;b.disabled=busy();b.onclick=fn;parent.append(b);return b
 }
 function value(){
  if(pending)throw Error('图片处理中，请稍候');
  return {images:[...images],concepts:[...selected]}
 }
 function question(input){
  const a=value(),text=String(input||'').trim();
  return [text,a.concepts.length?'请结合材料解释：'+a.concepts.join('、'):!text&&a.images.length?'请解释图片中的核心概念及其关系。':''].filter(Boolean).join('\n')
 }
 function resetFound(){
  for(const v of found)selected.delete(v);
  found=[];notice='';previewIndex=-1
 }
 async function run(label,fn){
  if(busy())return;
  const current=++epoch;
  pending=true;notice=label;draw();
  try{const apply=await fn();if(current===epoch){notice='';apply()}}
  catch(e){if(current===epoch)notice=e.message||'操作未完成'}
  finally{if(current===epoch){pending=false;draw()}}
 }
 function add(list){
  const files=Array.from(list);
  if(!files.length||busy())return;
  if(images.length+files.length>maxImages){notice='每次最多添加3张图片';draw();return}
  run('正在准备图片…',async()=>{
   const next=[];for(const f of files)next.push(await encode(f));
   return ()=>{resetFound();images=[...new Set([...images,...next])]}
  })
 }
 function recognize(){
  run('正在识别图中概念…',async()=>{
   const result=await opts.recognize([...images]);
   const names=unique(String(result||'').split(/[，,、；;\n]/)).slice(0,16);
   return ()=>{resetFound();found=names;expanded=true;search='';if(!names.length)notice='未识别出清晰术语，可手动输入'}
  })
 }
 function draw(){
  if(!host)return;
  host.replaceChildren();host.classList.add('ask-media');
  const row=document.createElement('div');row.className='am-row';host.append(row);
  const picker=document.createElement('input');picker.type='file';picker.accept='image/png,image/jpeg,image/webp';picker.multiple=true;picker.hidden=true;picker.disabled=busy();
  picker.onchange=()=>{add(picker.files);picker.value=''};row.append(picker);
  const upload=button(row,'＋ 图片',()=>picker.click());upload.title='添加图片 · 也可拖入或粘贴';upload.disabled=busy()||images.length>=maxImages;
  const choose=button(row,selected.size?`概念 · ${selected.size}`:'选概念',()=>{expanded=!expanded;draw();host.querySelector('.am-choose')?.focus({preventScroll:true})});
  choose.className='am-choose';choose.setAttribute('aria-expanded',String(expanded));
  if(images.length&&opts.recognize){
   const read=button(row,'识别图中概念',recognize);read.title='将这些图片发送至当前模型，提取可勾选的概念'
  }
  if(images.length){
   const strip=document.createElement('div');strip.className='am-strip';host.append(strip);
   function toggle(index){
     previewIndex=index;
     for(const [j,item] of Array.from(strip.children).entries()){
      const active=previewIndex===j;
      item.classList.toggle('am-large',active);
      item.firstChild.setAttribute('aria-expanded',String(active));
      item.firstChild.title=active?'收起预览':'放大预览'
     }
   }
   images.forEach((src,i)=>{
    const tile=document.createElement('span'),preview=document.createElement('img');preview.alt=`图片 ${i+1}`;preview.src=src;preview.draggable=false;
    const zoom=button(tile,'',()=>toggle(previewIndex===i?-1:i));
    zoom.className='am-preview';zoom.append(preview);strip.append(tile);
    zoom.onkeydown=e=>{if(e.key==='Escape'&&previewIndex===i){e.preventDefault();e.stopPropagation();toggle(-1)}};
    const remove=button(tile,'×',()=>{images.splice(i,1);resetFound();draw()});
    remove.className='am-remove';
    remove.setAttribute('aria-label',`移除图片 ${i+1}`)
   });toggle(previewIndex)
  }
  if(notice){const msg=document.createElement('div');msg.className='am-status';msg.role='status';msg.textContent=notice;host.append(msg)}
  if(expanded){
   const filter=document.createElement('input');filter.type='search';filter.placeholder='搜索或输入概念';filter.value=search;filter.disabled=busy();filter.setAttribute('aria-label',filter.placeholder);
   const list=document.createElement('div');list.className='am-list';host.append(filter,list);
   const names=unique([...selected,...found,...(opts.concepts||[])]);
   function show(){
    list.replaceChildren();const q=clean(search).toLowerCase();
    const matches=names.filter(s=>s.toLowerCase().includes(q));
    if(q&&q.length<=100&&!matches.some(v=>v.toLowerCase()===q))matches.unshift(clean(search));
    for(const text of matches.slice(0,60)){
     const label=document.createElement('label'),check=document.createElement('input');
     check.type='checkbox';check.checked=selected.has(text);check.disabled=busy();
     check.onchange=()=>{
      if(check.checked&&selected.size>=8){check.checked=false;notice='最多选择8个概念';draw();return}
      if(check.checked){selected.add(text);if(!names.includes(text))names.unshift(text)}else selected.delete(text);
      choose.textContent=selected.size?`概念 · ${selected.size}`:'选概念'
     };
     label.append(check,document.createTextNode(text));list.append(label)
    }
   }
   filter.oninput=()=>{search=filter.value;show()};show()
  }else if(selected.size){
   const tags=document.createElement('div');tags.className='am-tags';host.append(tags);
   for(const text of selected)button(tags,text+' ×',()=>{selected.delete(text);draw()})
  }
 }
 function mount(el,config={}){
  events?.abort();events=new AbortController();const {signal}=events;
  host=el;opts=config;zone=opts.dropZone||host;draw();
  for(const type of ['dragenter','dragover','dragleave','drop']){
   zone.addEventListener(type,e=>{
    if(!Array.from(e.dataTransfer?.types||[]).includes('Files'))return;
    e.stopPropagation();e.preventDefault();
    if(type==='dragleave'&&zone.contains(e.relatedTarget))return;
    zone.classList.toggle('am-over',type==='dragenter'||type==='dragover');
    if(type==='drop')add(e.dataTransfer.files)
   },{signal})
  }
  zone.addEventListener('paste',e=>{
   const files=Array.from(e.clipboardData?.files||[]).filter(f=>f.type.startsWith('image/'));
   if(files.length){e.stopPropagation();e.preventDefault();add(files)}
  },{signal})
 }
 function clear(){epoch++;images=[];selected.clear();resetFound();search='';pending=expanded=false;draw()}
 return {mount,clear,value,question,lock(flag){if(locked!==!!flag){locked=!!flag;draw()}},destroy(){events?.abort();host=null;clear()}}
}
window.PaperAskMedia={create,terms};
})();
