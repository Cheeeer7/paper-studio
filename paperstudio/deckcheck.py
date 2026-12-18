"""Deterministic QA, local slide previews and native appear effects for the built-in template.

Only generated decks pass through the layout engine. Imported hand-tuned masters
and their calibrated screenshots are never reflowed or replaced.
"""
from __future__ import annotations

import io
import math
import os
import posixpath
import re
import zipfile
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

from lxml import etree
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.xmlchemy import OxmlElement

SCALE = 2
_P = '{http://schemas.openxmlformats.org/presentationml/2006/main}'
_M = '{http://schemas.openxmlformats.org/officeDocument/2006/math}'


def office_installed():
    if os.name != 'nt':return False
    import winreg
    for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,r'PowerPoint.Application\CLSID',0,winreg.KEY_READ|view) as key:
                if winreg.QueryValueEx(key,'')[0]:return True
        except OSError:pass
    return False


@lru_cache(maxsize=64)
def font(size,bold=False,math_font=False):
    folder=Path(os.environ.get('WINDIR',''))/'Fonts'
    faces=(['cambria.ttc'] if math_font else [])+(['msyhbd.ttc','msjhbd.ttc'] if bold else [])+['msyh.ttc','msjh.ttc','simsun.ttc']
    for face in faces:
        path=folder/face
        if path.is_file():
            try:return ImageFont.truetype(str(path),round(size*SCALE),index=1 if face=='cambria.ttc' else 0,layout_engine=ImageFont.Layout.BASIC)
            except OSError:pass
    # Win11 installations without East Asian language packs still get local CJK previews.
    import pymupdf
    return ImageFont.truetype(io.BytesIO(pymupdf.Font('china-s').buffer),round(size*SCALE),layout_engine=ImageFont.Layout.BASIC)


def lines(text,width,size,bold=False,math_font=False):
    face=font(size,bold,math_font);limit=max(1,width*SCALE*.96)
    result=[]
    for para in str(text).split('\n'):
        line='';used=0
        for token in re.findall(r'[A-Za-z0-9_./+\-]+|.',para):
            for part in ([token] if face.getlength(token)<=limit else token):
                length=face.getlength(part)
                if line and used+length>limit:
                    result.append(line.rstrip());line='';used=0
                if part.isspace() and not line:continue
                line+=part;used+=length
        result.append(line.rstrip())
    return result


def height(text,width,size,bold=False,math_font=False):
    return math.ceil(len(lines(text,width,size,bold,math_font))*size*1.32+max(0,text.count('\n'))*2)


def fitted(text,width,room,size,bold=False):
    floor=min(size,18 if size>=22 else 14 if size>=16 else 11)
    for pt in range(size,floor-1,-1):
        if height(text,width,pt,bold)<=room+.5:return pt
    raise ValueError('课件文字超出固定版式，请拆分正文或缩短标题（原文未删减）。')


def slot_heights(slots,width,room):
    for pt in (18,17,16,15,14):
        sizes=[max(25,height(t,width-38,pt)+6) for _,t in slots]
        if sum(sizes)<=room:
            extra=(room-sum(sizes))/len(sizes)
            return pt,[v+extra for v in sizes]
    raise ValueError('课件内容超出页面，请拆分分镜。')


def paginate(slides):
    """Split overflowing, automatically generated pages at bullet boundaries before assigning IDs."""
    result=[]
    for s in slides:
        width=347 if s.get('figure') else 852
        room=307-(116 if s.get('equation') else 0)
        groups=[];group=[]
        for n,text in enumerate([*s.get('body',[]),*s.get('steps',[])]):
            item=(n>=len(s.get('body',[])),text)
            try:slot_heights([*group,item],width,room)
            except ValueError:
                if not group:raise
                groups.append(group);group=[]
                slot_heights([item],width,room)
            group.append(item)
        if group:groups.append(group)
        if len(groups)<=1:result.append(dict(s));continue
        for j,items in enumerate(groups,1):
            result.append(dict(s,title=f"{s['title']}  {j}/{len(groups)}",
                               body=[v for step,v in items if not step],steps=[v for step,v in items if step]))
    return [dict(s,id='p'+str(i+1)) for i,s in enumerate(result)]


def _stage(sh):
    found=re.match(r'^stage(\d+)_',sh.name or '')
    return int(found[1]) if found else 0


def _node(parent,name,**attrs):
    node=OxmlElement('p:'+name)
    for k,v in attrs.items():node.set(k,str(v))
    parent.append(node)
    return node


