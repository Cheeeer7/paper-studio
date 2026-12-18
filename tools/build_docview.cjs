'use strict';
// Rebuild using the exact native packages and verified npm integrity fields:
// node tools/build_docview.cjs --restore   (only the maintainer build needs npm)
const fs=require('node:fs'),path=require('node:path'),child=require('node:child_process'),crypto=require('node:crypto');
const base=path.resolve(__dirname,'..'),work=path.join(base,'.qa','doc32deps'),modules=path.join(work,'node_modules');
const dest=path.join(base,'static','docvendor');
fs.mkdirSync(work,{recursive:true});fs.mkdirSync(dest,{recursive:true});
if(process.argv.includes('--restore')){
 for(const [from,to] of [['docview-package.json','package.json'],['docview-lock.json','package-lock.json']])fs.copyFileSync(path.join(__dirname,from),path.join(work,to));
 child.execFileSync(process.platform==='win32'?'npm.cmd':'npm',['ci','--ignore-scripts','--no-audit','--no-fund'],{cwd:work,stdio:'inherit',windowsHide:true,shell:process.platform==='win32'});
}
const lock=JSON.parse(fs.readFileSync(path.join(__dirname,'docview-lock.json'),'utf8'));
const digest=b=>crypto.createHash('sha256').update(b).digest('hex');
const files={},packages={},notices=[];
function emit(name,blob){
 if(name.startsWith('/')||name.includes('..')||name.includes('\\')||!name||files[name])throw Error(name);
 const dir=path.dirname(path.join(dest,name));fs.mkdirSync(dir,{recursive:true});fs.writeFileSync(path.join(dest,name),blob);files[name]=digest(blob)
}
const read=name=>fs.readFileSync(path.join(modules,name));
const esbuild=require(path.join(modules,'esbuild'));
const code=`import {EditorState,Compartment} from '@codemirror/state';
import {EditorView,keymap,lineNumbers,highlightActiveLineGutter,highlightSpecialChars,drawSelection} from '@codemirror/view';
import {foldGutter,syntaxHighlighting,defaultHighlightStyle,bracketMatching,StreamLanguage} from '@codemirror/language';
import {openSearchPanel,searchKeymap,search,highlightSelectionMatches} from '@codemirror/search';
import {defaultKeymap} from '@codemirror/commands';
import {python} from '@codemirror/lang-python'; import {javascript} from '@codemirror/lang-javascript';
import {cpp} from '@codemirror/lang-cpp'; import {sql} from '@codemirror/lang-sql'; import {json} from '@codemirror/lang-json';
import {html} from '@codemirror/lang-html'; import {css} from '@codemirror/lang-css'; import {yaml} from '@codemirror/lang-yaml';
import {markdown} from '@codemirror/lang-markdown'; import {rust} from '@codemirror/lang-rust';import {java} from '@codemirror/lang-java';
import {r} from '@codemirror/legacy-modes/mode/r'; import {stex} from '@codemirror/legacy-modes/mode/stex';
import {octave} from '@codemirror/legacy-modes/mode/octave';import {toml} from '@codemirror/legacy-modes/mode/toml';
import {powerShell} from '@codemirror/legacy-modes/mode/powershell';import {shell} from '@codemirror/legacy-modes/mode/shell';
import {go} from '@codemirror/legacy-modes/mode/go';import {csharp} from '@codemirror/legacy-modes/mode/clike';
const stream=m=>()=>StreamLanguage.define(m);
const modes={py:python,r:stream(r),m:stream(octave),js:javascript,jsx:()=>javascript({jsx:true}),ts:()=>javascript({typescript:true}),tsx:()=>javascript({typescript:true,jsx:true}),cpp,c:cpp,h:cpp,hpp:cpp,cc:cpp,md:markdown,markdown,css,java,rs:rust,sql,sh:stream(shell),json,jsonl:json,yaml,yml:yaml,tex:stream(stex),go:stream(go),html,htm:html,xml:html,vue:html,ps1:stream(powerShell),cs:stream(csharp),toml:stream(toml)};
export function editor(parent,text,ext,wrap,change){const linewrap=new Compartment(),syntax=modes[ext];const view=new EditorView({parent,state:EditorState.create({doc:text,extensions:[EditorState.readOnly.of(true),EditorView.editable.of(false),EditorView.contentAttributes.of({tabindex:'0','aria-label':'只读正文'}),linewrap.of(wrap?EditorView.lineWrapping:[]),lineNumbers(),highlightActiveLineGutter(),highlightSpecialChars(),drawSelection(),foldGutter(),bracketMatching(),search({top:true}),highlightSelectionMatches(),keymap.of([...searchKeymap,...defaultKeymap]),syntaxHighlighting(defaultHighlightStyle,{fallback:true}),syntax?syntax():[],EditorView.updateListener.of(change)]})});
 return {view,find:()=>openSearchPanel(view),wrap:b=>view.dispatch({effects:linewrap.reconfigure(b?EditorView.lineWrapping:[])}),go:n=>{const a=view.state.doc.line(Math.min(view.state.doc.lines,Math.max(1,n))).from;view.dispatch({selection:{anchor:a},effects:EditorView.scrollIntoView(a,{y:'start',yMargin:0})})}}}
`;
const dependencies=new Set(['pdfjs-dist','docx-preview','jszip','dompurify']);
const bundle=esbuild.buildSync({absWorkingDir:work,stdin:{contents:code,resolveDir:work,loader:'js'},minify:true,write:false,bundle:true,platform:'browser',format:'esm',target:'es2022',metafile:true,legalComments:'inline'});
emit('code.mjs',bundle.outputFiles[0].contents);
for(const name of Object.keys(bundle.metafile.inputs)){if(!name.startsWith('node_modules/'))continue;const m=name.match(/^node_modules\/((?:@[^/]+\/)?[^/]+)/);if(m)dependencies.add(m[1])}
for(const name of ['pdf.min.mjs','pdf.worker.min.mjs'])emit(name,read('pdfjs-dist/build/'+name));
for(const name of ['pdf_viewer.css','pdf_viewer.mjs'])emit(name,read('pdfjs-dist/web/'+name));
for(const folder of ['cmaps','standard_fonts','iccs','wasm','web/images'])for(const name of fs.readdirSync(path.join(modules,'pdfjs-dist',folder)).sort()){
 if(name.startsWith('quickjs-')||name.endsWith('.map'))continue;
 const f='pdfjs-dist/'+folder+'/'+name;emit(folder.replace('web/','')+'/'+name,read(f));
}
for(const [name,f] of [['docx.js','docx-preview/dist/docx-preview.min.js'],['jszip.js','jszip/dist/jszip.min.js'],['clean.js','dompurify/dist/purify.min.js']])emit(name,read(f));
for(const name of [...dependencies].sort()){
 const p=JSON.parse(read(name+'/package.json').toString('utf8')),pinned=lock.packages['node_modules/'+name];
 if(p.version!==pinned.version||!pinned.integrity)throw Error('Dependency mismatch: '+name);
 packages[name]={version:p.version,license:p.license,integrity:pinned.integrity};
 const licenses=fs.readdirSync(path.join(modules,name)).filter(f=>/^(?:license|licence|notice|copying)(?:[\-.]|$)/i.test(f));
 if(!licenses.length)throw Error('Missing license: '+name);
 for(const f of licenses)notices.push(name+' '+p.version+' / '+f+'\n'+read(name+'/'+f).toString('utf8'));
}
emit('LICENSES.txt',notices.join('\n\n'+('-'.repeat(78))+'\n\n'));
fs.writeFileSync(path.join(dest,'manifest.json'),JSON.stringify({files,packages},null,2)+'\n');
console.log('Verified browser bundles',Object.keys(files).length,'files /',Object.keys(packages).length,'packages');
