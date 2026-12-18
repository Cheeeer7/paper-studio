"""Enable CPU Torch from a user's independently obtained Intel OpenMP wheel.

No downloads, package-manager execution, shell integrations or system installs.
The optional files belong to the user, outside the application uninstall list.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
PACKAGE='intel_openmp-2025.3.1'
WHEEL_SHA='bf325e802d9f52f95ca8d2558bb66f30d1839aed30426533063a78a3587e9035'
LIBRARIES={
    'libiomp5md.dll':'d41a71c38f627a95748596820ab380135dcccc4ceecd6fe7d4e247d015bf55a4',
    'libiompstubs5md.dll':'137dd44f652a926eb540861994c58ea24ebfbf6b45886ac964a68c5742549c47',
}


def inspect(wheel):
    with wheel.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest()!=WHEEL_SHA:
            raise ValueError('Expected the original intel_openmp-2025.3.1-py2.py3-none-win_amd64.whl from PyPI.')
        src.seek(0)
        with zipfile.ZipFile(src) as package:
            license_text=package.read(PACKAGE+'.dist-info/LICENSE.txt')
            for name,digest in LIBRARIES.items():
                with package.open(PACKAGE+'.data/data/Library/bin/'+name) as stream:
                    if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:
                        raise ValueError('Incorrect OpenMP library: '+name)
        return license_text


def enable(wheel,license_text):
    pkgs=ROOT/'.science/pkgs'
    target=pkgs/'torch/lib'
    python=ROOT/'.venv/Scripts/python.exe'
    if (os.name!='nt' or not (ROOT/'.installed').is_file() or not target.is_dir()
            or not python.is_file() or target.resolve()!=target or python.resolve()!=python):
        raise ValueError('Run this command inside an installed Windows copy of Paper Studio.')
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError('Read the license and choose interactively in a terminal.')
    print(license_text.decode('utf-8-sig'))
    print('\n仅从你提供的文件启用此安装内的 CPU PyTorch，不改动系统。卸载后自备文件会保留。')
    if input('若接受上述 Intel 条款并选择安装，请输入 ACCEPT；其余输入取消：').strip()!='ACCEPT':
        print('已取消，未安装。')
        return
    with wheel.open('rb') as src:
        if hashlib.file_digest(src,'sha256').hexdigest()!=WHEEL_SHA:
            raise ValueError('Wheel changed during confirmation.')
        src.seek(0)
        with zipfile.ZipFile(src) as package:
            files={name:package.read(PACKAGE+'.data/data/Library/bin/'+name) for name in LIBRARIES}
    files[PACKAGE+'-LICENSE.txt']=license_text
    created=[]
    try:
        for name,data in files.items():
            path=target/name
            if path.resolve()!=path:raise ValueError('Unexpected redirected library path.')
            if path.exists():
                if path.read_bytes()!=data:raise ValueError('Refusing to overwrite an existing file: '+name)
                continue
            with path.open('xb') as f:
                created.append(path)
                f.write(data)
        with tempfile.TemporaryDirectory(prefix='ps-torch-') as tmp:
            env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','COMSPEC','SYSTEMDRIVE','PATHEXT')}
            env.update(PATH=str(Path(os.environ['WINDIR'])/'System32'),TEMP=tmp,TMP=tmp,HF_HOME=tmp,
                       HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
            code=('import sys;sys.path.insert(0,sys.argv[1]);import torch;'
                  'from transformers import BertConfig,BertModel;'
                  'assert torch.version.cuda is None and (torch.arange(4).sum().item()==6);'
                  'print("CPU PyTorch",torch.__version__)')
            subprocess.run([python,'-B','-I','-c',code,pkgs],cwd=tmp,env=env,check=True,timeout=240)
    except BaseException:
        for path in created:
            if path.resolve()==path and path.is_file() and path.read_bytes()==files[path.name]:
                path.unlink()
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wheel',type=Path,required=True)
    parser.add_argument('--check',action='store_true',help='Validate hashes only; never install or accept terms.')
    args=parser.parse_args()
    try:
        license_text=inspect(args.wheel)
        if args.check:print('Intel OpenMP 2025.3.1 wheel and both DLL hashes verified. No files installed.')
        else:enable(args.wheel,license_text)
    except (OSError,ValueError,EOFError,subprocess.SubprocessError) as exc:
        parser.exit(1,str(exc)+'\n')