def timing(slide):
    """One native on-click group per reveal, with its bullet number in the same group."""
    targets={}
    for sh in slide.shapes:
        if _stage(sh):targets.setdefault(_stage(sh),[]).append(sh.shape_id)
    if not targets:return
    root=slide._element
    timing=_node(root,'timing')
    par=_node(_node(timing,'tnLst'),'par')
    root_node=_node(par,'cTn',id=1,dur='indefinite',restart='never',nodeType='tmRoot')
    seq=_node(_node(root_node,'childTnLst'),'seq',concurrent=1,nextAc='seek')
    track=_node(seq,'cTn',id=2,dur='indefinite',nodeType='mainSeq')
    steps=_node(track,'childTnLst');i=2
    for _,items in sorted(targets.items()):
        i+=1;group=_node(_node(steps,'par'),'cTn',id=i,fill='hold')
        _node(_node(group,'stCondLst'),'cond',delay='indefinite')
        i+=1;block=_node(_node(_node(group,'childTnLst'),'par'),'cTn',id=i,fill='hold')
        _node(_node(block,'stCondLst'),'cond',delay=0)
        effects=_node(block,'childTnLst')
        for number,shape_id in enumerate(items):
            i+=1;effect=_node(_node(effects,'par'),'cTn',id=i,presetID=1,presetClass='entr',presetSubtype=0,fill='hold',nodeType='withEffect' if number else 'clickEffect')
            _node(_node(effect,'stCondLst'),'cond',delay=0)
            change=_node(_node(effect,'childTnLst'),'set');behavior=_node(change,'cBhvr')
            i+=1;item=_node(behavior,'cTn',id=i,dur=1,fill='hold')
            _node(_node(item,'stCondLst'),'cond',delay=0)
            _node(_node(behavior,'tgtEl'),'spTgt',spid=shape_id)
            _node(_node(behavior,'attrNameLst'),'attrName').text='style.visibility'
            _node(_node(change,'to'),'strVal',val='visible')
    for event,kind in (('onPrev','prevCondLst'),('onNext','nextCondLst')):
        cond=_node(_node(seq,kind),'cond',evt=event,delay=0)
        _node(_node(cond,'tgtEl'),'sldTgt')
    builds=_node(timing,'bldLst')
    for ids in targets.values():
        for sid in ids:_node(builds,'bldP',spid=sid,grpId=0)


def _geometry(sh):
    return [float(v)/12700 for v in (sh.left,sh.top,sh.width,sh.height)]


def _words(sh):
    eq=''.join(node.text or '' for node in sh._element.iter(_M+'t'))
    if eq:return eq,20.5,False,'#20362E',True
    if not sh.has_text_frame or not sh.text:return None
    para=sh.text_frame.paragraphs[0]
    if not para.runs:raise ValueError('课件文本框缺少字体设置')
    run=para.runs[0]
    return sh.text,(run.font.size.pt if run.font.size else 17),bool(run.font.bold),'#'+str(run.font.color.rgb),False


def preview(slide,step,path):
    canvas=Image.new('RGB',(960*SCALE,540*SCALE),'#FAFAF6');draw=ImageDraw.Draw(canvas)
    for sh in slide.shapes:
        if _stage(sh)>step:continue
        x,y,w,h=_geometry(sh);left,top=round(x*SCALE),round(y*SCALE)
        if sh.shape_type==MSO_SHAPE_TYPE.PICTURE:
            with Image.open(io.BytesIO(sh.image.blob)) as source:
                canvas.paste(source.convert('RGB').resize((round(w*SCALE),round(h*SCALE)),Image.Resampling.LANCZOS),(left,top))
        elif sh.shape_type==MSO_SHAPE_TYPE.AUTO_SHAPE and not sh.text:
            draw.rectangle((left,top,round((x+w)*SCALE),round((y+h)*SCALE)),fill='#'+str(sh.fill.fore_color.rgb))
        elif info:=_words(sh):
            text,size,bold,color,math_font=info
            face=font(size,bold,math_font)
            for j,line in enumerate(lines(text,w,size,bold,math_font)):
                draw.text((left,top+round((j*1.32+.11)*size*SCALE)),line,fill=color,font=face,anchor='lt')
    canvas.resize((1440,810),Image.Resampling.LANCZOS).save(path)


def offline(raw,out,temp,manifest):
    from .delivery import deck
    doc=Presentation(raw)
    for slide,row in zip(doc.slides,manifest,strict=True):
        timing(slide)
        for k in range(len(row['stops'])+1):preview(slide,k,temp/f"{row['i']:03d}-{k}.png")
    buf=io.BytesIO();doc.save(buf)
    data=deck(buf.getvalue());(out/'course.pptx').write_bytes(data)
    for module in sorted({row['mod'] for row in manifest}):
        sub=Presentation(io.BytesIO(data))
        for i,ref in reversed(list(enumerate(sub.slides._sldIdLst))):
            if manifest[i]['mod']==module:continue
            sub.part.drop_rel(ref.rId);sub.slides._sldIdLst.remove(ref)
        sub.save(out/'modules'/f'{module:02d}.pptx')


