"""Project-local DOCX review. Immutable imports plus a journal of accepted edits.

No Word process is started until the user explicitly asks to inspect a copy.
The document body is edited only in simple paragraphs. Fields, drawings,
equations, mixed formatting, section boundaries and tables are not flattened.
"""
from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import zipfile

from filelock import FileLock
from lxml import etree as ET
from . import core, storage

W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SPACE='{http://www.w3.org/XML/1998/namespace}space'
BODY='word/document.xml'
MAX=32*1024*1024
MAX_TEXT=16000
ID=re.compile(r'[0-9a-f]{32}\Z')


def _xml(data):
    node=ET.fromstring(data,ET.XMLParser(resolve_entities=False,load_dtd=False,no_network=True,recover=False))
    if node.getroottree().docinfo.doctype:raise ValueError('不支持带DTD的文档')
    return node


def _part(folder,name):
    path=folder/name
    storage._plain(path)
    return path


def _open(data,*,native=False):
    if not data or len(data)>MAX:raise ValueError('请选择32 MiB以内的DOCX')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as doc:
            files=doc.infolist();seen=set()
            if len(files)>6000 or sum(f.file_size for f in files)>128*1024**2:raise ValueError('文档解压后过大')
            for item in files:
                n=item.filename.casefold()
                if n in seen or '..' in PurePosixPath(n).parts or n.startswith('/') or ':' in n or '\\' in n or item.flag_bits&1:
                    raise ValueError('不支持加密或结构异常的DOCX')
                if n.endswith('vbaproject.bin') or n.startswith(('_xmlsignatures/','word/activex/')):
                    raise ValueError('含宏、签名或活动控件的文档仅可在Word中处理')
                if native and (n.startswith('word/embeddings/') or n.endswith(('.htm','.html','.mht','.mhtml'))):
                    raise ValueError('嵌入式对象不自动打开，请导出后在Word核对')
                if native and n.endswith('.rels'):
                    for rel in _xml(doc.read(item)):
                        if rel.get('TargetMode','').lower()=='external' and not (rel.get('Type','').endswith('/hyperlink') and rel.get('Target','').lower().startswith(('http://','https://'))):
                            raise ValueError('含外部资源链接，已停用自动版面核对')
                if native and n.startswith('word/') and n.endswith('.xml'):
                    part=_xml(doc.read(item))
                    if any(el.tag in (W+'fldSimple',W+'instrText',W+'altChunk',W+'object') for el in part.iter()):
                        raise ValueError('含动态域或嵌入内容，请在Word中手工核对版面')
                seen.add(n)
            if doc.getinfo(BODY).file_size>16*1024**2:raise ValueError('正文XML过大，请按章导入')
            types=_xml(doc.read('[Content_Types].xml'))
            if not any(t.get('PartName')=='/'+BODY and t.get('ContentType')=='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml' for t in types):
                raise ValueError('请另存为标准DOCX文档再导入')
            root=_xml(doc.read(BODY))
            if root.tag!=W+'document' or root.find(W+'body') is None:raise ValueError('不支持当前Word文档格式')
            if doc.testzip() is not None:raise ValueError('文档内容损坏')
            return root
    except (KeyError,zipfile.BadZipFile,ET.XMLSyntaxError,RuntimeError,NotImplementedError) as exc:
        raise ValueError('无法读取文档，请检查是否为未加密的DOCX') from exc


