'use strict';
window.PaperModes=(()=>{
 const names={catalog:'快速收录',study:'全文精读',study_deck:'精读＋PPT'};
 const explain={catalog:'提取题录，生成中文摘要和检索词。',study:'双语全文、逐句讲解、公式推导和AI封面。',study_deck:'在全文精读基础上，制作可编辑自学课件。'};
 const rank=m=>Object.keys(names).indexOf(m);
 function story(host){
  const label=document.createElement('label'),check=document.createElement('input');check.type='checkbox';label.className='story-check';label.append(check,'生成论文脉络图');host.append(label);
  check.checked=localStorage.getItem('ps.story_map')==='1';check.onchange=()=>localStorage.setItem('ps.story_map',check.checked?'1':'0');return check
 }
 async function uploadFile(f){const r=await fetch('/api/upload-file',{method:'POST',headers:{'X-Studio':'2','X-Filename':encodeURIComponent(f.name),'Content-Type':'application/octet-stream'},body:f});const x=await r.json();if(!r.ok)throw Error(x.error||'文件未收录');return x}
 function mount(host,update){
  const box=document.createElement('fieldset'),title=document.createElement('legend');title.textContent='处理方式';box.append(title);box.className='mode-picker';host.append(box);
  const group='mode-'+crypto.randomUUID();
  for(const [key,name] of Object.entries(names)){
   const l=document.createElement('label'),radio=document.createElement('input'),t=document.createElement('strong'),sub=document.createElement('small');
   radio.type='radio';radio.value=key;radio.name=group;radio.required=true;t.textContent=name;sub.textContent=explain[key];radio.onchange=update;l.append(radio,t,sub);box.append(l)
  }
  const note=document.createElement('small');note.className='mode-note';box.append(note);
  const check=story(box),all=()=>[...box.querySelectorAll('input[type=radio]')];
  return {box,story:()=>!check.disabled&&check.checked,value:()=>box.querySelector('input[type=radio]:checked')?.value||'',reset(){all().forEach(x=>x.checked=x.value===localStorage.getItem('ps.defaultMode'));check.checked=localStorage.getItem('ps.story_map')==='1'},secret(v){check.disabled=v;check.parentElement.hidden=v;for(const x of all()){x.disabled=v&&x.value!=='catalog';x.checked=!v&&x.value===localStorage.getItem('ps.defaultMode')}box.querySelector('label small').textContent=v?'仅在本机保存、检索，不发送模型。':explain.catalog;note.textContent=v?'秘文仅可本地收录。':'快速收录仅发送必要片段。精读发送全文和页图，默认另用摘要、图注等绘制封面，可能额外计费。'},note}
 }
 return {mount,names,rank,story,uploadFile}
})();
window.setupTour=async({api,button,node,showShelf})=>{
 const info=await api('guide');document.querySelector('#settings aside>small').textContent='Paper Studio　'+info.version;
 const pages=[['#import','导入时决定读多深','快速收录便于日后查找；全文精读逐句讲解；精读＋PPT再加一套可编辑课件。批量导入也能单独调整。'],['[data-section="概念"]','从一句话深入到公式','阅读时点句子看讲解，点术语查定义，展开公式看中间步骤。概念页汇总跨论文用法。'],['#tasks','掌握进度与模型','在这里查看、暂停或继续任务。右侧设置中添加全局服务，在聊天框旁切换本次问读的模型和推理强度。'],['[data-section="知识库"]','围绕问题继续研究','在知识库延续对话，关联资料，审改文稿或运行小型实验。需要时再展开右侧成果区。']];
 if(info.update){
  pages[0]=['#tasks','按页接续','已通过的页面不重做。点进度条下方的状态行，可以查看正在回补的页码。'];
  pages[1]=['#preferences','模型分工与学习时间','在设置中分配主讲、助手和复核模型，查看学习时间与Token绿墙。'];pages.length=2
 }
 let i=0,prev;
 const d=node('dialog','','welcome'),badge=node('small'),h=node('h2'),body=node('p'),foot=node('footer');d.id='welcome';d.setAttribute('aria-labelledby','welcome-title');h.id='welcome-title';
 const skip=button('跳过',finish),back=button('上一步',()=>{i--;paint()}),next=button('下一步',()=>{if(i===pages.length-1)finish();else{i++;paint()}});next.className='tour-next';foot.append(skip,back,next);d.append(badge,h,body,foot);document.body.append(d);
 const choice=node('label','','study-opt-in'),check=node('input');check.type='checkbox';choice.append(check,' 在本机记录有效学习时间');choice.hidden=true;foot.before(choice);
 const stats=await window.Learning36.init();
 function place(){if(!d.open)return;const r=prev.getBoundingClientRect();d.style.left=Math.max(10,Math.min(innerWidth-d.offsetWidth-10,r.left+r.width/2-d.offsetWidth/2))+'px';d.style.setProperty('top',Math.max(10,Math.min(innerHeight-d.offsetHeight-10,r.bottom+14))+'px')}
 function paint(){choice.hidden=!!stats.chosen||i!==pages.length-1;prev?.classList.remove('guided');prev=document.querySelector(pages[i][0]);prev.classList.add('guided');badge.textContent=(info.update?'新版导览':'初次使用')+'  ·  '+(i+1)+' / '+pages.length;h.textContent=pages[i][1];body.textContent=pages[i][2];back.hidden=!i;next.textContent=i===pages.length-1?'开始使用':'下一步';place();next.focus({preventScroll:true})}
 function finish(){if(!stats.chosen&&!choice.hidden)Learning36.change({enabled:check.checked}).catch(()=>{});prev?.classList.remove('guided');d.close();api('guide',{dismiss:true}).catch(()=>{})}
 function open(){showShelf();i=0;d.showModal();paint()}
 addEventListener('resize',place);d.oncancel=e=>{e.preventDefault();finish()};$('replay-tour').onclick=()=>{$('settings').close();open()};function $(id){return document.getElementById(id)}
 if(!info.seen&&!document.querySelector('dialog[open]'))open()
};