def audit(path,manifest,*,native=False):
    """Inspect the file that will actually be shipped, not merely input metadata."""
    with zipfile.ZipFile(path) as z:
        names=set(z.namelist())
        if z.testzip() or len(names)!=len(z.namelist()):raise ValueError('PPTX压缩包损坏或包含重复项')
        for name in names:
            if not name.endswith('.rels'):continue
            base=posixpath.dirname(posixpath.dirname(name))
            for rel in etree.fromstring(z.read(name)):
                if rel.get('TargetMode')=='External':continue
                item=unquote(rel.get('Target','')).split('#',1)[0]
                target=posixpath.normpath(posixpath.join(base,item)).lstrip('/')
                if target not in names:raise ValueError('PPTX存在缺失的素材或内部引用')
    pres=Presentation(path)
    if len(pres.slides)!=len(manifest):raise ValueError('课件页数与分镜不符')
    for slide,row in zip(pres.slides,manifest,strict=True):
        page=row['i'];areas=[];all_text=[];formula=[];expected={};pictures=0
        for sh in slide.shapes:
            x,y,w,h=_geometry(sh)
            if min(x,y)<-.25 or min(w,h)<=0 or x+w>960.25 or y+h>540.25:
                raise ValueError(f'第{page}页有元素超出画面')
            if stage:=_stage(sh):expected.setdefault(stage,set()).add(str(sh.shape_id))
            if sh.shape_type==MSO_SHAPE_TYPE.PICTURE:
                pictures+=1
                with Image.open(io.BytesIO(sh.image.blob)) as image:
                    if abs((image.width/image.height)/(w/h)-1)>.015:raise ValueError(f'第{page}页图片比例错误')
                    image.verify()
            elif sh.has_text_frame and (sh.text or any(True for _ in sh._element.iter(_M+'t'))):
                eq=''.join(node.text or '' for node in sh._element.iter(_M+'t'))
                if eq:formula.append(eq)
                all_text.append(sh.text)
                if not native:
                    text,size,bold,_,math_font=_words(sh)
                    if height(text,w,size,bold,math_font)>h+1:raise ValueError(f'第{page}页文字超过可用高度')
            else:continue
            for l,t,r,b in areas:
                if min(r,x+w)-max(l,x)>1 and min(b,y+h)-max(t,y)>1:raise ValueError(f'第{page}页图文重叠')
            areas.append((x,y,x+w,y+h))
        if sorted(expected)!=list(range(1,len(row['stops'])+1)):raise ValueError(f'第{page}页动画分组缺失')
        if (bool(row.get('figure')) and not pictures) or any(abs(float(v))>.0001 for sh in slide.shapes if sh.shape_type==MSO_SHAPE_TYPE.PICTURE for v in (sh.crop_left,sh.crop_top,sh.crop_right,sh.crop_bottom)):
            raise ValueError(f'第{page}页缺少图片或图片被裁切')
        # PowerPoint wraps Office Math in mc:AlternateContent, invisible to the
        # python-pptx shapes iterator; it also normalizes spaces to NBSP.
        if native:formula=[n.text or '' for n in slide._element.iter(_M+'t')]
        if row.get('formula') and re.sub(r'\s+','',''.join(formula))!=re.sub(r'\s+','',row['formula']):
            raise ValueError(f'第{page}页公式不完整')
        notes=slide.notes_slide.notes_text_frame.text
        compact=lambda value:re.sub(r'\s+','',str(value))
        visible=compact(''.join(all_text))
        if any(compact(v) not in visible for v in (row['title'],row['sub'],*row['stops'],*row.get('body',[]),'p.'+row['pages'])):
            raise ValueError(f'第{page}页标题、正文或页码与来源不符')
        if compact(row['note']) not in compact(notes) or compact('来源：'+', '.join(row['source_ids'])) not in compact(notes):
            raise ValueError(f'第{page}页备注或出处与分镜不符')
        if expected:
            timed=slide._element.find(_P+'timing')
            if timed is None:raise ValueError(f'第{page}页动画时间线缺失')
            groups=[]
            for node in timed.iter(_P+'cTn'):
                if node.get('nodeType') not in ('clickEffect','withEffect'):continue
                if node.get('nodeType')=='clickEffect':groups.append(set())
                if not groups:raise ValueError(f'第{page}页动画次序无效')
                groups[-1].update(x.get('spid') for x in node.iter(_P+'spTgt'))
            if groups!=[expected[k] for k in sorted(expected)]:raise ValueError(f'第{page}页动画目标或点击次序不符')
    return len(manifest)
