"""Pinned, offline research tools. Never installed into the service interpreter.

To stage from scratch on Windows x64, run `python installer/science.py --stage`.
The consuming builder also checks BUNDLE_SHA256 while writing the final ZIP.
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import subprocess

SRC=Path(__file__).resolve().parent
ROOT=SRC.parent
STAGE=ROOT/'.qa/science'
PKGS=STAGE/'pkgs'
PYTHON=ROOT/'.qa/installer-runtime/cpython-3.11.16-windows-x86_64-none/python.exe'
WEBVIEW=STAGE/'WebView2.exe'
WEB_URL=('https://msedge.sf.dl.delivery.mp.microsoft.com/filestreamingservice/files/'
         '43207df9-e138-4c66-b6d4-73b5f82d6702/MicrosoftEdgeWebView2RuntimeInstallerX64.exe')
WEB_HASH='00e9d4b9a1fc262393234092f4aa5ec565479caed2801d2df01634a7429674eb'
LOCK=SRC/'science-lock.txt'
LOCK_HASH='e6c8aa63dbabac95280cc08239a93cb44832c138955a420651e660262f1c485f'
# PyPI tokenizers 0.22.2 sdist: tokenizers/LICENSE (missing from the Windows wheel).
TOKEN_LICENSE=SRC/'science-tokenizers-LICENSE.txt'
LICENSE_HASH='c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4'
BUNDLE_SHA256='31a25c92dc784ea0a8647bc8f47221ec085036900aab7b9f1aee3fa0cafe2655'
VC_ALIASES=set((SRC/'vc-aliases.txt').read_text('ascii').splitlines())
VC_EXCLUDED=VC_ALIASES|{'torch/lib/msvcp140.dll'}
EXCLUDED=VC_EXCLUDED|{'torch/lib/libiomp5md.dll','torch/lib/libiompstubs5md.dll'}
PUBLIC_BUNDLE_SHA256='49cbe02faca77d643c774f36f8e95158c729bafbcd04df8bc06a517ce74d8965'


def digest(src):
    if isinstance(src,bytes):return hashlib.sha256(src).hexdigest()
    with src.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def verify_webview():
    if WEBVIEW.stat().st_size!=295406344 or digest(WEBVIEW)!=WEB_HASH:
        raise ValueError('WebView2 x64 offline installer has changed')
    script="""$ErrorActionPreference='Stop'
