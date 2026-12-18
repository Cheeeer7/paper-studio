"""Rebuild the release SBOM and attribution rollup from an isolated Windows install.

No imports from the installed application, no user settings and no network.
Only explicit package trees are read. Invoke with --check to compare, not write.
"""
from __future__ import annotations

import argparse
import email.parser
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
PROJECT = 'https://github.com/Cheeeer7/paper-studio'
VERSION = '3.6.1'
NA = 'NOASSERTION'
DOC = 'SPDXRef-DOCUMENT'
APP = 'SPDXRef-PaperStudio'
LICENSE_FILE = re.compile(r'^(?:licen[cs]es?|notice[s]?|copying|thirdparty(?:notices)?|authors|copyright)(?:[._-].*)?$|\.LICENSE\.txt$|^third-party-licenses\.json$',re.I)


def digest(filepath):
    with filepath.open('rb') as src:
        return hashlib.file_digest(src,'sha256').hexdigest()


def read(path):
    if path.resolve()!=path or not path.is_file() or path.stat().st_size>5_000_000:
        raise ValueError('Untrusted or oversized input: '+path.name)
    raw=path.read_bytes()
    for enc in ['utf-8-sig','cp1252','latin-1']:
        try:return raw.decode(enc).replace('\r\n','\n').replace('\r','\n').strip()
        except UnicodeDecodeError:continue


def load(path):return json.loads(read(path))


def python_license(meta):
    name=meta['Name'].lower().replace('_','-')
    explicit={'pymupdf':'AGPL-3.0-only','pywin32':'BSD-3-Clause AND PSF-2.0 AND MIT AND LGPL-2.1-only',
              'numpy':'BSD-3-Clause','scipy':'BSD-3-Clause','cycler':'BSD-3-Clause','kiwisolver':'BSD-3-Clause',
              'nest-asyncio':'BSD-2-Clause','jinja2':'BSD-3-Clause','matplotlib':'LicenseRef-Matplotlib'}
    if name in explicit:return explicit[name]
    if meta['License-Expression']:return meta['License-Expression']
    lic=str(meta.get('License','')).split('\n')[0].strip() or ','.join(i.split(' :: ')[-1] for i in meta.get_all('Classifier',[]) if i.startswith('License'))
    if lic in ('BSD','BSD License','BSD 3-Clause License','New BSD'):return 'BSD-3-Clause'
    if lic in ('Apache','Apache 2.0','Apache 2.0 License','Apache Software License'):return 'Apache-2.0'
    if lic in ('MIT','MIT License'):return 'MIT'
    if lic=='2-clause BSD':return 'BSD-2-Clause'
    if lic in ('MPL-2.0 AND MIT','MPL-2.0','BSD-3-Clause','BSD-2-Clause','Apache-2.0'):return lic
    raise ValueError('Unknown wheel license: '+name)


def cdx_license(component):
    types=component.get('licenses') or []
    if not types and component.get('name')=='openssl':return 'Apache-2.0'
    return ' AND '.join(x.get('expression') or x.get('license',{}).get('id') or NA for x in types) or NA


