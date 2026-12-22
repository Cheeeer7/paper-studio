"""Reproduce the Windows core distribution from an explicit source allowlist."""
import hashlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from lxml import etree

ROOT=Path(__file__).resolve().parents[1]
PACKAGE="PaperStudio-Windows-Core.zip"
CLI_VERSION="0.177.4"
CLI_ROOT="desktop/cli/node_modules/@openai/codex-win32-x64/"
VENDOR=CLI_ROOT+"vendor/x86_64-pc-windows-msvc/"
# Only the authenticated native release and its Windows sandbox helpers.
# Do not collect vendor/ recursively: it also contains the optional voice stack.
CLI_HASHES={
    VENDOR+"bin/codex.exe":"a7e945068d6eee4c2f6ffbaf0e7532fb1f2fbee787f87c967c0303d81a19b03b",
    VENDOR+"codex-resources/codex-command-runner.exe":"b5933ab6a17e6226f36ad45631aa387ae6951d0935a2ab1eeb94f05d23b08a8b",
    VENDOR+"codex-resources/codex-windows-sandbox-setup.exe":"f136a2e50461c972a9fd5547aa9a29e5387db9657a4f7088acec691ff3c6a123",
}
LEGAL_FILES=['LICENSE','THIRD-PARTY-NOTICES.txt','SBOM.spdx.json','legal/SOURCES.json','legal/REDISTRIBUTION.md']
FILES=LEGAL_FILES+"""AI_INSTALL.md
PaperStudio.exe
desktop/Launcher.cs
desktop/Version.cs
desktop/shortcut.ps1
使用说明.md
CONTRACT.md
pyproject.toml
uv.lock
install.ps1
paper.py
run_mcp.py
shelf_server.py
start_reader.py
启动书架.cmd
停止书架.cmd
启动问读.cmd
更换密钥.cmd
检查问读直连.cmd
启动桌面阅读.cmd
tools/check_gateway_cors.py
tools/check_recovery.py
tools/check_empty_webview.ps1
tools/EmptyWebView.cs
tools/export_slides.ps1
tools/verify_install.py
tools/package_portable.py
tools/bootstrap.ps1
tools/bootstrap_native.py
tools/build_typeset.cjs
tools/typeset.theme.css
tools/typeset/package.json
tools/typeset/package-lock.json
tools/atlas/build.cjs
tools/atlas/package.json
tools/atlas/package-lock.json
tools/check_portable_archive.py
paperstudio/__init__.py
paperstudio/bridge.py
paperstudio/cli.py
paperstudio/core.py
paperstudio/presentation.py
paperstudio/render.py
paperstudio/server.py
paperstudio/shelf.py
paperstudio/validation.py
paperstudio/workspace.py
paperstudio/research.py
paperstudio/terms.py
paperstudio/lookup.py
paperstudio/vectors.py
paperstudio/webapp.py
paperstudio/jobs.py
paperstudio/page_repair.py
paperstudio/recovery.py
paperstudio/sources.py
paperstudio/delivery.py
paperstudio/gateway.py
static/home.js
static/home.css
static/reading.css
static/reading.js
static/state.js
static/depth.js
static/depth.css
static/typeset.vendor.js
static/typeset.css
static/typeset.js
static/jobs.js
static/jobs.css
templates/home.html
tools/install_semantic.ps1
tools/verify_playback.ps1
desktop/README.md
desktop/build.ps1
desktop/app.manifest
desktop/Program.cs
desktop/Form1.cs
desktop/studio.ico
desktop/LICENSE-J7.txt
desktop/cli/LICENSE.txt
desktop/cli/NOTICE.txt
desktop/cli/package.json
desktop/cli/package-lock.json
desktop/packages/webview2.nupkg
desktop/bin/PaperStudio.exe
desktop/bin/Microsoft.Web.WebView2.Core.dll
desktop/bin/Microsoft.Web.WebView2.WinForms.dll
desktop/bin/WebView2Loader.dll
desktop/bin/LICENSE.txt
desktop/bin/NOTICE.txt
templates/desk.html
static/desk.js
static/desk.css
static/pane.css
static/canopy.svg
static/glacier.svg
tools/refresh_readers.py
tools/qa_workspace.py
tools/qa_workspace.cjs
tools/fixture_public.py
tools/fixture_browser.cjs
skills/paper-studio/references/terms.md
static/ask.js
static/course.css
static/course.js
static/credential.js
static/guides.js
static/icons.svg
static/reader.css
static/reader.js
static/studio.js
static/style.css
templates/master.pptx
templates/reader.html.j2
skills/paper-studio/SKILL.md
skills/paper-studio/agents/openai.yaml
skills/paper-studio/references/ppt-authoring.md
skills/paper-studio/references/original-ppt-prompt.txt""".splitlines()
FILES.extend([CLI_ROOT+"package.json",VENDOR+"codex-package.json",*CLI_HASHES])
FILES.extend(['paperstudio/extensions.py','paperstudio/imports.py','paperstudio/replica.py','paperstudio/lessons.py',
              'static/imports.js','static/imports.css','static/extras.css','static/extras.js','static/comfort.css',
              'static/layout.js','static/reading_eval.js','static/recipe.js','examples/reading.json','examples/bibliography.json'])
