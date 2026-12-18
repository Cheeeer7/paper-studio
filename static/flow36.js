'use strict';
window.Flow36=(()=>{
 let versions={},items=new Map(),mode=false,epoch=0,offlineMode=false;
 const idle=fn=>window.requestIdleCallback?requestIdleCallback(fn,{timeout:1000}):setTimeout(fn,120);
 function resetJobs(){versions={};items.clear();epoch++}
 async function events(api,preview){
  if(preview!==mode){mode=preview;resetJobs()}
  const ticket=++epoch;
  const x=await api('job-events',{versions,preview});
  if(ticket!==epoch)return {...x,items:[...items.values()]};
  if(x.reset)items.clear();for(const id of x.removed||[])items.delete(id);
  for(const item of x.items)items.set(item.pid,item);versions=x.versions;
  return {...x,items:[...items.values()].sort((a,b)=>b.changed-a.changed)}
 }
 function markShelf(){
  const shelf=document.getElementById('shelf-inner');if(!shelf?.getClientRects().length||shelf.scrollTop<1)return ()=>{};
  const first=[...shelf.querySelectorAll('.row')].find(row=>row.getBoundingClientRect().bottom>shelf.getBoundingClientRect().top);
  if(!first)return ()=>{};const start=first.getBoundingClientRect().top,top=shelf.scrollTop;
  return ()=>{if(first.isConnected&&shelf.scrollTop===top)shelf.scrollTop+=first.getBoundingClientRect().top-start}
 }
 function offline(cards,notify){
  offlineMode=true;document.documentElement.dataset.offline='1';
  const $=id=>document.getElementById(id);$('shelf-heading').textContent='书架 · 资料盘离线';$('subtitle').textContent='本机题录';$('feature').replaceChildren();
  for(const el of document.querySelectorAll('#import,#sort,#tasks,#compare,#rail-switch,#nav button:not([data-section="书架"])'))el.disabled=true;
  $('shelf').classList.add('org-collapsed');$('shelf-rail').hidden=true;
  const show=()=>{const q=$('q').value.trim().toLowerCase(),host=$('list');host.replaceChildren();let n=0;
   for(const p of cards){if(![p.title,p.en,p.authors,p.doi,p.year].join(' ').toLowerCase().includes(q))continue;
    const row=document.createElement('article');row.className='row offline-entry';const title=document.createElement('strong');title.textContent=p.title;
    const sub=document.createElement('small');sub.textContent=[p.year,p.authors,p.doi].filter(Boolean).join(' · ');row.append(title,sub);host.append(row);n++
   }$('count').textContent=n;
  };$('q').oninput=show;$('search').onsubmit=e=>{e.preventDefault();show()};show();notify('请接回资料盘后重启，当前仅可查阅本机题录。')
 }
 return {idle,events,resetJobs,markShelf,offline,get isOffline(){return offlineMode}}
})();
