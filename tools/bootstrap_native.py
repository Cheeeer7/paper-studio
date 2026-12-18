"""Restore only the signed-off SVG extension; verify the checkout's other native inputs."""
import hashlib
import os
from pathlib import Path
import tempfile
import urllib.request
import zipfile

from package_portable import CLI_HASHES, DV_HASHES, ROOT, CLI_ROOT, VENDOR

WHEEL = 'resvg_py-0.5.0-cp310-abi3-win_amd64.whl'
URL = 'https://files.pythonhosted.org/packages/fe/53/aa8f92ce6eb2f97095d8b6359a1613c5a5ee0aa9b1a33434df9294362979/' + WHEEL
SHA = '1f6b8956c4143dbfe107bcd35799d0dfd778a40a8cd537893c0bf489898a6c3c'
EXTENSION = 'paperstudio/svg_runtime/resvg_py.pyd'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def restore():
    extension = ROOT / EXTENSION
    if extension.is_file() and digest(extension) == DV_HASHES[EXTENSION]:
        return
    cache = ROOT / '.qa'
    cache.mkdir(exist_ok=True)
    if cache.resolve() != cache or extension.parent.resolve() != extension.parent:
        raise ValueError('Refusing to restore into redirected directories.')
    wheel = cache / WHEEL
    if not wheel.exists():
        with urllib.request.urlopen(URL, timeout=100) as response:
            data = response.read(4 * 1024 * 1024)
        if hashlib.sha256(data).hexdigest() != SHA:
            raise ValueError('Unexpected SVG renderer wheel.')
        with wheel.open('xb') as f:
            f.write(data)
    if wheel.resolve() != wheel or digest(wheel) != SHA:
        raise ValueError('Unverified SVG renderer cache: ' + str(wheel))
    with zipfile.ZipFile(wheel) as z:
        binary = z.read('resvg_py/resvg_py.pyd')
        license_text = z.read('resvg_py-0.5.0.dist-info/licenses/LICENSE')
    if (hashlib.sha256(binary).hexdigest() != DV_HASHES[EXTENSION]
            or license_text != extension.with_name('LICENSE').read_bytes()):
        raise ValueError('SVG renderer binary or license mismatch.')
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as staged:
        staged.write(binary)
    os.replace(staged.name, extension)


if __name__ == '__main__':
    restore()
    files = {**CLI_HASHES, **DV_HASHES,
             CLI_ROOT + 'package.json': '1c8573719eb01b9730503dc8d4707d4077434244eeeeb71787b2d2173f556763',
             VENDOR + 'codex-package.json': 'df2a86a9e92a784b587b1a28211cd24e8a4d50b18f0dff900b5b267548d80174'}
    for name, expected in files.items():
        path = ROOT / name
        if path.resolve() != path or digest(path) != expected:
            raise ValueError('Unverified release dependency: ' + name)
    print('Verified', len(files), 'document, SVG and CLI inputs')
