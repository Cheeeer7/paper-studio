/* Only the fixed shelf is a persistent credential origin. No cookies or raw storage strings. */
const ShelfCredential=(()=>{
 'use strict';
 const origin='http://127.0.0.1:8765',onShelf=location.origin===origin;
 const dbName='paper-studio-reader.direct.v2',store='credentials',slot='api.openai.com';
 let volatile='',hasSaved=false,storageIssue=false,loading=onShelf,version=0,stamp='',touched=false;
 let queue=Promise.resolve(),channel=null;
 const changed=()=>window.dispatchEvent(new Event('shelf-credential'));
 const notify=t=>{try{channel?.postMessage({op:t})}catch{}};
 function open(){
  return new Promise((resolve,reject)=>{
   let r=indexedDB.open(dbName,1);
   r.onupgradeneeded=()=>r.result.createObjectStore(store);
   r.onerror=()=>reject(Error('无法打开浏览器密钥库。'));
   r.onblocked=()=>reject(Error('密钥库正被另一个窗口占用。'));
   r.onsuccess=()=>{r.result.onversionchange=()=>r.result.close();resolve(r.result)};
  });
 }
 async function transact(mode,fn){
  const db=await open();
  try{return await new Promise((resolve,reject)=>{
   const tx=db.transaction(store,mode),request=fn(tx.objectStore(store));
   tx.oncomplete=()=>resolve(request.result);tx.onabort=tx.onerror=()=>reject(Error('浏览器未完成密钥存储操作。'));
  })}finally{db.close()}
 }
 const record=()=>transact('readonly',s=>s.get(slot));
 function track(r){
  const next=r?.revision||'';if(next!==stamp){version++;stamp=next}
  hasSaved=!!r;storageIssue=false;
 }
 function ordered(fn){
  const next=queue.then(fn);queue=next.catch(()=>{});return next;
 }
 async function refresh(){
  if(!onShelf)return;
  return ordered(async()=>{try{track(await record())}catch{storageIssue=true}finally{loading=false;changed()}});
 }
 if(onShelf){
  try{channel=new BroadcastChannel(dbName);channel.onmessage=e=>{
   if(e.data?.op==='forget'){volatile='';version++;window.dispatchEvent(new Event('shelf-forgotten'))}refresh()
  }}catch{}
  addEventListener('focus',refresh);addEventListener('pageshow',refresh);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
 }
 const init=onShelf?refresh():Promise.resolve();
 function put(input,permanent){
  const value=String(input||'').trim();
  if(!/^[\x21-\x7e]{1,4096}$/.test(value))return Promise.reject(Error('请输入不含空格的有效Key。'));
  return ordered(async()=>{
   if(permanent){
    if(!onShelf||!globalThis.crypto?.subtle||!globalThis.indexedDB)throw Error('此地址或浏览器不支持持久保存，请使用固定书架或选择仅本次使用。');
    let bytes=new TextEncoder().encode(value);
    try{
     const wrapping=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['encrypt','decrypt']);
     const iv=crypto.getRandomValues(new Uint8Array(12));
     const ciphertext=await crypto.subtle.encrypt({name:'AES-GCM',iv},wrapping,bytes);
     const r={wrapping,ciphertext,iv,revision:crypto.randomUUID()};
     await transact('readwrite',s=>s.put(r,slot));track(r);volatile='';notify('change')
    }catch{throw Error('未保存Key：浏览器存储不可用。可重新选择“仅本次使用”。')}finally{bytes.fill(0)}
   }else{volatile=value;version++}
   touched=true;changed();
  })
 }
 function forget(){return ordered(async()=>{
  volatile='';version++;touched=true;
  if(onShelf){
   try{await transact('readwrite',s=>s.delete(slot));track(null)}catch{storageIssue=true;changed();throw Error('无法确认永久记录已删除，请清除此书架的站点数据。')}
   notify('forget')
  }
  changed();window.dispatchEvent(new Event('shelf-forgotten'))
 })}
 async function authorization(){
  await init;await queue;
  if(volatile)return 'Bearer '+volatile;
  if(!onShelf)throw Error('未填写本次使用的Key。');
  // Reload the record for each request: a stale tab must not send a forgotten or replaced key.
  let r;try{r=await record();track(r)}catch{throw Error('无法读取浏览器密钥库。')}
  if(!r){changed();throw Error('此书架没有已保存的Key。')}
  try{
   const bytes=new Uint8Array(await crypto.subtle.decrypt({name:'AES-GCM',iv:r.iv},r.wrapping,r.ciphertext));
   try{return 'Bearer '+new TextDecoder().decode(bytes)}finally{bytes.fill(0)}
  }catch{throw Error('无法解密本机记录，可在连接设置中更换或忘记Key。')}
 }
 return {origin,onShelf,init,put,forget,authorization,get status(){return {saved:hasSaved,temporary:!!volatile,ready:hasSaved||!!volatile,storageIssue,loading,version,touched}}};
})();
