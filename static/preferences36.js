'use strict';
window.Preferences36=(()=>{
 const groups=[['阅读与外观',['appearance','reading','labels']],['论文处理',['process','routing']],['AI与模型',['ai','teaching']],['学习记录',['activity','usage']],['资料与同步',['data','cache','sync']],['系统与扩展',['plugins','dev','diagnostics']]];
 const words={appearance:'主题 图片 颜色 背景 壁纸 透明度 明暗',reading:'文字 字距 行长 行距 专注 双语 动画 效果 性能 模糊',process:'并行 并发 上限 自动恢复 断点 等待 重试 处理方式 封面 SVG 思维导图',routing:'推理 强度 模型组合 分工 协作 复核 助手 主讲',ai:'模型 服务商 URL Key 密钥 账号 图片 封面 Images SVG 测试',teaching:'AGENTS.md 规则 偏好',activity:'时长 阅读 研读 时间 统计 学习 活动 静读',usage:'用量 Token 统计 绿墙',data:'保密 备份 迁移 位置 文件夹 原件 存储 目录 压缩 对话',cache:'空间 上限 清除 缩略图 离线',sync:'同步 加密 本地副本',plugins:'插件 扩展 Zotero ima',dev:'命令行 CLI API 接口 令牌',diagnostics:'故障 问题 耗时 运行 记录 修复 Codex 快捷键'};
 const glyph={appearance:'M12 3a9 9 0 1 0 0 18c5 0-3-7 4-7C25 14 21 3 12 3Z M7 12h.2M10 8h.2M15 8h.2',reading:'M3 19 9 4l6 15M5 14h8m3-2q5-2 5 1v6m0-4q-5-1-5 2t5 1',process:'M5 5h14m-14 7h14m-14 7h14M8 3v4m8 3v4M9 17v4',routing:'M4 5h6v5H4zM14 14h6v5h-6zM4 14h6v5H4zM7 10v4m3-7h7v7',ai:'m12 3 2.4 6.6 6.6 2.4-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4Z',teaching:'M3 5q5-2 9 1 4-3 9-1v14q-5-2-9 1-4-3-9-1zM12 6v14',activity:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 6v6l4 2',usage:'M4 20v-6m5 6V7m6 13V4m5 16v-9',data:'M3 7V5h7l2 2h9v12H3Z',cache:'M3 17h18l-3-11H6L3 17v3h18v-3M7 13h3',sync:'M5 7a8 8 0 0 1 14 2m1-5v6h-6M19 17a8 8 0 0 1-14-2m-1 5v-6h6',plugins:'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM17 14v6m-3-3h6',dev:'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',diagnostics:'M2 12h5l3-8 4 16 3-8h5'};
 words.labels='颜色 标签 命名 自定义 名称 快捷键 1–9';
 glyph.labels='M3 4h9l9 9-8 8-10-10z M8 8a1 1 0 1 0 .01 0';
 groups.at(-1)[1].push('about');
 words.about='关于 源代码 开源 许可 版本 更新 致谢 反馈 GitHub AGPL cheer';
 glyph.about='M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.4';
 const fx=v=>document.documentElement.dataset.fx=v||'auto';fx(localStorage.getItem('ps.fx36'));
 function nav({node,icon,titles,open}){
  const host=document.getElementById('pref-nav'),search=node('input');search.type='search';search.id='pref-find';search.placeholder='搜索设置';search.setAttribute('aria-label','搜索设置');host.before(search);host.replaceChildren();let all=[];
  for(const [name,keys] of groups){const group=node('div','','pref-section'),head=node('small',name);group.append(head);host.append(group);
   for(const k of keys){const b=node('button',titles[k]);b.type='button';b.dataset.pane=k;const s=icon('book');s.firstChild.setAttribute('d',glyph[k]);b.prepend(s);group.append(b);all.push([b,[name,titles[k],words[k]].join(' ').toLowerCase()])}}
  const filter=()=>{const q=search.value.trim().toLowerCase();for(const [b,index] of all)b.hidden=!!q&&!index.includes(q);for(const section of host.children)section.hidden=!section.querySelector('button:not([hidden])')};
  search.oninput=filter;search.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();host.querySelector('button:not([hidden])')?.click()}if(e.key==='Escape'&&search.value){e.preventDefault();e.stopPropagation();search.value='';filter()}};
  document.getElementById('settings').addEventListener('close',()=>{search.value='';filter()});
  return ()=>{search.value='';filter()}
 }
 function select(make,p,label,value,choices){const row=make('label',p,label,'pref-line'),s=make('select',row);s.setAttribute('aria-label',label);for(const [k,v] of choices)s.add(new Option(v,k));s.value=value;return s}
 function effects({make,group}){
  const selectFx=select(make,group(),'界面效果',localStorage.getItem('ps.fx36')||'auto',[['auto','自动'],['full','完整'],['light','轻量']]);selectFx.onchange=()=>{localStorage.setItem('ps.fx36',selectFx.value);fx(selectFx.value)}
 }
 async function mount(key,opt){
  const {body,make,group,line,call,say,act,note,toggle,perform,stale,open,button}=opt;
  if(key==='activity')return mountLearning36(opt);
  const op={process:'processing-settings',routing:'model-routing',cache:'cache',diagnostics:'diagnostics'}[key];
  const initial=await call(op,key==='cache'?'status':'get');if(stale())return;
  let data=structuredClone(initial),undo=null;
  const redraw=()=>{if(stale())return;const y=body.scrollTop;body.replaceChildren();draw();body.scrollTop=y};
  const send=async values=>{const before=structuredClone(data);const result=await call(op,'set',values);if(stale())return;undo=before;data=result;redraw()};
  const restore=(fn)=>{const box=line(body,'pref-actions pref-undo');if(undo)act(box,'撤销',async()=>{const previous=undo;await fn(previous);undo=null;redraw()});act(box,'恢复默认',()=>fn(null),'pref-link')};
  const jump=(parent,label,k)=>{const b=button(label,()=>open(k),'next');b.className='pref-jump';parent.append(b)};
  function draw(){
   if(key==='process'){
    const mode=localStorage.getItem('ps.defaultMode')||'',intro=group();make('strong',intro,'导入PDF时');
    const target=select(make,intro,'预选方式',mode,[['','每次选择'],...Object.entries(PaperModes.names)]);target.onchange=()=>{localStorage.setItem('ps.defaultMode',target.value);ReadingState36.pref('ps.defaultMode',target.value)};
    toggle(intro,'生成论文脉络图',localStorage.getItem('ps.story_map')==='1',v=>{localStorage.setItem('ps.story_map',v?'1':'0');ReadingState36.pref('ps.story_map',v?'1':'0')});
    const card=group();make('strong',card,'并行与恢复');
    for(const [k,name,min,max,unit] of [['papers','同时研读',1,6,'篇'],['units','单篇并行',1,2,'页'],['requests','请求上限',1,8,'个'],['retry_max','最长退避',5,300,'秒']]){
     const row=make('label',card,'','pref-slider');make('span',row,name);const slide=make('input',row);slide.type='range';slide.min=min;slide.max=max;slide.step=k==='retry_max'?5:1;slide.value=data[k];slide.setAttribute('aria-label',name);const output=make('output',row);
     slide.oninput=()=>output.textContent=slide.value+unit;slide.oninput();slide.onchange=()=>perform(async()=>{try{await send({[k]:+slide.value})}catch(e){redraw();throw e}})
    }
    note('连续推导按顺序处理，问读优先。上游明确限流时按服务商要求恢复。',card);
    const links=group();jump(links,'模型分工','routing');jump(links,'SVG与封面服务','ai');jump(links,'查看复核记录','diagnostics');
    restore(async old=>{await send(old||{papers:3,units:2,requests:4,retry_max:300});if(!old){localStorage.setItem('ps.defaultMode','');localStorage.setItem('ps.story_map','0');redraw()}})
   }else if(key==='routing'){
    const grid=line(body,'routing-tabs');
    for(const [m,title] of [['single','同源协作'],['dual','双模型'],['custom','自由组合']]){
     const b=act(grid,title,()=>send({mode:m,roles:data.roles,revision:data.revision}));b.setAttribute('aria-pressed',String(m===data.mode));
    }
    note(data.mode==='single'?'同一模型按任务调整推理强度，便于统一术语与行文风格。':data.mode==='dual'?'主讲兼任复核，助手分担重复性整理。':'不同服务可分别承担讲解、整理与复核。');
    const global=data.items.find(x=>x.id===data.active),items=[['','跟随全局 · '+(global?.model||'内置登录')],...data.items.map(x=>[x.id,x.name+' · '+x.model])];
    for(const [k,name,caption] of [['lead','主讲','论文原页、上下文与科学讲解'],['helper','助手','题录、书目、格式修补与SVG封面'],['review','复核','疑难页、局部草稿和校验结果']]){
     const v=data.roles[k],section=group();section.classList.add('route36');const header=line(section);make('strong',header,name);make('small',header,caption);
     if(data.mode==='dual'&&k==='review'){note('跟随主讲',section);continue}
     const pick=line(section,'route-picks'),options=items.slice();if(v.id&&!items.some(x=>x[0]===v.id))options.push([v.id,'服务已移除，请重新选择']);
     const profile=select(make,pick,name+'模型',v.id,options),effort=select(make,pick,name+'强度',v.effort,data.efforts.map(x=>[x,({auto:'自动',none:'无',minimal:'极低',low:'低',medium:'中',high:'高',xhigh:'极高'})[x]||x]));profile.disabled=data.mode==='single';
     profile.onchange=effort.onchange=()=>perform(async()=>{const roles=structuredClone(data.roles);roles[k]={id:profile.value,effort:effort.value};try{await send({roles,mode:data.mode,revision:data.revision})}catch(e){redraw();throw e}})
    }
    jump(body,'添加服务或另一模型','ai');restore(async old=>{undo=data;data=await call(op,old?'set':'reset',{...old,revision:data.revision});redraw()})
   }else if(key==='cache'){
    const top=group();make('strong',top,'本机加速缓存');const size=make('div',top,'','cache-number');make('b',size,(data.bytes/1048576).toFixed(1));make('small',size,' MB');
    const bar=make('progress',top);bar.max=Math.max(1,data.mb)*1048576;bar.value=data.bytes;bar.setAttribute('aria-label','已用缓存');
    const pick=select(make,top,'容量上限',data.mb,[[0,'关闭'],[256,'256 MB'],[512,'512 MB'],[1024,'1 GB'],[2048,'2 GB'],[4096,'4 GB']]);pick.onchange=()=>perform(()=>send({mb:+pick.value}));
    note('只保留可重建的非秘题录和缩略图。清理不影响论文、进度和笔记。',top);act(top,'清除缓存',async()=>{data=await call(op,'clear');redraw()},'pref-link');restore(old=>send({mb:old?.mb??1024}))
   }else{
    const facts=group(),names={notes:'笔记查询',catalog:'书架查询','job-events':'任务更新',state:'阅读状态','reading-state':'位置保存',concepts:'概念查询'};make('strong',facts,'本次服务 · P95');
    for(const [k,v] of Object.entries(data.performance||{})){const row=line(facts);make('span',row,names[k]||k);make('small',row,v.p95+' ms · '+v.count+' 次')}
    const repairs=group();make('strong',repairs,'自动复核 · '+data.total);if(!data.items.length)note('暂无修复记录。',repairs);
    for(const x of data.items){const d=make('details',repairs,'','repair36'),p=window.psLibrary36?.().find(p=>p.id===x.pid&&!p.secret);make('summary',d,[p?.code,x.page?'第'+x.page+'页':'',x.reason||x.kind,x.result].filter(Boolean).join(' · '));note([x.action,x.defect?'疑似程序缺陷':'',x.attempts+'次',new Date(x.ts).toLocaleString(),x.version].filter(Boolean).join(' · '),d)}
    const shortcuts=group();for(const [name,key] of [['全屏','F11'],['对读','Ctrl + Shift + D'],['专注','Ctrl + Shift + F'],['设置','Ctrl + ,']]){const r=line(shortcuts);make('span',r,name);make('kbd',r,key)}
   }
  }
  draw()
 }
 return {nav,mount,effects}
})();