FILES.extend(['paperstudio-cli.exe','desktop/Cli.cs','paperstudio/developer.py','paperstudio/providers.py',
              'paperstudio/storage.py','static/settings.css','static/settings.js','DEVELOPER.md',
              'installer/Setup.cs','installer/Common.cs','installer/Remove.cs','installer/build.py','installer/README.md','installer/vc-aliases.txt'])
FILES.extend(['paperstudio/'+name+'.py' for name in ('concept_index','pipeline','deckcheck','codex_session','lab','notebook','cell','manuscript')])
FILES.extend(['static/'+name+'.'+ext for name in ('controls','manuscript','lab') for ext in ('css','js')])
FILES.extend(['installer/science.py','installer/enable_torch.py','installer/science-requirements.txt','installer/science-lock.txt','installer/science-tokenizers-LICENSE.txt','skills/research/K-Dense-LICENSE.md'])
FILES.extend(['skills/research/'+name+'/SKILL.md' for name in ('scientific-writing','scientific-visualization','literature-review','scientific-critical-thinking','remote-sensing','tensor-lab','derivation','literary-editing')])
FILES.extend(['paperstudio/'+name+'.py' for name in ('organizer','topic_worker','atlas','teaching','optimize','docview')])
FILES.extend(['static/'+name+'.'+ext for name in ('organizer','teaching','atlas','docview') for ext in ('js','css')])
FILES.extend(['paperstudio/entries.py','static/entries.js','static/entries.css','tools/check_entries.py'])
FILES.extend(['paperstudio/cli_provider.py','paperstudio/usage.py','static/usage.js','static/usage.css'])
FILES.extend(['static/appearance.js','static/appearance.css','static/jackets.js','static/jackets.css'])
FILES.extend(['paperstudio/'+name+'.py' for name in ('jackets','jacket_art','jacket_draw','jacket_figures')])
FILES.extend(['static/atlas.vendor.js','static/atlas.worker.js','static/atlas.LICENSE.txt','static/optimize.js','installer/zstd32.py','tools/build_docview.cjs','tools/docview-package.json','tools/docview-lock.json','static/docvendor/manifest.json'])
DV_HASHES={'static/docvendor/'+n:sha for n,sha in json.loads((ROOT/'static/docvendor/manifest.json').read_text('utf8'))['files'].items()}
if any('..' in Path(n).parts or not re.fullmatch(r'[a-zA-Z0-9._/-]+',n) or not re.fullmatch('[a-f0-9]{64}',sha) for n,sha in DV_HASHES.items()):raise ValueError('Unexpected reader component')
DV_HASHES.update({'paperstudio/svg_runtime/resvg_py.pyd':'9bbd3bf155c211e9370db13610b004ad5ac45d2228388e7ea43e1b5587c095d9',
 'paperstudio/svg_runtime/LICENSE':'753a9e3c09cece8584467a0f605e065005c2a5e5c6da4f0cbb0493d2d52b96f6',
 'paperstudio/svg_runtime/NOTICE.txt':'62c1a27069320602817fffaa0458f059e987d4cc5034c4385a7de259c1989efa'})
FILES.extend(DV_HASHES)
FILES.extend(['paperstudio/'+s+'.py' for s in ('jacket_svg','reading_state','study_review','fastpath','activity')])
FILES.extend(['static/reading-state.js','static/flow36.js','static/learning.js','static/preferences36.js','static/studio36.css'])
FILES.extend(['paperstudio/chunks37.py','paperstudio/structure37.py',
              'paperstudio/evidence37.py','paperstudio/evidence_store37.py',
              'static/evidence37.js','static/evidence37.css',
              'static/ask-media.js','static/ask-media.css'])
FILES.extend(['tools/'+s+'.py' for s in ('check_art36','check_study36','check_persistence36','upgrade_snapshot','check_flow36')])
secret=re.compile(rb"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{32,}|-----BEGIN (?:OPENSSH |RSA |EC |ENCRYPTED )?PRIVATE KEY-----")


