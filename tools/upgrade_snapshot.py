"""Preflight for the staged installer, using only the verified *new* interpreter.

Never launches the previous installation, imports its modules or opens writable
connections to old databases. Quiescent previous workers can resume from SQLite.
"""
from __future__ import annotations
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time
import uuid


def _checked(path):
    if not path.is_absolute() or path.drive.startswith('\\\\') or path==path.parent or '..' in path.parts or path.resolve()!=path:
        raise ValueError('Unsafe path')
    return path


def quiesce(old,local):
    """Stop only this installation's idle loopback service. Never interrupt user jobs."""
    import http.client
    identity=hashlib.sha256(os.path.normcase(str(old)).encode('utf-8')).hexdigest()[:16]
    state=local/'Shelf'/identity;record=state/'instance'
    if not record.is_file():return
    key=_checked(record).read_text('ascii')
    if not re.fullmatch('[a-f0-9]{32}',key):raise ValueError('Invalid launch record')
    client=http.client.HTTPConnection('127.0.0.1',8765,timeout=5)
    try:
        try:client.request('HEAD','/')
        except ConnectionRefusedError:return
        r=client.getresponse();r.read()
        if r.status!=200 or r.getheader('X-PaperStudio-Shelf-Instance')!=key:return
        client.request('POST','/api/jobs',body='{}',headers={'Origin':'http://127.0.0.1:8765','X-Studio':'2','Content-Type':'application/json'})
        r=client.getresponse()
        if r.status!=200:raise ValueError('Cannot confirm service state')
        rows=json.loads(r.read(16*1024**2))['items']
        if any(x['state'] in ('running','waiting') or (x.get('jacket') or {}).get('state') in ('drawing','waiting') for x in rows):
            raise ValueError('Active processing')
    finally:client.close()
    if record.read_text('ascii')!=key:raise ValueError('Server changed during upgrade')
    _checked(state/('stop-'+key)).touch()
    for _ in range(120):
        if not record.exists():
            # The marker disappears just before the Python interpreter exits.
            time.sleep(.8);return
        time.sleep(.1)
    raise ValueError('The previous service is still active')


def snapshot(old):
    old=_checked(old);local=Path(os.environ['LOCALAPPDATA'])/'PaperStudio'
    if not (old/'.installed').is_file():raise ValueError('Not a Paper Studio installation')
    override=os.environ.get('PAPERSTUDIO_DATA_DIR','')
    install=hashlib.sha256(os.path.normcase(str(old)+'|'+override).encode('utf-8')).hexdigest()[:20]
    reg=local/'Storage'/'libraries-v1.json';legacy=local/'Storage'/(install+'.json')
    config=reg if reg.exists() and not override else legacy
    if config.exists():
        data=json.loads(_checked(config).read_text('utf-8-sig'));source=_checked(Path(data['root']))
        if data.get('library_id'):
            marker=_checked(source/'workspace/.library-id')
            if marker.read_text('ascii').strip()!=data['library_id']:raise ValueError('Library identity changed')
    else:source=_checked(Path(override) if override else local/'Data'/install)
    if old==source or old in source.parents:raise ValueError('Installed program mixed with user data')
    quiesce(old,local)
    db=source/'workspace/studio.sqlite'
    if not db.is_file():
        if config.exists() or (source/'library').is_dir() and any((source/'library').glob('*/ingestion.json')):
            raise ValueError('Reconnect your data disk first')
        return None
    # Keep snapshots on the same protected data volume, not in the install tree.
    directory=_checked(source/'workspace/backups');directory.mkdir(exist_ok=True)
    prefix='upgrade-'+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8]
    def copy(path,name):
        target=directory/name;temporary=target.with_suffix('.tmp')
        try:
            with contextlib.closing(sqlite3.connect(_checked(path).as_uri()+'?mode=ro',uri=True,timeout=5)) as src:
                src.execute('PRAGMA trusted_schema=OFF')
                if path==db:
                    if not src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='records'").fetchone():raise ValueError('Invalid data store')
                    if src.execute("SELECT 1 FROM sqlite_master WHERE name='study_jobs'").fetchone() and src.execute("SELECT 1 FROM study_jobs WHERE state='running'").fetchone():raise ValueError('Active processing')
                with contextlib.closing(sqlite3.connect(temporary)) as dst:
                    src.backup(dst,pages=512,sleep=.1)
                    if dst.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Backup integrity')
            os.replace(temporary,target)
        finally:temporary.unlink(missing_ok=True)
    copy(db,prefix+'.sqlite')
    imports=source/'library/.imports/catalog.sqlite'
    if imports.is_file():copy(imports,prefix+'.imports-backup')
    return directory/(prefix+'.sqlite')


if __name__=='__main__':snapshot(Path(sys.argv[1]))
