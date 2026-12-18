'use strict';
// All mutations stay behind the desk's settings-only bridge.
window.mountStorageAudit=(body,{call,make,note,line,group,act,say})=>{
 const panel=group(body),title=line(panel);make('strong',title,'空间管理');
 const api=(cmd,args={})=>call('storage','optimize',{cmd,...args});
 const policy=make('label',panel,'','pref-line pref-switch');make('span',policy,'始终保留PDF原件');
 const keep=make('input',policy);keep.type='checkbox';keep.disabled=true;
 note('新导入的非秘PDF仅在通过本地检查且节省明显时优化。不调用AI。原件至少保留30天，之后仍需确认才会清理。',panel);
 const summary=make('div',panel,'','pref-hint');summary.setAttribute('role','status');
 const bar=make('progress',panel);bar.hidden=true;bar.style.cssText='width:100%;height:4px;accent-color:var(--accent)';
 const actions=line(panel,'pref-actions'),rows=make('div',panel);let timer,seq=0;
 const fmt=n=>n>=1048576?(n/1048576).toFixed(1)+' MiB':Math.ceil(n/1024)+' KiB';
 async function update(cmd='status',args={}){
  const ticket=++seq;clearTimeout(timer);const d=await api(cmd,args);if(ticket!==seq||!panel.isConnected)return;
  keep.disabled=false;keep.checked=!!d.keep_original;actions.replaceChildren();rows.replaceChildren();bar.hidden=true;
  const busy=['scanning','running','stopping'].includes(d.state),info=[d.message||'',d.pending?'后台待优化 '+d.pending+' 项':''].filter(Boolean);
  if(busy){bar.hidden=false;bar.max=d.total||1;if(d.total)bar.value=d.done;else bar.removeAttribute('value');info.push(d.done+' / '+d.total);act(actions,'停止',()=>update('cancel'))}
  else{
   act(actions,'分析可节省空间',()=>update('scan'));
   if(d.state==='ready'&&d.token&&d.changes.length){
    info.push('预计节省 '+fmt(d.savings)+'（原件暂存期不计）');
    act(actions,'整理选中项',async()=>{
      const ids=[...rows.querySelectorAll('input:checked')].map(e=>e.value);
      if(!ids.length)throw Error('请先选中待整理资料。');
      if(confirm('整理选中的 '+ids.length+' 项？仅处理资料库副本，不修改外部来源。原件至少保留30天。'))await update('run',{token:d.token,papers:ids,confirm:true})
    },'pref-main')
   }
  }
  summary.textContent=info.join(' · ')||'原有资料只在你确认后整理。';
  if(d.changes.length&&!busy){const results=make('details',rows);make('summary',results,'检查结果 · '+d.changes.length);results.open=d.state==='ready';
   const list=make('div',results);list.style.cssText='max-height:210px;overflow:auto';
   for(const v of d.changes){const l=make('label',list,'','pref-line');if(d.state==='ready'&&v.savings>0){const c=make('input',l);c.type='checkbox';c.checked=true;c.value=v.id}make('span',l,v.name);make('small',l,(v.savings?fmt(v.savings)+' · ':'')+v.reason)}
  }
  if(d.retained.length){const details=make('details',rows),expired=d.retained.filter(v=>v.expired).length;details.open=expired>0;make('summary',details,'保留原件 · '+d.retained.length+(expired?'（'+expired+'项可清理）':''));
   for(const v of d.retained){const item=make('div',details,'','pref-group');make('strong',item,v.name);make('small',item,'保留 '+fmt(v.size)+' · '+(v.expired?'保留期已满':v.until?'至少保留至 '+new Date(1000*v.until).toLocaleDateString():'可恢复')+' · 优化后减少 '+fmt(v.saved));const ops=line(item,'pref-actions');
    act(ops,'恢复原件',async()=>{if(confirm('恢复「'+v.name+'」的原始PDF？不影响阅读记录。'))await update('restore',{paper:v.id,sha:v.sha,confirm:true})});
    if(v.expired)act(ops,'清理原件',async()=>{if(confirm('永久清理「'+v.name+'」保留的原始字节？仅保留优化副本。此操作不能撤销，原始来源文件不受影响。'))await update('purge',{paper:v.id,sha:v.sha,confirm:true})},'pref-danger')
   }
  }
  if(busy||d.pending)timer=setTimeout(()=>{if(panel.isConnected)update().catch(e=>say(e.message,true))},900);
 }
 keep.onchange=async()=>{const v=keep.checked;keep.disabled=true;try{await update('preferences',{keep_original:v})}catch(e){keep.checked=!v;keep.disabled=false;say(e.message,true)}};
 update().catch(e=>{if(panel.isConnected)say(e.message,true)})
};