def render(install):
    install=install.resolve(strict=True)
    wheels=[('service',install/'.venv/Scripts/Lib/site-packages',39),('science',install/'.science/pkgs',93)]
    packages=[];links=[];parts={};head=[];matplotlib='';archives=load(ROOT/'legal/SOURCES.json')['archives']
    def package(scope,name,version,license_id,url=NA,*,parent=APP,kind='CONTAINS',note='',purl=None,checksum=None,conclusion=None):
        key=f'{scope}|{name}|{version}|{parent}'
        ident='SPDXRef-'+re.sub('[^A-Za-z0-9.-]','-',name)+'-'+hashlib.sha256(key.encode()).hexdigest()[:16]
        if any(pkg['SPDXID']==ident for pkg in packages):return ident
        data=dict(SPDXID=ident,name=name,versionInfo=version or NA,downloadLocation=url,filesAnalyzed=False,
                  licenseDeclared=license_id,licenseConcluded=conclusion or NA,copyrightText=NA,
                  comment=scope+(': '+note if note else ''))
        if purl:data['externalRefs']=[dict(referenceCategory='PACKAGE-MANAGER',referenceType='purl',referenceLocator=purl)]
        if checksum:data['checksums']=[dict(algorithm='SHA256',checksumValue=checksum)]
        packages.append(data)
        a,b=(ident,parent) if kind=='OPTIONAL_DEPENDENCY_OF' else (parent,ident)
        links.append(dict(spdxElementId=a,relationshipType=kind,relatedSpdxElement=b))
        return ident
    def notice(label,text):
        if not text or '\x00' in text:raise ValueError('Invalid notice: '+label)
        parts.setdefault(text,[]).append(label)
    def include(label,path):notice(label,read(path))
    def source(name):return next(r['url'] for r in archives if r['file'].startswith(name))
    packages.append(dict(SPDXID=APP,name='Paper Studio',versionInfo=VERSION,downloadLocation=PROJECT+'/archive/refs/tags/v'+VERSION+'.zip',
                         filesAnalyzed=False,licenseDeclared='AGPL-3.0-only',licenseConcluded='AGPL-3.0-only',primaryPackagePurpose='APPLICATION',
                         copyrightText='Copyright (C) 2026 cheer',homepage=PROJECT))
    links.append(dict(spdxElementId=DOC,relationshipType='DESCRIBES',relatedSpdxElement=APP))
    include('CPython 3.11.16',install/'.venv/Scripts/LICENSE.txt')
    package('service','CPython','3.11.16','Python-2.0','https://www.python.org/ftp/python/3.11.16/Python-3.11.16.tgz',note='Selected runtime components; see installer/build.py and CPython notices.')
    for scope,tree,count in wheels:
        records=sorted(tree.glob('*.dist-info/METADATA'),key=lambda f:f.parent.name)
        if len(records)!=count:raise ValueError(f'{scope}: expected {count} installed distributions; got {len(records)}')
        for f in records:
            if f.resolve()!=f:raise ValueError('Linked metadata')
            meta=email.parser.BytesParser().parsebytes(f.read_bytes(),headersonly=True)
            n,v=meta['Name'],meta['Version'];lic=python_license(meta);normalized=re.sub('[-_.]+','-',n).lower()
            url='https://pypi.org/project/'+normalized+'/'+v+'/'
            if n=='torch':url='https://download.pytorch.org/whl/cpu/torch/'
            parent=package(scope,n,v,lic,url,purl=f'pkg:pypi/{normalized}@'+quote(v,safe=''),
                           note='Package metadata and retained distribution notices; see dependency locks.' if n!='pymupdf' else 'Artifex dual license; AGPL option selected.',
                           conclusion='AGPL-3.0-only' if n=='pymupdf' else None)
            head.append(f'{scope:10}  {n} {v}  |  {lic}')
            notices=sorted((x for x in f.parent.rglob('*') if x.is_file() and LICENSE_FILE.search(x.name)),key=lambda x:x.as_posix())
            if n=='tokenizers':notices.append(ROOT/'installer/science-tokenizers-LICENSE.txt')
            if not notices:raise ValueError('No license text: '+n)
            for path in notices:
                label=path.relative_to(tree if path.is_relative_to(tree) else ROOT).as_posix()
                text=read(path);notice(scope+'/'+label,text)
                if n=='matplotlib' and path.name=='LICENSE':matplotlib=text
            for cdx in sorted(f.parent.glob('sboms/*.json')):
                for comp in load(cdx).get('components',[]):
                    if comp.get('scope')=='excluded':continue
                    name=comp.get('name','');ver=comp.get('version','');ls=cdx_license(comp)
                    # Supplier BOM URLs may contain local build paths. Never publish them.
                    pu=comp.get('purl','').split('?')[0];pu=pu if pu.startswith('pkg:cargo/') and re.fullmatch('pkg:cargo/[A-Za-z0-9._+-]+@[A-Za-z0-9._+-]+',pu) else None
                    optional=comp.get('scope')=='optional'
                    package('Supplier CycloneDX',name,ver,ls,parent=parent,purl=pu,
                            kind='OPTIONAL_DEPENDENCY_OF' if optional else 'CONTAINS',note=cdx.name+'; '+('optional upstream capability, not evidence of use' if optional else 'supplier-reported component'))
        # Notice files outside dist-info, but only from paths owned by a wheel.
        import csv
        for f in records:
            with (f.parent/'RECORD').open('r',encoding='utf8',newline='') as fp:
                for row in csv.reader(fp):
                    if not row:continue
                    name=row[0];rel=Path(name)
                    if rel.is_absolute() or '..' in rel.parts or '.dist-info' in name or not LICENSE_FILE.search(rel.name):continue
                    path=tree/rel
                    if path.is_file():include(scope+'/'+rel.as_posix(),path)
    if not matplotlib:raise ValueError('Matplotlib license not found')
    for name in ['desktop/LICENSE-J7.txt','desktop/cli/LICENSE.txt','desktop/cli/NOTICE.txt','skills/research/K-Dense-LICENSE.md',
                 'static/atlas.LICENSE.txt','static/docvendor/LICENSES.txt','tools/compliance/upstream-notices.txt','paperstudio/svg_runtime/LICENSE','paperstudio/svg_runtime/NOTICE.txt']:
        include(name,ROOT/name)
    for name in ['desktop/bin/LICENSE.txt','desktop/bin/NOTICE.txt']:include(name,install/name)
    for path in sorted((ROOT/'static/docvendor').rglob('LICENSE*')):
        if path.name!='LICENSES.txt':include(path.relative_to(ROOT).as_posix(),path)
    typeset=read(ROOT/'static/typeset.vendor.js')
    if not typeset.startswith('/*!') or '*/' not in typeset:raise ValueError('Missing math notices')
    notice('static/typeset.vendor.js',typeset[3:typeset.index('*/')].strip())
    for file,title in [('static/docvendor/manifest.json','Document viewer'),('tools/typeset/package-lock.json','Typesetting'),('tools/atlas/package-lock.json','Atlas')]:
        for key,entry in load(ROOT/file)['packages'].items():
            n=key.removeprefix('node_modules/')
            if not n or 'esbuild' in n or n=='commander':continue
            v=entry['version'];lic=entry['license'];url='https://www.npmjs.com/package/'+n+'/v/'+v
            package(title,n,v,lic,url,purl='pkg:npm/'+quote(n,safe='/')+'@'+v,conclusion={'dompurify':'Apache-2.0','jszip':'MIT'}.get(n))
            head.append(f'{title:10}  {n} {v}  |  {lic}')
    svg=package('SVG renderer','resvg-py','0.5.0','MIT',source('resvg_py-'),purl='pkg:pypi/resvg-py@0.5.0')
    for name,version,lic in re.findall(r'(?m)^(\S+) (\S+) — (.+?)$',read(ROOT/'paperstudio/svg_runtime/NOTICE.txt')):
        package('resvg-py supplier inventory',name,version,lic,'https://crates.io/crates/'+name+'/'+version,parent=svg,purl='pkg:cargo/'+name+'@'+version)
    for n,v,lic,url in [
        ('J7 Surf','91cfacc7f648712679cf96658d578aee6f9376a8','MIT','https://github.com/J7Technology/J7-Surf-Browser/tree/91cfacc7f648712679cf96658d578aee6f9376a8'),
        ('K-Dense research skills',NA,'MIT','https://github.com/K-Dense-AI/claude-scientific-skills'),
        ('OpenAI Codex CLI','0.177.4','Apache-2.0',source('codex-')),
        ('Microsoft.Web.WebView2','1.0.4370.26','BSD-3-Clause','https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4370.26'),
        ('MuPDF','1.28.2','AGPL-3.0-only',source('mupdf-')),
        ('Eclipse Layout Kernel','0.11.0','EPL-2.0',source('elk-')),
        ('GEOS','3.13.0','LGPL-2.1-or-later',source('geos-3.13.0')),('GEOS','3.14.1','LGPL-2.1-or-later',source('geos-3.14.1')),
        ('libiconv','1.18','LGPL-2.1-or-later',source('libiconv-1.18')),('libiconv','1.19','LGPL-2.1-or-later',source('libiconv-1.19')),
        ('libzmq','4.3.5','MPL-2.0',source('libzmq-')),('libsodium','1.0.22','ISC',source('libsodium-')),
        ('SpatiaLite','5.1.0','MPL-1.1 OR GPL-2.0-or-later OR LGPL-2.1-or-later',source('libspatialite-')),
        ('FreeXL','2.0.0','MPL-1.1 OR GPL-2.0-or-later OR LGPL-2.1-or-later',source('freexl-')),
        ('libxml2','2.11.9','MIT',source('libxml2-')),('libxslt','1.1.45','MIT',source('libxslt-')),
        *[('GDAL',v,'MIT',source('gdal-'+v)) for v in ['3.10.3','3.12.4']],
        *[('PROJ',v,'MIT',source('PROJ-'+v)) for v in ['9.5.1','9.6.0','9.8.1']]]:
        package('Redistributed or adapted upstream',n,v,lic,url)
        head.append(f'upstream    {n} {v}  |  {lic}')
    if (install/'.science/WebView2.exe').exists():
        expected='00e9d4b9a1fc262393234092f4aa5ec565479caed2801d2df01634a7429674eb'
        if digest(install/'.science/WebView2.exe')!=expected:raise ValueError('Unreviewed Evergreen installer')
        package('Separate Microsoft installer','WebView2 Evergreen Standalone Installer x64','1.3.327.23',NA,
                'https://developer.microsoft.com/microsoft-edge/webview2/',checksum=expected,note='Microsoft runtime terms, not AGPL. Version identifies the signed installer, not the browser engine.')
    for n,v,url in [('Microsoft Visual C++ x64 Runtime','14','https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist'),
                    ('Intel OpenMP x64','2025.3.1','https://pypi.org/project/intel-openmp/2025.3.1/')]:
        package('External prerequisite',n,v,NA,url,kind='DEPENDS_ON',note='Separate vendor terms. Not covered by the application license.')
    packages.sort(key=lambda i:i['SPDXID']);links.sort(key=lambda v:(v['spdxElementId'],v['relatedSpdxElement'],v['relationshipType']))
    sbom={'spdxVersion':'SPDX-2.3','dataLicense':'CC0-1.0','SPDXID':DOC,'name':'Paper Studio '+VERSION+' Windows x64',
          'documentNamespace':PROJECT+'/releases/download/v'+VERSION+'/SBOM.spdx.json',
          'creationInfo':{'created':'2026-12-18T00:00:00Z','creators':['Person: cheer','Tool: Paper-Studio-Inventory-1.0']},
          'comment':'Release-date epoch, package-level inventory. Scope and source references: legal/REDISTRIBUTION.md. No legal assurance.',
          'hasExtractedLicensingInfos':[{'licenseId':'LicenseRef-Matplotlib','name':'Matplotlib license','extractedText':matplotlib}],
          'packages':packages,'relationships':links}
    notice_text='''Paper Studio 3.6.1 • Third-party notices and license texts

Original Paper Studio software: Copyright (C) 2026 cheer, AGPL-3.0-only.
Third-party works retain their own licenses. For source code and rebuild notes,
see legal/REDISTRIBUTION.md and legal/SOURCES.json. This document consolidates
upstream license/notice files shipped with the pinned wheels and reader assets.
Identical text is printed once, with all associated file names listed together.
The project is independent and is not endorsed by any upstream maintainer.

Microsoft Edge WebView2 Evergreen is a separate Microsoft runtime, not AGPL.
See https://developer.microsoft.com/microsoft-edge/webview2/ for runtime terms.
System Visual C++ and Intel OpenMP prerequisites are separately licensed.
This inventory is not a license grant from Microsoft or Intel.

'''+ '\n'.join(sorted(head,key=str.casefold))+'\n'
    for text,labels in sorted(parts.items(),key=lambda x:sorted(x[1])[0]):
        notice_text+='\n'+'='*78+'\n'+'\n'.join(sorted(set(labels)))+'\n'+'-'*78+'\n'+text+'\n'
    print(len(packages),'SPDX packages;',len(links),'relationships;',len(parts),'distinct notice texts')
    return {'SBOM.spdx.json':json.dumps(sbom,ensure_ascii=False,indent=2)+'\n','THIRD-PARTY-NOTICES.txt':notice_text}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install',type=Path,required=True,help='Disposable clean installation (not the data library)')
    parser.add_argument('--schema',type=Path,help='Official SPDX 2.3 JSON schema')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args();results=render(args.install)
    if args.schema:
        from jsonschema import Draft7Validator
        schema=load(args.schema);Draft7Validator.check_schema(schema);Draft7Validator(schema).validate(json.loads(results['SBOM.spdx.json']))
        print('SPDX 2.3 schema OK')
    for name,text in results.items():
        if re.search(r'(?i)\b[A-Z]:[\\/]+users[\\/]+|file:///|\.dpapi\b|\b[A-Z]:[\\/]+OpenSource[\\/]',text):
            raise ValueError('Private build paths in '+name)
        if args.check:
            if (ROOT/name).read_text('utf8')!=text:raise ValueError('Stale '+name)
        else:(ROOT/name).write_text(text,encoding='utf8',newline='\n')
        print(name,len(text.encode('utf8')),'bytes')


if __name__=='__main__':main()
