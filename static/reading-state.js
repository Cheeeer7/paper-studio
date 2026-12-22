/* Per-library positions. Documents report their cursor, never a document body or key. */
(()=>{'use strict';
 const explicit=new Set(['ps.layout','ps.motion','ps.fx36','ps.defaultMode','ps.story_map','ps.spread','paper-studio.reading.3','paperstudio.appearance.1']);
 const accepted=key=>explicit.has(key)||/^(ps32\.split\.[a-z0-9._-]{1,72}|ps\.dir\.[0-9a-f]{32}|paperstudio\.deskmode\.[a-z0-9_-]{1,80})$/.test(key);
 const sources=new Map(),positions=new Map(),pending=new Map(),failed=new Map(),prefs=new Map(),openTimes=new Map();
 let library='',startup,channel,closing=false,draining=false,lastSaved=0,snapshotTimer,queuedOffline=false;
 function stamp(){return lastSaved=Math.max(Date.now(),lastSaved+1)}
 const keyOf=x=>x.action==='pref'?'pref:'+x.name:[x.kind,x.paper,x.format].join(':');
 const api=async d=>{const r=await fetch('/api/reading-state',{method:'POST',headers:{'X-Studio':'2','Content-Type':'application/json'},body:JSON.stringify(d),keepalive:true});const v=await r.json();if(!r.ok)throw Error(v.error||'未能保存位置');return v};
 function bind(rows){for(const p of rows||[]){
  if(!p.source_sha256)continue;
  const before=sources.get(p.id);if(before&&before!==p.source_sha256)positions.delete(p.id);
  sources.set(p.id,p.source_sha256);
  if(library&&!before&&!p.secret)legacy(p.id,p.source_sha256)
 }}
 function legacy(id,source){
  if(get(id,'html'))return;
  try{
   const owner=localStorage.getItem('ps.active-library.36');if(owner&&owner!==library)return;
   const k='paperstudio.deskpos.'+id,pos=JSON.parse(localStorage.getItem(k));
   if(pos?.anchor&&!pos.anchor.startsWith('page=')){
    save(id,'html',{...pos,time:1},'paper',source).then(ok=>{if(ok!==false)localStorage.removeItem(k)})
   }
  }catch{}
 }
 function receive(x){
  if(x.library!==library)return;
  if(x.action==='pref'){prefs.set(x.name,x.value);return}
  if(x.action==='open'){
   const key=[x.kind,x.paper,x.source].join(':');
   if(x.time>(openTimes.get(key)||0))openTimes.set(key,x.time);
   return
  }
  if(x.kind!=='paper'||sources.has(x.paper)&&sources.get(x.paper)!==x.source)return;
  let rows=positions.get(x.paper);if(!rows)positions.set(x.paper,rows={});
  if(x.time>(rows[x.format]?.time||0)){
   rows[x.format]={...x.position,time:x.time,source:x.source,format:x.format};
   if(x.format!=='course')window.dispatchEvent(new CustomEvent('paper-position-changed',{detail:x.paper}))
  }
 }
 function notice(text){window.dispatchEvent(new CustomEvent('reading-save-warning',{detail:text}));const n=document.getElementById('toast');if(n&&!n.textContent){n.textContent=text;n.hidden=false;setTimeout(()=>{if(n.textContent===text){n.textContent='';n.hidden=true}},5000)}}
 function queue(data){
  const key=keyOf(data);failed.delete(key);
  const prior=pending.get(key)||Promise.resolve();
  const send=prior.catch(()=>{}).then(async()=>{
   if(!data.library)await init();data.library=data.library||library;
   if(!data.library||data.library!==library)throw Error('资料库已切换');
   if(data.action==='save'&&!data.source)data.source=sources.get(data.paper);
   const result=await api(data);
   if(result.queued){queuedOffline=true;notice('资料盘暂不可用，位置已在本机加密暂存。');return}
   if(result.position)receive({...data,position:result.position,time:result.position.time});
   if(!result.saved)return;
   if(data.action==='open'){try{channel?.postMessage(data)}catch{}return}
   if(data.action==='pref'||data.kind!=='paper')return;
   try{channel?.postMessage({...data,position:{...data.position,title:''}})}catch{}
  }).catch(e=>{if(pending.get(key)===send)failed.set(key,data);if(!closing)notice('位置尚未写入，将自动重试。');return false});
  pending.set(key,send);send.then(()=>{if(pending.get(key)===send)pending.delete(key)});return send
 }
 function save(id,format,value,kind='paper',source=''){
  if(!id||!value?.anchor)return Promise.resolve(false);
  const position={};for(const k of ['anchor','offset','percent','title','step','expanded','zoom','fit','rotation','spread','fraction','x'])if(value[k]!=null)position[k]=value[k];
  const row={action:'save',library:value.library||library,kind,paper:id,source:source||value.source||sources.get(id),format,position,time:value.time||stamp()};
  if(row.library&&library&&row.library!==library)return Promise.resolve(false);
  if(row.source&&kind==='paper'&&!sources.has(id))sources.set(id,row.source);
  const old=kind==='paper'?get(id,format):null;
  if(old&&Object.keys(position).every(k=>old[k]===position[k]))return Promise.resolve(true);
  if(row.library)receive(row);return queue(row)
 }
 function get(id,fmt){const row=positions.get(id)?.[fmt];return row&&(!sources.has(id)||sources.get(id)===row.source)?row:null}
 function lastOpen(item,kind='paper'){
  if(!item)return 0;
  const source=kind==='paper'?item.source_sha256||sources.get(item.id):item.sha||item.sha256;
  return openTimes.get([kind,item.id,source].join(':'))||0
 }
 function opened(id,kind='paper',source=''){
  if(kind==='paper')source=sources.get(id)||source;
  if(!id||!source)return;
  const row={action:'open',library,kind,paper:id,source,time:stamp()};
  receive(row);return queue(row)
 }
 addEventListener('studio-doc-opened',({detail:x})=>opened(x.id,x.kind,x.source));
 function pref(name,value){if(arguments.length===1)return prefs.get(name);if(name!=='compare'&&!accepted(name))return;
  if(prefs.get(name)===value)return;prefs.set(name,value);return queue({action:'pref',name,value,library,time:stamp()})}
 function snapshot(){
  if(!library)return;
  try{
   const keys=new Set([...explicit,...prefs.keys()]);for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k&&accepted(k))keys.add(k)}
   for(const k of keys){if(!accepted(k))continue;const v=localStorage.getItem(k);if(v!=null&&v.length<=4096)pref(k,v)}
  }catch{}
 }
 function observe(){clearTimeout(snapshotTimer);snapshotTimer=setTimeout(snapshot,350)}
 async function init(){
  if(startup)return startup;
  return startup=api({action:'list'}).then(async data=>{
   library=data.library;
   for(const row of data.opened||[])receive({...row,action:'open',library});
   for(const [id,rows] of Object.entries(data.positions||{})){
    const source=Object.values(rows)[0]?.source;if(!sources.has(id))sources.set(id,source);
    for(const [fmt,v] of Object.entries(rows))receive({library,kind:'paper',paper:id,format:fmt,position:v,time:v.time,source:v.source});
   }
   if(!channel&&typeof BroadcastChannel==='function'){channel=new BroadcastChannel('reading-position-36.'+library);channel.onmessage=e=>receive(e.data)}
   if(!data.offline){
    const previous=localStorage.getItem('ps.active-library.36');
    await window.PaperAppearance?.restorePreferences?.(data.prefs?.['paperstudio.appearance.1']);
    for(const [k,v] of Object.entries(data.prefs||{})){
     prefs.set(k,v);if(!accepted(k)||typeof v!=='string')continue;
     // A live browser's newer in-session changes win. On reinstall restore missing keys.
     if(localStorage.getItem(k)==null||previous!==library&&k!=='paperstudio.appearance.1'){
      localStorage.setItem(k,v);
      if(k==='paper-studio.reading.3')try{window.PaperLayout?.update(JSON.parse(v),false)}catch{}
      if(k==='ps.motion')document.documentElement.dataset.motion=v;
      if(k==='ps.fx36')document.documentElement.dataset.fx=v
     }
    }
    // Legacy desktop cursors have no timestamp; use them only when no database marker exists.
    if(!previous||previous===library)for(const [id,source] of sources)legacy(id,source);
    localStorage.setItem('ps.active-library.36',library);window.dispatchEvent(new CustomEvent('reading-preferences-ready'));snapshot()
   }
   return data
  }).catch(e=>{startup=null;throw e})
 }
 function capture(){
  const jobs=[];
  for(const frame of document.querySelectorAll('iframe')){
   if(!frame.isConnected||!frame.getClientRects().length)continue;
   try{const w=frame.contentWindow;if(w.location.origin!==location.origin)continue;
    if(w.captureReading36)w.captureReading36();else w.PaperDocs?.flush?.();
    if(w.flushReader36)jobs.push(w.flushReader36())
   }catch{}
  }
  snapshot();return Promise.all(jobs)
 }
 async function flush(){
  closing=true;
  try{
   await capture();await new Promise(r=>setTimeout(r,0));
   for(const d of [...failed.values()])queue(d);
   while(pending.size)await Promise.all([...pending.values()]);
   if(failed.size)throw Error('阅读位置尚未写入。请连接资料盘后重试。');
   return true
  }finally{closing=false}
 }
 async function replay(){
  if(draining||!library||document.hidden)return;
  draining=true;
  try{for(const d of [...failed.values()])queue(d);const r=await api({action:'replay'});queuedOffline=!!r.pending}catch{}finally{draining=false}
 }
 window.ReadingState36={init,bind,get,save,opened,lastOpen,pref,flush,capture,replay,get library(){return library}};
 for(const name of ['change','input','pointerup','keyup'])document.addEventListener(name,observe,{passive:true,capture:true});
 addEventListener('storage',e=>{if(e.key&&accepted(e.key))observe()});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)capture();else if(failed.size||queuedOffline)replay()});
 addEventListener('online',replay);addEventListener('pagehide',capture);
 let retry;function heartbeat(){clearTimeout(retry);retry=setTimeout(()=>{if(failed.size||queuedOffline)replay();heartbeat()},15000)}heartbeat()
})();
