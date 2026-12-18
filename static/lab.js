'use strict';
window.setupLab=({node,button,icon,read,papers,notify})=>{
 const $=id=>document.getElementById(id),root=$('lab'),messages=$('lab-messages'),panel=$('lab-content'),status=$('lab-status');
 const key=document.querySelector('meta[name="studio-lab"]').content;
 let project=null,thread='',index=[],threads=[],cursor=null,current=null,ticket=0,historyTicket=0,dirty=false,dispose=null,view='',nb=null,revision='',running=false,stopAll=false,typingTimer,ready=false;

 const policy=()=>$('lab-policy').value;
 const report=e=>{status.textContent=e.message||String(e)};
 const act=(s,fn,i)=>button(s,async e=>{try{await fn(e)}catch(err){report(err)}},i);
 async function call(action,fields={},path='lab'){
  const res=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Studio':'2','X-Studio-Lab':key},body:JSON.stringify({project:project?.id,action,...fields})});
  const d=await res.json();if(!res.ok)throw Error(d.error||'请求未完成');return d
 }
 const download=(name,data,type='text/plain')=>{const a=node('a');a.href=URL.createObjectURL(new Blob([data],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)};
 function blank(){
  const box=node('div','','lab-blank');box.append(node('h1',project?'想验证什么？':'从一个研究问题开始'),node('p',project?'可以先找出处，再用一个小实验检验想法。':'选择左侧的研究项目，或直接开始对话。'));
  if(!project)box.append(act('新建研究项目',()=>editProject(),'plus'));
  messages.replaceChildren(box)
 }
 function fresh(){if(current)return;ticket++;thread='';blank();status.textContent='';$('lab-input').value='';$('lab-input').focus()}
 function editProject(){$('project-form').hidden=false;root.classList.add('show-rail');root.classList.remove('hide-rail');$('project-form').querySelector('input').focus()}
 $('project-new').onclick=editProject;
 $('project-form').onsubmit=async e=>{e.preventDefault();const input=e.target.querySelector('input');try{const v=await call('create',{name:input.value});input.value='';e.target.hidden=true;await available();await select(v.id)}catch(err){report(err)}};
 function rail(){
  const box=$('project-list');box.replaceChildren();
  for(const v of index){const b=act(v.name,()=>select(v.id));b.classList.toggle('on',v.id===project?.id);b.title=v.name;box.append(b)}
  if(!index.length)box.append(act('新建项目',editProject,'plus'))
 }
 async function available(){const data=await call('projects');index=data.items;$('lab-model').textContent=data.model;const skills=$('lab-skill'),last=skills.value;skills.replaceChildren(new Option('自动选技能',''));for(const [v,label] of Object.entries(data.skills))skills.add(new Option(label,v));skills.value=last;rail()}
 async function ensure(){if(project)return;if(!index.length){const v=await call('create',{name:'我的研究'});await available();await select(v.id,false)}else await select(index[0].id,false)}
 async function select(id,reset=true){
  if(current||running)throw Error('请先停止当前任务。');if(!hidePanel())return;
  const n=++ticket,v=await call('open',{project:id});if(n!==ticket)return;project=v;localStorage.setItem('ps.research',id);$('lab-name').textContent=v.name;$('lab-policy').value='assist';rail();drawThreads();if(reset)fresh();root.classList.remove('show-rail')
 }
 function drawThreads(){const list=$('thread-list'),term=$('thread-filter').value.trim().toLowerCase();list.replaceChildren();
  const local=(project?.threads||[]).filter(t=>!term||t.title.toLowerCase().includes(term));
  const items=[...local,...threads].sort((a,b)=>b.time-a.time);
  for(const x of items){const b=act(x.title,()=>history(x));b.title=x.title;b.classList.toggle('on',thread===x.id);b.append(node('small',x.active?'进行中':x.source||'项目'));list.append(b)}
  if(cursor)list.append(act('更多会话',()=>loadThreads(cursor)));
  if(!items.length)list.append(node('small',term?'未找到匹配的会话':'暂无本机会话'))
 }
 async function loadThreads(after=null){const n=++historyTicket;try{const x=await call('threads',{cursor:after,q:$('thread-filter').value});if(n!==historyTicket)return;threads=after?[...threads,...x.items]:x.items;cursor=x.cursor;drawThreads()}catch(e){if(n!==historyTicket)return;drawThreads();$('thread-list').append(node('small',e.message))}}
 async function history(x,after=null){
  if(current||running)throw Error('请先停止当前任务。');await ensure();const n=++ticket;
  const data=await call('history',{thread:x.id,cursor:after});if(n!==ticket)return;
  thread=x.id;root.classList.remove('show-rail');drawThreads();if(!after)messages.replaceChildren();
  const top=messages.scrollHeight,host=document.createDocumentFragment();messages.querySelector('.lab-earlier')?.remove();
  if(data.cursor){const b=act('更早的消息',()=>history(x,data.cursor));b.className='lab-earlier';host.append(b)}
  for(const row of data.items)bubble(row.role,row.text,host);
  messages.prepend(host);messages.scrollTop=after?messages.scrollHeight-top:messages.scrollHeight;
  status.textContent=x.active?'原会话正在运行。请等待完成后继续。':x.source==='Codex'?'Codex 本机会话 · 发送后在原会话续聊。':''
 }
 function bubble(role,text,host=messages){
  const box=node('article','','lab-'+role);host.append(box);const body=node('div');box.append(body);
  if(role==='user')body.textContent=text;else if(text)renderAnswer(box,text);return box
 }
 function renderAnswer(box,text,refs=[]){
  const body=node('div');PaperTypeset.render(body,text);box.replaceChildren(body);
  window.PaperTeaching?.attach(body,{sense:'project:'+project?.id});
  const tools=node('div','','lab-actions');tools.append(act('转为文稿',()=>word(text)),act('复制',()=>navigator.clipboard.writeText(text)));
  box.append(tools);for(const r of refs)box.append(source(r))
 }
 function source(r){const b=act(r.code||r.paper,()=>{const p=papers().find(v=>v.id===r.paper&&!v.secret);if(p)read(p,r.anchor||'');else notify('来源已移除或密级已改变')},'book');b.className='lab-source';b.title=r.content||r.text||r.caption||'';return b}
 async function ask(text,wordOnly=false){
  if(current)throw Error('当前对话还在处理。');await ensure();
  if(policy()==='manual'&&!confirm(wordOnly?'把选定段落及必要上下文发送给科研模型？':'把问题及本项目检索到的相关非秘资料发送给科研模型？'))return '';
  const n=++ticket;let box;current={id:'',cancel:false};$('lab-send').hidden=true;$('lab-stop').hidden=false;$('lab-new').disabled=true;
  if(!wordOnly){messages.querySelector('.lab-blank')?.remove();bubble('user',text);box=bubble('assistant','');box.classList.add('lab-thinking');messages.scrollTop=messages.scrollHeight}
  try{
   let t=await call('start',{thread:wordOnly?'':thread,text,kind:wordOnly?'word':'chat',permission:policy(),skill:wordOnly?'scientific-writing':$('lab-skill').value});current.id=t.id;
   while(t.state==='running'){
    if(current.cancel)await call('stop',{id:t.id});
    status.textContent=t.stage+(t.tokens?' · '+t.tokens+' tokens':'');
    if(box&&t.text){const follow=messages.scrollHeight-messages.scrollTop-messages.clientHeight<96;box.firstChild.textContent=t.text;if(follow)messages.scrollTop=messages.scrollHeight}
    await new Promise(r=>setTimeout(r,310));t=await call('poll',{id:t.id})
   }
   if(t.state!=='done')throw Error(t.error||'任务未完成');
   status.textContent=t.tokens?t.tokens.toLocaleString()+' tokens':'';
   if(!wordOnly&&n===ticket){thread=t.thread;renderAnswer(box,t.text,t.refs);project=await call('open');loadThreads();drawThreads();

   }
   return t.text
  }catch(e){if(box&&!box.firstChild.textContent)box.remove();report(e);throw e}
  finally{box?.classList.remove('lab-thinking');current=null;$('lab-send').hidden=false;$('lab-stop').hidden=true;$('lab-new').disabled=false}
 }
 $('lab-stop').onclick=()=>{if(current){current.cancel=true;if(current.id)call('stop',{id:current.id}).catch(report)}};
 $('composer').onsubmit=async e=>{e.preventDefault();const q=$('lab-input'),text=q.value.trim();if(!text||current)return;q.value='';try{if(!await ask(text))q.value=text}catch(err){if(!q.value)q.value=text;report(err)}};
 $('lab-input').onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey){e.preventDefault();$('composer').requestSubmit()}};
 $('lab-new').onclick=()=>{fresh();drawThreads()};$('lab-model').onclick=()=>StudioSettings.open('ai');$('lab-policy').onchange=()=>{if(policy()==='workspace'&&!confirm('允许智能体在项目工作区操作并保存新版本？随文实验由你点击运行。内核仍隔离网络、密钥与其他文件。'))$('lab-policy').value='assist'};
 $('lab-rail').onclick=()=>root.classList.toggle(innerWidth<900?'show-rail':'hide-rail');$('thread-reload').onclick=()=>loadThreads();$('thread-filter').oninput=()=>{clearTimeout(typingTimer);typingTimer=setTimeout(()=>loadThreads(),300)};
 function hidePanel(){if(running){report(Error('请先停止运行中的代码。'));return false}if(dispose?.canClose&&!dispose.canClose())return false;if(dirty&&!confirm('实验稿有未保存的修改，放弃修改？'))return false;dispose?.();dispose=null;dirty=false;view='';panel.replaceChildren();$('lab-preview').hidden=$('lab-divider').hidden=true;root.classList.remove('wide','swapped');return true}
 function pane(name){if(!hidePanel())return false;view=name;$('lab-caption').textContent=name;$('lab-preview').hidden=$('lab-divider').hidden=false;return true}
 async function word(initial=''){await ensure();if(!pane('Word 文稿'))return;dispose=mountManuscript(panel,d=>call(d.action,d,'manuscript'),p=>ask(p,true),initial)}
 $('lab-word').onclick=()=>word().catch(report);$('lab-close').onclick=hidePanel;$('lab-wide').onclick=()=>root.classList.toggle('wide');$('lab-swap').onclick=()=>root.classList.toggle('swapped');
 const divider=$('lab-divider');function width(x){const n=Math.max(28,Math.min(72,x));root.style.setProperty('--lab-share',n+'%');divider.setAttribute('aria-valuenow',Math.round(n))}
 divider.onpointerdown=e=>{divider.setPointerCapture(e.pointerId);divider.onpointermove=ev=>{const x=root.getBoundingClientRect(),left=root.querySelector('.lab-main').getBoundingClientRect();const w=left.width+$('lab-preview').clientWidth;width(100*(root.classList.contains('swapped')?ev.clientX-(x.right-w):x.right-ev.clientX)/w)}};
 divider.onlostpointercapture=()=>divider.onpointermove=null;divider.ondblclick=()=>width(45);divider.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();width(parseFloat(root.style.getPropertyValue('--lab-share')||45)+(e.key==='ArrowLeft'?3:-3))}};
 async function refs(){await ensure();if(!pane('项目资料'))return;project=await call('open');if(view!=='项目资料')return;
  const notes=node('details'),title=node('summary','研究记录'),memo=node('textarea');memo.rows=6;memo.maxLength=3500;memo.value=project.memory||'';memo.placeholder='研究问题、已确认结论、待验证假设、下一步…';memo.setAttribute('aria-label','研究记录');
  notes.append(title,memo,node('small','保存后会随本项目的问题发给所选模型。'),act('保存记录',async()=>{const body=memo.value;const out=await call('memory',{text:body,rev:project.memory_rev});project.memory_rev=out.rev;project.memory=body;dirty=memo.value!==body;notify('研究记录已更新')}));memo.oninput=()=>dirty=memo.value!==project.memory;panel.append(notes);
  const search=node('input');search.type='search';search.placeholder='筛选书架中的论文';const list=node('div','','lab-materials'),tools=node('div','','lab-actions');panel.append(search,list,tools);
  const ids=new Set(project.papers);function draw(){list.replaceChildren();for(const p of papers().filter(x=>!x.secret&&[x.title,x.en,x.code].join(' ').toLowerCase().includes(search.value.trim().toLowerCase()))){const l=node('label'),c=node('input');c.type='checkbox';c.checked=ids.has(p.id);c.onchange=()=>c.checked?ids.add(p.id):ids.delete(p.id);l.append(c,node('span',p.title||p.en||p.id));list.append(l)}if(!list.childElementCount)list.append(node('small','没有匹配的非秘论文。'))}search.oninput=draw;draw();
  tools.append(act('保存关联',async()=>{await call('attach',{papers:[...ids]});project=await call('open');notify('已更新项目资料')}));
  for(const k of ['bib','ris'])tools.append(act(k==='bib'?'BibTeX':'RIS',async()=>{const x=await call('references');if(!x[k])throw Error('请先关联论文');download('引用.'+k,x[k])}));
  const label=node('label','向本机开发接口公开项目名与成果名称'),c=node('input');c.type='checkbox';c.checked=project.shared;c.onchange=async()=>{try{await call('share',{enabled:c.checked})}catch(e){c.checked=!c.checked;report(e)}};label.prepend(c);panel.append(label);
  const q=node('input');q.type='search';q.placeholder='在关联资料中按关键词找出处';const result=node('section');panel.append(q,result);q.onkeydown=async e=>{if(e.key==='Enter'){try{const x=await call('find',{q:q.value});result.replaceChildren();for(const r of x.items)result.append(source(r),node('p',r.content));if(!x.items.length)result.append(node('small','未找到匹配的出处。'))}catch(e){report(e)}}};
  const online=node('details'),q2=node('input'),results=node('div');q2.placeholder='仅发送你输入的检索词';q2.maxLength=200;
  online.append(node('summary','查找公开文献 · Crossref'),q2,act('检索题录',async()=>{
   const text=q2.value.trim();if(!text)return;if(policy()!=='workspace'&&!confirm('仅将以下检索词发送到 Crossref？\n'+text))return;
   results.textContent='正在查找公开题录…';let x;try{x=await call('literature',{q:text,confirmed:true})}catch(e){results.textContent=e.message;return}results.replaceChildren();
   for(const r of x.items){const link=node('a',r.title);link.href='https://doi.org/'+r.doi;link.target='_blank';link.rel='noopener noreferrer';const excerpt=[r.author,r.year,r.title,r.doi].join(' · ');results.append(link,node('p',[r.author,r.year].filter(Boolean).join(' · ')),act('引用到提问',()=>{$('lab-input').value+='\n题录（未读全文）：'+excerpt+'\n';$('lab-input').focus()}))}
   if(!x.items.length)results.textContent='未找到带DOI的题录。'
  }),results);panel.append(online);
  if(project.quotes.length){panel.append(node('h3','原专题摘录'),act('导出 Markdown',()=>download('专题摘录.md',project.quotes.map(q=>'## '+q.code+'\n\n'+q.text).join('\n\n'))));for(const r of project.quotes)panel.append(source(r),node('p',r.text))}
 }
 $('lab-refs').onclick=()=>refs().catch(report);
 const makeCell=(source='',type='code')=>({cell_type:type,id:crypto.randomUUID(),metadata:{},source,...(type==='code'?{outputs:[],execution_count:null}:{})});
 const str=s=>Array.isArray(s)?s.join(''):String(s||'');
 function showOutput(body,c){body.replaceChildren();for(const o of c.outputs||[]){const png=o.data?.['image/png'];if(png){const a=node('a'),image=node('img');image.src='data:image/png;base64,'+str(png);a.href=image.src;a.download='实验结果.png';image.alt='运行生成的图像，点击保存';a.append(image);body.append(a)}else{const text=str(o.text||o.data?.['text/plain']||o.traceback||o.evalue);if(text)body.append(node('pre',text,o.output_type==='error'?'error':''))}}}
 async function save(){const doc=nb,old=JSON.stringify(doc),r=await call('save-notebook',{notebook:doc,rev:revision});if(doc!==nb||view!=='Python 实验')return;revision=r.rev;dirty=old!==JSON.stringify(doc);status.textContent=dirty?'已保存，仍有新修改':'实验稿已保存'}
 async function runCell(c,reviewed=false){
  if(running||!nb.cells.includes(c))return;if(policy()==='manual'&&!reviewed&&!confirm('运行当前代码单元？'))return;
  running=true;const code=str(c.source);const box=panel.querySelector('[data-cell="'+CSS.escape(c.id)+'"]');box.classList.add('lab-thinking');status.textContent='在本机隔离内核中计算…';
  try{const r=await call('run',{code,confirmed:true});if(code!==str(c.source))throw Error('代码已更改，请重新运行');
   c.execution_count=r.count;c.metadata.paper_studio={seed:r.seed,versions:r.versions,sha256:r.sha256,variables:r.variables};
   c.outputs=r.outputs.map(o=>o.type==='image'?{output_type:'display_data',data:{'image/png':o.data},metadata:{}}:o.type==='error'?{output_type:'error',ename:'Python',evalue:o.text,traceback:[o.text]}:{output_type:'stream',name:'stdout',text:o.text});
   showOutput(box.querySelector('.cell-output'),c);box.querySelector('small').textContent='['+(r.count||'–')+']  '+Object.entries(r.variables).slice(-5).map(([k,v])=>k+': '+v).join('  ');dirty=true;await save();drawCells();if(r.outputs.some(o=>o.type==='error'))stopAll=true
  }finally{running=false;box.classList.remove('lab-thinking')}
 }
 function drawCells(){const list=$('cell-list');list.replaceChildren();for(const c of nb.cells){
  const block=node('section','','lab-cell'),text=node('textarea'),out=node('div','','cell-output'),bar=node('div','','lab-actions');block.dataset.cell=c.id;list.append(block);block.append(bar,text,out);
  text.spellcheck=false;text.value=str(c.source);text.rows=Math.min(18,Math.max(3,text.value.split('\n').length+1));text.setAttribute('aria-label',c.cell_type==='code'?'代码单元':'Markdown单元');text.oninput=()=>{c.source=text.value;dirty=true;if(c.cell_type==='markdown')PaperTypeset.render(out,c.source);else{c.outputs=[];c.execution_count=null;out.replaceChildren()}};
  if(c.cell_type==='code'){bar.append(act('运行',()=>runCell(c),'play'),node('small','['+(c.execution_count||' ')+']'));showOutput(out,c);text.onkeydown=e=>{if(e.key==='Enter'&&e.shiftKey){e.preventDefault();runCell(c).catch(report)}}}
  else{bar.append(node('small','Markdown'));PaperTypeset.render(out,text.value)}
  if(c.cell_type==='code'&&c.outputs?.length)bar.append(act('结合结果提问',()=>{const result=c.outputs.map(x=>x.text||x.evalue||x.data?.['text/plain']||(x.data?.['image/png']?'已生成图片（未发送像素）':'')).join('\n').slice(0,2000);$('lab-input').value='请解释这次计算，检查结论是否成立。\n```python\n'+str(c.source).slice(0,5000)+'\n```\n输出：'+result;if(innerWidth<900)hidePanel();$('lab-input').focus()}));
  bar.append(act('移除',()=>{if(!running){nb.cells.splice(nb.cells.indexOf(c),1);dirty=true;drawCells()}},'close'))
 }}
 async function experiment(code=''){
  await ensure();if(view==='Python 实验'&&code&&nb){nb.cells.push(makeCell(code));dirty=true;drawCells();panel.scrollTop=panel.scrollHeight;return true}
  if(!pane('Python 实验'))return false;const x=await call('notebook');if(view!=='Python 实验')return false;
  nb=x.notebook;revision=x.rev;if(code){nb.cells.push(makeCell(code));dirty=true}else if(!nb.cells.length)nb.cells.push(makeCell());
  const tools=node('div','','lab-actions nb-tools'),list=node('div'),input=node('input');input.type='file';input.accept='.ipynb,.py';input.hidden=true;list.id='cell-list';panel.append(tools,list,input);
  function add(type){if(running)return;nb.cells.push(makeCell('',type));dirty=true;drawCells();list.lastChild.querySelector('textarea').focus()}
  tools.append(act('代码',()=>add('code'),'plus'),act('文字',()=>add('markdown'),'plus'),act('全部运行',async()=>{if(running)return;stopAll=false;for(const c of nb.cells){if(stopAll)break;if(c.cell_type==='code'&&str(c.source).trim())await runCell(c)}}),act('停止并重置',async()=>{stopAll=true;await call('interrupt');status.textContent='已清空内核变量，代码和已保存输出保留。'}),act('保存',save),act('导入',()=>input.click()),act('.ipynb',()=>download('实验.ipynb',JSON.stringify(nb,null,2),'application/x-ipynb+json')),act('.py',()=>download('实验.py',nb.cells.filter(x=>x.cell_type==='code').map(c=>'# %%\n'+str(c.source)).join('\n\n'))));
  tools.append(act('历史',async()=>{const v=await call('versions');const existing=panel.querySelector('.nb-history');if(existing){existing.remove();return}const h=node('div','','nb-history');if(!v.items.length)h.append(node('small','暂无更早版本。'));for(const item of v.items)h.append(act(new Date(item.time).toLocaleString(),async()=>{if(running||!confirm('把此版本载入编辑区？保存前不会替换现有文件。'))return;const x=await call('version',{version:item.id});nb=x.notebook;dirty=true;drawCells();h.remove()}));tools.after(h)}));
  input.onchange=async()=>{try{const f=input.files[0];if(!f||running)return;if(f.size>18000000)throw Error('导入文件须小于18MB');if((dirty||revision)&&!confirm('用导入内容替换当前实验稿？已保存版本保留。'))return;const raw=await f.text(),cells=/\.py$/i.test(f.name)?[makeCell(raw)]:JSON.parse(raw).cells;if(!Array.isArray(cells)||cells.length>200)throw Error('无效的Notebook');nb.cells=cells.map(c=>makeCell(str(c.source),c.cell_type==='markdown'?'markdown':'code'));dirty=true;drawCells()}catch(e){report(e)}};
  drawCells();if(code)panel.scrollTop=panel.scrollHeight;return true
 }
 $('lab-code').onclick=()=>experiment().catch(report);
 document.getElementById('settings').addEventListener('close',()=>{if(!root.hidden)available().catch(report)});
 async function open(){if(!ready){blank();await available();const id=localStorage.getItem('ps.research');if(index.length)await select(index.find(v=>v.id===id)?.id||index[0].id,false);ready=true;blank()}else await available();loadThreads()}
 return {open,experiment}
};