def write(z,name,data):
    entry=ZipInfo(name,(2020,1,1,0,0,0))
    entry.compress_type=ZIP_DEFLATED
    z.writestr(entry,data,compresslevel=9)


def clean_master(source):
    """Drop printing/device metadata and Office personal properties from the distribution only."""
    dst=io.BytesIO()
    with ZipFile(io.BytesIO(source)) as src, ZipFile(dst,"w") as out:
        for n in src.namelist():
            if n.startswith("ppt/printerSettings/") or n=="docProps/thumbnail.jpeg":continue
            data=src.read(n)
            if n.endswith((".rels",".xml")):
                root=etree.fromstring(data);dirty=False
                if n.endswith(".rels"):
                    for child in list(root):
                        if child.get("Type","").rsplit("/",1)[-1] in ("thumbnail","printerSettings"):
                            root.remove(child);dirty=True
                elif n=="[Content_Types].xml":
                    for child in list(root):
                        if "printerSettings" in child.get("ContentType","") or child.get("PartName")=="/docProps/thumbnail.jpeg":
                            root.remove(child);dirty=True
                elif n=="docProps/core.xml":
                    for child in list(root):root.remove(child)
                    dirty=True
                elif n=="docProps/app.xml":
                    for child in root:
                        if etree.QName(child).localname in {"Company","Manager","HyperlinkBase","Template"}:
                            child.text=None;dirty=True
                if dirty:data=etree.tostring(root,encoding="utf-8",xml_declaration=True,standalone=True)
            if secret.search(data):raise ValueError("Unexpected credential in template")
            write(out,n,data)
    return dst.getvalue()


def write_native(out,name,path):
    entry=ZipInfo(name,(2020,1,1,0,0,0))
    entry.compress_type=ZIP_DEFLATED
    digest=hashlib.sha256()
    with path.open('rb') as src, out.open(entry,'w') as dst:
        while block:=src.read(1024*1024):
            digest.update(block)
            dst.write(block)
    if digest.hexdigest()!=CLI_HASHES[name]:raise ValueError("Codex binary differs from pinned release: "+name)
    return {"path":name,"bytes":entry.file_size,"sha256":digest.hexdigest()}


def pack(release=None):
    release=Path(release) if release is not None else ROOT/"dist"
    release.mkdir(exist_ok=True)
    vendor=json.loads((ROOT/VENDOR/"codex-package.json").read_text("utf-8"))
    if vendor.get("version")!=CLI_VERSION or vendor.get("entrypoint")!="bin/codex.exe" or vendor.get("target")!="x86_64-pc-windows-msvc":
        raise ValueError("Incorrect Codex version or platform")
    fd,tmp=tempfile.mkstemp(suffix=".zip",dir=release);os.close(fd);tmp=Path(tmp)
    try:
        manifest=[]
        with ZipFile(tmp,"w") as out:
            for name in FILES:
                p=ROOT/name
                if p.resolve()!=p or not p.is_file():raise ValueError("Invalid input: "+name)
                if name in CLI_HASHES:
                    manifest.append(write_native(out,name,p))
                    continue
                data=p.read_bytes()
                if name in DV_HASHES:
                    if hashlib.sha256(data).hexdigest()!=DV_HASHES[name]:raise ValueError('Changed reader dependency: '+name)
                elif name=="templates/master.pptx":data=clean_master(data)
                elif secret.search(data) or re.search(rb"(?i)[a-z]:[\\/]+users[\\/]+[^\\/\s]+[\\/]",data) or os.fsencode(str(ROOT).lower()) in data.lower():
                    raise ValueError("Unexpected embedded credential or machine-specific path: "+name)
                write(out,name,data)
                manifest.append({"path":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()})
            write(out,"MANIFEST.json",json.dumps({"name":"paper-studio","platform":"windows-x64","layout":3,"codex":CLI_VERSION,"files":manifest},ensure_ascii=False,indent=2).encode("utf-8"))
        with ZipFile(tmp) as z:
            if z.testzip() or len(z.namelist())!=len(FILES)+1 or set(z.namelist())!=set(FILES)|{"MANIFEST.json"}:raise ValueError("ZIP verification failed")
        dest=release/PACKAGE;os.replace(tmp,dest)
        with dest.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
        (release/(PACKAGE+".sha256")).write_text(f"{digest}  {PACKAGE}\n",encoding="ascii")
        print(f"{dest}\n{dest.stat().st_size} bytes, {len(manifest)+1} files\nSHA256 {digest}")
    finally:tmp.unlink(missing_ok=True)

if __name__=="__main__":pack()
