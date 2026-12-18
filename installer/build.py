"""Build the self-contained x64, per-user Paper Studio installer. No user account or papers."""
from __future__ import annotations
import argparse, csv, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, time, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import package_portable as portable
import science,zstd32
SRC=ROOT/'installer'
CACHE=ROOT/'.qa'
RUNTIME=CACHE/'installer-runtime/cpython-3.11.16-windows-x86_64-none'
DEPS=CACHE/'installer-deps'
EXE='PaperStudio-3.6.1-Setup-x64.exe'
CSC=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
RUNTIME_HASH='46f68a987010eb72b9e7385cf1ad7c026bf39c99047eee1942891b7528f47ea0'
LOCK='6ae517b3e262714ea5edeffff0557c7630f39b5b823d4bf5adceeee12ecca6d3'

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def prepare():
    if sha(ROOT/'uv.lock')!=LOCK: raise ValueError('Rebuild and pin installer dependencies for the current uv.lock before distributing')
    CACHE.mkdir(exist_ok=True)
    if not (RUNTIME/'python.exe').exists():
        result=subprocess.run(['uv','python','install','3.11.16','--install-dir',RUNTIME.parent,'--no-bin','--no-registry'],cwd=ROOT)
        # On volumes without junction support, uv may report failure after the full verified extraction.
        if not (RUNTIME/'python.exe').exists():result.check_returncode()
    subprocess.run([RUNTIME/'python.exe','-I','-B','-c','import sys;assert sys.version_info[:3]==(3,11,16) and sys.maxsize>2**32'],check=True)
    if not (DEPS/'mcp/__init__.py').exists():
        req=CACHE/'installer-locked.txt'
        subprocess.run(['uv','export','--no-config','--frozen','--no-dev','--no-emit-project','--format','requirements-txt','-o',req,'--quiet'],cwd=ROOT,check=True)
        subprocess.run(['uv','pip','install','--no-config','-r',req,'--target',DEPS,'--python',RUNTIME/'python.exe','--require-hashes',
                        '--only-binary',':all:','--no-installer-metadata','--link-mode','copy'],cwd=ROOT,check=True)
    if len(list(DEPS.glob('*.dist-info')))!=38:raise ValueError('Dependency tree does not match lockfile')
    if not CSC.exists():raise FileNotFoundError('Windows .NET Framework 4.x x64 compiler required')

def _record(file,shipped):
    """Keep metadata for delivered files only. uv's unshipped bin/*.exe
    launcher hashes depend on the absolute interpreter path on the build PC."""
    data=io.StringIO()
    with file.open('r',encoding='utf8',newline='') as f:
        rows=sorted(row for row in csv.reader(f) if row and row[0] in shipped)
    if not any(row[0]==file.relative_to(DEPS).as_posix() for row in rows):
        raise ValueError('Missing wheel metadata for '+file.parent.name)
    csv.writer(data,lineterminator='\n').writerows(rows)
    return data.getvalue().encode('utf8')

def runtime_files():
    prefix='.venv/Scripts/'
    for name in ['python.exe','pythonw.exe','python3.dll','python311.dll','vcruntime140_1.dll','vcruntime140.dll','LICENSE.txt']:
        yield prefix+name,RUNTIME/name
    for path,base in [(RUNTIME/'DLLs',prefix+'DLLs/'),(RUNTIME/'Lib',prefix+'Lib/'),(DEPS,prefix+'Lib/site-packages/')]:
        shipped={}
        for file in sorted(path.rglob('*')):
            rel=file.relative_to(path)
            if set(rel.parts)&{'__pycache__','tests','test'} or file.suffix in ('.pyc','.pdb','.chm') or file.is_dir():continue
            if path==RUNTIME/'Lib' and rel.parts[0] in {'site-packages','ensurepip','idlelib','tkinter','turtledemo','venv'}:continue
            if path==RUNTIME/'DLLs' and ('tcl' in file.name or 'tk' in file.name):continue
            if path==DEPS and rel.parts[0] in {'Scripts','bin','share','.lock','pyvenv.cfg'}:continue
            if file.resolve()!=file:raise ValueError('Linked runtime file')
            shipped[rel.as_posix()]=file
        for relative,file in shipped.items():
            body=_record(file,shipped) if path==DEPS and relative.endswith('.dist-info/RECORD') else file
            yield base+relative,body
    for name in ('pywintypes311.dll','pythoncom311.dll'):yield prefix+name,DEPS/'pywin32_system32'/name
    # No ambient site.py, PYTHONPATH, user .pth or developer installation. Windows
    # path canonicalization needs the final separator after both parent segments.
    yield prefix+'python311._pth',b'.\nDLLs\nLib\nLib\\site-packages\nLib\\site-packages\\win32\nLib\\site-packages\\win32\\lib\nLib\\site-packages\\pywin32_system32\n..\\..\\\n'