def _paragraphs(root):
    """Only change simple runs with one formatting signature and no structural children."""
    out=[];fields=0
    for block in root.find(W+'body'):
        pending=fields>0
        for fld in block.iter(W+'fldChar'):
            if fld.get(W+'fldCharType')=='begin':fields+=1
            elif fld.get(W+'fldCharType')=='end':fields=max(fields-1,0)
        if block.tag==W+'sectPr':continue
        i=len(out);text=''.join(t.text or '' for t in block.iter(W+'t'))
        if block.tag==W+'tbl':
            text='\n'.join('  ·  '.join(''.join(t.text or '' for t in cell.iter(W+'t')) for cell in tr.findall(W+'tc')) for tr in block.findall(W+'tr'))
        if not text and block.tag==W+'p' and block.find('.//'+W+'drawing') is None and block.find('.//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath') is None:continue
        reason=''
        if block.tag!=W+'p':reason='表格或结构化对象'
        elif pending or fields or any(child.tag not in (W+'pPr',W+'r') for child in block):reason='引用、修订或对象'
        elif block.find('.//'+W+'sectPr') is not None or block.find('.//'+W+'pPrChange') is not None:reason='分节或段落修订'
        elif len(text)>MAX_TEXT:reason='段落较长'
        signatures=set();runs=block.findall(W+'r')
        for run in runs:
            if any(child.tag not in (W+'rPr',W+'t') for child in run) or run.find(W+'t') is None or run.find('.//'+W+'rPrChange') is not None:
                reason='公式、图片或结构化内容';break
            props=run.find(W+'rPr')
            signatures.add(ET.tostring(props,method='c14n',exclusive=True) if props is not None else b'')
        if not reason and (len(signatures)!=1 or not text.strip()):reason='混合格式或非文本对象'
        style=block.find('./'+W+'pPr/'+W+'pStyle')
        out.append((block,dict(id=i,text=text if not reason else text[:360],style=style.get(W+'val','') if style is not None else '',locked=reason)))
    if not out:raise ValueError('文档没有可预览的正文')
    if len(out)>20000:raise ValueError('文档段落过多，请按章导入')
    return out


def _state(directory,ident):
    if not isinstance(ident,str) or not ID.fullmatch(ident):raise ValueError('请选择文稿')
    folder=_part(directory,ident)
    state=core.read(_part(folder,'review.json'))
    if state['id']!=ident:raise ValueError('文稿编号不匹配')
    data=_part(folder,'source.docx').read_bytes()
    if hashlib.sha256(data).hexdigest()!=state['source']:raise ValueError('原稿校验失败，已停止写入')
    return folder,state,data


def _view(state,rows,version=None):
    changes=state['changes'];rev=len(changes) if version is None else version
    if type(rev)!=int or not 0<=rev<=len(changes):raise ValueError('文稿版本无效')
    result=[dict(r) for _,r in rows]
    undone={x['undo'] for x in changes[:rev] if 'undo' in x}
    last_edit=next((i for i in reversed(range(rev)) if i not in undone and 'undo' not in changes[i]),None)
    for edit in changes[:rev]:
        row=result[edit['id']]
        if row['locked'] or row['text']!=edit['before']:raise ValueError('文稿记录与原件不一致')
        row.update(text=edit['after'],edited=edit['after']!=rows[edit['id']][1]['text'])
    return dict(id=state['id'],name=state['name'],revision=rev,current=len(changes),paragraphs=result,
                last=changes[last_edit]['id'] if last_edit is not None else None,undo_index=last_edit,native=_has_word())


def _has_word():
    if os.name!='nt':return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r'Word.Application\CLSID'):return True
    except OSError:return False


def _run(template,text,deleted=False):
    run=ET.Element(W+'r');prop=template.find(W+'rPr')
    if prop is not None:run.append(copy.deepcopy(prop))
    t=ET.SubElement(run,W+('delText' if deleted else 't'));t.set(SPACE,'preserve');t.text=text
    return run


def _export(data,root,rows,view,tracked):
    change_id=max([int(k) for el in root.iter() if (k:=el.get(W+'id','')).isdigit()]+[0])+1
    for (paragraph,old),new in zip(rows,view['paragraphs']):
        if old['text']==new['text']:continue
        if old['locked']:raise ValueError('复杂对象只读')
        template=paragraph.find(W+'r')
        if not tracked:
            # Keep every original run, its properties, paragraph style and identifiers intact.
            items=list(paragraph.iter(W+'t'))
            for index,t in enumerate(items):t.set(SPACE,'preserve');t.text=new['text'] if not index else ''
        else:
            for run in paragraph.findall(W+'r'):paragraph.remove(run)
            for name,text in [('del',old['text']),('ins',new['text'])]:
                wrapper=ET.SubElement(paragraph,W+name,{W+'id':str(change_id),W+'author':'Paper Studio',W+'date':core.now().replace('+00:00','Z')})
                wrapper.append(_run(template,text,name=='del'));change_id+=1
    xml=ET.tostring(root,encoding='UTF-8',xml_declaration=True,standalone=True)
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src,zipfile.ZipFile(out,'w') as dst:
        for item in src.infolist():dst.writestr(item,xml if item.filename==BODY else src.read(item))
    result=out.getvalue();checked=_open(result)
    if not tracked and [r['text'] for _,r in _paragraphs(checked)]!=[r['text'] for r in view['paragraphs']]:
        raise ValueError('导出核对失败，原稿未变')
    return result


