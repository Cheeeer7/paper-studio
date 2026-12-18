"""Collect supplemental runtime notices from hash-verified upstream archives.

Run after sources.py when updating a dependency. Never extract paths or run code.
"""
from pathlib import Path
import argparse
import re
import tarfile
from sources import ROOT,read_index,verify


def collect(cache):
    included={}
    for row in read_index()['archives']:
        name=row['file']
        if not name.startswith(('mupdf-','libxml2-','libxslt-','libiconv-','freexl-','libspatialite-',
                'libzmq-','libsodium-','geos-','PROJ-','fribidi-','gdal-')):continue
        file=cache.resolve()/name
        verify(file,row)
        with tarfile.open(file) as archive:
            for member in archive:
                if not member.isfile() or not 1<=member.size<=250000:continue
                if not re.fullmatch(r'(?i)(?:COPYING(?:\.LIB)?|LICENSE(?:\.txt|\.md)?|Copyright|NOTICE)',Path(member.name).name):continue
                if member.name.count('/')!=1 and not (name.startswith('mupdf-') and '/thirdparty/' in member.name or '/resources/fonts/' in member.name or '/src/control_points/' in member.name):continue
                with archive.extractfile(member) as f:raw=f.read()
                try:text=raw.decode('utf-8-sig')
                except UnicodeDecodeError:text=raw.decode('latin-1')
                included.setdefault(text.replace('\r\n','\n').strip(),[]).append(member.name)
    lines=['Supplemental notices from the exact upstream source archives in legal/SOURCES.json.','',
           'Individual source files may have additional notices. Optional upstream modules','are not necessarily present or enabled in the Windows build.','']
    for text,labels in sorted(included.items(),key=lambda entry:entry[1][0]):
        lines.extend(['='*78,*sorted(labels),'-'*78,text,''])
    if len(included)<15:raise ValueError('Missing notices')
    print(len(included),'distinct upstream notice texts')
    return '\n'.join(lines)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,default=ROOT/'.qa/upstream')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args();text=collect(args.cache)
    path=ROOT/'tools/compliance/upstream-notices.txt'
    if args.check:
        if path.read_text('utf8')!=text:raise ValueError('Stale upstream notices')
    else:path.write_text(text,'utf8',newline='\n')
