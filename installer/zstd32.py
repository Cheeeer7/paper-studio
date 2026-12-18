"""Pinned native Zstandard for the Windows CPython 3.11 application runtime."""
from __future__ import annotations
import hashlib,io,zipfile,urllib.request
from pathlib import Path

NAME='zstandard-0.25.0-cp311-cp311-win_amd64.whl'
URL='https://files.pythonhosted.org/packages/43/a3/c6155f5c1cce691cb80dfd38627046e50af3ee9ddc5d0b45b9b063bfb8c9/'+NAME
HASH='daab68faadb847063d0c56f361a289c4f268706b598afbf9ad113cbe5c38b6b2'
STAGE=Path(__file__).resolve().parents[1]/'.qa/zstd32'


def files():
    wheel=STAGE/NAME
    if not wheel.exists():
        STAGE.mkdir(parents=True,exist_ok=True)
        with urllib.request.urlopen(URL,timeout=60) as f:data=f.read(8*1024*1024)
        if hashlib.sha256(data).hexdigest()!=HASH:raise ValueError('Unverified Zstandard wheel')
        wheel.write_bytes(data)
    data=wheel.read_bytes()
    if hashlib.sha256(data).hexdigest()!=HASH:raise ValueError('Zstandard wheel hash mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in sorted(archive.namelist()):
            if not name.startswith(('zstandard/','zstandard-0.25.0.dist-info/')) or '..' in name or ':' in name or '\\' in name:raise ValueError('Invalid wheel path')
            yield '.venv/Scripts/Lib/site-packages/'+name,archive.read(name)


if __name__=='__main__':
    for name,data in files():
        dest=STAGE/name.split('site-packages/',1)[1]
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(data)
    print('Verified and staged',NAME)
