(()=>{
'use strict';
const by=id=>document.getElementById(id),find=(sel,n=document)=>n.querySelector(sel),many=(sel,n=document)=>[...n.querySelectorAll(sel)];
const node=(tag,txt='',cls='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
const btn=(text,fn,cls='')=>{const b=node('button',text,cls);b.type='button';b.onclick=e=>{e.stopPropagation();fn(b)};return b};
const terms=PAPER.terms||[],index=new Map(terms.map(t=>[t.id,t]));
const state=t=>PS.get('term',t.id,{}),aliases=t=>[...new Set([t.name,t.en,...t.aliases||[]].filter(Boolean))];
const block='.pair,.plate,.tablebox,.bib',anchor=e=>e?.closest(block)||study.ctx;
const tag=k=>/^u\d+$/.test(k)?'§'+String(+k.slice(1)+1).padStart(3,'0'):k.replace(/^f(?=\d)/,'图').replace(/^t(?=\d)/,'表').replace(/^ref/,'文献 ').replace(/^p/,'课件 ');
const copy=async s=>{try{await navigator.clipboard.writeText(s);study.toast('已复制')}catch{prompt('复制文本',s)}};
const fold=(title,text)=>{const d=node('details');d.append(node('summary',title));if(text)d.append(node('p',text));return d};
const tip=node('aside','','ps-tip'),panel=node('aside','','ps-panel'),bar=node('div','','ps-select');
tip.hidden=panel.hidden=bar.hidden=true;tip.id='ps-tooltip';tip.setAttribute('role','tooltip');
panel.setAttribute('aria-label','概念详情');panel.tabIndex=-1;panel.id='termPanel';document.body.append(tip,panel,bar);
let stack=[],origin=null,active=null,showTimer,leaveTimer,until=0,down=false,scrollTimer,temporary;
function place(n,r){
 const w=n.offsetWidth,h=n.offsetHeight;
 n.style.left=Math.max(8,Math.min(innerWidth-w-9,r.left))+'px';
 const y=r.top>h+68?r.top-h-8:r.bottom+8;
 n.style.top=Math.max(6,Math.min(innerHeight-h-8,y))+'px'
}
function closeTip(){clearTimeout(showTimer);clearTimeout(leaveTimer);tip.hidden=true;active?.removeAttribute('aria-describedby');active=null}
function deferClose(){clearTimeout(leaveTimer);leaveTimer=setTimeout(()=>{if(!tip.matches(':hover')&&!active?.matches(':hover'))closeTip()},200)}
tip.onpointerenter=()=>clearTimeout(leaveTimer);tip.onpointerleave=deferClose;
function preview(el,keyboard=false){
 if(!el||down||getSelection()?.toString()||document.querySelector('dialog[open]')||document.activeElement?.matches('input,textarea,[contenteditable=true]'))return;
 if(el===active){clearTimeout(leaveTimer);return}closeTip();active=el;
 const t=index.get(el.dataset.term);if(!t)return;
 const show=()=>{
 if(active!==el||down||(!keyboard&&(performance.now()<until||!el.matches(':hover')))||getSelection()?.toString())return;
 const start=performance.now(),k=anchor(el).id;
 const ambiguity=terms.filter(v=>v.anchors.includes(k)&&aliases(v).some(a=>norm(a)===norm(el.textContent)));
 if(ambiguity.length>1){tip.replaceChildren(node('strong','此处有多个可能含义'),node('p',ambiguity.map(v=>v.name).join(' / ')),node('small','点击对照原文及候选定义'));tip.hidden=false;place(tip,el.getBoundingClientRect());return}
 tip.replaceChildren(node('strong',t.name),node('small',t.en||t.code),node('p',t.brief));
 if(t.usage?.[k]||t.use)tip.append(node('p',t.usage?.[k]||t.use,'use'));
 tip.append(node('small',t.origin+' · '+t.sources.map(tag).slice(0,3).join('、')+'　点击固定'));
 el.setAttribute('aria-describedby',tip.id);tip.hidden=false;
 let r=el.getBoundingClientRect(),p=el.closest('.pair')?.getBoundingClientRect();
 place(tip,p&&(p.top>tip.offsetHeight+75||p.bottom+tip.offsetHeight+16<innerHeight)?{left:r.left,top:p.top,bottom:p.bottom}:r);
 tip.dataset.ms=(performance.now()-start).toFixed(2)
 };
 if(keyboard)show();else showTimer=setTimeout(show,350)
}
const escRE=s=>s.replace(/[.*+?^$(){}|[\]\\]/g,'\\$&'),norm=s=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,'').replace(/[−–]/g,'-');
// Personal definitions are an overlay. They never rewrite the published paper,
// author-provided definitions, or the shared concept cache.
function personalTerm(id,v){
 if(!/^manual-[a-f0-9-]{36}$/.test(id)||v?.type!=='definition'||typeof v.name!=='string'||!v.name.trim()||v.name.length>180||
    typeof v.body!=='string'||!v.body.trim()||v.body.length>4000||typeof v.anchor!=='string'||!by(v.anchor)?.matches(block))return null;
 const names=[v.name,typeof v.quote==='string'?v.quote.slice(0,180):''].filter(Boolean),keys=names.map(norm);
 const anchors=entries.filter(x=>{const text=norm(x.textContent);return keys.some(k=>k&&text.includes(k))}).map(x=>x.id);
 return {id,name:v.name,aliases:names.slice(1).filter(x=>x!==v.name),brief:v.body,origin:'个人补充',manual:true,
  anchors:[...new Set([v.anchor,...anchors])],sources:[v.anchor],code:typeof v.code==='string'?v.code.slice(0,150):tag(v.anchor)}
}
for(const r of PS.all('personal')){
 const t=personalTerm(r.id,r.value);if(!t||index.has(t.id))continue;
 terms.push(t);index.set(t.id,t)
}
const seen=new Set();
function decorate(host,k,candidates){
 const rules=[];
 for(const t of candidates)for(const a of aliases(t)){
   let pat=(/^[A-Za-z0-9]/.test(a)?'(?<![a-zA-Z0-9_])':'')+escRE(a)+(/[A-Za-z0-9]$/.test(a)?'(?![a-zA-Z0-9_])':'');
   rules.push([t,new RegExp(pat,a.length===1||/^[A-Z0-9]+$/.test(a)?'gu':'giu')])
 }
 if(!rules.length)return;
 const walk=document.createTreeWalker(host,NodeFilter.SHOW_TEXT),nodes=[];
 while(walk.nextNode())if(!walk.currentNode.parentElement.closest('a,sup,button,.ps-term,script,style,textarea,.ps-math,code,pre'))nodes.push(walk.currentNode);
 for(const txt of nodes){
  const s=txt.nodeValue,spans=[];
  for(const [t,re] of rules)for(const m of s.matchAll(re))spans.push([m.index,m.index+m[0].length,t]);
  if(!spans.length)continue;
  spans.sort((a,b)=>a[0]-b[0]||b[1]-a[1]);let offset=0,frag=document.createDocumentFragment();
  for(const [a,b,t] of spans){if(a<offset)continue;
    frag.append(s.slice(offset,a));const link=node('span',s.slice(a,b),'ps-term');link.dataset.term=t.id;link.setAttribute('role','button');
    const key=t.id+(host.closest('.english')?'en':'zh'),first=!seen.has(key);seen.add(key);
    link.tabIndex=first||t.scope?.includes(k)?0:-1;link.classList.toggle('first',first||!!t.scope);
    link.setAttribute('aria-label',link.textContent+'，解释'+t.name);
    frag.append(link);offset=b
  }frag.append(s.slice(offset));txt.replaceWith(frag)
 }
}
window.paperDecorate=host=>{const k=host.closest('.pair,.plate,.tablebox')?.id;if(k)decorate(host,k,terms.filter(t=>t.anchors.includes(k)))};
for(const x of many('main .pair,main .plate,main .tablebox')){
 const ts=terms.filter(t=>t.anchors.includes(x.id));
 for(const host of many('.english,.chinese,th,td',x))decorate(host,x.id,ts)
}
function dismiss(){
 closeTip();panel.hidden=true;stack=[];const o=origin;origin=null;
 if(o?.isConnected){until=performance.now()+300;o.focus({preventScroll:true});closeTip()}
}
function push(t,el,k){
 if(!t)return;closeTip();bar.hidden=true;
 if(panel.hidden){origin=el;stack=[]}
 if(stack.length)stack.at(-1).scroll=panel.scrollTop;
 stack.push({t,k:k||anchor(el).id,scroll:0});draw()
}
function appendSourcePreview(host,id,label=tag(id)){
 const target=by(id);if(!target)return null;
 const snippet=node('div','','ps-snippet');snippet.hidden=true;
 for(const lang of ['english','chinese']){
  const p=node('p'),text=PaperTypeset.raw(target.querySelector('.'+lang))||target.querySelector('summary')?.innerText||'';
  p.innerHTML=window.fortyEmphasize?window.fortyEmphasize(text,id,lang==='english'?'en':'zh'):text;
  if(text)snippet.append(p)
 }
 if(target.matches('.plate,.tablebox')){
  const table=target.querySelector('table'),img=target.querySelector('img');
  if(table||img)snippet.append((table||img).cloneNode(true))
 }
 snippet.append(btn('前往原处 ↗',()=>{dismiss();locate(id)},'ps-chip'));
 const button=btn(label,el=>{snippet.hidden=!snippet.hidden;el.setAttribute('aria-expanded',String(!snippet.hidden))},'ps-chip');
 button.setAttribute('aria-expanded','false');host.append(button,snippet);return button
}
async function deepExplain(t,k,b){
 const page=stack.at(-1),src=[k,...t.sources,...t.anchors].find(id=>by(id)?.matches(block));
 if(!src)return study.toast('未找到本篇对应原文');
 b.disabled=true;b.classList.add('depth-busy');
 try{
  const saved=state(t).deep;
  let cached=t.canonical_id&&!saved?await PS.api('term-cache-get',{canonical_id:t.canonical_id}):null;
  let detail=cached?.cached?{...cached.detail,source_paper:cached.source_paper,reused:true}:null;
  if(!detail){
   const r=await PaperDepth.request(src,{类型:'概念详解',概念:t.name,定义:t.brief,本句作用:t.usage?.[k]||t.use},b);
   detail={...r,anchor:src,source_paper:PAPER.id,source_title:PAPER.title_zh};
   if(t.canonical_id)await PS.api('term-cache-save',{term_id:t.id,text:detail.text,evidence:detail.evidence,model:detail.model})
  }
  if(!detail.reused)await PS.commit('term',t.id,{...state(t),deep:detail});
  if(stack.at(-1)===page){page.reuse=detail;draw();const box=find('.ps-deep-cache',panel);if(box){box.open=true;panel.scrollTop+=box.getBoundingClientRect().top-panel.getBoundingClientRect().top-60}}
 }catch(e){study.toast(e.message)}
 finally{b.disabled=false;b.classList.remove('depth-busy')}
}
async function showOtherUses(t,list,button){
 const active=stack.at(-1),old=button.textContent;button.disabled=true;button.textContent='正在查本地词典…';
 try{
  const result=await PS.api('term-lookup',{query:t.name,limit:12});
  if(stack.at(-1)?.t?.id!==active?.t?.id)return;
  const found=new Map();
  for(const x of result.items||[])if(x.paper_id!==PAPER.id)found.set(x.paper_id+'|'+x.canonical_id,x);
  list.replaceChildren();
  if(!found.size){list.append(node('small','其他已发布论文尚未收录这个表达。'));return}
  for(const x of found.values()){
   const card=node('article','','ps-cross-term');
   card.append(node('strong',x.name+(x.en?' · '+x.en:'')),node('small',[x.domain,x.paper_id].filter(Boolean).join(' · ')),node('p',x.context_use||x.use||x.brief||''));
   if(x.cached_detail?.text)card.append(fold('查看已缓存的深入解释',x.cached_detail.text));
   const source=x.source_ids?.[0];
   if(PS.host&&source&&/^[A-Za-z0-9_.=-]+$/.test(source)){
    const a=node('a','在对应论文中打开 ↗');a.href='/library/'+x.paper_id+'/published/reader.html#'+source;a.target='_blank';a.rel='noopener noreferrer';card.append(a)
   }
   list.append(card)
  }
 }catch(e){list.replaceChildren(node('small','本地概念索引暂不可用：'+(e.message||'读取失败')))}
 finally{button.disabled=false;button.textContent=old}
}
function draw(){
 const {t,k,scroll}=stack.at(-1);delete panel.dataset.teachSense;delete panel.dataset.teachAnchor;delete panel.dataset.teachPaper;panel.dataset.sense=t.id||'';panel.dataset.anchor=k;
 const inCourse=by('course-dialog')?.open;const parent=inCourse?by('course-dialog'):document.body;
 if(panel.parentNode!==parent)parent.append(panel);panel.hidden=false;panel.replaceChildren();
 let head=node('div','','ps-head');
 head.append(btn(stack.length>1?'← '+stack.at(-2).t.name:'← 返回阅读',()=>{if(stack.length>1){stack.pop();draw()}else dismiss()}),btn('关闭 ×',dismiss));head.lastChild.setAttribute('aria-label','关闭概念详情');panel.append(head);
 if(t.list){
  const q=node('input','','sp-input');q.type='search';q.placeholder='查中文、英文、符号或定位码';q.setAttribute('aria-label','查本篇概念');q.value=t.q||'';
  const list=node('div','','ps-list'),filter=node('select','','sp-input');filter.add(new Option('全部概念',''));filter.add(new Option('★ 已收藏','stars'));filter.value=t.filter||'';filter.setAttribute('aria-label','筛选收藏');
  const english=t.list==='phrases',switches=node('div','','ps-index-tabs');
  switches.append(btn('名词解释',()=>push({name:'概念索引',list:true,q:q.value},by('glossary'),'fieldlab'),english?'ps-chip':'ps-chip active'));
  switches.append(btn('英文表达',()=>push({name:'英文表达库',list:'phrases',q:q.value},by('glossary'),'fieldlab'),english?'ps-chip active':'ps-chip'));
  function show(){t.q=q.value;t.filter=filter.value;list.replaceChildren();
   if(english){
    const phrases=(PAPER.phrases||[]).filter(x=>[x.quote,x.pattern,x.function,x.meaning,x.register,x.caution,...(x.aliases||[])].filter(Boolean).some(v=>norm(v).includes(norm(q.value))));
    list.append(node('small',phrases.length+' 条可复用表达'));
    for(const p of phrases){
     const anchors=p.anchors||[p.anchor].filter(Boolean);
     const b=btn(p.quote||p.pattern,el=>push({...p,id:p.id,name:p.pattern||p.function,brief:p.meaning||p.function,en:p.register||'',phraseDetail:true,sources:p.sources||anchors,anchors,code:PAPER.code+'-W-'+p.id,origin:'本文原文'},el,anchors[0]||'fieldlab'));
     b.append(node('small',(p.pattern||p.function||'学术表达')+' · '+tag(anchors[0]||'')));list.append(b)
    }
    if(!phrases.length)list.append(node('p','本篇尚未整理英文表达。只收录确有写作价值的原文句式；可选中英文原句按需解释。'))
   }else{
    const results=terms.filter(a=>(!t.filter||!!PS.get('bookmark','concept:'+a.id,false))&&[...aliases(a),a.code,a.canonical_id,a.domain,a.brief].filter(Boolean).some(v=>norm(v).includes(norm(q.value))));
    list.append(node('small',results.length+' 个词义 · 本篇'));
    for(const a of results){const b=btn(a.name,el=>push(a,el,a.sources?.[0]||a.anchors?.[0]||'fieldlab'));b.append(node('small',(a.domain?a.domain+' · ':'')+(a.en||a.code)));list.append(b)}
    if(!results.length)list.append(node('p','本篇未收录，可选中正文中的词语查找。'))
   }
  }
  q.oninput=filter.onchange=show;panel.append(switches,node('h2',english?'英文表达库':'概念索引'),q,...(english?[]:[filter]),list);show();q.focus({preventScroll:true});panel.scrollTop=scroll;return
 }
 const s=state(t),use=t.usage?.[k]||t.use;
 if(t.visual==='matrix')panel.append(node('small','易混提示 · UA按预测类别计算，PA按参考类别计算。'));
 panel.append(node('small',t.origin+'  /  '+t.code),node('h2',t.name));
 if(!t.phraseDetail&&index.has(t.id)&&window.PaperAtlas){
  const term={...t,paper:PAPER.id};panel.dataset.teachSense=t.id;panel.dataset.teachAnchor=k;panel.dataset.teachPaper=PAPER.id;
  const starred=()=>!!PS.get('bookmark','concept:'+t.id,false);
  const showStar=v=>{if(!head.isConnected)return;head.querySelector('.at-star')?.remove();head.insertBefore(PaperAtlas.star(term,v),head.lastChild)};
  const before=starred();showStar(before);if(PS.host&&!SESSION.secret)PS.api('concept-graph',{sense:t.id,action:'state'}).then(x=>{if(starred()===before&&!head.querySelector('.at-star')?.disabled)showStar(x.favorite)}).catch(()=>{});
  panel.append(btn('概念树与文献出处 ↗',()=>PaperAtlas.concept(term,{beforeNavigate:dismiss,onFavorite:()=>{if(!PS.host)showStar(starred());else PS.api('concept-graph',{sense:t.id,action:'state'}).then(x=>showStar(x.favorite)).catch(()=>{})}}),'ps-chip at-open'))
 }
 if(t.domain)panel.append(node('small',t.domain));
 if(t.en)panel.append(node('div',t.en,'ps-en'));
 if(t.aliases?.length)panel.append(node('small','同一词义的其他表达：'+t.aliases.join('、'),'ps-aliases'));
 panel.append(node('p',t.brief,'ps-brief'));
 if(t.unlisted||t.manual){
  panel.append(btn(t.manual?'编辑定义':'补充概念',b=>editDefinition(t,k,b),t.manual?'ps-chip':'primary'));
  if(t.unlisted&&!SESSION.secret)panel.append(btn('请AI结合本段解释',()=>askTerm(by(k),t.name),'ps-chip'))
 }
 if(use)panel.append(node('p',use,'ps-use'));
 if(t.example)panel.append(node('h4','结合实例'),node('p',t.example));
 if(t.visual)visual(panel,t);
 if(t.formal)panel.append(fold('专业定义与适用条件',t.formal));
 if(t.physical_model)panel.append(fold('直观物理/统计模型',t.physical_model));
 if(t.assumptions?.length)panel.append(fold('成立条件',t.assumptions.join('\n')));
 if(t.misconceptions?.length)panel.append(fold('容易混淆处',t.misconceptions.join('\n')));
 if(t.formula){
  const f=fold('公式与推导'),eq=typeof t.formula==='string'?t.formula:t.formula.expression||t.formula.equation||'';
  if(window.PaperDepth){PaperDepth.formula(f,t,k,appendSourcePreview)}else{
  if(eq)f.append(node('p',eq,'ps-equation'));
  for(const [i,step] of (t.derivation||[]).entries()){
   const line=node('div','','ps-derivation');line.append(node('b','第'+(i+1)+'步'));if(step.origin)line.append(node('small',step.origin,'ps-step-origin'));line.append(node('p',step.equation||step.expression||''),node('p',step.reason||step.explanation||step.rationale||''));
   for(const id of step.sources||[])appendSourcePreview(line,id,tag(id));
   f.append(line)
  }
  for(const v of t.formula?.variables||[])f.append(node('p',[v.symbol,v.meaning,v.unit].filter(Boolean).join(' · '),'ps-use'));
  }panel.append(f)
 }
 const current=PaperTypeset.raw(by(k)?.querySelector('.chinese'));
 if(current){const here=fold('结合本句理解 · '+tag(k),current);here.append(node('p',t.usage?.[k]||PAPER.lessons?.[k]?.explanation||by(k).dataset.n||t.use||t.brief,'ps-use'));panel.append(here)}
 if(t.visual==='slope'){
 const f=fold('解释整条公式 · 式3');if(index.has('FIT3'))f.append(btn('查看逐步推导',b=>{push(index.get('FIT3'),b,'u130');window.PaperDepth?.openFormula(panel)},'ps-chip'));f.append(node('p','dh / tan(α) = a cos(b − Ψ) + c','ps-brief'));
 for(const [key,label] of [['DH','dh'],['SLOPE','α'],['ASPECT','Ψ'],['SHIFT','a'],['DIR','b'],['OFFSET','c']]){
 const a=index.get(key);if(a){const v=node('p');v.append(btn(label,e=>push(a,e,'u130'),'ps-chip'),document.createTextNode(a.name+' · '+a.brief));f.append(v)}
 }panel.append(f)}
 const rel=[...new Set([...(t.requires||[]),...(t.related||[])])].map(j=>index.get(j)).filter(Boolean);
 if(rel.length){panel.append(node('h4','相关概念'));for(const a of rel)panel.append(btn(a.name,e=>push(a,e,k),'ps-chip'))}
 if(t.phraseDetail){
  panel.append(node('h4','英文原句'),node('blockquote',t.quote||''),node('h4','句式与功能'),node('p',t.function||t.pattern||''),node('p',t.meaning||''),node('p',(t.register?'语域：'+t.register+'。':'')+(t.caution||'')));
  panel.append(btn('复制原文',()=>copy(t.quote||''),'ps-chip'),btn('复制句式结构',()=>copy(t.pattern||''),'ps-chip'))
 }
 const cached=stack.at(-1).reuse||s.deep;
 if(cached?.text){
  const deep=fold('已缓存的深入解释 · '+(cached.model||'AI补充'),cached.text);deep.className+=' ps-deep-cache';
  if(cached.source_title)deep.append(node('small',(cached.reused?'同一词义的既有详解 · ':'生成来源 · ')+cached.source_title));
  for(const ref of cached.evidence||[]){if(ref.type==='paper'&&cached.source_paper&&cached.source_paper!==PAPER.id){deep.append(node('small','来源论文 · '+tag(ref.id)))}else if(ref.type==='paper'&&by(ref.id)){appendSourcePreview(deep,ref.id,tag(ref.id))}else if(ref.type==='library'&&PS.host&&/^[a-z0-9_-]+$/.test(ref.paper||'')&&/^[A-Za-z0-9_.=-]+$/.test(ref.anchor||'')){const a=node('a',ref.code||tag(ref.anchor));a.href='/library/'+ref.paper+'/published/reader.html#'+ref.anchor;a.target='_blank';a.rel='noopener noreferrer';deep.append(a)}else if(ref.type==='web'&&/^https?:/.test(ref.url||'')){const a=node('a',ref.title||ref.url);a.href=ref.url;a.target='_blank';a.rel='noopener noreferrer';deep.append(a)}}
  panel.append(deep)
 }
 if(!t.phraseDetail&&!SESSION.secret&&PS.host&&!t.unlisted)panel.append(btn(cached?.text?'更新专业详解':'深入解释',b=>deepExplain(t,k,b),'ps-deep-action'));
 const sources=fold('出处与全文用法 · '+t.anchors.length);
 if(rel.length){
  const graph=fold('查看局部关系');
  for(const a of rel){const r=node('div','','ps-edge');r.append(node('b',t.name),node('small',(t.requires||[]).includes(a.id)?'依赖 →':'关联 ↔'),btn(a.name,e=>push(a,e,k),'ps-chip'));graph.append(r)}panel.append(graph)
 }
 for(const a of [...new Set([...t.sources,...t.anchors])]){
   const target=by(a);if(!target&&!/^p\d+$/.test(a))continue;
   const b=btn(tag(a)+(t.sources.includes(a)?' · 依据':''),el=>{if(el.nextElementSibling?.classList.contains('ps-snippet')){el.nextElementSibling.remove();return}
   let snippet=node('div','','ps-snippet');
   if(target){for(const lang of ['english','chinese']){const p=node('p');p.innerHTML=window.fortyEmphasize(PaperTypeset.raw(target.querySelector('.'+lang))||target.querySelector('summary')?.innerText||'',a,lang==='english'?'en':'zh');snippet.append(p)}
    if(target.matches('.plate,.tablebox')){const table=target.querySelector('table'),img=target.querySelector('img');if(table||img)snippet.append((table||img).cloneNode(true))}
    snippet.append(btn('前往原处 ↗',()=>{dismiss();if(inCourse)by('course-dialog').close();setTimeout(()=>{location.hash=a;locate(a)},50)}))}
   else snippet.textContent=course.slides.find(x=>x.i===+a.slice(1))?.note||tag(a);
   el.after(snippet)},'ps-chip');sources.append(b)
 }
 if(t.url&&/^https:\/\//.test(t.url)&&!SESSION.secret){let a=node('a','查阅领域来源 ↗');a.href=t.url;a.target='_blank';a.rel='noopener noreferrer';sources.append(a)}
 panel.append(sources,node('h4','我的理解'));
 const memo=node('textarea','','notebox');memo.placeholder='用自己的话记下理解，自动保存';memo.value=s.memo||'';
 const save=()=>PS.commit('term',t.id,{...state(t),memo:memo.value,anchor:k,code:t.code,name:t.name});
 memo.oninput=save;panel.append(memo);
 for(const [a,v] of [['复制短码',t.code],['复制定义',t.name+' · '+t.brief],['复制出处',PAPER.title+' · '+t.sources.map(tag).join('、')+' · '+PAPER.doi],['复制笔记',[t.code,t.name,t.brief,use,t.formal,PAPER.doi].filter(Boolean).join('\n')]])panel.append(btn(a,()=>copy(v),'ps-chip'));
 if(PS.host&&!SESSION.secret){
  const list=node('div','','ps-cross-results'),findUses=btn('查找其他论文中的同词用法',b=>showOtherUses(t,list,b),'ps-chip');
  panel.append(findUses,list)
 }
 panel.scrollTop=scroll;panel.focus({preventScroll:true})
}
document.addEventListener('pointerover',e=>{let x=e.target.closest('.ps-term');if(x&&e.pointerType!=='touch')preview(x)});
document.addEventListener('pointerout',e=>{if(e.target===active)deferClose()});
document.addEventListener('focusin',e=>{if(e.target.matches('.ps-term')&&performance.now()>until)preview(e.target,true)});
document.addEventListener('pointerdown',e=>{down=true;if(!tip.contains(e.target))closeTip()},{capture:true});
for(const k of ['pointerup','pointercancel'])document.addEventListener(k,()=>down=false,true);
document.addEventListener('click',e=>{
 const el=e.target.closest('[data-term],[data-concept]');if(!el||getSelection()?.toString())return;
 e.preventDefault();e.stopPropagation();const key=el.dataset.term||el.dataset.concept;let x=anchor(el);if(el.dataset.term&&x!==study.ctx&&!study.locked()&&!x.matches('.bib'))selected(x);
 const candidates=terms.filter(t=>t.anchors.includes(x.id)&&aliases(t).some(a=>norm(a)===norm(el.textContent)));
 if(el.dataset.term&&candidates.length>1)push({name:'词义选择',list:true,q:el.textContent},el,x.id);
 else push(index.get(key),el,x.id)
},true);
document.addEventListener('keydown',e=>{
 if(document.querySelector('dialog.ps-atlas[open]'))return;
 if(e.key==='Escape'&&(!tip.hidden||!panel.hidden||!bar.hidden)){e.preventDefault();e.stopImmediatePropagation();if(!bar.hidden)bar.hidden=true;else if(!tip.hidden)closeTip();else if(stack.length>1){stack.pop();draw()}else dismiss()}
 else if(['Enter',' '].includes(e.key)&&e.target.matches('.ps-term')){e.preventDefault();e.target.click()}
},true);
by('glossary').onclick=()=>push({name:'概念索引',list:true},by('glossary'),study.ctx.id);
const course=JSON.parse(by('forty-course-data').textContent);
if(window.PaperAtlas&&(PAPER.story_map||PS.host&&!SESSION.secret)){
 const openStory=async()=>{
  if(by('drawer')?.open)by('drawer').close();
  const options={paper:PAPER.id,anchor:study.ctx?.id,map:PAPER.story_map};
  if(!options.map&&PS.host){
   try{const x=await PS.api('story-map',{action:'get'});if(x.available)options.map=x.map;else{if(!confirm('用现有讲解在本机整理脉络图？不重新翻译或调用模型。'))return;options.build=true}}
   catch(e){study.toast(e.message);return}
  }
  await PaperAtlas.open(options)
 };
 for(const root of [by('links'),by('mobileLinks')])if(root){const entry=btn('论文脉络',openStory,'ps-story-link');const first=root.querySelector('.lablink');if(first)first.after(entry);else root.prepend(entry)}
}

let previousAnchor=null;
window.studyCourse=(root,s)=>{
 if(!root.isConnected)return;
 if(!previousAnchor)previousAnchor=study.ctx;const guide=find('.c-guide',root);guide.querySelector('.ps-group')?.remove();
 const links=node('div','','ps-group');
 for(const t of terms.filter(a=>a.anchors.includes('p'+s.i)||s.anchors.some(j=>a.anchors.includes('u'+j))))links.append(btn(t.name,b=>push(t,b,'p'+s.i),'ps-chip'));
 for(const id of (s.source_ids||[]).filter(v=>!/^u\d+$/.test(v))){
 const target=by(id);if(!target)continue;const d=fold(tag(id)+' · '+(target.querySelector('h3,summary b')?.textContent||'来源'),PaperTypeset.raw(target.querySelector('.chinese')));
 const source=target.querySelector('table,img');if(source){let wrapper=node('div','','ps-snippet');wrapper.append(source.cloneNode(true));d.append(wrapper)}links.append(d)
}
guide.append(links);const a=by('u'+s.anchors[0])||by(s.source_ids?.[0]);if(a&&!study.locked())study.sync(a)
};
by('course-dialog')?.addEventListener('close',()=>{if(!panel.hidden)dismiss();if(previousAnchor&&!study.locked())study.sync(previousAnchor);previousAnchor=null});
function visual(parent,t){
 const box=node('section','','ps-lab');parent.append(box);
 if(t.visual==='matrix'){
 box.innerHTML='<b>同一张误差矩阵</b><p>教学计数示例 · 行为地图类别，列为参考类别</p><table><tr><th></th><th>目标</th><th>其他</th></tr><tr><th>目标</th><td>60 TP</td><td>20 FP</td></tr><tr><th>其他</th><td>40 FN</td><td>80 TN</td></tr></table>';
 const out=node('p'),cells=many('td',box);
 const mode=m=>{cells.forEach((c,i)=>c.classList.toggle('lit',i===0||i===m));out.textContent=m===1?'用户精度 = 60 ÷ (60 + 20) = 75%':'生产者精度 = 60 ÷ (60 + 40) = 60%'};
 for(const [v,i] of [['UA · 看行',1],['PA · 看列',2]]){const b=btn(v,()=>mode(i));b.onpointerenter=b.onfocus=()=>mode(i);box.append(b)}box.append(out);mode(t.id==='PA'?2:1)
 }else if(t.visual==='slope'||t.visual==='cosine-fit'){
 box.innerHTML='<b>式3 · 坡面与余弦</b><p>教学示例，固定垂直偏差为0。横轴为坡向Ψ，纵轴为高差（米）。</p>';
 const controls=[['水平错位 a',0,25,10,'m'],['位移方位 b',0,360,90,'°'],['坡度 α',0,60,25,'°'],['坡向 Ψ',0,360,70,'°']];
 const inputs=controls.map(([name,min,max,value,unit])=>{let l=node('label'),txt=node('span',name),x=node('input');x.type='range';Object.assign(x,{min,max,value});x.setAttribute('aria-label',name);l.append(txt,x);box.append(l);return x});
 const g=node('div'),out=node('p');let normalized=true;
 const toggle=btn('显示原始高差',()=>{normalized=!normalized;drawCurve()});box.append(g,toggle,out);
 function drawCurve(){const [a,b,alpha,psi]=inputs.map((x,i)=>{x.previousElementSibling.textContent=controls[i][0]+'  '+x.value+controls[i][4];return +x.value}),rad=Math.PI/180;
 toggle.textContent=normalized?'显示原始高差':'除以 tan(α)';let scale=Math.tan(alpha*rad);
 if(alpha===0&&normalized){g.replaceChildren();out.textContent='α＝0°时分母为零，归一化无定义。';return}
 const val=x=>a*Math.cos((b-x)*rad)*(normalized?1:scale),y=x=>132-val(x)*1.12;
 let path=Array.from({length:121},(_,i)=>(i?'L':'M')+(18+i*2.2)+','+y(i*3)).join(' ');
 const h=48-20*scale*Math.cos((b-psi)*rad),shift=a*2;
 g.innerHTML='<svg role="img" aria-label="同一坡面在位移方向的剖面和坡向余弦曲线" viewBox="0 0 300 206"><g fill="none" stroke-width="2"><path stroke="#287c69" d="M30 '+(96-h)+' L230 '+h+'"/><path stroke="#c07b42" stroke-dasharray="5 3" d="M'+(30+shift)+' '+(96-h)+' L'+(230+shift)+' '+h+'"/><path stroke="#98aca1" stroke-width="1" d="M18 132H282M18 78V184"/><path d="'+path+'" stroke="#26766c"/><circle cx="'+(18+psi*264/360)+'" cy="'+y(psi)+'" r="4" fill="#b45829"/></g><g fill="currentColor" font-size="11"><text x="14" y="12">原坡面与水平平移后的剖面</text><text x="16" y="199">0°</text><text x="137" y="199">180°</text><text x="254" y="199">360°</text></g></svg>';
 out.textContent=(normalized?'dh/tan(α)':'dh')+' = '+val(psi).toFixed(2)+' m。'+(alpha<4?'接近平地，除法会放大观测噪声。':'圆点表示当前坡向。')}
 inputs.forEach(x=>x.oninput=drawCurve);drawCurve()
 }else if(t.visual==='confound'){box.innerHTML='<b>一种可能的解释 · 教学示意</b><p style="text-align:center">既有健康状况<br>↙　　　　　　↘<br>性活动情况　⇢　后续健康状况</p><small>实线为假设的共同影响，虚线为研究关心的关系。摘要没有报告足以确定先后顺序的资料。</small>'}
}


const base=by('margin'),pdf=node('div','','ps-pdf'),pic=node('img'),nav=node('div','','ps-head'),pg=node('small');
let page=1;
function showPage(n){page=Math.min(SESSION.pages||1,Math.max(1,parseInt(n)||1));pic.src='/page/'+PAPER.id+'/'+page;pic.alt='原件第'+page+'页';pg.textContent=page+' / '+SESSION.pages}
nav.append(btn('←',()=>showPage(page-1)),pg,btn('→',()=>showPage(page+1)),btn('放大',()=>pic.classList.toggle('full')),btn('原PDF ↗',()=>window.open('/source/'+PAPER.id+'#page='+page,'_blank','noopener')),btn('关闭',()=>{by('mode').value='both';mode();pdf.hidden=true}));
pdf.append(nav,pic);pdf.hidden=true;base.prepend(pdf);
let wasFocus=false;
function viewMode(){
 if(wasFocus&&by('mode').value!=='focus')notes(!small());wasFocus=by('mode').value==='focus';
 const want=by('mode').value==='pdf';pdf.hidden=!want;
 if(want){if(!PS.host||PAPER.source_type!=='pdf'){study.toast('请从本机书架打开含PDF的档案进行原页核对');by('mode').value='both';mode();pdf.hidden=true;return}notes(true);showPage(study.ctx.dataset.p)}
 if(by('mode').value==='focus')notes(false)
}
by('mode').addEventListener('change',viewMode);viewMode();
const syncPage=new MutationObserver(()=>{if(!pdf.hidden&&parseInt(study.ctx.dataset.p)!==page)showPage(study.ctx.dataset.p)});
syncPage.observe(by('workspace'),{childList:true});
by('skin').onclick=()=>{const values=['light','paper','dark'];document.body.dataset.skin=values[(values.indexOf(document.body.dataset.skin)+1)%3];put('theme',document.body.dataset.skin)};
document.body.dataset.skin=get('theme','light');
pic.onclick=()=>pic.classList.toggle('full');
if(PS.host){find('.wordmark').href='/';find('.wordmark').title='返回书架'}
if(SESSION.secret){document.body.classList.add('restricted');find('.wordmark span:last-child').textContent='秘 · 本机阅读';many('a[href^="http"]').forEach(a=>{a.removeAttribute('href');a.title='秘文已关闭外部链接'})}
const citeCode=x=>PAPER.code+'-'+(x.id.startsWith('u')?'S'+(+x.id.slice(1)+1):x.id.toUpperCase());
const itemName=x=>(x.querySelector('.chinese,summary b,h3')?.textContent||x.id).slice(0,110);
const addTopic=(x,sel='')=>{const topic=prompt('添加到专题，输入名称');if(topic?.trim())PS.commit('topic',crypto.randomUUID(),{topic:topic.trim(),anchor:x.id,text:sel||itemName(x),code:citeCode(x)}).then(()=>study.toast('已收录到专题'))};
const tools=node('div','','ps-tools');
tools.append(btn('复制定位',()=>copy(citeCode(study.ctx))),btn('加入专题',()=>addTopic(study.ctx)),btn('原页',()=>{by('mode').value='pdf';mode();viewMode()}));
if(!PS.host)tools.lastChild.remove();
if(!PS.host||PAPER.source_type!=='pdf')by('mode').querySelector('option[value=pdf]')?.remove();
base.insertBefore(tools,by('workspace'));
if(SESSION.secret)many('[data-tab=ai]').forEach(e=>e.remove());
const claims=fold('研究结论与对应出处 · '+(PAPER.claims||[]).length);claims.className='ps-claims';
for(const c of PAPER.claims||[]){const p=node('p',c.text+'  ');for(const source of c.sources){const b=node('button',tag(source),'ps-chip');b.dataset.peek=source;p.append(b)}claims.append(p)}
if(claims.children.length>1)by('fieldlab').append(claims);
function selected(x){if(x.matches('.pair'))select(x);else study.sync(x)}
let manualUntil=location.hash?Infinity:0;
window.addEventListener('hashchange',()=>{manualUntil=Infinity});
for(const ev of ['wheel','touchmove','keydown','pointerdown'])window.addEventListener(ev,e=>{
 if(ev==='keydown'&&!['ArrowDown','ArrowUp','PageDown','PageUp','Home','End',' '].includes(e.key))return;
 if(ev==='pointerdown'&&e.clientX<document.documentElement.clientWidth-3)return;
 if(!e.target.closest?.('.margin,.ps-panel,dialog'))manualUntil=0
},{passive:true,capture:true});
matchMedia('(max-width:730px)').addEventListener('change',e=>{base.classList.remove('mobile');notes(!e.matches&&by('mode').value!=='focus')});
const toggleDefs=null;
for(const t of terms.filter(t=>t.formula?.anchor)){
 const el=by(t.formula.anchor);if(!el)continue;
 find('.idline',el)?.append(btn(t.formula.label||'公式推导',b=>{push(t,b,el.id);window.PaperDepth?.openFormula(panel)},'ps-chip derivation-entry'))
}
document.addEventListener('click',e=>{
 const x=e.target.closest(block);if(x||e.target.closest('a,.hit,[data-go]'))manualUntil=Infinity;
 if(x?.matches('.plate,.tablebox')&&!e.target.closest('button,a,.ps-term')&&!getSelection().toString())selected(x)
},true);
addEventListener('scroll',()=>{
 until=performance.now()+180;closeTip();bar.hidden=true;clearTimeout(scrollTimer);
 scrollTimer=setTimeout(()=>{
 if(!panel.hidden||study.locked()||document.querySelector('dialog[open]')||getSelection().toString()||performance.now()<manualUntil)return;
 const y=innerHeight*.32;
 let x=many('main .pair,main .tablebox,main .plate').find(x=>x.getBoundingClientRect().bottom>y);
 if(x&&x.getBoundingClientRect().top<innerHeight*.8){if(study.ctx!==x)selected(x);put('last',{anchor:x.id,offset:x.getBoundingClientRect().top})}
 },240)
},{passive:true});
function searchText(q){by('query').value=q;openFind()}
function askTerm(x,s){if(SESSION.secret)return;
 if(!panel.hidden)dismiss();
 study.open('ai',x,'请结合所在段落解释「'+s.slice(0,180)+'」，区分本文用法、专业定义和成立条件。');
 by('question')?.focus({preventScroll:true})
}
function editDefinition(t,k,trigger){
 const current=stack.at(-1),box=node('div','','ps-definition'),name=node('input','','sp-input'),body=node('textarea','','notebox');
 const old=t.manual?PS.get('personal',t.id,{}):{},x=by(old.anchor||k);
 name.maxLength=180;name.setAttribute('aria-label','概念名称');name.value=t.name.slice(0,180);
 body.maxLength=4000;body.setAttribute('aria-label','概念定义');body.placeholder='写下定义、成立条件或本文用法';body.value=old.body||state(t)?.memo||'';
 const status=node('small');status.setAttribute('role','status');
 const save=btn('保存概念',async b=>{
  const title=name.value.trim(),definition=body.value.trim();
  if(!title||!definition){status.textContent='请填写名称和定义。';(!title?name:body).focus();return}
  const id=t.manual?t.id:'manual-'+crypto.randomUUID();
  const value={type:'definition',name:title,body:definition,quote:old.quote||t.name.slice(0,180),anchor:x.id,code:citeCode(x)};
  const term=personalTerm(id,value);if(!term){status.textContent='找不到原文位置，请重新选择。';return}
  b.disabled=cancel.disabled=true;
  try{
   const result=await PS.commit('personal',id,value);
   if(!result||result.conflict){status.textContent=result?.conflict?'另一个窗口已修改，请刷新后查看。':'未保存，请重试。';return}
   // Remove just this definition's own wrappers; never replace the text of a
   // formula, link, existing published term, or the whole reading paragraph.
   for(const link of many('main .ps-term[data-term="'+id+'"]')){
    const p=link.parentNode;link.replaceWith(document.createTextNode(link.textContent));p.normalize()
   }
   if(index.has(id))terms[terms.indexOf(index.get(id))]=term;else terms.push(term);
   index.set(id,term);seen.delete(id+'en');seen.delete(id+'zh');
   for(const key of term.anchors)for(const host of many('.english,.chinese,th,td',by(key)))decorate(host,key,[term]);
   const before=rows.findIndex(r=>r.t?.id===id),body=[term.code,...aliases(term),term.brief].join(' ');
   const row={el:x,body,type:'概念',t:term,normal:norm(body)};
   if(before<0)rows.push(row);else rows[before]=row;
   if(stack.at(-1)===current){current.t=term;current.scroll=0;draw()}
   study.toast('已保存到本篇概念')
  }catch{status.textContent='未保存，请检查本机存储后重试。'}
  finally{b.disabled=cancel.disabled=false}
 },'primary');
 const cancel=btn('取消',()=>{box.remove();trigger.hidden=false;trigger.focus({preventScroll:true})},'ps-chip');
 box.append(name,body,save,cancel,status);trigger.hidden=true;trigger.after(box);body.focus({preventScroll:true})
}
async function explain(s,x){
 const ts=terms.filter(t=>aliases(t).some(a=>norm(a)===norm(s))&&(!t.scope||t.scope.includes(x.id)));
 const match=ts.filter(t=>t.anchors.includes(x.id));
 if(match.length===1||ts.length===1)return push(match[0]||ts[0],x,x.id);
 if(ts.length>1)return push({name:'选择本文义项',list:true,q:s},x,x.id);
 const id='mine-'+Array.from(s.slice(0,48)).map(c=>c.codePointAt(0).toString(36)).join('-');
 const hits=entries.filter(v=>norm(v.textContent).includes(norm(s))).map(v=>v.id);
 push({id,name:s,unlisted:true,origin:'本机查找',brief:'本篇暂未收录这个词的独立定义。',anchors:hits,sources:[x.id],code:citeCode(x)},x,x.id);
 const local=stack.at(-1);
 if(PS.host)try{let matches=await PS.api('search',{q:s,kind:'概念',paper:SESSION.secret?PAPER.id:null,privacy:SESSION.secret?'private':'public',semantic:!SESSION.secret});if(local!==stack.at(-1))return;
 for(const v of matches.items.slice(0,4)){if(v.secret&&!SESSION.secret)continue;const a=node('p',v.caption+' · '+v.content.slice(0,160),'ps-use');panel.append(a)}
 }catch{study.toast('本机索引不可用，保留本篇查找')}
}
function menu(){
 const sel=getSelection(),s=sel.rangeCount?PaperTypeset.selected(sel.getRangeAt(0)).trim():'';if(!s||!sel.rangeCount||s.length>2000){bar.hidden=true;return}
 const x=sel.anchorNode?.parentElement?.closest(block);if(!x||!panel.hidden||document.querySelector('dialog[open]')||!x.contains(sel.focusNode)||!sel.anchorNode.parentElement.closest('.english,.chinese,th,td'))return;
 const r=sel.getRangeAt(0).getBoundingClientRect();
 const action=(name,fn)=>btn(name,()=>{bar.hidden=true;fn()});
 bar.replaceChildren(action('解释',()=>explain(s,x)),action('查找',()=>searchText(s)),action('笔记',()=>study.open('notes',x,'「'+s+'」')),action('专题',()=>addTopic(x,s)));
 if(!SESSION.secret)bar.append(action('问读',()=>askTerm(x,s)));
 const lesson=PAPER.lessons?.[x.id];
 if(lesson?.syntax&&SESSION.extensions?.syntax!==false){
  bar.append(action('句法',()=>push({id:'syntax-'+x.id,name:'英语句法与逻辑',brief:lesson.syntax,use:lesson.explanation,sources:[x.id],anchors:[x.id],code:tag(x.id),origin:'随文解析'},x,x.id)))
 }
 if(PS.host&&!SESSION.secret)for(const ext of SESSION.extensions?.plugins||[]){
  bar.append(action(ext.name,async()=>{
   try{
    const rights=await PS.api('reader-tools');
    const current=rights.plugins.find(e=>e.id===ext.id&&e.version===ext.version);
    if(!current)throw Error('已停用');
    const values={selection:s,words:String(s.split(/\s+/).length)};
    if(current.permissions.includes('sentence.read')){values.sentence=PaperTypeset.raw(x.querySelector('.english'));values.translation=PaperTypeset.raw(x.querySelector('.chinese'))}
    if(current.permissions.includes('lesson.syntax'))values.syntax=lesson?.syntax||'本句未收录句法';
    const brief=await window.StudioRecipe.run({kind:'reader',recipe:current.recipe,values});
    push({id:'plugin-'+ext.id+'-'+x.id,name:ext.name,brief,sources:[x.id],anchors:[x.id],code:tag(x.id),origin:'阅读扩展'},x,x.id)
   }catch{study.toast('扩展不可用或已停用，正文未改变')}
  }))
 }
 bar.hidden=false;place(bar,r)
}
bar.onpointerdown=e=>e.preventDefault();
document.addEventListener('selectionchange',()=>{if(!getSelection()?.toString())bar.hidden=true});
document.addEventListener('focusout',e=>{if(e.target===active)deferClose()});
document.addEventListener('pointerdown',e=>{if(!e.target.closest('.ps-select,.ps-tip,.ps-term'))bar.hidden=true},true);
document.addEventListener('pointerup',e=>{if(!bar.contains(e.target))setTimeout(menu,30)});
document.addEventListener('keyup',e=>{if(e.shiftKey)menu()});
document.addEventListener('contextmenu',e=>{
 if(e.target.closest('input,textarea,button,a,.ps-panel,dialog,[contenteditable=true]'))return;
 const s=getSelection()?.toString().trim(),x=e.target.closest(block);
 if(s&&x&&x.contains(getSelection().anchorNode)){menu();if(!bar.hidden)e.preventDefault()}
});
window.addEventListener('message',async e=>{
 if(PS.host&&!SESSION.secret&&e.source===parent&&e.origin===location.origin&&e.data==='studio-extensions-updated'){
   try{SESSION.extensions=await PS.api('reader-tools');bar.hidden=true;if(!panel.hidden)dismiss();study.refresh()}catch{}
 }
});
const rows=entries.map(el=>({el,body:el.matches('.tablebox')?many('tr',el).map(tr=>many('td,th',tr).map(c=>c.textContent).join(' · ')).join('\n')+' '+el.querySelector('summary').textContent:el.textContent,type:el.matches('.pair')?'正文':el.matches('.bib')?'书目':'图表'}));
rows.unshift({el:by('fieldlab'),body:find('.cover').textContent+' '+by('fieldlab').textContent,type:'导读'});
for(const t of terms)rows.push({el:by(t.sources[0])||by('fieldlab'),body:[t.code,...aliases(t),t.brief,t.use,t.formal,t.example].join(' '),type:'概念',t});
for(const s of course.slides)rows.push({el:by('u'+s.anchors[0])||by('fieldlab'),body:[s.title,s.note,s.sub,...s.screen.flat()].join(' '),type:'课件 '+s.i,slide:s.i});
for(const p of PAPER.phrases||[])rows.push({el:by(p.anchors?.[0]||p.anchor)||by('fieldlab'),body:[PAPER.code+'-W-'+p.id,p.quote,p.function,p.pattern,p.meaning].join(' '),type:'英文表达',phrase:p});
for(const r of rows)r.normal=norm(r.body);
function phrase(p){const a=p.anchors||[p.anchor];push({...p,id:p.id,name:p.function,brief:p.pattern,phraseDetail:true,sources:a,anchors:a,code:PAPER.code+'-W-'+p.id,origin:'本文原文'},by('glossary'),a[0])}
lookup=function(){
 const q=norm(by('query').value.trim()),results=by('results');results.replaceChildren();
 const found=q.match(/-e(\d+)$/),codeMatch=q.startsWith(norm(PAPER.code)+'-');
 const hits=q?rows.filter(r=>r.normal.includes(q)||norm(citeCode(r.el))===q||codeMatch&&found&&r.body.includes('（式'+found[1]+'）')||codeMatch&&r.slide&&q===norm(PAPER.code+'-P'+r.slide)):[];
 if(/^[0-9.%-]+$/.test(q))hits.sort((a,b)=>Number(b.el.matches('.tablebox')&&!b.t&&!b.slide)-Number(a.el.matches('.tablebox')&&!a.t&&!a.slide));
 by('status').textContent=q?hits.length+'处匹配':'检索本篇正文、术语、导读、课件、图表与文献';
 for(const r of hits.slice(0,limit)){let i=r.body.toLowerCase().indexOf(by('query').value.trim().normalize('NFKC').toLowerCase());
 const b=btn('',()=>{
 by('searchDialog').close();if(r.phrase)return phrase(r.phrase);if(r.t){push(r.t,by('find'),r.el.id);return}if(r.slide){openStudySlide(r.slide,by('find'));return}
 location.hash=r.el.id;locate(r.el.id);
 many('.ps-hit').forEach(c=>c.classList.remove('ps-hit'));
 if(r.el.matches('.tablebox')){const cell=many('td,th',r.el).find(c=>norm(c.textContent).includes(q));if(cell){cell.classList.add('ps-hit');cell.scrollIntoView({block:'center',inline:'center'})}}
 },'hit');b.append(node('small',r.type+' · '+citeCode(r.el)+' '+(r.el.dataset.p?' P.'+r.el.dataset.p:'')),document.createTextNode(r.body.slice(Math.max(0,i-36),Math.max(0,i)+90)));results.append(b)}
 by('more').hidden=hits.length<=limit;
 if(PS.host&&!SESSION.secret&&q)results.append(btn('在全库查找 ↗',()=>window.open('/#q='+encodeURIComponent(by('query').value),'_blank','noopener')))
};
const jump=()=>{
 const key=location.hash.slice(1);if(/^page=\d+$/.test(key)&&PS.host&&PAPER.source_type==='pdf'){
 const n=+key.slice(5),x=entries.find(e=>parseInt(e.dataset.p)===n);if(x)locate(x.id);by('mode').value='pdf';mode();viewMode();showPage(n)
 }
 if(key.startsWith('phrase-')){const p=PAPER.phrases?.find(v=>v.id===key.slice(7));if(p)phrase(p)}
 if(key.startsWith('term-')&&index.has(key.slice(5)))push(index.get(key.slice(5)),by('glossary'),index.get(key.slice(5)).sources[0]);
 if(/^slide-\d+$/.test(key)&&+key.slice(6)<=course.slides.length)openStudySlide(+key.slice(6),by('glossary'));
 if(/^(t\d+|bands)-r\d+-c\d+$/.test(key)){const [id,r,c]=key.split('-');locate(id);const cell=by(id)?.querySelector('table')?.rows[+r.slice(1)]?.cells[+c.slice(1)];if(cell){cell.classList.add('ps-hit');cell.scrollIntoView({block:'center',inline:'center'})}}
};
addEventListener('hashchange',jump);setTimeout(jump,40);
})();
