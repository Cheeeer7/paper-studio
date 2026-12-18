// Build only from our pinned packages. npm ci --ignore-scripts --prefix tools/atlas
const path=require('node:path'),fs=require('node:fs');
const dir=path.resolve(process.argv[2]||__dirname),out=path.resolve(__dirname,'../../static');
const modules=path.join(dir,'node_modules');const read=f=>fs.readFileSync(path.join(modules,f),'utf8');
const es=require(path.join(modules,'esbuild'));
const licenses=[];
for(const name of fs.readdirSync(modules).filter(x=>x.startsWith('d3-')||x==='elkjs').sort()){
 const pkg=JSON.parse(read(name+'/package.json')),license=read(name+'/'+(name==='elkjs'?'LICENSE.md':'LICENSE'));
 licenses.push(name+' '+pkg.version+' · '+pkg.license+'\nSource: '+pkg.repository.url+'\n'+license);
}
const license='Paper Studio • Atlas\nELK worker is redistributed unchanged. Sources: https://github.com/kieler/elkjs/tree/0.11.0 / https://www.npmjs.com/package/elkjs/v/0.11.0\n'+licenses.join('\n\n');
const js=es.buildSync({stdin:{resolveDir:dir,contents:`import {select} from 'd3-selection';import {zoom,zoomIdentity} from 'd3-zoom';import ELK from 'elkjs/lib/elk-api.js';window.AtlasTools={select,zoom,zoomIdentity,ELK}`},bundle:true,format:'iife',minify:true,target:'es2020',legalComments:'inline',write:false}).outputFiles[0].text;
fs.writeFileSync(path.join(out,'atlas.vendor.js'),('/*!\n'+license.replace(/\*\//g,'* /')+'\n*/\n'+js).replace(/<\/script/gi,'<\\/script'));
fs.writeFileSync(path.join(out,'atlas.LICENSE.txt'),license);
fs.copyFileSync(path.join(modules,'elkjs/lib/elk-worker.min.js'),path.join(out,'atlas.worker.js'));
