/* Worker implements a finite recipe language; package strings are data, never script. */
window.StudioRecipe=(()=>{
 function worker(){
  function csv(s){
   const rows=[];let row=[],value='',quoted=false;
   for(let i=0;i<s.length;i++){
    const c=s[i];
    if(c==='"'){if(quoted&&s[i+1]==='"'){value+='"';i++}else quoted=!quoted}
    else if(!quoted&&(c===','||c==='\n'||c==='\r')){
     row.push(value);value='';
     if(c!==','){if(c==='\r'&&s[i+1]==='\n')i++;rows.push(row);row=[]}
    }else value+=c
   }
   if(quoted)throw Error('CSV引号未闭合');
   if(row.length||value)rows.push([...row,value]);
   const names=rows.shift();
   if(!names||new Set(names).size!==names.length)throw Error('CSV表头不唯一');
   return rows.map(fields=>Object.fromEntries(names.map((n,i)=>[n,fields[i]])))
  }
  onmessage=({data})=>{
   try{
    const {recipe:r,kind,values,text}=data;
    if(kind==='reader'){
     const lines=r.lines.map(line=>line.replace(/\{(words|sentence|syntax|selection|translation)\}/g,(_,k)=>values[k]||''));
     postMessage({result:lines.join('\n\n').slice(0,20000)});return
    }
    const items=r.format==='csv'?csv(text.replace(/^\uFEFF/,'')):JSON.parse(text);
    if(!Array.isArray(items)||items.length>4000)throw Error('请选择最多4000条记录的JSON数组或CSV文件');
    const result=items.map(x=>Object.fromEntries(Object.entries(r.fields).map(([field,name])=>[field,x&&Object.hasOwn(x,name)?String(x[name]??'').slice(0,1000):''])));
    if(result.some(x=>!x.title.trim()))throw Error('部分记录没有标题，请检查字段名');
    postMessage({result})
   }catch{postMessage({error:'格式不兼容，请核对文件与字段映射。'})}
  }
 }
 function run(data){
  return new Promise((resolve,reject)=>{
   const u=URL.createObjectURL(new Blob(['('+worker.toString()+')()'],{type:'text/javascript'}));
   let w;try{w=new Worker(u)}finally{URL.revokeObjectURL(u)}
   const done=(value,err)=>{clearTimeout(timer);w.terminate();if(err)reject(new Error(err));else resolve(value)};
   const timer=setTimeout(()=>done(null,'扩展执行超时，已中止该实例。'),3000);
   w.onmessage=e=>done(e.data.result,e.data.error);w.onerror=()=>done(null,'扩展未能运行。');w.postMessage(data)
  })
 }
 return {run}
})();