def _native(data,folder):
    if not _has_word():raise ValueError('请先安装桌面版Word，或直接导出修订版DOCX')
    _open(data,native=True)
    import pythoncom,win32com.client
    pythoncom.CoInitialize();app=doc=None
    try:
        with tempfile.TemporaryDirectory(dir=folder,prefix='preview-') as temp:
            path=Path(temp)/'review.docx';path.write_bytes(data)
            app=win32com.client.DispatchEx('Word.Application');app.Visible=False;app.DisplayAlerts=0
            try:
                app.AutomationSecurity=3
                doc=app.Documents.Open(str(path),ConfirmConversions=False,ReadOnly=True,AddToRecentFiles=False,Visible=False)
                doc.Repaginate()
                return {'pages':int(doc.ComputeStatistics(2)),'revisions':int(doc.Revisions.Count)}
            finally:
                try:
                    if doc is not None:doc.Close(False)
                finally:app.Quit(False)
    except Exception as exc:raise ValueError('Word未能完成版面核对，可直接导出DOCX查看') from exc
    finally:pythoncom.CoUninitialize()


def _new(name,text):
    """Build a small, fully editable DOCX from explicitly reviewed plain text."""
    if not isinstance(text,str) or not text.strip() or len(text)>500000:
        raise ValueError('请输入正文（不超过50万字）')
    if not isinstance(name,str) or not name.strip() or len(name)>160 or re.search(r'[\\/:*?"<>|\x00-\x1f]',name):
        raise ValueError('文稿名称不能含路径或特殊字符')
    title=re.sub(r'(?i)\.docx$','',name.strip()).strip()
    if not title:raise ValueError('请填写文稿名称')
    content=[v.strip().replace('\t','    ') for v in text.splitlines() if v.strip()]
    if any(len(v)>MAX_TEXT for v in content):raise ValueError('单段不能超过16000字，请先分段')
    body=ET.Element(W+'document',nsmap={'w':W[1:-1]});b=ET.SubElement(body,W+'body')
    if re.sub('^#+ +','',content[0])!=title:content.insert(0,title)
    for index,line in enumerate(content):
        para=ET.SubElement(b,W+'p');pr=ET.SubElement(para,W+'pPr')
        marker=re.match('^(#{1,3}) +(.+)$',line)
        style='Title' if not index else 'Heading'+str(len(marker[1])) if marker else 'Normal'
        ET.SubElement(pr,W+'pStyle',{W+'val':style})
        run=ET.SubElement(para,W+'r');t=ET.SubElement(run,W+'t');t.set(SPACE,'preserve');t.text=marker[2] if marker else line
    section=ET.SubElement(b,W+'sectPr');ET.SubElement(section,W+'pgSz',{W+'w':'11906',W+'h':'16838'})
    ET.SubElement(section,W+'pgMar',{W+k:'1440' for k in ('top','left','bottom','right')})
    styles=ET.Element(W+'styles',nsmap={'w':W[1:-1]})
    for label,size,level in [('Normal','24',None),('Title','36',None),('Heading1','30',0),('Heading2','28',1),('Heading3','26',2)]:
        attrs={W+'type':'paragraph',W+'styleId':label}
        if label=='Normal':attrs[W+'default']='1'
        st=ET.SubElement(styles,W+'style',attrs);ET.SubElement(st,W+'name',{W+'val':label})
        if label!='Normal':ET.SubElement(st,W+'basedOn',{W+'val':'Normal'})
        pp=ET.SubElement(st,W+'pPr');ET.SubElement(pp,W+'spacing',{W+'after':'150',W+'line':'345',W+'lineRule':'auto'})
        if level is not None:ET.SubElement(pp,W+'outlineLvl',{W+'val':str(level)})
        rp=ET.SubElement(st,W+'rPr');ET.SubElement(rp,W+'rFonts',{W+'ascii':'Cambria',W+'hAnsi':'Cambria',W+'eastAsia':'宋体'})
        if label!='Normal':ET.SubElement(rp,W+'b')
        ET.SubElement(rp,W+'sz',{W+'val':size})
    parts=io.BytesIO();rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
    with zipfile.ZipFile(parts,'w',zipfile.ZIP_DEFLATED) as dst:
        dst.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
        for path,kind,target in [('_rels/.rels','officeDocument',BODY),('word/_rels/document.xml.rels','styles','styles.xml')]:
            dst.writestr(path,f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{rel}{kind}" Target="{target}"/></Relationships>')
        dst.writestr(BODY,ET.tostring(body,encoding='UTF-8',xml_declaration=True,standalone=True))
        dst.writestr('word/styles.xml',ET.tostring(styles,encoding='UTF-8',xml_declaration=True,standalone=True))
    return title+'.docx',parts.getvalue()


def handle(root:Path,d:dict):
    """The host resolves a trusted project root. No caller-supplied path is opened."""
    root=Path(root);storage._plain(root)
    if not root.is_dir() or not isinstance(d,dict):raise ValueError('请先选择当前研究项目')
    base=_part(root,'manuscripts');base.mkdir(exist_ok=True)
    action=d.get('action');lock=_part(base,'.review.lock')
    with FileLock(str(lock),timeout=12):
        if action=='list':
            items=[]
            for folder in base.iterdir():
                if not ID.fullmatch(folder.name):continue
                storage._plain(folder);f=_part(folder,'review.json')
                if f.is_file():
                    state=core.read(f);items.append(dict(id=folder.name,name=state['name'],revision=len(state['changes']),updated=state['updated']))
            return {'items':sorted(items,key=lambda x:x['updated'],reverse=True)}
        if action in ('import','new'):
            encoded=d.get('data');name=d.get('name')
            if action=='new':
                name,data=_new(name,d.get('text'))
                encoded=base64.b64encode(data).decode('ascii')
            if not isinstance(name,str) or not name.lower().endswith('.docx') or re.search(r'[\\/:*?"<>|\x00-\x1f]',name) or len(name)>220:raise ValueError('请选择有效的DOCX文件')
            if not isinstance(encoded,str) or len(encoded)>MAX*4//3+4:raise ValueError('文稿超过32 MiB')
            try:data=base64.b64decode(encoded,validate=True)
            except (ValueError,binascii.Error):raise ValueError('文稿内容无效') from None
            rows=_paragraphs(_open(data));source=hashlib.sha256(data).hexdigest();ident=source[:32]
            folder=_part(base,ident);folder.mkdir(exist_ok=True)
            if _part(folder,'review.json').exists():
                _,state,_=_state(base,ident)
                return _view(state,rows)
            state=dict(id=ident,source=source,name=name,changes=[],updated=core.now())
            _part(folder,'source.docx').write_bytes(data);core.save(folder/'review.json',state)
            return _view(state,rows)
        folder,state,data=_state(base,d.get('id'));doc=_open(data);rows=_paragraphs(doc)
        view=_view(state,rows,d.get('rev'))
        if action=='read':return view
        if action in ('save','undo'):
            if view['current']!=d.get('rev'):raise ValueError('文稿已更新，请刷新后再审改')
            index=d.get('paragraph');text=d.get('text')
            if action=='undo':
                if view['undo_index'] is None:raise ValueError('没有已采纳的修改')
                latest=state['changes'][view['undo_index']];index=latest['id'];text=latest['before']
            if type(index)!=int or not 0<=index<len(rows):raise ValueError('段落不存在')
            r=view['paragraphs'][index]
            if r['locked']:raise ValueError('复杂对象已保护，请在Word中编辑这一段')
            if not isinstance(text,str) or not text.strip() or len(text)>MAX_TEXT or re.search(r'[\x00-\x1f\ud800-\udfff\ufffe\uffff]',text):raise ValueError('请保留一个非空段落，不含换行或控制字符')
            if text==r['text']:return view
            state['updated']=core.now();state['changes'].append(dict(id=index,before=r['text'],after=text,at=state['updated']))
            if action=='undo':state['changes'][-1]['undo']=view['undo_index']
            result=_view(state,rows);core.save(_part(folder,'review.json'),state);return result
        if action not in ('download','native'):raise ValueError('未知文稿操作')
        tracked=action=='native' or d.get('tracked') is True
        result=_export(data,doc,rows,view,tracked)
        if action=='download':
            name=state['name'][:-5]+'-v'+str(view['revision'])+('-修订' if tracked else '-审定')+'.docx'
            return dict(name=name,data=base64.b64encode(result).decode('ascii'))
    return _native(result,folder)
