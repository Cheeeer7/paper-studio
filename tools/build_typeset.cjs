// Regenerate after: npm ci --prefix tools/typeset --ignore-scripts
// The reader never loads these packages from a CDN.
const fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..'),modules=path.join(__dirname,'typeset','node_modules');
const read=source=>fs.readFileSync(path.join(modules,source),'utf8');
const write=(name,s)=>fs.writeFileSync(path.join(root,'static',name),s);
const pkg=name=>JSON.parse(read(name+'/package.json'));
let css=read('katex/dist/katex.min.css').replace(/src:url\((fonts\/[^)]*?\.woff2)\)[^}]+/g,(_,font)=>{
  const bytes=fs.readFileSync(path.join(modules,'katex','dist',font));
  return 'src:url("data:font/woff2;base64,'+bytes.toString('base64')+'") format("woff2")'
});
if(/url\((?!["']?data:)/.test(css))throw Error('Unbundled fonts');
const licenses=[];
for(const name of fs.readdirSync(modules).filter(n=>!n.startsWith('.')).sort()){
  if(name==='commander')continue;
  const file=fs.readdirSync(path.join(modules,name)).find(n=>/^license(?:-mit)?(?:\.md|\.txt)?$/i.test(n));
  if(!file)throw Error(name+' needs a license');
  licenses.push(name+' '+pkg(name).version+'\n'+read(name+'/'+file))
}
const js=['katex/dist/katex.min.js','markdown-it/dist/browser/markdown-it.umd.min.js']
  .map(f=>read(f).replace(/^\/\/# sourceMappingURL=.*$/gm,'')).join(';\n');
write('typeset.vendor.js',('/*!\n'+licenses.join('\n\n').replace(/\*\//g,'* /')+'\n*/\n'+js).replace(/<\/script/gi,'<\\/script'));
write('typeset.css',css+'\n'+fs.readFileSync(path.join(__dirname,'typeset.theme.css'),'utf8'));
console.log('Self-contained math fonts:',(css.match(/data:font/g)||[]).length,'libraries:',licenses.map(x=>x.split('\n')[0]).join(', '));
