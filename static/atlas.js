/* Paper Studio 3.2 • reusable knowledge views; no document code or remote assets are executed. */
(()=>{
 'use strict';
 const el=(tag,txt='',cls='')=>{const x=document.createElement(tag);if(cls)x.className=cls;x.textContent=txt;return x};
 const svg=(tag,attrs={})=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);return n};
 const btn=(name,action,cls='')=>{const b=el('button',name,cls);b.type='button';b.onclick=async e=>{e.stopPropagation();try{await action(b,e)}catch(err){const box=b.closest('dialog')?.querySelector('.at-status');if(box)box.textContent=err.message;else window.study?.toast?.(err.message)}};return b};
 const txt=(host,value,cls='')=>{if(!value)return;const p=el('div','',cls||'at-text');const s=Array.isArray(value)?value.join('\n\n'):String(value);if(window.PaperTypeset&&/[$*`\\]/.test(s))PaperTypeset.render(p,s);else p.textContent=s;host.append(p);return p};
 const tag=s=>String(s||'').replace(/^u(\d+)$/,(_,n)=>'§'+(+n+1)).replace(/^f(\d+)$/,'图 $1').replace(/^t(\d+)$/,'表 $1').replace(/^ref(\d+)$/,'参考文献 $1').replace(/^p(\d+)$/,'课件 $1').replace(/^page=(\d+)$/,'原件第 $1 页');
 const call=async(op,d,signal)=>{const r=await fetch('/api/'+op,{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify(d),signal});const x=await r.json();if(!r.ok)throw Error(x.error||'本机服务未响应');return x};
 const reader=()=>typeof PAPER!=='undefined'&&typeof PS!=='undefined';
 const stop=e=>e.stopPropagation();
 function modal(name,cls){
  const d=el('dialog','','ps-atlas '+cls),head=el('div','','at-bar'),body=el('div','','at-body'),status=el('div','','at-status'),title=el('strong',name);d.setAttribute('aria-label',name);status.setAttribute('role','status');
  const origin=document.activeElement,close=btn('×',()=>d.close(),'at-x');close.setAttribute('aria-label','关闭'+name);head.append(title,close);d.append(head,body,status);document.body.append(d);
  d.addEventListener('keydown',stop);d.addEventListener('pointerdown',e=>{stop(e);if(e.target===d){const b=d.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)d.close()}});
  d.addEventListener('close',()=>{d.remove();if(origin?.isConnected)origin.focus({preventScroll:true})},{once:true});d.showModal();return {d,head,body,status,title,close}
 }
 function jump(paper,anchor,nav){
  if(nav){nav(paper,anchor);return}
  if(reader()&&paper===PAPER.id){if(/^p\d+$/.test(anchor)&&typeof openStudySlide==='function')openStudySlide(+anchor.slice(1),document.getElementById('glossary'));else if(typeof locate==='function')locate(anchor);return}
  const url='/library/'+encodeURIComponent(paper)+'/published/reader.html#'+encodeURIComponent(anchor||'fieldlab');
  const a=el('a');a.href=url;a.hidden=true;document.body.append(a);a.click();a.remove()
 }
 function saveOffline(t,value){return PS.commit('bookmark','concept:'+t.id,{sense:t.id},!value)}
 async function favorite(term,value){
  if(reader()&&!PS.host){await saveOffline(term,value);return value}
  const x=await call('concept-graph',{action:'favorite',paper:term.paper,sense:term.id,value});
  for(const pid of x.updated||[]){try{const c=new BroadcastChannel('paperstudio.'+pid+'.changes');c.postMessage({kind:'bookmark'});c.close()}catch{}}
  if(reader()&&PS.host)await PS.refresh().catch(()=>{});
  document.dispatchEvent(new CustomEvent('atlas-favorite',{detail:{paper:term.paper,id:term.id,favorite:x.favorite}}));return x.favorite
 }
 function star(term,initial,callback){
  let value=!!initial;
  const b=btn('',async()=>{b.disabled=true;try{value=await favorite(term,!value);paint();callback?.(value)}finally{b.disabled=false}},'at-star');
  function paint(){b.textContent=value?'★':'☆';b.setAttribute('aria-pressed',String(value));b.title=value?'取消收藏':'收藏概念';b.setAttribute('aria-label',b.title+' · '+term.name)}
  paint();return b
 }
 const labels={prerequisite:['理论基础','依赖此概念'],part:['构成要素','所属整体'],category:['所属类别','细分类别'],derived:['演变来源','演变分支'],improves:['改进对象','改进变体'],alternative:['替代方案','替代方案'],special:['一般形式','特例'],equivalent:['数学等价','数学等价'],calculation:['计算依赖','用于计算'],application:['适用场景','使用方法'],contrast:['概念辨析','概念辨析'],related:['相关概念','相关概念']};
 function localConcept(target){
  const terms=PAPER.terms||[],t=terms.find(x=>x.id===target.id);if(!t)throw Error('本篇未收录该词义。');
  const relations=[];
  for(const item of terms){const links=[...(item.connections||[]),...(item.requires||[]).map(target=>({target,kind:'prerequisite'})),...(item.related||[]).map(target=>({target,kind:'related'}))];
   for(const e of links){if(item.id!==t.id&&e.target!==t.id)continue;const reverse=item.id!==t.id,other=terms.find(v=>v.id===(reverse?item.id:e.target));if(!other||!labels[e.kind])continue;
    relations.push({...e,paper:PAPER.id,label:labels[e.kind][+reverse],reverse,name:other.name,id:other.id,brief:other.brief})
   }
  }
  const anchors=[...new Set([...(t.sources||[]),...(t.anchors||[])])];
  const evidence=anchors.slice(0,12).map(anchor=>{const n=document.getElementById(anchor);return {anchor,en:n?.querySelector('.english')?.innerText,zh:n?.querySelector('.chinese')?.innerText,page:n?.dataset.p}});
  return {term:{...t,paper:PAPER.id,secret:SESSION.secret},favorite:!!PS.get('bookmark','concept:'+t.id,false),relations,sources:[{paper:PAPER.id,id:t.id,code:t.code,title:PAPER.title_zh||PAPER.title,origin:t.origin,use:t.use,primary:t.sources,anchors,usage:t.usage,evidence,memo:PS.get('term',t.id,{})?.memo}]}
 }
 const details=(title,body)=>{const n=el('details');n.append(el('summary',title));if(body)txt(n,body);return n};
 function concept(t,options={}){
  const {d,head,body,title,status,close}=modal('概念详情','at-concept'),stack=[];let request;
  const back=btn('‹ 返回',()=>{if(stack.length>1){stack.pop();show(stack.at(-1),true)}else d.close()},'at-back');head.prepend(back);
  const load=(x)=>{if(stack.length)stack.at(-1).scroll=body.scrollTop;const row={paper:x.paper,id:x.id,name:x.name,scroll:0};stack.push(row);return show(row)};
  function visit(pid,key){d.close();options.beforeNavigate?.();jump(pid,key,options.navigate)}
  async function show(current,returning=false){
   request?.abort();request=new AbortController();const {signal}=request;
   title.textContent=current.name;back.hidden=stack.length===1;status.textContent='';
   const clock=setTimeout(()=>{if(!signal.aborted)status.textContent='正在读取词义和出处…'},180);
   try{
    const x=reader()&&!PS.host?localConcept(current):await call('concept-graph',{paper:current.paper,sense:current.id},signal);
    if(signal.aborted||!d.open)return;status.textContent='';head.querySelector('.at-star')?.remove();head.insertBefore(star(x.term,x.favorite,options.onFavorite),close);
    const a=x.term,main=el('div','','at-copy'),aside=el('div','','at-tree');main.dataset.teachSense=a.id;main.dataset.teachPaper=a.paper;main.dataset.teachAnchor=a.sources?.[0]||a.anchors?.[0]||'';
    main.append(el('small',[a.domain,a.origin,a.secret?'本地秘文':''].filter(Boolean).join(' · ')),el('h2',a.name));
    const terms=[...new Set([a.en,...a.aliases||[]].filter(y=>y&&y!==a.name))];if(terms.length)main.append(el('div',terms.join('  ·  '),'at-alias'));
    txt(main,a.brief,'at-brief');
    function section(label,v){if(!v||Array.isArray(v)&&!v.length||v===a.brief)return;main.append(el('h3',label));txt(main,v)}
    section('问题起点',a.problem);section('构成要素',a.components);section('工作机制',a.physical_model);section('数学定义',a.formal);
    if(a.formula){const f=a.formula;section('公式',f.expression?'$$'+f.expression+'$$':typeof f==='string'?f:'');
     if(f.variables?.length){const list=el('dl');for(const v of f.variables){const key=el('dt');txt(key,'$'+v.symbol+'$');list.append(key,el('dd',v.meaning+(v.unit?' · '+v.unit:'')))}main.append(list)}
     if(a.derivation?.length){const proof=details('逐步推导');if(f.start)txt(proof,'$$'+f.start+'$$');for(const row of a.derivation){if(row.equation)txt(proof,'$$'+row.equation+'$$');txt(proof,row.reason||row.explanation);if(row.between?.length){const extra=details('查看中间步骤');for(const x of row.between){txt(extra,'$$'+x.equation+'$$');txt(extra,x.reason)}proof.append(extra)}}main.append(proof)}
    }
    section('成立条件',a.assumptions);section('应用实例',a.example);section('概念辨析',a.misconceptions);section('演变路径',a.history);
    const variants=x.relations.filter(v=>['improves','derived','special','alternative','contrast'].includes(v.kind));
    if(variants.length){main.append(el('h3','方法变体与取舍'));for(const r of variants){const area=el('section','','at-variant');area.append(btn(r.label+' · '+r.name,()=>load(r)));txt(area,r.why||r.brief);if(r.tradeoff)txt(area,'取舍：'+r.tradeoff);for(const anchor of r.sources||[])area.append(btn(tag(anchor),()=>visit(r.paper,anchor),'at-source'));main.append(area)}}
    const mayAssist=!a.secret&&(!reader()||PS.host);
    const graph=(action,data={})=>call('concept-graph',{action,paper:a.paper,sense:a.id,...data},signal);
    const reload=async message=>{if(signal.aborted||!d.open)return;current.scroll=body.scrollTop;await show(current,true);if(stack.at(-1)===current&&d.open)status.textContent=message};
    if(x.relations.length||mayAssist){
     const header=el('div','','at-link-head');header.append(el('h3','概念树'));aside.append(header);
     if(mayAssist){
      const panel=el('div','','at-link-picker');panel.hidden=true;aside.append(panel);
      const toggle=btn('AI整理关联',async b=>{
       if(!panel.hidden){panel.hidden=true;b.setAttribute('aria-expanded','false');status.textContent='';return}
       if(panel.childElementCount){panel.hidden=false;b.setAttribute('aria-expanded','true');return}
       b.disabled=true;status.textContent='正在读取已收录概念…';
       try{
        const plan=await graph('candidates');if(signal.aborted)return;
        if(!plan.items.length){status.textContent='暂无可新增的关联。';return}
        panel.hidden=false;b.setAttribute('aria-expanded','true');status.textContent='';
        const choice=(name,selected,detail='')=>{const l=el('label'),input=el('input');input.type='checkbox';input.checked=selected;l.append(input,el('span',name));if(detail)l.append(el('small',detail));panel.append(l);return input};
        panel.append(el('small',`${plan.model} · 仅发送当前和所选概念的简释及短引文，可能计费。`));
        const consent=plan.manual?choice('本次允许发送我补录的定义',false):null;
        const checks=plan.items.map((v,i)=>choice(v.name,v.paper===a.paper&&i<6,v.paper===a.paper?'':v.code));
        const ask=btn('生成建议',async run=>{
         const targets=plan.items.filter((_,i)=>checks[i].checked).map(({paper,id})=>({paper,id}));
         if(!targets.length||consent&&!consent.checked)return;
         b.disabled=true;run.disabled=true;panel.querySelectorAll('input').forEach(n=>n.disabled=true);status.textContent='正在核对概念关系…';
         let preview;
         try{preview=await graph('suggest',{targets,stamp:plan.stamp,allow_manual:!!consent?.checked})}
         finally{b.disabled=false;run.disabled=false;panel.querySelectorAll('input').forEach(n=>n.disabled=false)}
         if(signal.aborted)return;panel.replaceChildren();status.textContent='';
         if(!preview.items.length){panel.hidden=true;b.setAttribute('aria-expanded','false');status.textContent='没有找到依据充分的新关系。';return}
         panel.append(el('small','建议预览 · 勾选后加入概念树'));
         const accept=btn('添加所选',async submit=>{
          const selected=picks.flatMap((f,i)=>f.checked?[i]:[]);if(!selected.length)return;
          submit.disabled=true;try{const result=await graph('accept',{ticket:preview.ticket,selected});await reload(result.added?`已添加 ${result.added} 条关联。`:'没有可新增的关系。')}finally{submit.disabled=false}
         },'at-link-confirm');
         const picks=preview.items.map(v=>{const input=choice(v.label+' · '+v.name,false);input.onchange=()=>accept.disabled=!picks.some(f=>f.checked);panel.append(el('div',v.why,'at-link-why'),el('blockquote',v.quote));return input});
         accept.disabled=true;panel.append(accept);aside.scrollTop=0
        },'at-link-confirm');
        const enable=()=>ask.disabled=!checks.some(f=>f.checked)||!!consent&&!consent.checked;
        for(const box of panel.querySelectorAll('input'))box.onchange=enable;enable();panel.append(ask)
       }finally{b.disabled=false}
      },'at-assist');toggle.setAttribute('aria-expanded','false');header.append(toggle)
     }
     const group=items=>{const area=el('div','','at-branches');for(const r of items){
      const b=btn('',()=>load(r),'at-branch');b.append(el('small',r.label+(r.aiLink?' · AI辅助':'')),el('b',r.name));if(r.why)b.title=r.why;area.append(b);
      if(r.aiLink){const note=details('关联依据');note.className='at-link-evidence';note.append(el('div',r.why),el('blockquote',r.quote));
       const remove=btn('撤销关联',async self=>{self.disabled=true;try{await graph('unlink',{link:r.aiLink});await reload('已撤销关联。')}finally{self.disabled=false}},'at-unlink');remove.setAttribute('aria-label','撤销与'+r.name+'的关联');note.append(remove);area.append(note)}
     }if(items.length)aside.append(area)};
     const before=r=>!r.reverse&&['prerequisite','category','calculation','derived','special','improves'].includes(r.kind);
     group(x.relations.filter(before));aside.append(el('div',a.name,'at-root'));group(x.relations.filter(r=>!before(r)));
     if(stack.length>1)aside.append(btn('返回最初概念',()=>{stack.splice(1);return show(stack[0],true)},'at-back'))
    }
    if(x.alternatives?.length){const others=details('相同表达，其他词义 · '+x.alternatives.length);for(const r of x.alternatives){others.append(btn([r.name,r.domain||r.code].filter(Boolean).join(' · '),()=>load(r)));txt(others,r.brief)}aside.append(others)}
    if(!aside.childElementCount)aside.hidden=true;
    main.append(el('h3','文献用法与出处 · '+x.sources.length));
    for(const src of x.sources){const box=details(src.title);box.className='at-paper';box.open=x.sources.length===1;
     box.append(el('small',[src.code,src.origin].filter(Boolean).join(' · ')));txt(box,src.use);if(src.memo)txt(box,'我的理解 · '+src.memo,'at-memo');
     const shown=new Set();for(const e of src.evidence||[]){const pair=details(tag(e.anchor)+(e.page?' · 第'+e.page+'页':'')+((src.primary||[]).includes(e.anchor)?' · 依据':''));
      shown.add(e.anchor);txt(pair,e.en,'at-english');txt(pair,e.zh);if(src.usage?.[e.anchor]&&src.usage[e.anchor]!==src.use)txt(pair,src.usage[e.anchor],'at-memo');pair.append(btn('查看原文 ↗',()=>visit(src.paper,e.anchor),'at-source'));box.append(pair)}
     const rest=(src.anchors||[]).filter(key=>!shown.has(key));if(rest.length){const more=details('其他位置 · '+rest.length);for(const k of rest)more.append(btn(tag(k),()=>visit(src.paper,k),'at-source'));box.append(more)}main.append(box)
    }
    if(!a.secret&&/^https:\/\//.test(a.url||'')){const site=el('a','查看领域来源 ↗');site.href=a.url;site.target='_blank';site.rel='noopener noreferrer';main.append(site)}
    body.replaceChildren(main,aside);body.classList.toggle('at-no-tree',aside.hidden);body.scrollTop=returning?current.scroll:0;body.focus({preventScroll:true});
    document.dispatchEvent(new CustomEvent('atlas-render',{detail:{host:main,term:a}}))
   }catch(e){if(!signal.aborted)status.textContent=e.message}finally{clearTimeout(clock)}
  }
  body.tabIndex=-1;d.addEventListener('close',()=>request?.abort(),{once:true});load(t);return d
 }
 const memory=new Map(),palettes=['#218979','#b57c3b','#617db1','#a16481','#597d57','#9b6e4b'];
 const closest=(xs,index)=>xs.findIndex(x=>x.start<=index&&x.end>=index);
 async function open(options){
  const {paper,anchor,navigate}=options;
  const {d,head,body,status,title,close}=modal('论文脉络','at-story');
  const ctl=new AbortController();let alive=true,engine=null,resize=null,frame=0;
  d.addEventListener('close',()=>{alive=false;ctl.abort();resize?.disconnect();if(frame)cancelAnimationFrame(frame);engine?.terminateWorker()},{once:true});
  const loading=setTimeout(()=>{if(alive)status.textContent='整理脉络…'},180);
  try{
   let data=options.map;
   if(!data){const result=await call('story-map',{paper,action:options.build?'build':'get'},ctl.signal);data=result.map}
   if(!alive)return d;
   if(!data){status.textContent='未生成脉络。可以在书架的论文菜单中补建。';return d}
   clearTimeout(loading);status.textContent='';
   if(!window.AtlasTools&&/^https?:$/.test(location.protocol)){
    await (window.psAtlasLib||=new Promise((resolve,reject)=>{const s=document.createElement('script');s.src='/static/atlas.vendor.js';s.onload=resolve;s.onerror=()=>{window.psAtlasLib=null;reject(Error('图谱组件加载失败，请重试。'))};document.head.append(s)}));if(!alive)return d
   }
   const {select,zoom,zoomIdentity,ELK}=window.AtlasTools;
   const levels=data.levels,leaves=levels.at(-1),max=levels.length-1,leafById=new Map(leaves.map(g=>[g.id,g])),anchors=new Map();
   for(const g of leaves)for(const id of [...(g.anchors||[g.anchor]),...(g.evidence||[])])if(!anchors.has(id))anchors.set(id,g.start);
   const current=anchors.get(anchor),remember=memory.get(paper),restore=remember?.data===JSON.stringify([data.scope,data.count,data.title]);
   let depth=restore?remember.depth:0,focus=restore?remember.focus:current||0,trans=zoomIdentity,pending=false;
   const stage=el('div','','at-canvas'),detail=el('aside','','at-inspect'),controls=el('div','','at-selector'),tools=el('div','','at-zoom'),trail=el('div','','at-route'),outline=el('select');
   const canvas=svg('svg',{width:'100%',height:'100%',role:'group','aria-label':'论文脉络图，滚轮或双指调整详略，方向键选择节点',tabindex:'0'});
   const plane=svg('g');canvas.append(plane);stage.append(canvas,tools);body.append(stage,detail);
   const titleText=el('span',data.title,'at-docname');title.textContent=data.scope==='overview'?'摘要脉络':'论文脉络';head.insertBefore(controls,close);head.insertBefore(titleText,controls);
   const key=el('div',data.coverage,'at-coverage');outline.setAttribute('aria-label','按原文顺序跳到节点');trail.append(key,outline);stage.append(trail);
   const tierNames=['全文','区域','论证','句群'];
   const picks=levels.map((_,n)=>btn(data.scope==='overview'?'摘要总览':tierNames[n],()=>change(n,focus)));controls.append(...picks);
   const jumpTo=key=>{d.close();options.beforeNavigate?.();jump(paper,key,navigate)};
   let cellX=236,cellY=124,cols=3,layout=[],width=0,height=0,index=0,originIndex=0,highlight=new Map();
   const level=()=>levels[depth];
   const s=select(canvas),workerLayouts=new Map();
   const behavior=zoom().scaleExtent([.22,8]).filter(e=>e.type==='wheel'||e.type==='touchstart'||!e.button&&!e.target.closest?.('[data-at-idx]')).on('zoom',e=>{
    trans=e.transform;
    if(e.sourceEvent&&(trans.k>1.46&&depth<max||trans.k<.61&&depth>0)){
     const r=canvas.getBoundingClientRect(),pointer=e.sourceEvent.touches?.[0]||e.sourceEvent;
     const x=Number.isFinite(pointer.clientX)?pointer.clientX-r.left:width/2,y=Number.isFinite(pointer.clientY)?pointer.clientY-r.top:height/2;
     let nearest=layout[index],dist=Infinity;const p=trans.invert([x,y]);
     for(const g of layout){const q=(p[0]-g.x)**2+(p[1]-g.y)**2;if(q<dist){dist=q;nearest=g}}
     const target=nearest.index===index?focus:level()[nearest.index].start;
     const next=depth+(trans.k>1?1:-1);if(!pending){pending=true;queueMicrotask(()=>{pending=false;if(alive)change(next,target,[x,y])})}return
    }
    schedule()
   });s.call(behavior).on('dblclick.zoom',null);
   function schedule(){if(!frame)frame=requestAnimationFrame(()=>{frame=0;if(alive)paint()})}
   function coords(){
    const n=level().length;cols=Math.min(n,Math.max(1,Math.min(4,Math.floor((width-20)/228))));
    const grid=workerLayouts.get(cols);cellX=grid?.dx||235;cellY=132;
    layout=level().map((g,j)=>{const row=Math.floor(j/cols),col=row%2?cols-1-j%cols:j%cols;return {x:col*cellX,y:row*cellY,index:j}});
   }
   async function worker(){
    // ELK runs only for short route segments. The same geometry is reused across
    // all parallel rows. Large papers never send their text or all nodes to a worker.
    if(!/^https?:$/.test(location.protocol)||!ELK||typeof Worker==='undefined'||reader()&&SESSION.secret||cols<2||workerLayouts.has(cols))return;
    const n=cols;workerLayouts.set(n,{dx:235});
    try{
     if(!engine)engine=new ELK({workerUrl:'/static/atlas.worker.js',algorithms:['layered']});
     const graph=await engine.layout({id:'route',layoutOptions:{'elk.algorithm':'layered','elk.direction':'RIGHT','elk.layered.spacing.nodeNodeBetweenLayers':'31','elk.edgeRouting':'ORTHOGONAL'},children:Array.from({length:n},(_,i)=>({id:'n'+i,width:204,height:98})),edges:Array.from({length:n-1},(_,i)=>({id:'e'+i,sources:['n'+i],targets:['n'+(i+1)]}))});
     if(!alive)return;
     const dx=graph.children[1].x-graph.children[0].x;
     if(dx>=224&&dx<=256){workerLayouts.set(n,{dx});if(cols===n){coords();schedule()}}
     d.dataset.layout='elk'
    }catch{d.dataset.layout='local'}
   }
   function position(j,point=null,k=null){
    if(!layout.length)return;const g=layout[j]||layout[0];
    const scale=k||Math.max(.66,Math.min(1,(width-24)/(204+(cols-1)*cellX)));
    const x=point?.[0]??width/2,y=point?.[1]??height/2;
    let tx=x-g.x*scale,ty=y-g.y*scale;
    if(!point){tx=width/2-(cols-1)*cellX*scale/2;
     const tall=(layout.at(-1).y+98)*scale;ty=tall<height-88?(height-layout.at(-1).y*scale)/2:Math.min(ty,96*scale+25);
     if(tall>=height-88)ty=Math.max(ty,height-132-layout.at(-1).y*scale)
    }
    s.call(behavior.transform,zoomIdentity.translate(tx,ty).scale(scale))
   }
   function change(depthNext,target,point=null){
    depth=Math.min(max,Math.max(0,depthNext));focus=target;index=Math.max(0,closest(level(),target));originIndex=current===undefined?-1:closest(level(),current);
    d.dataset.depth=depth;for(const [i,b] of picks.entries())b.setAttribute('aria-pressed',String(i===depth));
    outline.replaceChildren(...level().map((g,i)=>new Option(`${i+1}  ${g.title}`,i)));
    coords();worker();position(index,point);inspect();schedule()
   }
   function choose(n,recenter=false){
    if(n<0||n>=layout.length)return;
    index=n;focus=level()[n].start;inspect();if(recenter)position(n,null,Math.max(.66,Math.min(1.3,trans.k)));schedule()
   }
   function dependencies(){
    const result=new Map(),active=level()[index];
    for(const e of data.links||[]){const a=leafById.get(e.source),b=leafById.get(e.target);if(!a||!b)continue;
     const inside=g=>g.start>=active.start&&g.start<=active.end;
     if(inside(a)===inside(b))continue;
     const other=inside(a)?b:a,j=closest(level(),other.start);if(j<0||j===index)continue;
     const direction=e.shared||e.why==='上下文'?'关联':inside(a)?'后续':'依据';
     if(!result.has(j)||result.get(j).direction==='关联')result.set(j,{direction,why:e.why})
    }return result
   }
   function inspect(){
    const g=level()[index];outline.value=String(index);detail.replaceChildren();detail.scrollTop=0;detail.dataset.teachPaper=paper;detail.dataset.teachAnchor=g.anchor;
    const caption=[g.role,data.scope==='full'?(g.count>1?tag(g.anchor)+' – '+tag(g.last||'u'+g.end):tag(g.anchor)):'摘要',g.page?'第'+g.page+'页':''].filter(Boolean).join('  ·  ');
    detail.append(el('small',caption),el('h2',g.title));
    if(depth===0&&data.summary&&data.scope==='full')txt(detail,data.summary,'at-summary');
    if(g.purpose&&g.purpose!==g.title&&g.purpose!==data.summary){detail.append(el('h3',depth===3?(g.annotated?'作者为什么在这里说明':'对应讲解'):data.scope==='full'?'这部分的作用':'摘要依据'));txt(detail,g.purpose)}
    if(depth<max){detail.append(btn('展开'+tierNames[depth+1]+' ›',()=>change(depth+1,focus),'at-expand'))}
    const deps=highlight=dependencies();if(deps.size)detail.append(el('h3','论证关系'));
    for(const [j,x] of deps){const b=btn('',()=>choose(j,true),'at-dep');b.append(el('small',x.direction+' · '+x.why),el('span',level()[j].title));detail.append(b)}
    if(g.concepts?.length&&reader()){
     detail.append(el('h3','涉及概念'));
     for(const id of g.concepts){const term=PAPER.terms.find(t=>t.id===id);if(term)detail.append(btn(term.name,()=>concept({...term,paper:paper},{beforeNavigate:()=>d.close()}),'at-source'))}
    }
    if(data.scope==='full')detail.append(el('h3','回到原文'));
    const links=el('div','','at-links');
    for(const id of [...g.anchors||[g.anchor],...g.evidence||[]])links.append(btn(data.scope==='overview'?'查看原件 ↗':tag(id),()=>jumpTo(id),'at-source'));
    detail.append(links);document.dispatchEvent(new CustomEvent('atlas-render',{detail:{host:detail,node:g}}))
   }
   function wrap(text,max,lines){
    let line='',length=0;const out=[];
    for(const c of String(text)){const add=/[\x00-\x7f]/.test(c)?.58:1;if(length+add>max){out.push(line);if(out.length===lines){out[lines-1]=line.slice(0,-1)+'…';return out}line='';length=0}line+=c;length+=add}if(line)out.push(line);return out
   }
   function paint(){
    const rect=canvas.getBoundingClientRect();if(!rect.width)return;
    const [x0,y0]=trans.invert([-160,-125]),[x1,y1]=trans.invert([width+160,height+125]);
    const visible=g=>g.x>=x0&&g.x<=x1&&g.y>=y0&&g.y<=y1,fragment=document.createDocumentFragment(),near=highlight;
    const edge=(a,b,cls)=>{let p;if(cls==='at-track')p=a.y===b.y?`M${a.x},${a.y} H${b.x}`:`M${a.x},${a.y} V${b.y}`;
     else p=`M${a.x-76},${a.y} C${a.x-190},${a.y+68} ${b.x-190},${b.y-68} ${b.x-76},${b.y}`;
     fragment.append(svg('path',{d:p,class:cls,fill:'none'}))};
    const start=Math.max(0,Math.floor(y0/cellY)*cols-cols),end=Math.min(layout.length,(Math.ceil(y1/cellY)+2)*cols);
    for(let i=Math.max(start,1);i<end;i++)if(visible(layout[i])||visible(layout[i-1]))edge(layout[i-1],layout[i],'at-track');
    for(const [j] of near)if(visible(layout[index])||visible(layout[j]))edge(layout[index],layout[j],'at-support');
    for(const g of layout.slice(start,end)){if(!visible(g))continue;const n=level()[g.index],color=palettes[(Math.max(0,closest(levels[0],n.start)))%palettes.length],active=g.index===index;
     const group=svg('g',{transform:`translate(${g.x-102},${g.y-49})`,role:'button','data-at-idx':g.index,'aria-label':n.role+' · '+n.title,'aria-pressed':active,class:'at-node'+(active?' selected':'')+(near.has(g.index)?' linked':'')});
     group.style.setProperty('--at-index',color);group.append(svg('rect',{width:204,height:98,rx:14}));
     const small=svg('text',{x:14,y:23,class:'at-node-code'});small.textContent=String(g.index+1).padStart(2,'0')+'  ·  '+n.role.slice(0,9);group.append(small);
     if(g.index===originIndex){const here=svg('text',{x:188,y:23,'text-anchor':'end',class:'at-node-here'});here.textContent='在读';group.append(here)}
     for(const [line,v] of wrap(n.title,12,2).entries()){const word=svg('text',{x:14,y:49+line*21});word.textContent=v;group.append(word)}
     const sub=svg('text',{x:190,y:88,'text-anchor':'end',class:'at-node-count'});sub.textContent=depth<max&&n.children.length>1?n.children.length+' 个'+tierNames[depth+1]:depth===max&&data.scope==='full'?tag(n.anchor):'';group.append(sub);
     const t=svg('title');t.textContent=n.title;group.append(t);fragment.append(group)
    }
    plane.replaceChildren(fragment);plane.setAttribute('transform',trans.toString());
    memory.set(paper,{data:JSON.stringify([data.scope,data.count,data.title]),depth,focus,trans,width,height});if(memory.size>40)memory.delete(memory.keys().next().value)
   }
   let lastClick=0,lastNode=-1;
   canvas.addEventListener('click',e=>{
    const target=e.target.closest('[data-at-idx]');if(!target)return;const i=+target.dataset.atIdx,now=performance.now();
    if(lastNode===i&&now-lastClick<400&&depth<max){lastClick=0;change(depth+1,level()[i].start);return}lastClick=now;lastNode=i;choose(i)
   });
   canvas.addEventListener('keydown',e=>{if(['ArrowDown','ArrowRight','ArrowLeft','ArrowUp','Enter','+','-','Home','End'].includes(e.key))e.preventDefault();else return;
    if(e.key==='Enter'||e.key==='+')change(depth+1,focus);else if(e.key==='-')change(depth-1,focus);else choose(e.key==='Home'?0:e.key==='End'?level().length-1:index+(['ArrowDown','ArrowRight'].includes(e.key)?1:-1),true)
   });
   outline.onchange=()=>choose(+outline.value,true);
   tools.append(btn('−',()=>depth?change(depth-1,focus):s.call(behavior.scaleBy,.85)),btn('＋',()=>depth<max?change(depth+1,focus):s.call(behavior.scaleBy,1.2)),btn('定位',()=>position(index)),btn('开头',()=>change(0,0)));
   if(current!==undefined)tools.append(btn('在读处',()=>change(max,current)));
   width=stage.clientWidth;height=stage.clientHeight;change(depth,focus);
   if(restore&&Math.abs(width-remember.width)<4&&Math.abs(height-remember.height)<4)s.call(behavior.transform,remember.trans);
   resize=new ResizeObserver(()=>{if(!alive)return;const w=stage.clientWidth,h=stage.clientHeight;if(!w||!h||w===width&&h===height)return;width=w;height=h;coords();worker();position(index)});resize.observe(stage);
  }catch(e){if(alive)status.textContent=e.message||'无法打开脉络。'}finally{clearTimeout(loading)}
  return d
 }
 window.PaperAtlas={open,concept,star,call};
})();
