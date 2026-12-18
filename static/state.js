const PS=(()=>{
'use strict';
const paper=PAPER.id,prefix='paperstudio.'+paper+'.',host=!!SESSION.managed, cache=new Map(),pending=new Map();
const api=async(op,d={})=>{const r=await fetch('/api/'+op,{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify({paper,...d}),keepalive:JSON.stringify(d).length<14000});const v=await r.json();if(!r.ok)throw Error(v.error||'服务不可用');return v};
const key=(k,i)=>k+':'+i;
const local=(name,f)=>{try{return JSON.parse(localStorage.getItem(name))??f}catch{return f}};
const saved=local(prefix+'v2.records',[]);
for(const x of host?SESSION.records:saved)cache.set(key(x.kind,x.id),x);
const all=k=>[...cache.values()].filter(x=>!x.deleted&&x.kind===k);
const get=(k,id,f)=>{const r=cache.get(key(k,id));return !r||r.deleted?f:r.value};
const notice=s=>window.study?.toast(s);
let channel;try{channel=new BroadcastChannel(prefix+'changes')}catch{}
const commit=(kind,id,value,deleted=false)=>{
 const k=key(kind,id),prev=cache.get(k),row={kind,id,value:structuredClone(value),deleted,rev:prev?.rev||0,paper,time:Date.now()};
 if(prev&&prev.deleted===deleted&&JSON.stringify(prev.value)===JSON.stringify(value))return pending.get(k)||Promise.resolve(prev);
 cache.set(k,row);
 if(!host){
  const rows=local(prefix+'v2.records',[]);let old=rows.find(x=>x.kind===kind&&x.id===id);
  if(old&&old.rev!==row.rev&&kind==='note'&&!deleted&&old.value.body!==value.body){row.id=crypto.randomUUID();row.value.id=row.id;cache.set(k,old);cache.set(key(kind,row.id),row);notice('已保留不同版本的笔记')}
  row.rev++;localStorage.setItem(prefix+'v2.records',JSON.stringify(rows.filter(x=>x.kind!==kind||x.id!==row.id).concat(row)));return Promise.resolve(row)
 }
 const send=async prior=>{
  if(prior?.rev&&prior.id===id)row.rev=prior.rev;
  const r=await api('save',row);
  if(r.conflict){notice('另一个窗口已修改，已保留原记录。请在笔记库查看。');if(r.kept){cache.set(key(kind,r.id),r);if(r.current)cache.set(k,r.current);}else if(r.current)cache.set(k,r.current)}
  else if(cache.get(k)===row)cache.set(k,r);
  if(r.backup_error)notice('记录已保存，自动备份失败，请检查磁盘');
  if(kind==='note'&&!deleted&&!r.conflict)notice('笔记已保存到本机');
  channel?.postMessage({kind,id});return r
 };
 const next=(pending.get(k)||Promise.resolve()).then(send).catch(e=>{notice('保存失败，已保留在本页，请导出备份。'+e.message);return null});
 pending.set(k,next);next.then(()=>{if(pending.get(k)===next)pending.delete(k)});return next
};
function read(k,f){
 const name=k.slice(prefix.length);
 if(!host)return local(k,f);
 if(name==='reader.last'&&SESSION.reading?.html)return SESSION.reading.html;
 if(name==='course.v1'&&SESSION.reading?.course){const pos=SESSION.reading.course;return {...(get('course',name,{})||{}),page:Number(pos.anchor.slice(6)),step:pos.step,last:true,expanded:pos.expanded}}
 if(name==='notes.v1')return all('note').map(r=>r.value);
 if(name==='drafts.v1')return Object.fromEntries(all('draft').map(r=>[r.id,r.value]));
 return get(name==='reader.last'?'last':name==='course.v1'?'course':'prefs',name,f)
}
function write(k,v){
 const name=k.slice(prefix.length);
 if(!host){localStorage.setItem(k,JSON.stringify(v));return true}
 if(name==='notes.v1'||name==='drafts.v1'){
  const kind=name==='notes.v1'?'note':'draft',items=kind==='note'?v.map(x=>[x.id,x]):Object.entries(v);
  const ids=new Set(items.map(x=>x[0]));
  for(const [id,x] of items)commit(kind,id,x);
  if(kind==='draft')for(const r of all(kind))if(!ids.has(r.id)&&r.id===window.study?.ctx?.id)commit(kind,r.id,r.value,true);
 }else if(name==='course.v1'){
  const pos={anchor:'slide-'+v.page,step:v.step||0,expanded:!!v.expanded,library:SESSION.library,source:SESSION.fingerprint,time:Date.now()};
  if(SESSION.reading)SESSION.reading.course=pos;
  if(parent!==window&&parent.ReadingState36)parent.ReadingState36.save(paper,'course',pos);
  else if(SESSION.library)api('reading-state',{action:'save',library:SESSION.library,source:SESSION.fingerprint,format:'course',position:pos,time:pos.time}).catch(()=>{});
  commit('course',name,v)
 }else commit(name==='reader.last'?'last':name==='course.v1'?'course':'prefs',name,v);
 return true
}
async function refresh(){
 if(!host||pending.size)return;
 const v=await api('state');if(v.secret!==SESSION.secret){location.reload();return}
 let changed=false;
 for(const r of v.records){const k=key(r.kind,r.id);if(pending.has(k)||cache.get(k)?.rev===r.rev)continue;
 if(r.kind==='note'&&document.querySelector('#nbBody')&&document.querySelector('[data-do=cancelEdit]'))continue;
 cache.set(k,r);changed=true}
 if(changed)window.study?.update()
}
if(host){
 let invalid=false,refreshing=false;
 const check=async()=>{if(!invalid||pending.size||document.hidden||refreshing)return;invalid=false;refreshing=true;try{await refresh()}catch{invalid=true}finally{refreshing=false;if(invalid&&!document.hidden)setTimeout(check,2000)}};
 if(channel)channel.onmessage=e=>{if(e.data?.privacy){location.reload();return}invalid=true;check()};
 document.addEventListener('visibilitychange',check);addEventListener('focus',check);
 setInterval(()=>{if(!document.hidden&&document.body?.offsetWidth){invalid=true;check()}},60000);
 window.flushReader36=()=>Promise.all([...pending.values()]).then(results=>{if(results.some(x=>x===null))throw Error('仍有未保存的阅读记录')})
}
const legacy=['reader.theme','reader.last','reader.book','reader.mode','reader.size','course.v1','drafts.v1','notes.v1'];
function exportAll(){
 const data={format:'paperstudio-2',paper,secret:!!SESSION.secret,doi:PAPER.doi,records:[...cache.values()],legacy:Object.fromEntries(legacy.map(k=>[k,read(prefix+k,null)]))};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.download=paper+'-研读记录.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000)
}
async function importPack(pack){
 if(pack.secret&&!SESSION.secret)throw Error('请先将目标文章设为秘文');if(pack.paper!==paper||pack.doi&&PAPER.doi&&pack.doi!==PAPER.doi)throw Error('论文不一致');
 for(const r of pack.records||[]){
 if(r.deleted||!['term','personal','topic','highlight','bookmark','prefs','course','last','note','draft'].includes(r.kind))continue;
 if(r.kind==='note'&&(!Array.isArray(r.value.tags)||!Array.isArray(r.value.refs)||!document.getElementById(r.value.anchor)))throw Error('定位失效');
 if(!cache.has(key(r.kind,r.id)))await commit(r.kind,r.id,r.value)
 }
 for(const k of legacy){let v=pack.legacy?.[k];if(v==null)continue;
 if(k==='notes.v1'){const existing=read(prefix+k,[]);for(let n of v){if(typeof n.body!=='string'||!Array.isArray(n.tags)||!Array.isArray(n.refs)||!document.getElementById(n.anchor))throw Error('无效笔记');let old=existing.find(x=>x.id===n.id);if(!old)existing.push(n);else if(old.body!==n.body)existing.push({...n,id:crypto.randomUUID()})}v=existing}
 else if(k==='drafts.v1')v={...v,...read(prefix+k,{})};
 else if(k==='reader.book')v=[...new Set([...v,...read(prefix+k,[])])];
 else if(read(prefix+k,null)!=null)continue;
 write(prefix+k,v)}
 await Promise.all(pending.values())
}
if(host&&!SESSION.secret&&!get('migration','v1',false)){
 const legacyData=Object.fromEntries(legacy.map(k=>[k,local(prefix+k,null)]));
 if(Object.values(legacyData).some(x=>x!=null))addEventListener('load',async()=>{await importPack({paper,legacy:legacyData});await commit('migration','v1',true);location.reload()})
}
return {api,commit,get,all,read,write,export:exportAll,importPack,refresh,host,remove(id){const n=cache.get(key('note',id));if(n)commit('note',id,n.value,true)}}
})();
