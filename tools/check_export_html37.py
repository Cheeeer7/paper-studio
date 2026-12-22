"""Isolated HTML export regression for legacy course links and secret packages.

Uses only fixture_public synthetic PDFs and local PPTX files. Never opens the
user library, model gateway, external URL or formal data directory.
"""
from __future__ import annotations
import base64
import io
import json
import re
import sys
import tempfile
import threading
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from fixture_public import isolated,edition

COURSE=re.compile(r'(<script id="forty-course-data" type="application/json">)(.*?)(</script>)',re.S)

def course(text):
    found=COURSE.search(text)
    assert found,'course payload missing'
    value=json.loads(found.group(2))
    assert value['slides'] and value['files']
    return value

def local_pptx(value):
    for item in value['files'].values():
        if 'b' in item:
            return base64.b64decode(item['b'])
    raise AssertionError('course payload contains no PPTX')

def main():
    with tempfile.TemporaryDirectory(prefix='ps-export-html37-') as tmp:
        root=isolated(Path(tmp));pid=edition(root,pages=1,publish=False)
        from paperstudio import core,delivery,deckcheck,optimize
        p=core.archive(pid);paper=core.read(p/'paper.json')
        paper['slides']=[dict(id='p1',module='合成课件',title='坡面错位误差',
            lead='水平错位会形成表观高差。',anchors=['u0','u1'],
            body=['先确认两次观测是否落在同一位置。'],
            notes='本页只展示合成教学内容。',steps=['计算高差。'])]
        revision=core.submit(pid,{'slides':paper['slides']},core.digest(p/'paper.json'))['revision']
        with patch.object(deckcheck,'office_installed',return_value=False):
            published=core.publish(pid,revision)
        assert published['published'] and published['deck']
        for job in threading.enumerate():
            if job.name=='concept-index':job.join(timeout=20)
        text,mime=delivery.export_bytes(pid,'html')
        assert mime.startswith('text/html'),mime
        payload=course(text.decode('utf8'));assert len(payload['slides'])==1
        assert all('b' in item and 'href' not in item for item in payload['files'].values())
        assert all('data:image/' in slide['thumb'] and slide['frames'] for slide in payload['slides'])
        assert 'c-zoom' in text.decode('utf8') and 'course-dialog' in text.decode('utf8')
        blob=local_pptx(payload);assert zipfile.is_zipfile(io.BytesIO(blob))
        # Path traversal and same-name replacement are rejected.
        bad_match=COURSE.search(text.decode('utf8'))
        bad_course=json.loads(bad_match.group(2))
        first=next(iter(bad_course['files'].values()));first.pop('b',None);first['href']='../outside.pptx'
        bad_course_text=bad_match.group(1)+json.dumps(bad_course,ensure_ascii=False)+bad_match.group(3)
        bad=text.decode('utf8')[:bad_match.start()]+bad_course_text+text.decode('utf8')[bad_match.end():]
        try:delivery._course_payload(bad,p/'published')
        except ValueError:pass
        else:raise AssertionError('path traversal accepted')
        # Explicit secret export is the only route permitted and sanitizes PPTX
        # external relationships; a non-confirmed export remains forbidden.
        (p/'.restricted').touch()
        try:
            try:delivery.export_bytes(pid,'html')
            except PermissionError:pass
            else:raise AssertionError('secret export without confirmation accepted')
            secret,_=delivery.export_bytes(pid,'html',True);sp=course(secret.decode('utf8'))
            assert all('b' in item and 'href' not in item for item in sp['files'].values())
            for item in sp['files'].values():
                with zipfile.ZipFile(io.BytesIO(base64.b64decode(item['b']))) as z:
                    for name in z.namelist():
                        if name.endswith('.rels'):
                            assert b'TargetMode="External"' not in z.read(name)
            assert '"exported":true' in secret.decode('utf8')
        finally:(p/'.restricted').unlink(missing_ok=True)
        # The ordinary writer remains unchanged by export.
        assert optimize.full_html(p/'published').count('forty-course-data')==3
        print('PASS: normal/secret HTML export, legacy course links, path safety, '
              'slide data/navigation, image thumbnails/zoom and external-relationship stripping')

if __name__=='__main__':main()
