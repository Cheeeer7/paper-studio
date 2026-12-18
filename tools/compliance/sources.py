"""Build the unmodified upstream source attachment from the reviewed allowlist.

Python 3.11+, stdlib only. Never executes or extracts a third-party archive.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import os
import re
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HOSTS = {'codeload.github.com', 'download.gnome.org', 'download.libsodium.org',
         'download.osgeo.org', 'files.pythonhosted.org', 'ftp.gnu.org', 'github.com',
         'mupdf.com', 'casper.mupdf.com', 'www.gaia-gis.it', 'release-assets.githubusercontent.com'}


def approved(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password or p.port not in (443, None):
        raise ValueError('Unapproved source host')


class HttpsRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        approved(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_index():
    index = json.loads((ROOT / 'legal/SOURCES.json').read_text('utf8'))
    rows = index['archives']
    if index['schema'] != 1 or not rows or len(set(r['file'].casefold() for r in rows)) != len(rows):
        raise ValueError('Invalid upstream manifest')
    for r in rows:
        approved(r['url'])
        if (not re.fullmatch(r'[A-Za-z0-9._+-]+\.tar\.(gz|xz|bz2)', r['file']) or
                not re.fullmatch('[a-f0-9]{64}', r['sha256']) or not 1 <= r['bytes'] < 2**31):
            raise ValueError('Malformed source entry')
    return index


def verify(path, record):
    if not path.is_file() or path.is_symlink() or path.resolve() != path or path.stat().st_size != record['bytes']:
        raise ValueError('Unexpected source file: ' + record['file'])
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != record['sha256']:
            raise ValueError('Checksum mismatch: ' + record['file'])


def fetch(cache, record, offline):
    path = cache / record['file']
    if path.exists() or offline:
        verify(path, record)
        return path
    for attempt in range(5):
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            part = Path(tmp) / 'source'
            try:
                request = urllib.request.Request(record['url'], headers={'User-Agent':'paper-studio-source-fetch/1'})
                with urllib.request.build_opener(HttpsRedirect()).open(request, timeout=180) as src, part.open('xb') as dst:
                    remaining = record['bytes']
                    while block := src.read(min(remaining + 1, 1024**2)):
                        if len(block) > remaining:
                            raise ValueError('Source exceeds approved length')
                        dst.write(block)
                        remaining -= len(block)
                verify(part, record)
                os.replace(part, path)
                return path
            except OSError:
                if attempt == 4:
                    raise RuntimeError('Cannot retrieve ' + record['file'] + '; no unverified fallback') from None
                time.sleep(2**attempt)


def package(output, cache, offline=False):
    index = read_index()
    name = 'PaperStudio-' + index['version'] + '-ThirdParty-Source.zip'
    output, cache = Path(output).resolve(), Path(cache).resolve()
    for path in (output, cache):
        path.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        files = list(pool.map(lambda r: fetch(cache, r, offline), index['archives']))
    with tempfile.TemporaryDirectory(dir=output) as temp:
        archive = Path(temp) / name
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_STORED) as z:
            for f in [ROOT/'legal/SOURCES.json', ROOT/'legal/REDISTRIBUTION.md', *files]:
                info = zipfile.ZipInfo(f.name, (2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                with f.open('rb') as src, z.open(info, 'w') as dst:
                    shutil.copyfileobj(src, dst, 1024**2)
        with zipfile.ZipFile(archive) as z:
            for r in index['archives']:
                with z.open(r['file']) as f:
                    if hashlib.file_digest(f, 'sha256').hexdigest() != r['sha256']:
                        raise ValueError('Packed source differs: ' + r['file'])
        os.replace(archive, output/name)
    print(name, len(files), 'verified archives,', (output/name).stat().st_size, 'bytes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'dist')
    parser.add_argument('--cache', type=Path, default=ROOT/'.qa/upstream')
    parser.add_argument('--offline', action='store_true', help='Verify cached sources without making requests')
    a = parser.parse_args()
    package(a.output, a.cache, a.offline)
