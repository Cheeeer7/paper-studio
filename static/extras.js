'use strict';
window.StudioExtras={
 async show(kind,ui){
  const {body,call,make,note,line,group,field,toggle,act,say,host,native,perform,clear,close,stale}=ui;
  const labels={'selection.read':'所选文字','sidebar.show':'显示讲解','sentence.read':'当前句对','lesson.syntax':'句法分析','file.selected':'选定文件','import.preview':'预览题录','source.zotero':'主动选择的本机文献','source.ima':'主动授权的知识库'};
  const announce=()=>{for(const frame of document.querySelectorAll('#stage iframe'))frame.contentWindow?.postMessage('studio-extensions-updated',location.origin)};
  function choose(accept,fn){
   const f=document.createElement('input');f.type='file';f.accept=accept;
   f.onchange=()=>{if(f.files.length)perform(()=>fn(f.files[0]))};f.click()
  }
  async function plugins(state){
   if(stale())return;
   clear();
   const toolbar=line();make('strong',toolbar,'已安装 · '+state.items.length);
   const change=async(action,data)=>{const s=await call('extensions',action,data);await plugins(s);announce()};
   const install=act(toolbar,'从文件安装',()=>choose('.zip,.json,.psx',async f=>{
    if(f.size>262144)throw Error('扩展包不能超过256KB');
    const buf=new Uint8Array(await f.arrayBuffer());let str='';
    for(let i=0;i<buf.length;i+=4096)str+=String.fromCharCode(...buf.subarray(i,i+4096));
    const pack=btoa(str),check=await call('extensions','preview',{package:pack});
    const m=check.manifest;
    if(!confirm(m.name+' · '+m.version+'\n\n允许：'+m.permissions.map(p=>labels[p]||p).join('、')+'\n\n确认安装或升级此扩展？'))return;
    await change('install',{package:pack,confirm:check.fingerprint});say('已安装，下一次选词或导入时可用。')
   }),'pref-main','plus');install.disabled=state.safe;
   const box=group();
   for(const e of state.items){
    const row=make('div',box,'','pref-provider');
    const sw=toggle(row,e.name,e.active,value=>change('toggle',{id:e.id,value}));sw.disabled=state.safe;
    make('small',row,[e.builtin?'内置':e.version,...e.permissions.map(p=>labels[p])].join(' · '));
    if(!e.builtin){
     const bar=line(row,'pref-actions');
     if(e.active&&e.kind==='importer')act(bar,'选择题录文件',()=>choose('.'+e.recipe.format,async f=>{
      if(f.size>2000000)throw Error('请拆分为小于2MB的文件');
      const items=await StudioRecipe.run({kind:'importer',recipe:e.recipe,text:await f.text()});
      if(!items.length||JSON.stringify(items).length>1100000)throw Error('题录为空或过长，请分批导入。');
      const latest=await call('extensions','list');
      if(!latest.items.some(x=>x.id===e.id&&x.active&&x.version===e.version))throw Error('扩展已更改');
      document.getElementById('settings').close();window.openStudioImports({items,name:e.name})
     }),'pref-on');
     act(bar,'移除',()=>{if(confirm('移除此扩展？已经导入的论文不会删除。'))return change('remove',{id:e.id})},'pref-danger')
    }
   }
   const opts=group();toggle(opts,'安全模式 · 暂停全部扩展',state.safe,value=>change('safe',{value}));
   toggle(opts,'开发者模式 · 显示扩展声明',state.developer,value=>change('developer',{value}));
   if(state.developer){make('pre',body,JSON.stringify(state.items,null,2),'pref-code');note('只执行受限声明，不加载第三方JS、Python或DLL。示例位于安装目录的examples。')}
   note('来源连接器仅在你选定并确认后迁移。用户扩展无法直接访问密钥、网络、论文库或私人笔记。')
  }
  if(kind==='plugins'){
   try{await plugins(await call('extensions','list'))}catch(e){if(!stale())say(e.message,true)}
   return
  }
  make('strong',body,'本地加密副本');
  note('选择与工作资料库分开的文件夹。在另一台电脑上，用相同口令从副本取回资料。此操作不连接服务器。');
  const path=field(body,'副本位置','','本地磁盘上的独立目录');path.id='replica-path';
  if(host)act(body,'选择文件夹',()=>native('pick-folder'),'','shelf');
  const pass=field(body,'副本口令','','至少12个字符，请自行妥善保管','password');pass.autocomplete='new-password';
  const shared=toggle(body,'同时包含已获许可的共享来源',false,async()=>{});
  const bar=line(body,'pref-actions'),panel=group();
  note('仅处理非秘资料。排除原始对话、账号、密钥、插件和模型文件。丢失口令将无法恢复。',panel);
  const caption=v=>v.canceled?'已停止。再次发布可复用已校验的数据块。':'本机 '+v.local+' 篇　·　副本 '+v.remote+' 篇　·　其他资料 '+(v.materials||0)+' 份　·　版本 '+v.generation;
  const invalidate=()=>{panel.replaceChildren();panel.hidden=true};
  [path,pass,shared].forEach(n=>n.addEventListener('input',invalidate));
  act(bar,'查看副本',async()=>{
   invalidate();const options=()=>({path:path.value.trim(),password:pass.value,include_shared:shared.checked});
   const data=await call('replica','preview',options());
   panel.hidden=false;make('strong',panel,caption(data));
   const actions=line(panel,'pref-actions');
   for(const [op,title] of [['push','发布到副本'],['pull','取回到本机']]){
    const b=act(actions,title,async()=>{
     if(!confirm(title+'？原始对话和密钥不会传输。'+(shared.checked?'已选择含共享来源，请确认拥有复制权限。':'')))return;
     const stop=make('button',panel,'取消本次操作','pref-danger');stop.type='button';
     stop.onclick=()=>call('replica','cancel').then(()=>say('正在停止…')).catch(e=>say(e.message,true));
     say('正在校验并传输加密数据块…');
     try{
      const r=await call('replica',op,options());panel.replaceChildren();pass.value='';
      make('strong',panel,caption(r));note('变更 '+r.added+' 篇 · '+r.files+' 个文件 · '+r.records+' 条记录 · '+(r.bytes/1048576).toFixed(2)+' MB',panel);
      if(r.conflicts)note('保留了 '+r.conflicts+' 处差异。冲突笔记保留副本，论文异版存于历史目录。',panel);
      say(op==='pull'?'重新打开论文即可查看取回的内容。':'已处理本次副本任务。');
      if(op==='pull')window.refreshStudioShelf?.()
     }finally{stop.remove()}
    },op==='push'?'pref-main':'');
    if(op==='pull'&&!data.remote&&!data.materials)b.disabled=true
   }
   panel.scrollIntoView({block:'nearest'})
  },'pref-main');
  const later=group();make('strong',later,'远端存储 · 预留接口');note('WebDAV、S3、NAS和私有服务器尚未启用。当前不打开公网端口。',later)
 }
};