def put(z,records,name,src):
    if re.fullmatch(r'(?i)(?:(?:msvcp|msvcr|vcruntime|vcomp|concrt)\d+|libiomp)[^\\/]*\.dll',Path(name).name):
        raise ValueError('External system runtime cannot be redistributed: '+name)
    if len(name)>143:raise ValueError('Path too long: '+name)
    if name in records:raise ValueError('Duplicate file: '+name)
    h=hashlib.sha256()
    entry=zipfile.ZipInfo(name,(2026,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED
    entry._compresslevel=2
    with z.open(entry,'w') as out, (src.open('rb') if isinstance(src,Path) else io.BytesIO(src)) as f:
        while block:=f.read(1024*1024):
            h.update(block)
            out.write(block)
    records[name]=h.hexdigest()

def compile_app(dir_,name,src,*extra):
    out=dir_/name
    subprocess.run([CSC,'/nologo','/codepage:65001','/target:winexe','/platform:x64','/optimize+',
                   '/r:System.IO.Compression.dll','/r:System.Windows.Forms.dll','/r:System.Drawing.dll','/r:Microsoft.CSharp.dll',
                   '/win32icon:'+str(ROOT/'desktop/studio.ico'),'/out:'+str(out),SRC/'Common.cs',SRC/src,
                   '/resource:'+str(SRC/'vc-aliases.txt')+',vc.aliases',*extra],check=True,cwd=dir_)
    return out

def stage_science(packed):
    record={};component=hashlib.sha256()
    with zipfile.ZipFile(packed,'w') as z:
        for name,source in science.files():
            put(z,record,name,source)
            component.update(name.encode()+b'\0'+bytes.fromhex(record[name]))
            if len(record)%3000==0:print('Research runtime',len(record),flush=True)
    if component.hexdigest()!=science.PUBLIC_BUNDLE_SHA256:raise ValueError('Public research runtime digest mismatch: '+component.hexdigest())
    return record


def build(temp,preview=False):
    prepare()
    packed=temp/'files.zip'
    record={}
    files=list(dict.fromkeys(portable.FILES))
    for opt in ['desktop/FolderPicker.cs','desktop/Fullscreen.cs','static/settings.svg','openapi.json']:
        if (ROOT/opt).is_file() and opt not in files:files.append(opt)
    missing=[n for n in files if not (ROOT/n).is_file()]
    if missing:
        if not preview: raise FileNotFoundError(missing)
        print('Non-release probe missing:',missing)
    for pat in ['paperstudio/*.py','templates/*','static/*']:
        untracked=[str(p.relative_to(ROOT)) for p in ROOT.glob(pat) if p.is_file() and p.relative_to(ROOT).as_posix() not in files]
        if untracked: raise ValueError('Review new modules before adding to the allowlist: '+str(untracked))
    import tomllib
    version=tomllib.loads((ROOT/'pyproject.toml').read_text('utf8'))['project']['version']
    if (version not in EXE or f'Version="{version}"' not in (SRC/'Common.cs').read_text('utf8') or
        f'__version__ = "{version}"' not in (ROOT/'paperstudio/__init__.py').read_text('utf8') or
        f'AssemblyVersion("{version}.0")' not in (SRC/'Setup.cs').read_text('utf8')):raise ValueError('Inconsistent release versions')
    cache=os.environ.get('PAPERSTUDIO_BUILD_CACHE')
    if cache and Path(cache).is_file():
        shutil.copyfile(cache,packed)
        with zipfile.ZipFile(packed) as z:
            component=hashlib.sha256()
            for entry in z.infolist():
                name=entry.filename
                if not name.startswith('.science/') or name in record:raise ValueError('Invalid cached component')
                with z.open(entry) as content:record[name]=hashlib.file_digest(content,'sha256').hexdigest()
                component.update(name.encode()+b'\0'+bytes.fromhex(record[name]))
            if component.hexdigest()!=science.PUBLIC_BUNDLE_SHA256:raise ValueError('Cached public runtime mismatch')
    else:record=stage_science(packed)
    with zipfile.ZipFile(packed,'a') as z:
        put(z,record,'.installed',b'')
        for name in files:
            if name in missing:continue
            p=ROOT/name
            if p.resolve()!=p or not p.is_file():raise ValueError('Invalid input: '+name)
            if name in portable.DV_HASHES:
                put(z,record,name,p)
                if record[name]!=portable.DV_HASHES[name]:raise ValueError('Unverified reader dependency: '+name)
                continue
            if name in portable.CLI_HASHES:
                put(z,record,name,p)
                if record[name]!=portable.CLI_HASHES[name]:raise ValueError('Unexpected Codex release')
                continue
            data=p.read_bytes()
            if name=='templates/master.pptx':data=portable.clean_master(data)
            elif portable.secret.search(data):raise ValueError('Unexpected credential: '+name)
            elif re.search(rb'(?i)[a-z]:[\\/]+users[\\/]+[a-z0-9._-]+[\\/]',data) or os.fsencode(str(ROOT).lower()) in data.lower():
                raise ValueError('Machine path: '+name)
            put(z,record,name,data)
        print('Application files checked:',len(record),flush=True)
        component=hashlib.sha256()
        for name,source in runtime_files():
            if name in ('.venv/Scripts/vcruntime140.dll','.venv/Scripts/vcruntime140_1.dll'):
                component.update(name.encode()+b'\0'+bytes.fromhex(sha(source)))
                continue
            put(z,record,name,source)
            component.update(name.encode()+b'\0'+bytes.fromhex(record[name]))
        if component.hexdigest()!=RUNTIME_HASH:raise ValueError('Runtime, licensed dependencies or vendor tree changed; inspect and re-pin before distributing.')
        for name,source in zstd32.files():put(z,record,name,source)
        files_list=temp/'files.list'
        files_list.write_text(''.join(h+' '+n+'\n' for n,h in record.items()),encoding='utf8')
        uninstall=compile_app(temp,'Uninstall.exe','Remove.cs','/resource:'+str(files_list)+',files.list')
        put(z,record,'Uninstall.exe',uninstall)
        required=sum(info.file_size for info in z.infolist())
    cs=temp/'Release.cs'
    cs.write_text('internal static class Release { public const long Required='+str(required)+'L; public const string Hash="'+sha(packed)+'"; }',encoding='utf8')
    setup=compile_app(temp,EXE,'Setup.cs',cs,'/resource:'+str(packed)+',studio.zip')
    print('Self-contained installer:',len(record),'files,',setup.stat().st_size,'bytes; installed:',required,'bytes',flush=True)
    return setup

def verify(setup,temp):
    desktop=temp/'Paper Studio 安装'
    data=temp/'独立资料'
    env=dict(os.environ,PAPERSTUDIO_DATA_DIR=str(data),LOCALAPPDATA=str(temp/'Profile'),CODEX_HOME=str(temp/'Isolated Codex'),
             PATH=str(Path(os.environ['WINDIR'])/'System32'),PYTHONNOUSERSITE='1')
    def run(*cmd,ok=0,timeout=900):
        r=subprocess.run(cmd,cwd=temp,env=env,timeout=timeout,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if r.returncode!=ok:raise RuntimeError((Path(cmd[0]).name,r.returncode,r.stderr.decode('utf8','replace')[:600]))
        return r.stdout
    run(setup,'/S','/PORTABLE','/DIR='+str(desktop))
    assert (desktop/'.installed').exists() and not (desktop/'library').exists() and not (desktop/'workspace').exists()
    for name in portable.LEGAL_FILES:
        assert sha(desktop/name)==sha(ROOT/name),name
    print('PASS: installed license, notices, SBOM, source index and redistribution terms match the checkout.',flush=True)
    for alias in science.VC_ALIASES:
        original='vcomp140.dll' if alias.endswith('vcomp140.dll') else 'msvcp140.dll'
        assert sha(desktop/'.science/pkgs'/alias)==sha(Path(os.environ['WINDIR'])/'System32'/original)
    assert not list((desktop/'.venv/Scripts').glob('vcruntime*.dll'))
    assert not list((desktop/'.science/pkgs/torch/lib').glob('libiomp*.dll'))
    assert not (desktop/'.science/pkgs/torch/lib/msvcp140.dll').exists()
    print('PASS: only 8 local VC aliases, system runtime for Python, no bundled Intel OpenMP.',flush=True)
    audit=ROOT/'tools/compliance/inventory.py'
    if audit.is_file():
        subprocess.run([sys.executable,'-B','-X','utf8',audit,'--install',desktop,'--check'],
                       cwd=ROOT,env=env,check=True,timeout=300)
    py=desktop/'.venv/Scripts/python.exe'
    run(py,'-B','-X','utf8','-c','import pythoncom, win32api, pymupdf, mcp, jinja2, pptx, lxml, uvicorn, sqlite3, httpx; from paperstudio import core, workspace, jobs, webapp; assert not list(core.LIB.glob("*/ingestion.json")); jobs.startup();assert not jobs.snapshot()["items"];jobs.shutdown()')
    print('PASS: installed isolated desktop and Python, checking science bundle',flush=True)
    run(py,'-B','-X','utf8',desktop/'tools/check_recovery.py',timeout=60)
    print('PASS: installed job recovery, checkpoint continuity and accounting.',flush=True)
    run(py,'-B','-X','utf8',desktop/'tools/check_entries.py',timeout=90)
    print('PASS: installed library entries, metadata, progress, attachment recovery and privacy.',flush=True)
    for test in ('check_flow36','check_study36','check_art36','check_persistence36'):
        run(py,'-B','-X','utf8',desktop/('tools/'+test+'.py'),timeout=150)
        print('PASS installed:',test,flush=True)
    science.smoke(py,desktop/'.science/pkgs')
    smoke_cell='''from paperstudio import notebook
try:
 r=notebook.execute('qa','x=6;print(x*7)'); assert '42' in str(r['outputs']),str(r)[:160]
 r=notebook.execute('qa','plt.plot([1,x]);');assert any(v['type']=='image' for v in r['outputs']),str(r)[:160]
finally:notebook.stop()
'''
    run(py,'-B','-X','utf8','-c',smoke_cell)
    print('PASS: installed isolated IPython kernel state and rendered figure',flush=True)
    cli=desktop/'paperstudio-cli.exe'
    run(cli,'--help')
    assert json.loads(run(cli,'list'))==[]
    assert json.loads(run(cli,'openapi'))['openapi'].startswith('3.1.')
    assert json.loads(run(cli,'paths'))
    assert json.loads(run(cli,'openapi','--v2'))['info']['version']=='2.0.0'
    # Test the installed application, not a mocked HTTP handler. Use a new
    # loopback port and a temporary, process-specific service state directory.
    import socket,httpx
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        port=listener.getsockname()[1]
    state=temp/'http-state'
    addr='http://127.0.0.1:'+str(port)
    # Exercise adverse Windows file associations only inside this throwaway process.
    launch_test="""import sys,mimetypes
from pathlib import Path
from paperstudio import webapp as w
for suffix in ('.js','.css','.svg'):
    mimetypes.add_type('text/plain',suffix)
w.serve(w.ROOT,Path(sys.argv[1]),int(sys.argv[2]))
"""
    app=subprocess.Popen([py,'-B','-X','utf8','-c',launch_test,state,str(port)],cwd=temp,env=env,
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(200):
            if (state/'instance').is_file():break
            if app.poll() is not None:raise RuntimeError('Installed server did not start')
            time.sleep(.1)
        with httpx.Client(base_url=addr,trust_env=False,timeout=10) as client:
            html=client.get('/desk').raise_for_status().text
            assert 'id="tasks"' in html and '/static/settings.js' in html
            assets=set(re.findall(r'(?:src|href)="(/static/[^"]+)"',html))
            assert len(assets)>=6
            expected={'.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml'}
            for asset in assets|{'/static/home.js','/static/home.css','/static/pane.css','/static/glacier.svg','/static/canopy.svg'}:
                response=client.get(asset).raise_for_status()
                assert response.content
                assert response.headers['content-type'].partition(';')[0]==expected[Path(asset).suffix],asset
                assert response.headers['x-content-type-options']=='nosniff'
            print('PASS: desktop assets retain executable JS, stylesheet and SVG types with conflicting Windows associations.',flush=True)
            headers={'Origin':addr,'X-Studio':'2','X-PaperStudio-Settings':'desk'}
            assert client.post('/api/catalog',headers=headers,json={}).raise_for_status().json()['papers']==[]
            assert client.post('/api/storage',headers=headers,json={'action':'status'}).is_success
            assert client.get('/api/v1/openapi.json').raise_for_status().json()['openapi'].startswith('3.1.')
            paths=client.get('/api/v2/openapi.json').raise_for_status().json()['paths']
            assert all('/'+name in paths for name in ('imports','extensions','sync','explanations','reading-state'))
            assert client.get('/api/v2/documents').status_code==401
            assert client.post('/api/replica',headers=headers,json={'action':'preview','path':str(temp/'test-replica'),'password':os.urandom(20).hex()}).is_success
            for kind in ('v1','v2','control'):
                tok=client.post('/api/developer',headers=headers,json={'action':'rotate','version':kind}).raise_for_status().json()['token']
                auth={'Authorization':'Bearer '+tok}
                assert client.get('/api/v2/documents',headers=auth).status_code==(200 if kind=='v2' else 401)
                assert client.get('/api/v1/papers',headers=auth).status_code==(200 if kind=='v1' else 401)
                assert client.post('/api/v2/extensions',headers=auth,json={'action':'toggle','id':'syntax','value':False}).status_code==(200 if kind=='control' else 401)
                client.post('/api/developer',headers=headers,json={'action':'disable','version':kind}).raise_for_status()
            print('PASS: V2 read/control separation, v1 compatibility and offline encrypted vault preview.',flush=True)
            print('PASS: installed HTTP service, /desk and',len(assets),'linked assets, catalog, storage, OpenAPI.',flush=True)
    finally:
        if (state/'instance').exists():
            key=(state/'instance').read_text('ascii')
            if re.fullmatch('[a-f0-9]{32}',key):(state/('stop-'+key)).touch()
        try:app.wait(timeout=10)
        except subprocess.TimeoutExpired:app.terminate();app.wait(timeout=10)
    # Do not equate a successful HTTP response with successful UI startup.
    subprocess.run(['pwsh','-NoProfile','-File',ROOT/'tools/check_empty_webview.ps1',
                   '-Root',desktop,'-BadMime','-Screenshot',CACHE/'empty-installed-3.6.1.png'],
                   check=True,timeout=95,cwd=ROOT)
    run(desktop/portable.VENDOR/'bin/codex.exe','--version')
    if os.getenv('PLAYWRIGHT_PATH'):
        checks=['check31_ui.cjs','check32_ui.cjs','check33_ui.cjs']
        for test in checks:
            ui_env=dict(os.environ,PS_TEST_ROOT=str(desktop),LOCALAPPDATA=str(temp/'Profile'),CODEX_HOME=str(temp/'Isolated Codex'))
            ui_env.pop('PS_CHECK_PDF',None)
            subprocess.run(['node',ROOT/'tools'/test],env=ui_env,cwd=ROOT,check=True,timeout=300)
    probe=desktop/'保留的个人文件.txt'
    probe.write_text('keep',encoding='utf8')
    run(setup,'/S','/PORTABLE','/DIR='+str(desktop),ok=4)
    data.mkdir(parents=True,exist_ok=True)
    exemplar=data/'keep.txt';exemplar.write_text('keep',encoding='utf8')
    run(desktop/'Uninstall.exe','/S')
    for _ in range(80):
        if not (desktop/'Uninstall.exe').exists():break
        time.sleep(.1)
    assert probe.read_text('utf8')==exemplar.read_text('utf8')=='keep'
    assert not any((desktop/f).exists() for f in ('Uninstall.exe','PaperStudio.exe','paperstudio-cli.exe','.installed','.venv/Scripts/python.exe'))
    left=[p.name for p in desktop.rglob('*') if p.is_file() and p!=probe]
    if left:print('Non-package files left by runtime:',len(left),left[:5])
    print('PASS: silent isolated install, bundled runtime, Unicode path, CLI help, Codex, app imports, clean data, collision refusal, uninstall and user-file preservation.',flush=True)

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--verify',action='store_true')
    args.add_argument('--probe',action='store_true',help='test an in-progress build, never replace distribution')
    options=args.parse_args()
    (ROOT/'dist').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ps-setup-') as directory:
        temp=Path(directory)
        app=build(temp,options.probe)
        if options.verify or options.probe:verify(app,temp)
        if not options.probe:
            out=ROOT/'dist'/EXE
            copy=out.with_suffix('.new')
            shutil.copy2(app,copy)
            os.replace(copy,out)
            digest=sha(out)
            out.with_suffix('.exe.sha256').write_text(digest+'  '+out.name+'\n',encoding='ascii')
            print(out,digest)
