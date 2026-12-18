"""Inspect staged or committed Git blobs, then package only a clean, matching tag."""
# Copyright (C) 2026 cheer · SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations
import argparse, collections, hashlib, io, json, os, re, shutil, subprocess, sys, tomllib, zipfile
from pathlib import Path, PurePosixPath

ROOT=Path(__file__).resolve().parents[1]
VERSION=tomllib.loads((ROOT/'pyproject.toml').read_text('utf8'))['project']['version']
TAG='v'+VERSION
NOTICE='THIRD-PARTY-NOTICES.txt'
SBOM='SBOM.spdx.json'
STEM='PaperStudio-'+VERSION+'-'
EXE=STEM+'Setup-x64.exe'
THIRD=STEM+'ThirdParty-Source.zip'
CREDENTIALS=re.compile(rb'(?i)(?:gh[pousr]_[a-z0-9_]{30,}|github_pat_[a-z0-9_]{30,}|(?<![A-Za-z0-9])sk-[a-z0-9_-]{28,}|-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----|https?://[^\s/?@]{2,80}:[^\s/?@]{4,120}@|[a-z]:[\\/]+users[\\/]+[^\\/\s<>]+[\\/]|wxid_[a-z0-9]{6,}|\bpaper-[a-f0-9]{12}\b|https?://[a-z.]*[0-9]{5,}\.xyz)')
DENY={'.git','.qa','.venv','node_modules','.codegraph','.science','.codex','workspace','backups','exports','library','dist','__pycache__','.idea','.vscode','site-packages'}
ROOTS={'.github','desktop','docs','examples','installer','legal','paperstudio','skills','static','templates','tools'}
TOP={'.gitattributes','.gitignore','CITATION.cff','LICENSE',NOTICE,SBOM,'pyproject.toml','uv.lock','paper.py','run_mcp.py','start_reader.py','shelf_server.py','install.ps1','README.md','README.en.md','NOTICE.md','SECURITY.md','CONTRIBUTING.md','CHANGELOG.md','ROADMAP.md','DEVELOPER.md','CONTRACT.md','AI_INSTALL.md','使用说明.md','检查问读直连.cmd','启动桌面阅读.cmd','停止书架.cmd','更换密钥.cmd','启动书架.cmd','启动问读.cmd'}

def require(value,message):
    if not value:raise SystemExit(message)

def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT)
def digest(f):
    with f.open('rb') as handle:return hashlib.file_digest(handle,'sha256').hexdigest()

def scan(name,data):
    path=PurePosixPath(name);parts=path.parts
    require(not path.is_absolute() and '..' not in parts and not (set(name.lower().split('/'))&DENY) and '\\' not in name and ':' not in name,'Forbidden path: '+name)
    require((len(parts)>1 and parts[0] in ROOTS) or name in TOP,'Review new root path: '+name)
    require(not re.search(r'(?i)(?:^|/)\.env(?:\.|$)|\.(?:sqlite\w*|db|dpapi|pem|key|pfx|exe|msi|dll|pyd|pdf|docx?|ipynb|zip|tgz|tar|gz|7z|whl|nupkg|log|bak|lnk|pyc|pdb)$',name),'Disallowed release file: '+name)
    if name.startswith('docs/'):require(name in {'docs/index.html','docs/.nojekyll','docs/assets/icon.svg','docs/assets/reader.png','docs/assets/demo.gif','docs/assets/social.png','docs/assets/github-social.jpg','docs/assets/map.png','docs/assets/mobile.png'},'Review public page asset: '+name)
    if name.lower().endswith('.pptx'):
        require(name=='templates/master.pptx','Unexpected slide deck')
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            require(not any(n.startswith(('ppt/notesSlides/','docProps/thumbnail','ppt/printerSettings/','ppt/media/','ppt/embeddings/','customXml/')) for n in z.namelist()),'Embedded content in template')
            data=b'\n'.join(z.read(n) for n in z.namelist());require(b'TargetMode="External"' not in data,'External template relationship')
    require(len(data)<12_000_000,'Oversize blob '+name)
    if CREDENTIALS.search(data):raise SystemExit('Possible credential, private identifier or profile path: '+name)
    if name=='docs/index.html':
        require(b"connect-src 'none'" in data and b'127.0.0.1' not in data and b'localhost:' not in data and b'api.openai.com' not in data,'Demo must be self-contained')
    if name.endswith(('.py','.js','.cjs','.ps1','.cs','.md','.yml','.toml')) and not name.startswith('static/docvendor/'):
        require(not re.search(rb'(?i)\b[A-Z]:[\\/]+(?:OpenSource|DevCaches|[.]+[\\/]+AppData|temp[\\/]+ps\d+)',data),'Machine-specific path: '+name)

def tree(rev):
    items=git('ls-files','--stage','-z') if rev==':' else git('ls-tree','-r','-z',rev)
    for entry in items.split(b'\0'):
        if not entry:continue
        meta,name=entry.split(b'\t',1);fields=meta.decode('ascii').split();name=name.decode('utf8')
        require(fields[0] in ('100644','100755'),'Not a regular file: '+name)
        yield name,fields[1 if rev==':' else 2]