$s=Get-AuthenticodeSignature -LiteralPath 'WebView2.exe'
if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject -notmatch '^CN=Microsoft Corporation, O=Microsoft Corporation,'){throw 'Invalid WebView2 publisher or signature'}"""
    subprocess.run([Path(os.environ['WINDIR'])/'System32/WindowsPowerShell/v1.0/powershell.exe','-NoProfile','-NonInteractive','-Command',script],cwd=STAGE,check=True,timeout=100,env={k:v for k,v in os.environ.items() if k.upper()!='PSMODULEPATH'})


def stage():
    if digest(LOCK)!=LOCK_HASH:raise ValueError('Unreviewed research lock')
    (STAGE/'tmp').mkdir(exist_ok=True,parents=True)
    env=dict(os.environ,TEMP=str(STAGE/'tmp'),TMP=str(STAGE/'tmp'),UV_CACHE_DIR=str(STAGE/'cache'),UV_HTTP_TIMEOUT='300')
    if not WEBVIEW.is_file():
        part=WEBVIEW.with_suffix('.partial')
        subprocess.run(['curl.exe','--fail','--silent','--show-error','--retry','4','--location','--proto','=https',
                        '--proto-redir','=https','--output',part,WEB_URL],env=env,check=True)
        if digest(part)!=WEB_HASH: raise ValueError('Unexpected WebView2 binary')
        part.replace(WEBVIEW)
    verify_webview()
    subprocess.run(['uv','pip','install','--no-config','--python',PYTHON,'--only-binary',':all:',
                    '--target',PKGS,'--require-hashes','--no-installer-metadata','--link-mode','copy','-r',LOCK],env=env,check=True)


def include(name):
    # No generated launcher scripts (they encode the builder's interpreter path),
    # user configuration, package-manager files, C++ SDK, or development-only tests.
    p=PurePosixPath(name)
    if name.startswith(('bin/','Scripts/','share/','torch/include/','torch/share/','torch/csrc/','torch/bin/')):return False
    if {'__pycache__','tests','test'} & set(p.parts):return False
    if p.suffix.lower() in {'.pyc','.pdb','.lib','.exp','.h','.hpp','.pxd'}:return False
    if p.name in {'direct_url.json','INSTALLER','REQUESTED','uv_cache.json'}:return False
    return True


def manifest():
    # Keep only paths actually owned by the pinned wheels and write a filtered
    # RECORD so auditing tools see the bytes delivered, not absent test assets.
    if digest(LOCK)!=LOCK_HASH or digest(TOKEN_LICENSE)!=LICENSE_HASH:raise ValueError('Research package lock/license changed')
    records=sorted(PKGS.glob('*.dist-info/RECORD'),key=lambda p:p.parent.name)
    if len(records)!=93:raise ValueError(f'Expected 93 research wheels; found {len(records)}. Run installer/science.py --stage')
    seen=set()
    for record in records:
        record_name=record.parent.name+'/RECORD'
        out=io.StringIO();writer=csv.writer(out,lineterminator='\n')
        with record.open('r',encoding='utf-8',newline='') as f:
            entries=sorted(csv.reader(f))
        for name,h,size in entries:
            if name==record_name or not include(name):continue
            if not name or ':' in name or '\\' in name or '..' in name.split('/') or PurePosixPath(name).is_absolute():raise ValueError(name)
            if name.casefold() in seen:raise ValueError('Duplicate package path: '+name)
            seen.add(name.casefold())
            if not h.startswith('sha256='):raise ValueError('Missing wheel checksum: '+name)
            sha=base64.urlsafe_b64decode(h[7:]+'==').hex()
            writer.writerow((name,h,size))
            yield '.science/pkgs/'+name,PKGS/name,sha
        writer.writerow((record_name,'',''))
        body=out.getvalue().encode('utf-8')
        yield '.science/pkgs/'+record_name,body,digest(body)
    # This duplicate belongs only to the historic input digest. None of the
    # Visual C++ DLLs are distributed in public installers.
    msvc=PKGS/'sklearn/.libs/msvcp140.dll'
    yield '.science/pkgs/torch/lib/msvcp140.dll',msvc,digest(msvc)
    yield '.science/licenses/tokenizers-LICENSE.txt',TOKEN_LICENSE,LICENSE_HASH
    yield '.science/requirements.txt',LOCK,LOCK_HASH
    yield '.science/WebView2.exe',WEBVIEW,WEB_HASH


def files():
    verify_webview()
    original=hashlib.sha256();removed=set()
    for name,src,expected in manifest():
        # Authenticate the unmodified upstream contents *before* projecting
        # the release allowlist and normalizing RECORD ownership.
        actual=digest(src)
        if actual!=expected:raise ValueError('Changed staged file: '+name)
        original.update(name.encode()+b'\0'+bytes.fromhex(actual))
        rel=name.removeprefix('.science/pkgs/')
        if rel in EXCLUDED:
            removed.add(rel)
            continue
        if name.endswith('.dist-info/RECORD'):
            out=io.StringIO()
            rows=csv.reader(io.StringIO(src.decode('utf8')))
            csv.writer(out,lineterminator='\n').writerows(row for row in rows if row[0] not in EXCLUDED)
            src=out.getvalue().encode('utf8')
        yield name,src
    if original.hexdigest()!=BUNDLE_SHA256 or removed!=EXCLUDED or len(removed)!=11:
        raise ValueError('Unexpected research runtime or redistributables')


def check(read_files=True):
    verify_webview()
    result=hashlib.sha256();count=0;longest=0
    for name,src,expected in manifest():
        longest=max(longest,len(name));count+=1
        if read_files and digest(src)!=expected:raise ValueError('Changed staged file: '+name)
        result.update(name.encode()+b'\0'+bytes.fromhex(expected))
    print('Science files',count,'max path',longest,'SHA-256',result.hexdigest(),flush=True)
    if BUNDLE_SHA256 and result.hexdigest()!=BUNDLE_SHA256:raise ValueError('Unexpected research runtime')


SMOKE='''
import sys,os,io
from pathlib import Path
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
import numpy as np,scipy,pandas,statsmodels.api,sympy,sklearn,matplotlib,seaborn,plotly,openpyxl,docx
import IPython,ipykernel,jupyter_client,nbformat,matplotlib_inline
import rasterio,pyogrio,geopandas,shapely,pyproj,xarray
import einops
from matplotlib import pyplot as plt
if (Path(sys.argv[1])/'torch/lib/libiomp5md.dll').is_file():
    import torch,transformers
    from transformers import BertConfig,BertModel
    assert torch.version.cuda is None and not torch.cuda.is_available()
    torch.manual_seed(7);torch.set_num_threads(1)
    net=BertModel(BertConfig(vocab_size=16,hidden_size=8,num_hidden_layers=1,num_attention_heads=2,intermediate_size=16)).eval()
    with torch.no_grad():assert net(torch.tensor([[1,2,3]])).last_hidden_state.shape==(1,3,8)
    print('PASS: optional CPU BertModel',torch.__version__,transformers.__version__)
else:
    assert not (Path(sys.argv[1])/'torch/lib/libiompstubs5md.dll').exists()
    assert sklearn.__version__ and np.sum(np.arange(5))==10
    print('Testing default installation without optional Intel OpenMP')
assert pyproj.CRS.from_epsg(4326).is_geographic and rasterio.crs.CRS.from_epsg(3857).is_projected
assert not geopandas.GeoSeries([shapely.Point(0,0)],crs='EPSG:4326').to_crs(3857).is_empty.any()
buf=io.BytesIO();plt.plot([0,1],[0,2]);plt.savefig(buf,format='png');assert buf.getvalue().startswith(b'\\x89PNG');plt.close()
buf=io.BytesIO();d=docx.Document();d.add_paragraph('文档输出');d.save(buf);assert docx.Document(buf).paragraphs[0].text=='文档输出'
nbformat.validate(nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell('2+2')]))
print('PASS: offline research imports, projections, PNG, DOCX and Notebook')
'''


def smoke(python=PYTHON,pkgs=PKGS):
    tmp=STAGE/'tmp';tmp.mkdir(exist_ok=True,parents=True)
    env=dict({k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','COMSPEC','SYSTEMDRIVE','PATHEXT')},USERPROFILE=str(tmp),LOCALAPPDATA=str(tmp),APPDATA=str(tmp),PATH=str(Path(os.environ['WINDIR'])/'System32'),TEMP=str(tmp),TMP=str(tmp),MPLBACKEND='Agg',MPLCONFIGDIR=str(tmp/'mpl'),
             HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HOME=str(tmp/'hf'),IPYTHONDIR=str(tmp/'ipy'),JUPYTER_CONFIG_DIR=str(tmp/'jupyter'),
             HF_HUB_DISABLE_TELEMETRY='1',PROJ_NETWORK='OFF',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    subprocess.run([python,'-I','-X','utf8','-B','-c',SMOKE,pkgs],cwd=tmp,env=env,check=True,timeout=600)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',action='store_true');parser.add_argument('--smoke',action='store_true')
    params=parser.parse_args()
    if params.stage:stage()
    check()
    if params.smoke:smoke()

