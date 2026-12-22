"""Read-only, deterministic article evidence. The calling service owns cache and permissions."""
from __future__ import annotations

from collections import Counter,defaultdict
from pathlib import Path
from bisect import bisect_right
import base64
import hashlib
import io
import json
import math
import re
import unicodedata

import pymupdf as fitz
from PIL import Image
from . import structure37 as st

ENGINE='37.1'
FIG=re.compile(r'(?i)(?<![a-z])(?P<series>extended\s+data|supplementary|supplemental|supp\.|扩展数据|补充)?\s*(?P<type>fig(?:ure)?s?\.?|tables?|图|表)\s*(?P<number>[SA]?\d{1,4}(?:\.\d+)?)\s*(?P<panel>\([a-z]\)|[a-z](?!\w))?(?!\d)')
EXTRA=re.compile(r'(?i)\s*(?P<sep>[,，、;–—&-]|and\b|to\b)\s*(?P<number>[SA]?\d{1,4}(?:\.\d+)?)?(?P<panel>\([a-z]\)|[a-z])?(?![\w.])')
EQUATION=re.compile(r'(?i)\b(?:eq(?:uation)?s?\.?|formula)\s*\(?\s*([a-z]?\d{1,3}(?:\.\d+)?)\s*\)?')
EQ_NUMBER=re.compile(r'\(\s*([A-Z]?\d{1,3}(?:\.\d+)?)\s*\)\s*[.,;]?$')
CITE=re.compile(r'\[(\d{1,4}(?:\s*[,;–−-]\s*\d{1,4})*)\]|(?<![\d⁰¹²³⁴⁵⁶⁷⁸⁹])([⁰¹²³⁴⁵⁶⁷⁸⁹]{1,4}(?:[,–⁻-][⁰¹²³⁴⁵⁶⁷⁸⁹]{1,4})*)(?![⁰¹²³⁴⁵⁶⁷⁸⁹])')
SEE=re.compile(r'(?i)\b(?:see|in|under|following|described in|according to)\s+(?:the\s+)?(?P<name>(?:(?:online|supplementary)\s+)?(?:materials and methods|methods?|methodology)|(?:section|sec\.|appendix)\s+[A-Z]?\d+(?:\.\d+)*)\b')
METHOD=re.compile(r'(?i)^(?:\d+(?:\.\d+)*[.)]?\s*)?(?:(?:online|materials and|data and)\s+)?(?:methods?|methodology)\s*[:.]?$|^(?:研究|实验|数据与|材料与)?方法$')
AUTHOR=re.compile(r"(?<![\w-])([A-ZÀ-Þ][\w'’À-ž-]{2,})(?:\s+et al\.|\s+(?:and|&)\s+[A-ZÀ-Þ][\w'’À-ž-]{2,})?\s*[, (]\s*((?:19|20)\d{2}[a-z]?)\b")


def valid(box):
    return isinstance(box,(list,tuple)) and len(box)==4 and all(type(v) in (float,int) and math.isfinite(v) for v in box) and 0<=box[0]<box[2]<=1 and 0<=box[1]<box[3]<=1


def area(b):return (b[2]-b[0])*(b[3]-b[1]) if b else 0


def contains(b,point):return b and b[0]<=point[0]<=b[2] and b[1]<=point[1]<=b[3]


def center(b):return ((b[0]+b[2])/2,(b[1]+b[3])/2)


def crop(page,box):
    if not valid(box):return None
    clip=fitz.Rect(*(v*(page.rect.width if i%2==0 else page.rect.height) for i,v in enumerate(box)))
    if min(clip.width,clip.height)<2:return None
    factor=min(2.5,1150/max(clip.width,clip.height))
    try:
        pix=page.get_pixmap(matrix=fitz.Matrix(factor,factor),clip=clip,alpha=False,colorspace=fitz.csRGB,annots=False)
        im=Image.frombytes('RGB',(pix.width,pix.height),pix.samples);buf=io.BytesIO()
        im.save(buf,format='WEBP',quality=84,method=2)
        return 'data:image/webp;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
    except (OSError,RuntimeError,ValueError):return None


