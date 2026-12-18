// One expandable diagram per guide. The same diagram may be opened beside any of its passages.
(()=>{
  const guides=PAPER.guides||[],units=Array.from(document.querySelectorAll('main .pair'));
  if(!guides.length)return;
  const at=new Map(units.map((u,i)=>[u.id,i])),el=(name,cls='',t='')=>{let n=document.createElement(name);if(cls)n.className=cls;n.textContent=t;return n};
  const link=k=>{let n=el('button','textbtn',document.getElementById(k)?.querySelector('.idline span,summary b,h3,.legend')?.textContent||k);n.type='button';n.dataset.peek=k;return n};
  const ctl=(name,cls='')=>{let n=el('button',cls,name);n.type='button';return n};
  const valid=guides.filter(g=>at.has(g.start)).sort((a,b)=>at.get(a.start)-at.get(b.start));
  const groups=new Map(),feature=new Map(valid.filter(g=>at.has(g.feature)).map(g=>[g.feature,g]));let i=-1;
  function draw(g,host){
    let pairs=Array.isArray(g.body)?g.body:[],layers=g.layers?.filter(l=>typeof l.src==='string'&&(l.src.startsWith('data:image/')||/^media\/[a-f0-9]{24}\.webp$/.test(l.src)))||[];
    if(g.kind==='image'&&layers.length>=2){
      let box=el('div','picture'),base=el('img','base'),over=el('img','over'),bar=el('i','bar'),l=el('span','flabel l',layers[0].label),r=el('span','flabel r'),slide=el('input');over.src=layers[0].src;over.alt=layers[0].label;slide.type='range';slide.min='0';slide.max='100';slide.value='50';slide.setAttribute('aria-label','图层分界位置');const setCut=()=>box.style.setProperty('--cut',slide.value+'%');slide.oninput=setCut;setCut();
      box.append(base,over,bar,l,r,slide);let foot=el('div','labfooter'),select=el('select');select.setAttribute('aria-label','对照图层');layers.slice(1).forEach((v,j)=>select.add(new Option(v.label,j+1)));let change=()=>{let v=layers[Number(select.value)];base.src=v.src;r.textContent=base.alt=v.label};select.onchange=change;change();foot.append(el('span','',g.caption||''),select);host.append(box,foot);return;
    }
    if(g.kind==='stages'&&g.stages?.length){
      const buttons=el('div','stagegrid'),slab=el('div','slab');let select=j=>{[...buttons.children].forEach((n,i)=>n.setAttribute('aria-pressed',j===i));slab.replaceChildren();(g.stages[j].items||[]).forEach(([k,v])=>slab.append(el('b','',k),el('span','',v)))};
      g.stages.forEach((s,j)=>{let b=ctl('');b.append(el('small','',String(j+1).padStart(2,'0')),el('strong','',s.title));b.dataset.step=j;b.onclick=()=>select(j);buttons.append(b)});select(0);host.append(buttons,slab);return;
    }
    if(g.kind==='metrics'&&g.chart?.series?.length){
      const box=el('div','studytools'),label=el('label','','指标　'),select=el('select'),plot=el('div','statplot');select.setAttribute('aria-label','逐类指标');
      g.chart.series.forEach((s,j)=>select.append(new Option(s.title,j)));label.append(select);box.append(label);const draw=()=>{let s=g.chart.series[Number(select.value)];plot.replaceChildren();s.values.forEach(([name,v])=>{if(!Number.isFinite(v))return;let row=el('div','statrow'),track=el('i'),b=el('b');b.style.width=Math.max(0,Math.min(100,v/(Number(g.chart.max)||100)*100))+'%';track.append(b);row.append(el('span','',name),track,el('em','',v.toFixed(1)+(g.chart.unit||'')));plot.append(row)})};select.onchange=draw;draw();host.append(box,plot,el('small','',g.caption||''));return;
    }
    const type=['flow','outline','contrast','classes','formula','sample','area'].includes(g.kind)?g.kind:'contrast';
    const grid=el('div','aid-grid '+type);
    for(let j=0;j<pairs.length;j++){let [k,v]=pairs[j],node=el('div','aid-node');node.append(el('span','',(type==='flow'||type==='outline'?`${String(j+1).padStart(2,'0')} · `:'')+k),el('strong','',v));grid.append(node)}
    host.append(grid);
    if(g.parts?.length){let total=g.parts.reduce((n,x)=>n+Math.max(0,Number(x.value)||0),0),bar=el('div','samplebar');if(total){for(let p of g.parts){let seg=el('i');seg.style.width=Math.max(0,Number(p.value)||0)/total*100+'%';seg.style.flex='0 0 auto';bar.append(seg)}bar.setAttribute('aria-label',g.parts.map(p=>`${p.label} ${p.value}`).join('，'));host.append(bar)}}
    if(g.estimates?.length){let box=el('div','estimate');g.estimates.forEach(([label,val])=>box.append(el('strong','',val),el('span','',label)));host.append(box)}
    if(g.caption)host.append(el('small','',g.caption));
  }
  for(let n=0;n<units.length;n++){const u=units[n];while(i+1<valid.length&&at.get(valid[i+1].start)<=n)i++;const g=feature.get(u.id)||valid[i];if(!g||g.end&&n>at.get(g.end))continue;
    const b=ctl('段解','guide-toggle');b.dataset.guide=g.start;b.title=g.title;b.setAttribute('aria-expanded','false');u.querySelector('.idline').append(b);let box;
    const hide=()=>{if(!box)return;box.hidden=true;b.setAttribute('aria-expanded','false');groups.delete(g.start)};
    const show=(pin)=>{const top=u.getBoundingClientRect().top;groups.get(g.start)?.();if(!box){box=el('section','aid');box.id='aid-'+u.id;box.setAttribute('aria-label',g.title);let head=el('header');head.append(el('span','aid-label','段落图解'),el('h3','',g.title));let body=el('div','aid-body');draw(g,body);let src=el('div','guide-sources');src.append(el('span','','原文依据'));for(let k of g.sources||[]){if(document.getElementById(k))src.append(link(k))}box.append(head,body,src);u.after(box)}box.hidden=false;b.setAttribute('aria-expanded','true');b.setAttribute('aria-controls',box.id);groups.set(g.start,hide);if(pin)window.scrollBy(0,u.getBoundingClientRect().top-top)};
    b.onclick=e=>{e.stopPropagation();box&&!box.hidden?hide():show(true)};if(feature.get(u.id)===g)show(false);
  }
})();