def check(index=False,history=False):
    revisions=[':'] if index else git('rev-list','--all','HEAD').decode().splitlines() if history else ['HEAD']
    seen=set();total=0
    with subprocess.Popen(['git','cat-file','--batch'],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for rev in revisions:
            names=set()
            for name,sha in tree(rev):
                require(name.casefold() not in names,'Ambiguous file: '+name);names.add(name.casefold())
                if (name,sha) in seen:continue
                seen.add((name,sha));proc.stdin.write((sha+'\n').encode());proc.stdin.flush();head=proc.stdout.readline().split();require(len(head)==3 and head[1]==b'blob','Missing blob')
                data=proc.stdout.read(int(head[2]));require(proc.stdout.read(1)==b'\n','Interrupted Git stream');scan(name,data);total+=len(data)
        proc.stdin.close()
    latest=dict(tree(':' if index else 'HEAD'))
    for p in ['LICENSE',NOTICE,SBOM,'docs/index.html','tools/bootstrap.ps1','templates/master.pptx','static/typeset.css','static/typeset.vendor.js','static/atlas.worker.js','static/atlas.vendor.js','paperstudio/svg_runtime/NOTICE.txt','paperstudio/svg_runtime/LICENSE','legal/SOURCES.json','static/docvendor/manifest.json']:
        require(p in latest,'Missing release input: '+p)
    require(digest(ROOT/'LICENSE')=='0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0','Unexpected AGPL text')
    for name,sha in json.loads((ROOT/'static/docvendor/manifest.json').read_text('utf8'))['files'].items():
        key='static/docvendor/'+name;require(key in latest and digest(ROOT/key)==sha,'Reader asset mismatch: '+key)
    sbom=json.loads((ROOT/SBOM).read_text('utf8'));pkgs=sbom['packages'];ids={p['SPDXID'] for p in pkgs};require(len(ids)==len(pkgs) and sbom['spdxVersion']=='SPDX-2.3','SPDX inventory mismatch')
    require(any(p['name']=='Paper Studio' and p['versionInfo']==VERSION and p['licenseDeclared']=='AGPL-3.0-only' for p in pkgs),'Wrong SBOM edition')
    for r in sbom['relationships']:require({r['spdxElementId'],r['relatedSpdxElement']}<=ids|{sbom['SPDXID']},'SPDX reference missing')
    print('PASS:',len(revisions),'Git trees,',len(seen),'unique named blobs,',total,'bytes,',len(pkgs),'SPDX packages')

def package():
    check(history=True);require(not git('status','--porcelain'),'Not a clean release tree')
    require(git('rev-parse','HEAD')==git('rev-parse',TAG+'^{commit}'),'Tag does not identify checkout')
    dest=ROOT/'dist';out=dest/'public';out.mkdir(exist_ok=True)
    require(not list(out.iterdir()),'Use a new, empty publication directory')
    exe=dest/EXE;require(exe.is_file() and digest(exe)==(dest/(EXE+'.sha256')).read_text('ascii').split()[0],'Setup digest mismatch')
    index=json.loads((ROOT/'legal/SOURCES.json').read_text('utf8'));require(index['version']==VERSION,'Wrong third-party source edition')
    with zipfile.ZipFile(dest/THIRD) as z:
        require(sorted(z.namelist())==sorted(['SOURCES.json','REDISTRIBUTION.md']+[r['file'] for r in index['archives']]),'Unexpected source attachment')
        for n in ['SOURCES.json','REDISTRIBUTION.md']:require(z.read(n)==(ROOT/'legal'/n).read_bytes(),'Wrong source attachment notice')
        for r in index['archives']:
            with z.open(r['file']) as f:require(hashlib.file_digest(f,'sha256').hexdigest()==r['sha256'],'Upstream archive mismatch')
    source=out/(STEM+'Source.zip');subprocess.run(['git','archive','--format=zip','--prefix=paper-studio-'+VERSION+'/','-o',source,TAG],cwd=ROOT,check=True)
    with zipfile.ZipFile(source) as z:
        require(z.testzip() is None,'Invalid source ZIP');contents={i.filename.split('/',1)[1] for i in z.infolist() if not i.is_dir()};require(contents==set(dict(tree(TAG))),'Incomplete source ZIP')
        for name in contents:require(z.read('paper-studio-'+VERSION+'/'+name)==(ROOT/name).read_bytes(),'Different from tagged checkout: '+name)
    for path,name in [(exe,EXE),(dest/THIRD,THIRD),(ROOT/'docs/index.html',STEM+'Demo.html'),(ROOT/NOTICE,NOTICE),(ROOT/SBOM,SBOM)]:shutil.copyfile(path,out/name)
    entries=sorted(out.iterdir());require(len(entries)==6 and all(x.stat().st_size<2**31 for x in entries),'Unexpected assets')
    (out/'SHA256SUMS.txt').write_bytes(''.join(digest(x)+'  '+x.name+'\n' for x in entries).encode('ascii'));print('Verified assets:',out)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);subs=parser.add_subparsers(dest='cmd',required=True);p=subs.add_parser('check');mode=p.add_mutually_exclusive_group();mode.add_argument('--history',action='store_true');mode.add_argument('--index',action='store_true');subs.add_parser('package');a=parser.parse_args()
    if a.cmd=='package':package()
    else:check(a.index,a.history)