def printed(match):
    series=(match['series'] or '').lower();number=match['number'].upper()
    scope='extended' if 'extended' in series or '扩展' in series else 'supplement' if series or number.startswith('S') else 'main'
    kind='table' if match['type'].lower().startswith(('tab','表')) else 'figure'
    return kind,scope,number.removeprefix('S'),(match['panel'] or '').strip('()').lower()


def label(key):
    kind,scope,num=key
    return {'extended':'Extended Data ','supplement':'Supplementary ','main':''}[scope]+('Fig. ' if kind=='figure' else 'Table ')+num


def numbers(text):
    text=unicodedata.normalize('NFKC',text).replace('−','-').replace('–','-')
    for part in re.split('[,;]',text):
        parts=part.strip().split('-')
        if not all(x.strip().isdigit() for x in parts):continue
        a,b=int(parts[0]),int(parts[-1])
        if 0<a<=b<a+40:yield from range(a,b+1)


class PageIndex:
    """Normalized matching with a reversible map to individual PDF glyphs."""
    def __init__(self,page):
        self.lines=page['order'];self.starts=[];self.offsets=[];self.k=[];parts=[];n=0
        for row in self.lines:
            self.starts.append(n);row['at']=n
            for i,c in enumerate(row['text']):
                key=st.norm(c)
                if not key:continue
                self.offsets.extend([i]*len(key));parts.append(key);n+=len(key)
        self.text=''.join(parts)

    def find(self,text):
        key=st.norm(text);s=self.text.find(key) if key else -1
        if s<0 or self.text.find(key,s+1)>=0:return []
        return self.rows(s,s+len(key))

    def rows(self,a,b):
        if not 0<=a<b<=len(self.text):return []
        return self.lines[bisect_right(self.starts,a)-1:bisect_right(self.starts,b-1)]

    def locate(self,unit):
        key=st.norm(unit);direct=self.find(key)
        if direct:return direct,'high'
        if len(key)<27:return [],'review'
        # A common API difference is loss of a superscript/ligature. Require two
        # independent long literal fragments in the same order and close proximity.
        k=min(24,len(key)//3);a=self.text.find(key[:k]);b=self.text.find(key[-k:],max(0,a+k))
        if a<0 or b<0 or self.text.find(key[:k],a+1)>=0 or self.text.find(key[-k:],b+1)>=0:return [],'review'
        if abs((b+k-a)-len(key))>max(4,.12*len(key)):return [],'review'
        return self.rows(a,b+k),'high'


def project(analysis,pages,review):
    explanation={x['anchor']:x for x in analysis.get('explanations',[]) if x.get('anchor')}
    refs={st.norm(r.get('original')) for r in analysis.get('references',[])}
    caps={a.get('after') for a in analysis.get('assets',[])};result=[];seen=set()
    for item in analysis['units']:
        sid=item['id'];n=item['page'];text=item['en']
        if sid in seen or not isinstance(sid,str) or type(n)!=int or n not in pages or not isinstance(text,str):raise ValueError('无效精读稿定位')
        seen.add(sid);lesson=explanation.get(sid,{})
        matches,confidence=pages[n]['index'].locate(text)
        if not matches:review.append(dict(code='analysis_anchor_unmatched',page=n,source=sid))
        if sid in caps or st.CAP.match(text):kind='caption'
        # ``analysis.units[].heading`` is the editor's scientific gist for
        # nearly every sentence, not proof that the source line is a chapter
        # heading. Classify headings only from the actual printed source text.
        elif st.HEAD.fullmatch(text.strip()) or matches and all(r['kind']=='heading' for r in matches):kind='heading'
        elif st.norm(text) in refs and (st.NUMBER.match(text) or st.AUTHOR.match(text) or any(r['kind']=='reference' for r in matches)):kind='reference'
        elif matches and all(r['kind']=='equation' for r in matches):kind='equation'
        elif matches and all(r['kind']=='metadata' for r in matches):kind='metadata'
        else:kind='body'
        result.append(dict(id=sid,source_order=len(result),text=text,page=n,pages=[n],kind=kind,section=item.get('section',''),
                           paragraph=str(lesson.get('paragraph') or item.get('paragraph') or (matches[0]['id'] if matches else sid)),
                           confidence=confidence,spans=[r['id'] for r in matches],boxes=[r['box'] for r in matches]))
    return result


def boundary(units,rows,pages,review):
    joins=[];by_page=defaultdict(list);boundaries=[]
    for u in units:by_page[u['page']].append(u)
    def classify(a,b,source):
        edge=st.continuation(a,b)
        if not edge:return None
        edge.update(left=a['id'],right=b['id'],page=a['page'],next_page=b['page'],boundary=source)
        if edge['confidence']=='review':review.append(dict(code='join_review',**edge))
        joins.append(edge);return edge
    for n in range(1,len(pages)):
        left=by_page[n];right=by_page[n+1];edge=None
        for kind in ('body','reference'):
            a=next((u for u in reversed(left) if u['kind']==kind),None)
            b=next((u for u in right if u['kind']==kind),None)
            if not a or not b:continue
            # Never jump over a section heading or the beginning of a bibliography.
            if any(u['kind'] in ('heading','reference' if kind=='body' else 'body') for u in left[left.index(a)+1:]+right[:right.index(b)]):continue
            edge=classify(a,b,'page')
            if edge:break
        boundaries.append(dict(page=n,next_page=n+1,status=edge['confidence'] if edge else 'separate',
                               left=edge['left'] if edge else (left[-1]['id'] if left else None),right=edge['right'] if edge else (right[0]['id'] if right else None)))
    for a,b in zip(units,units[1:]):
        if a['page']!=b['page'] or a['kind']!=b['kind'] or a['kind'] not in ('body','reference'):continue
        if not a['spans'] or not b['spans']:continue
        ra,rb=rows[a['spans'][-1]],rows[b['spans'][0]]
        if ra['column']=='left' and rb['column']=='right':classify(a,b,'column')
        elif a['paragraph']==b['paragraph'] and a['section']==b['section'] and st.ends(a['text']):
            joins.append(dict(left=a['id'],right=b['id'],kind='paragraph',confidence='high',reason='同一自然段',page=a['page'],next_page=b['page'],boundary='paragraph'))
    return joins,boundaries


def _asset_geometry(page,meta,unit,kind):
    if not unit['boxes']:return None,None
    caption=unit['boxes'][0];candidates=[]
    if kind=='table':
        if 'tables' not in meta:
            meta['tables']=[]
            try:
                for table in page.find_tables().tables:
                    if table.row_count>=2 and table.col_count>=2:
                        meta['tables'].append((st.rect(page,table.bbox),[[str(cell or '') for cell in row] for row in table.extract()]))
            except (RuntimeError,ValueError,IndexError,TypeError,AttributeError):pass
        candidates=meta['tables']
    else:
        candidates=[(box,None) for box in meta['images'] if .012<area(box)<.85]
        if not candidates:
            if 'vectors' not in meta:
                try:meta['vectors']=[st.rect(page,b) for b in page.cluster_drawings()]
                except (AttributeError,RuntimeError,TypeError,ValueError):meta['vectors']=[]
            candidates=[(box,None) for box in meta['vectors'] if .025<area(box)<.80]
    ranked=[]
    for box,data in candidates:
        if not box:continue
        overlap=min(box[2],caption[2])-max(box[0],caption[0])
        if overlap<=.015:continue
        gap=caption[1]-box[3] if kind=='figure' else box[1]-caption[3]
        if -.016<=gap<.15:ranked.append((abs(gap),box,data))
    ranked.sort(key=lambda x:x[0]);
    if not ranked:return None,None
    if len(ranked)>1 and ranked[1][0]-ranked[0][0]<.012:return None,None
    return ranked[0][1:]


def _panels(meta,outer):
    """A letter alone is not a panel bound. Require a unique containing image or vector frame."""
    if not outer:return {}
    hits=defaultdict(list)
    for line in meta['lines']:
        m=re.fullmatch(r'\(?([a-h])\)?[. ]?',line['text'].strip(),re.I)
        if m and contains(outer,center(line['box'])):hits[m[1].lower()].append(line['box'])
    if len(hits)<2:return {}
    result={}
    for letter,boxes in hits.items():
        if len(boxes)!=1:continue
        options=[b for b in meta['images']+meta.get('vectors',[]) if b and .015*area(outer)<area(b)<.88*area(outer) and contains(outer,center(b)) and contains(b,center(boxes[0]))]
        if len(options)==1:result[letter]=options[0]
    return {k:v for k,v in result.items() if list(result.values()).count(v)==1}


def targets_for(doc,pages,units,analysis,review,images):
    targets={};keys=defaultdict(list);by_id={u['id']:u for u in units};by_page=defaultdict(list)
    for u in units:by_page[u['page']].append(u)
    def add(ident,kind,name,title,caption,page,box,anchor,key=None,**extra):
        if ident in targets:raise ValueError('重复证据标识')
        if page not in pages:raise ValueError('证据页码超出原文')
        t=dict(id=ident,kind=kind,label=name,title=title or name,caption=caption,page=page,box=box if valid(box) else None,anchor=anchor,**extra)
        if key is not None:keys[key].append(ident)
        if images and kind in ('figure','table','equation') and t['box']:
            data=crop(doc[page-1],box)
            if data:t['image']=data
        targets[ident]=t;return t
    used=set();sequence=Counter()
    def asset(a,u):
        kind=a['kind'];n=a['page'];meta=pages[n];pt=doc[n-1];cap=a.get('caption') or (u or {}).get('text','');m=FIG.match(cap.strip()) or FIG.match(a.get('title','').strip())
        sequence[kind]+=1;ident=a.get('id') or ('f' if kind=='figure' else 't')+str(sequence[kind])
        while ident in targets:ident+='x'
        key=printed(m)[:3] if m else None
        if key and key[0]!=kind:key=None
        name=label(key) if key else a.get('title') or ident
        anchor=(u or {}).get('id');box=a.get('box');rows=a.get('rows')
        if not valid(box) and u:box,detected=_asset_geometry(pt,meta,u,kind);rows=rows or detected
        t=add(ident,kind,name,a.get('title') or cap[:160],cap,n,box,anchor,key,caption_unit=anchor,spans=(u or {}).get('spans',[]))
        if rows:t['rows']=rows
        if not t['box']:review.append(dict(code='asset_box_unknown',page=n,target=ident))
        if kind=='figure' and t['box']:
            panels=_panels(meta,t['box'])
            if panels:t['panels']=panels
        if anchor:used.add(anchor)
    for a in analysis.get('assets',[]):
        if a.get('kind') in ('figure','table'):asset(a,by_id.get(a.get('after')))
    for u in units:
        if u['kind']!='caption' or u['id'] in used:continue
        m=FIG.match(u['text'].strip())
        if not m:continue
        key=printed(m)[:3]
        if any(targets[t]['page']==u['page'] for t in keys.get(key,[])):continue
        asset(dict(kind=key[0],page=u['page']),u)
    sections=analysis.get('sections',[])
    if sections:
        for section in sections:
            ident=section['id'];u=next((v for v in units if v['section']==ident),None)
            if not u:continue
            name=section.get('title') or section.get('en') or ident
            add(ident,'section',name,name,'',u['page'],None,u['id'],spans=u['spans'])
            for v in (name,section.get('en','')):
                if METHOD.fullmatch(v):keys['methods'].append(ident)
                number=re.match(r'^(\d+(?:\.\d+)*)\b',v)
                if number:keys['section',number[1]].append(ident)
    for u in units:
        if u['kind']=='heading':
            title=u['text'].strip();ident=u['section'] if u['section'] in targets else 'sect-'+u['id']
            if ident not in targets:add(ident,'section',title,title,'',u['page'],st.union(u['boxes']),u['id'],spans=u['spans'])
            if METHOD.fullmatch(title):keys['methods'].append(ident)
            num=re.match(r'^(\d+(?:\.\d+)*)\b',title)
            if num:keys['section',num[1]].append(ident)
        if u['kind']=='equation' or (len(u['text'])<270 and st.DISPLAY.search(u['text']) and EQ_NUMBER.search(u['text'])):
            m=EQ_NUMBER.search(u['text']);num=m[1] if m else None
            if not st.DISPLAY.search(u['text']):continue
            ident='eq'+num if num else 'eq-'+u['id']
            if ident in targets:ident+='-'+u['id']
            add(ident,'equation','Eq. ('+num+')' if num else '公式',u['text'][:170],u['text'],u['page'],st.union(u['boxes']),u['id'],('equation',num) if num else None,spans=u['spans'])
    entries=analysis.get('references') or [dict(id='ref'+str(i),page=u['page'],original=u['text'],anchor=u['id']) for i,u in enumerate((u for u in units if u['kind']=='reference'),1)]
    for item in entries:
        text=item.get('original','');n=item.get('page');ident=item['id'];m=st.NUMBER.match(text);num=(m[1] or m[2]) if m else None
        if n not in pages:continue
        u=by_id.get(item.get('anchor')) or next((s for s in by_page[n] if st.norm(s['text'])==st.norm(text)),None)
        loc=u['spans'] if u else [r['id'] for r in pages[n]['index'].find(text)]
        box=st.union(u['boxes']) if u else st.union(r['box'] for r in pages[n]['index'].find(text))
        add(ident,'reference','['+num+']' if num else ident,item.get('zh') or text[:170],text,n,box,(u or {}).get('id') or ident,('ref',num) if num else None,spans=loc)
        year=re.search(r'\b(?:19|20)\d{2}[a-z]?\b',text);author=re.match(r"(?:\[?\d+[\].)]\s+)?([A-ZÀ-Þ][\w’'-]+)",text)
        if year and author:keys['author',st.norm(author[1]),year[0]].append(ident)
    return targets,{k:list(dict.fromkeys(v)) for k,v in keys.items()}


def hit_box(doc,unit,rows,token):
    """Return exact glyph bounds. Never use the entire sentence as a reference hit."""
    if not token:return None,None
    found=[]
    for sid in unit['spans']:
        row=rows[sid];text=row['text']
        for m in re.finditer(re.escape(token.strip()),text,re.I):
            box=st.union(row['chars'][m.start():m.end()])
            if box:found.append((row['page'],st.rect(doc[row['page']-1],box)))
    return found[0] if len(found)==1 else (None,None)


def _mentions(text):
    for m in FIG.finditer(text):
        kind,scope,num,panel=printed(m);word=m[0].strip();offset=m.end()
        yield (kind,scope,num),panel,word
        for _ in range(10):
            extra=EXTRA.match(text,offset)
            if not extra or not (extra['number'] or extra['panel']):break
            raw=extra['number'] or num
            if raw[:1].upper()=='S':scope='supplement';raw=raw[1:]
            letter=(extra['panel'] or '').strip('()').lower();sep=extra['sep'].lower()
            if sep in ('–','—','-','to') and raw.isdigit() and num.isdigit() and 1<int(raw)-int(num)<=12:
                for k in range(int(num)+1,int(raw)):yield (kind,scope,str(k)),'',text[m.start():extra.end()].strip()
            if sep in ('–','—','-','to') and panel and letter and 'a'<=panel<letter<='z' and raw==num:
                for k in range(ord(panel)+1,ord(letter)):yield (kind,scope,num),chr(k),text[m.start():extra.end()].strip()
            token=text[extra.start('number') if extra['number'] else extra.start('panel'):extra.end()]
            yield (kind,scope,raw),letter,token
            num,panel,offset=raw,letter,extra.end()


def associate(doc,pages,units,rows,targets,keys,review):
    by_page=defaultdict(list);by_span=defaultdict(list);links=defaultdict(list);reverse=defaultdict(list);seen=set()
    for t in targets.values():by_page[t['page']].append(t)
    def add(u,ident,token,why,panel='',relation='direct',box=None,page=None):
        if not ident or ident not in targets:return
        t=targets[ident];sid=u['id']
        if sid==t['anchor']:return
        code=(sid,ident,panel,st.norm(token))
        if code in seen:return
        seen.add(code)
        if not box and token:page,box=hit_box(doc,u,rows,token)
        result=dict(target=ident,source=sid,label=t['label'],kind=t['kind'],why=why,panel=panel,
                    text=token,page=page or u['page'],box=box if valid(box) else None,relation=relation)
        links[sid].append(result)
        if sid not in reverse[ident]:reverse[ident].append(sid)
    for u in units:
        for sid in u['spans']:by_span[sid].append(u)
        if u['kind'] in ('reference','heading','metadata'):continue
        text=u['text']
        def lookup(key,token,panel='',relation='direct'):
            ids=keys.get(key,[])
            if len(ids)!=1:
                review.append(dict(code='ambiguous_target' if ids else 'missing_target',source=u['id'],page=u['page'],query=token,candidates=ids,kind=key[0] if isinstance(key,tuple) else key));return
            if panel and panel not in targets[ids[0]].get('panels',{}):
                review.append(dict(code='panel_unlocated',source=u['id'],page=u['page'],target=ids[0],panel=panel))
            add(u,ids[0],token,'正文明确引用' if relation!='citation' else '原文引文',panel,relation)
        for key,panel,token in _mentions(text):lookup(key,token,panel)
        for m in EQUATION.finditer(text):lookup(('equation',m[1]),m[0].strip())
        for m in SEE.finditer(text):
            v=m['name'];num=re.search(r'\d+(?:\.\d+)*',v)
            key=('section',num[0]) if num else ('supplementary-methods' if 'supplementary' in v.lower() else 'methods')
            lookup(key,m[0])
        for m in CITE.finditer(text):
            if m[2] and re.search(r'(?i)(?:\d|\bm|\bkm|\bcm|\bs|\byr|\ba|\bkg|\bmm|\bW|\bmol|\bPa|[⁻⁺])$',text[:m.start()]):continue
            for digit in numbers(m[1] or m[2]):lookup(('ref',str(digit)),m[0],relation='citation')
        for m in AUTHOR.finditer(text):
            key=('author',st.norm(m[1]),m[2])
            if key in keys:lookup(key,m[0],relation='citation')
    # Read native annotations (including GoTo destinations encoded as names).
    # Neither external URIs nor file actions are executed or returned.
    used=0
    for n,meta in pages.items():
        for native in meta['links']:
            box=native['box'];dst=native['page'];name=native['name'];pnt=native['to']
            hit=[r for r in meta['order'] if contains(r['box'],center(box))]
            if len(hit)!=1:continue
            row=hit[0];choices=by_span[row['id']]
            chars=[row['text'][i] for i,b in enumerate(row['chars']) if i<len(row['text']) and (g:=st.rect(doc[n-1],b)) and contains(box,center(g))]
            token=''.join(chars).strip()
            if not token:continue
            owners=[u for u in choices if st.norm(token) and st.norm(token) in st.norm(u['text'])]
            if len(owners)!=1:continue
            u=owners[0]
            if u['kind']=='reference':continue
            known=[targets[l['target']] for l in links.get(u['id'],[]) if targets[l['target']]['page']==dst and st.norm(token) in st.norm(l['text'])]
            ident=None
            if len(known)==1:
                for l in links[u['id']]:
                    if l['target']==known[0]['id'] and not l['box'] and st.norm(l['text'])==st.norm(token):l.update(box=box,page=n)
                used+=1;continue
            m=re.search(r'(?i)(?:_CR|:CR|[-.]bib[-.]?|:R)(\d+)(?:\b|$)',name)
            if m and len(keys.get(('ref',m[1]),[]))==1:ident=keys['ref',m[1]][0]
            if not ident and pnt:
                dest_page=doc[dst-1];point=(pnt[0]/dest_page.rect.width,pnt[1]/dest_page.rect.height)
                possible=[t for t in by_page[dst] if contains(t.get('box'),point)]
                if len(possible)==1:ident=possible[0]['id']
            if ident and targets[ident]['page']==dst:
                t=targets[ident];rel='citation' if t['kind']=='reference' else 'direct'
                add(u,ident,token,'PDF内部链接',relation=rel,box=box,page=n);used+=1
    # A local anaphor may inherit its immediately preceding unambiguous asset.
    for left,right in zip(units,units[1:]):
        if right['id'] in links or right['kind']!='body' or left['kind']!='body' or left['paragraph']!=right['paragraph'] or left['section']!=right['section']:continue
        if not re.match(r'(?i)^(?:this|these|it|they|such|the (?:figure|table|pattern|results)|该图|该表|这些|这表明)\b',right['text'].strip()):continue
        assets={x['target'] for x in links.get(left['id'],[]) if x['relation']=='direct' and x['kind'] in ('figure','table','equation')}
        if len(assets)==1:add(right,next(iter(assets)),'','同段上句的唯一指代对象',relation='context')
    return dict(links),dict(reverse),used


def build_path(pdf_path,analysis=None,*,ocr=False,tessdata=None,languages=('eng','chi_sim'),analysis_revision=None,source_sha256=None,images=True):
    path=Path(pdf_path).resolve(strict=True)
    if not path.is_file():raise ValueError('PDF不可用')
    with path.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
    if source_sha256 and source_sha256!=sha:raise ValueError('原件指纹不符')
    review=[];pages={}
    with fitz.open(path,filetype='pdf') as doc:
        if not doc.is_pdf or doc.needs_pass or not 1<=len(doc)<=5000:raise ValueError('加密、空白或超限PDF')
        for p in doc:pages[p.number+1]=st.extract(p,ocr,tessdata,languages,review)
        st.separate(list(pages.values()));rows={}
        for meta in pages.values():
            meta['index']=PageIndex(meta)
            for r in meta['lines']:rows[r['id']]=r
        units=project(analysis,pages,review) if analysis and analysis.get('units') else st.raw_units(list(pages.values()))
        joins,boundaries=boundary(units,rows,pages,review)
        targets=targets_for(doc,pages,units,analysis or {},review,images)
        targets,keys=targets
        links,reverse,native=associate(doc,pages,units,rows,targets,keys,review)
    spans=[{k:r[k] for k in ('id','page','text','box','column','kind','ocr')} for r in rows.values()]
    stats=dict(pages=len(pages),spans=len(spans),units=len(units),targets=len(targets),links=sum(map(len,links.values())),
               native_links=sum(len(p['links']) for p in pages.values()),native_resolved=native,review=len(review),joins=len(joins),
               columns=sum(p['columns']==2 for p in pages.values()),ocr_pages=sum(p['mode']=='ocr' for p in pages.values()),
               boundaries=len(boundaries),source_sha256=sha,engine=ENGINE)
    return dict(version=1,engine=ENGINE,source_sha256=sha,analysis_revision=analysis_revision or '',targets=targets,links=links,
                joins=joins,spans=spans,units=units,reverse=reverse,review=review,stats=stats,boundaries=boundaries)


def build(folder,analysis=None,**options):
    root=Path(folder).resolve(strict=True);source=root/'source.pdf'
    if source.resolve()!=source or (root/'.restricted').exists() or (root/'.standalone').exists():raise PermissionError('资料不可用于证据索引')
    if (root/'ingestion.json').is_file():
        info=json.loads((root/'ingestion.json').read_text('utf-8-sig'))
        if analysis and analysis.get('source_sha256') and analysis['source_sha256']!=info.get('sha256'):raise ValueError('精读稿与原文不对应')
        options.setdefault('source_sha256',info.get('stored_sha256') or info.get('sha256'))
    return build_path(source,analysis,**options)
