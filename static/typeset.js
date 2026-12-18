(()=>{
'use strict';
if(!window.markdownit||!window.katex)return;
const md=window.markdownit({html:false,breaks:true,linkify:false,typographer:false,maxNesting:32});
const restricted=()=>typeof SESSION!=='undefined'&&SESSION.secret;
const escape=md.utils.escapeHtml;
const cache=new Map(),source=new WeakMap();
const mdoc=/[$\\]|[*~#\x60]|(?:^|\n)\s*(?:[-+>]\s|\d+\.\s)|\]\(|\|.+\||__.+__/;
const mark=(el,s)=>{source.set(el,s);return el};
const raw=el=>el?(source.get(el)??el.textContent):'';
function tex(code,display=false,original=code){
 const key=(display?'d':'i')+code;
 let result=cache.get(key);
 if(!result){
  try{
   if(code.length>10000||/\\(?:includegraphics|href|url|html[A-Za-z]+|class|gdef|xdef|def|edef|let|futurelet|global)\b/.test(code))throw Error();
   result=katex.renderToString(code,{displayMode:display,throwOnError:true,strict:'ignore',trust:false,maxSize:12,maxExpand:600,output:'htmlAndMathml'});
   if(cache.size>=192)cache.delete(cache.keys().next().value);
   cache.set(key,result)
  }catch{return '<code class="ps-tex-source" title="保留公式源码">'+escape(original)+'</code>'}
 }
 return '<span class="ps-math'+(display?' ps-display':'')+'" data-tex="'+escape(code)+'" data-literal="'+escape(original)+'" title="右键复制 LaTeX">'+result+'</span>'
}
function equation(el,code){
 code=String(code??'').trim();
 const matched=delimited(code,0);
 el.innerHTML=tex(matched&&matched.end===code.length?matched.code:code,true,code);
 return mark(el,code)
}
function delimited(s,i){
 let open=s.startsWith('$$',i)?'$$':s[i]==='$'?'$':s.startsWith('\\(',i)?'\\(':s.startsWith('\\[',i)?'\\[':'';
 let close=({'\\(':'\\)','\\[':'\\]'}[open]||open),environment=false;
 if(!open){
  const m=s.slice(i,i+40).match(/^\\begin\{(equation\*?|align\*?|aligned|gather\*?|gathered|cases|[pbvBV]?matrix|split|multline\*?)\}/);
  if(!m)return;
  environment=true;open=m[0];close='\\end{'+m[1]+'}'
 }
 const a=i+open.length;if(open==='$'&&/\s/.test(s[a]))return;
 let k=a;
 while((k=s.indexOf(close,k))>=0){
  if(k-i>10000)return;
  let slash=0;for(let j=k-1;j>=0&&s[j]==='\\';j--)slash++;
  if(slash%2){k+=close.length;continue}
  if(open==='$'&&(/\s/.test(s[k-1])||/\d/.test(s[k+1])||s.slice(a,k).includes('\n')))return;
  const end=k+close.length;
  const code=(environment?s.slice(i,end):s.slice(a,k)).trim();
  if(!code)return;
  return {code,display:environment||open==='$$'||open==='\\[',end,original:s.slice(i,end)}
 }
}
// Run before Markdown's backslash and emphasis rules, never inside inline/fenced code.
md.inline.ruler.before('escape','paper_math',(state,silent)=>{
 const i=state.pos;if(!['$','\\'].includes(state.src[i]))return false;
 const m=delimited(state.src,i);if(!m)return false;
 if(!silent)state.push('paper_math','math',0).meta=m;
 state.pos=m.end;return true
});
md.renderer.rules.paper_math=(tokens,i)=>{const m=tokens[i].meta;return tex(m.code,m.display,m.original)};
md.renderer.rules.image=(tokens,i)=>escape(tokens[i].content||'');
const fence=md.renderer.rules.fence;
md.renderer.rules.fence=(tokens,i,...rest)=>/^(?:math|latex|tex)$/i.test(tokens[i].info.trim())?tex(tokens[i].content.trim(),true):fence(tokens,i,...rest);
md.validateLink=u=>{try{return !restricted()&&/^https?:\/\//i.test(u)&&!new URL(u).username&&!new URL(u).password}catch{return false}};
md.renderer.rules.link_open=(tokens,i,options,env,r)=>{tokens[i].attrSet('rel','noopener noreferrer');tokens[i].attrSet('target','_blank');return r.renderToken(tokens,i,options)};
function render(el,s,inline=false){
 s=String(s??'');
 try{
  el.innerHTML=inline?md.renderInline(s):md.render(s);
  el.classList.add('ps-doc')
 }catch{el.textContent=s}
 return mark(el,s)
}
function selected(range){
 const frag=range.cloneContents();
 const math=(range.commonAncestorContainer.nodeType===1?range.commonAncestorContainer:range.commonAncestorContainer.parentElement)?.closest('.ps-math');
 if(math)return '$'+math.dataset.tex+'$';
 if(!frag.querySelector('.ps-math'))return range.toString();
 for(const v of frag.querySelectorAll('.ps-math'))v.replaceWith((v.classList.contains('ps-display')?'$$':'$')+v.dataset.tex+(v.classList.contains('ps-display')?'$$':'$'));
 for(const br of frag.querySelectorAll('br,p,li,h1,h2,h3,h4,tr'))br.after('\n');
 return frag.textContent
}
function offset(body,range,original){
 const fragment=selected(range);
 if(!fragment)return;
 const before=range.cloneRange();before.selectNodeContents(body);before.setEnd(range.startContainer,range.startOffset);
 let a=before.toString().length;
 if(original.slice(a,a+fragment.length)!==fragment){
  const locations=[];let p=original.indexOf(fragment);
  while(p>=0){locations.push(p);p=original.indexOf(fragment,p+fragment.length)}
  if(!locations.length)return;
  a=locations.reduce((prev,x)=>Math.abs(x-a)<Math.abs(prev-a)?x:prev)
 }
 return [a,a+fragment.length]
}
// Known legacy notation is converted only on equation rows or explicitly identified numbered lines.
const sub='₀₁₂₃₄₅₆₇₈₉ᵢⱼₖₕ₌',sup='⁰¹²³⁴⁵⁶⁷⁸⁹ⁿᵏ';
function symbols(s){
 return s.replace(/→Z([₁₂₃])Z([₁₂₃])/g,'\\overrightarrow{Z$1 Z$2}')
 .replace(/([AX])track/g,'$1_{\\mathrm{track}}').replace(/Sε/g,'S_{ε}')
 .replace(/d∥/g,'d_{\\parallel}').replace(/ᾱ/g,'\\bar{α}').replace(/dh/g,'\\mathit{dh}')
 .replace(/Σ\(i=1至5\)/g,'\\sum_{i=1}^{5}').replace(/Σ/g,'\\sum ')
 .replace(/p_other/g,'p_{\\mathrm{other}}').replace(/p̂/g,'\\hat{p}').replace(/Â/g,'\\hat{A}')
 .replace(/(森林|地形|经营|天然)([,|]h)?/g,(_,x,b)=>'_{\\text{'+x+'}'+(b||'')+'}')
 .replace(/([₀-₉ᵢⱼₖₕ₌]+)/gu,(_,v)=>'_{'+Array.from(v,c=>'0123456789ijkh='[sub.indexOf(c)]).join('')+'}')
 .replace(/([⁰¹²³⁴⁵⁶⁷⁸⁹ⁿᵏ]+)/gu,(_,v)=>'^{'+Array.from(v,c=>'0123456789nk'[sup.indexOf(c)]).join('')+'}')
 .replace(/(atan2|mean|Cov|Var)/g,'\\operatorname{$1}').replace(/(sin|cos|tan)(?![a-z0-9])/g,'\\$1 ')
 .replace(/(UA|PA)/g,'\\mathrm{$1}').replace(/F1\b/g,'F_1')
 .replace(/√\(([^()]*)\)/g,'\\sqrt{$1}').replace(/√n/g,'\\sqrt{n}').replace(/½/g,'\\tfrac{1}{2}')
 .replace(/·/g,'\\cdot ').replace(/÷/g,'\\div ').replace(/−/g,'-')
 .replace(/(平均高差|对边|邻边|斜边|单位向量|位置向量|时预测偏差为)/g,'\\text{$1}')
 .replace(/；/g,';\\quad ').replace(/，/g,',\\quad ').replace(/：/g,':\\quad ')
}
function fractions(s){
 let depth=0;
 for(let i=0;i<s.length;i++){
  const c=s[i];
  if('(['.includes(c))depth++;
  else if(')]'.includes(c))depth--;
  else if(!depth&&'+−=≈；，'.includes(c))return fractions(s.slice(0,i))+c+fractions(s.slice(i+1));
 }
 depth=0;
 for(let i=0;i<s.length;i++){
  const c=s[i];if('(['.includes(c))depth++;else if(')]'.includes(c))depth--;
  else if(!depth&&c==='/'){
   const trim=x=>{const y=x.trim();return /^\([^()]*\)$/.test(y)?y.slice(1,-1):y};
   return '\\frac{'+fractions(trim(s.slice(0,i)))+'}{'+fractions(trim(s.slice(i+1)))+'}'
  }
 }
 return s.replace(/\(([^()]+\/[^()]+)\)/g,(_,v)=>'('+fractions(v)+')')
}
function legacy(s){
 if(s.includes('\\'))return s;
 if(!/[=≈≠]/.test(s))return '';
 if(/[^\s一-鿿a-zA-Z0-9₀-₉ᵢⱼₖₕ₌⁰¹²³⁴⁵⁶⁷⁸⁹ⁿᵏα-ωΑ-Ω·,;|(){}+\-=÷×−√½→∥̂̄Â≈≠，；：/._[\]]/u.test(s))return '';
 if(/[\u4e00-\u9fff]{6,}/.test(s))return '';
 return symbols(fractions(s))
}
function proof(el){
 const s=el.textContent.trim();if(!s)return;
 const m=delimited(s,0);
 if(m)return m.end===s.length?equation(el,s):render(el,s,true);
 const latex=legacy(s);
 if(latex){el.innerHTML=tex(latex,true,s);mark(el,s)}
 else if(mdoc.test(s))render(el,s,true)
}
function recoverTerms(el,markers){
 for(const token of markers){
  const key=token.textContent;
  const aliases=key==='ε'?['ϵ','ε']:[key];
  const found=[...el.querySelectorAll('.katex-html .mord,.katex-html .mop')].find(n=>!n.closest('[data-term]')&&aliases.includes(n.textContent));
  if(!found)continue;
  for(const attr of token.attributes)if(attr.name!=='class')found.setAttribute(attr.name,attr.value);
  found.classList.add(...token.classList);
  found.closest('.katex-html')?.removeAttribute('aria-hidden')
 }
}
function article(el){
 const s=el.textContent;
 if(!s||el.querySelector('.ps-math,button'))return;
 const markers=[...el.querySelectorAll('[data-term]')].map(n=>n.cloneNode(true));
 // Do not rebuild the surrounding reference runs: their event targets must survive.
 const numbered=s.match(/^(.+?)(?=[.。]\s*[（(](?:原文)?(?:式)?\s*\d+[^()（）]*[）)]\s*$)/);
 const inline=s.match(/(?:F1|p_other)\s*=\s*[^。]+?(?=[.。]$)/);
 const old=(numbered||inline);
 if(old&&/[=≈]/.test(old[0])){
  const code=legacy(old[0]);if(!code)return;
  const template=document.createElement('template');template.innerHTML=tex(code,true,old[0]);
  if(!template.content.querySelector('.ps-math'))return;
  const walk=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);let pos=0,n;const range=document.createRange();
  while((n=walk.nextNode())){
   const end=pos+n.length;
   if(old.index>=pos&&old.index<end)range.setStart(n,old.index-pos);
   if(old.index+old[0].length<=end){range.setEnd(n,old.index+old[0].length-pos);break}
   pos=end
  }
  range.deleteContents();range.insertNode(template.content);
  for(const blank of el.querySelectorAll('[data-term]'))if(!blank.textContent)blank.remove();
  if(numbered){
   const eq=el.querySelector('.ps-math'),number=document.createElement('span');number.className='ps-eq-label';
   while(eq.nextSibling)number.append(eq.nextSibling);
   if(number.firstChild?.nodeType===3)number.firstChild.data=number.firstChild.data.replace(/^[.。]\s*/,'');
   el.classList.add('ps-numbered');el.replaceChildren(eq,number)
  }else {
   const math=el.querySelector('.ps-math');math.classList.remove('ps-display');math.classList.add('ps-embedded')
  }
  recoverTerms(el,markers);mark(el,s);
 }else if(mdoc.test(s)&&/[$\\]|\*\*|\x60|~~|\]\(|^#+\s/.test(s)){
  if(!el.querySelector('sup,a,strong,button')){
   render(el,s,true);
   if(typeof window.paperDecorate==='function')window.paperDecorate(el);
   recoverTerms(el,markers)
  }else{
   const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT),parts=[];
   while(walker.nextNode())if(!walker.currentNode.parentElement.closest('a,sup,button,.ps-term')&&mdoc.test(walker.currentNode.nodeValue))parts.push(walker.currentNode);
   for(const n of parts){const t=document.createElement('span');render(t,n.nodeValue,true);n.replaceWith(t)}
   mark(el,s)
  }
 }
}
const previewTimers=new WeakMap();
function notePreview(n){
 if(n.id==="nbBody"&&n.closest(".note-page"))return;
 const section=n.parentElement;
 let preview=section.querySelector('.ps-note-preview');
 if(!preview){preview=document.createElement('div');preview.className='ps-note-preview';preview.setAttribute('aria-label','笔记排版预览');n.after(preview)}
 preview.hidden=!mdoc.test(n.value);
 if(!preview.hidden)render(preview,n.value)
}
document.addEventListener('input',e=>{
 const n=e.target;if(!n.matches('#nbBody,#termPanel textarea.notebox'))return;
 clearTimeout(previewTimers.get(n));previewTimers.set(n,setTimeout(()=>notePreview(n),175))
});
const categories='.dp-math,.dp-body,.dp-insert,.notecard>p,#answer,.c-lead,.c-narr,.c-step-desc,.c-screen-lines li,.c-paper-en,.c-paper-zh,.c-source>p,.ps-snippet>p,.ps-tip>p,.ps-cross-term>p,.ps-vars p,.ps-lab>p,.syn-lead,.syn-limit,.peek-en,.peektext,.peek-note>p,.guide-copy p,.ps-panel>p:not([data-dp]),.ps-panel details>p:not([data-dp]),.ps-claims>p,#nbBody,#termPanel textarea.notebox,#rows article>p,#rows .actions section>p';
function paint(n){
 if(!n.isConnected||n.closest('code,pre,.ps-math,.ps-doc,.ps-note-preview')||source.has(n))return;
 if(n.matches('textarea')){if(n.value)notePreview(n);return}
 if(n.matches('.dp-math'))return proof(n);
 if(n.matches('.ps-snippet>p,.c-paper-en,.c-paper-zh,.c-source>p,.peek-en,.peektext'))return article(n);
 if(n.matches('.dp-body')&&n.children.length){
  for(const part of [...n.childNodes])if(part.nodeType===3&&mdoc.test(part.data)){const s=document.createElement('span');render(s,part.data,true);part.replaceWith(s)}
  return
 }
 if(n.children.length||!mdoc.test(n.textContent))return;
 render(n,n.textContent,n.matches('.dp-body,.dp-insert,.ps-tip>p,.c-lead,.c-step-desc'))
}
function init(){
 const articleNodes=document.querySelectorAll('main .pair .english,main .pair .chinese,main .captionpair .english,main .captionpair .chinese,main figcaption .english,main figcaption .chinese,main table :is(th,td)');
 for(const el of articleNodes)article(el);
 for(const el of document.querySelectorAll(categories))paint(el);
 const observer=new MutationObserver(records=>{
  const items=new Set();
  for(const r of records){
   const parent=r.target;
   if(parent.nodeType!==1||parent.closest('.ps-math,.ps-note-preview'))continue;
   if(parent.matches(categories)&&!parent.children.length&&(!source.has(parent)||source.get(parent)!==parent.textContent)){
    source.delete(parent);parent.classList.remove('ps-doc');items.add(parent)
   }
   for(const n of r.addedNodes)if(n.nodeType===1&&!n.closest('.ps-math,.ps-doc')){
    if(n.matches(categories))items.add(n);
    for(const child of n.querySelectorAll(categories))items.add(child)
   }
  }
  for(const n of items)paint(n)
 });
 observer.observe(document.body,{childList:true,subtree:true})
}
const copy=document.createElement('button');copy.type='button';copy.className='ps-copy-tex';copy.textContent='复制 LaTeX';copy.hidden=true;
let pending='';
function hide(){copy.hidden=true;pending=''}
document.addEventListener('contextmenu',e=>{
 const m=e.target.closest('.ps-math');if(!m||getSelection()?.toString())return;
 e.preventDefault();e.stopImmediatePropagation();pending=m.dataset.tex;
 (m.closest('dialog[open]')||document.body).append(copy);copy.hidden=false;
 copy.style.left=Math.max(6,Math.min(innerWidth-copy.offsetWidth-8,e.clientX))+'px';
 copy.style.top=Math.max(6,Math.min(innerHeight-copy.offsetHeight-8,e.clientY))+'px';
 copy.focus({preventScroll:true})
},true);
copy.onclick=async()=>{const v=pending;hide();try{await navigator.clipboard.writeText(v);window.study?.toast('已复制 LaTeX')}catch{prompt('复制 LaTeX',v)}};
document.addEventListener('pointerdown',e=>{if(e.target!==copy)hide()},true);
document.addEventListener('scroll',hide,true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!copy.hidden){hide();e.stopImmediatePropagation();e.preventDefault()}},true);
document.addEventListener('copy',e=>{
 const s=getSelection();if(!s?.rangeCount||s.isCollapsed||e.target.closest?.('input,textarea'))return;
 const r=s.getRangeAt(0);if(!r.cloneContents().querySelector('.ps-math')&&!s.anchorNode.parentElement?.closest('.ps-math'))return;
 e.clipboardData.setData('text/plain',selected(r));e.preventDefault()
});
window.PaperTypeset={render,equation,selected,offset,raw,legacy};
if(document.readyState==='loading')addEventListener('DOMContentLoaded',()=>queueMicrotask(init));else init()
})();
