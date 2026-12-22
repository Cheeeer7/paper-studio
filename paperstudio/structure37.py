"""Source text and layout reconstruction. All exported boxes use displayed page fractions."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import math
import os
import re
import unicodedata

import pymupdf as fitz


CAP = re.compile(r'(?i)^\s*(?:(?:extended\s+data|supplementary|supplemental|supp\.)\s*)?(?:fig(?:ure)?\.?|table|图|表)\s*(?:[SA]?\d{1,4}(?:\.\d+)?[a-z]?)\s*(?:[.:|｜：。—–]|$)')
HEAD = re.compile(r'(?i)^(?:\d+(?:\.\d+)*[.)]?\s*)?(?:abstract|summary|introduction|background|related work|(?:data|materials)(?: and| &) methods|methods?(?: and data)?|methodology|results?(?: and discussion)?|discussion|conclusions?|data availability|code availability|acknowledg(?:e)?ments?|supplementary (?:information|materials?)|references|bibliography|literature cited|appendix(?:\s+[a-z])?|参考文献|方法|结果|讨论|摘要)\s*[:.]?$')
REF_HEAD = re.compile(r'(?i)^(?:\d+\.?\s*)?(?:references|bibliography|literature cited|参考文献)\s*[:.]?$')
NUMBER = re.compile(r'^\s*(?:\[(\d{1,4})\]|(\d{1,4})[.)])(?:\s+|(?=[A-ZÀ-Þ])|$)')
AUTHOR = re.compile(r"^[A-ZÀ-Þ][\w'’À-ž-]+(?:\s+[A-ZÀ-Þ][\w'’À-ž-]*)?\s*(?:,\s*[A-ZÀ-Þ][., ]|\s+[A-Z]{1,3}\b.{0,90}\b(?:19|20)\d\d)")
DISPLAY = re.compile(r'[=≈≃≠≤≥∝∑∏∫∮∂∇√]|\\(?:frac|sum|int)\b')
END = re.compile(r'''[.!?。！？]["'’”\])}⁰¹²³⁴⁵⁶⁷⁸⁹]*$''')
ABBR = re.compile(r'(?i)(?:\b(?:e\.g|i\.e|figs?|eqs?|dr|mr|ms|vs|cf|no|vol|sec|refs?|supp|approx|prof|st|et al)|\b[A-Z])\.$')
BREAK = re.compile(r'''[.!?。！？]["'’”\])}⁰¹²³⁴⁵⁶⁷⁸⁹]*(?=\s+|$|[\u3400-\u9fff])''')


def norm(text):
    """Matching only. Never write this representation back into reading text."""
    return ''.join(c for c in unicodedata.normalize('NFKC',str(text or '')).casefold() if c.isalnum())


def rect(page, box, *, displayed=False):
    r=fitz.Rect(box)
    if page.rotation and not displayed:r=r*page.rotation_matrix
    w,h=page.rect.width,page.rect.height
    if not w or not h or not all(map(math.isfinite,r)):return None
    a,b,c,d=[round(min(1.,max(0.,v)),7) for v in (r.x0/w,r.y0/h,r.x1/w,r.y1/h)]
    return [a,b,c,d] if c>a and d>b else None


def union(boxes):
    boxes=[b for b in boxes if b]
    if boxes:return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]


def tess_languages(tessdata, languages):
    value=tessdata or os.environ.get('TESSDATA_PREFIX') or Path(__file__).resolve().parents[1]/'tessdata'
    directory=Path(value).resolve()
    if isinstance(languages,str):languages=languages.split('+')
    supported=[n for n in languages if re.fullmatch('[a-z]{3}(?:_[a-z]+)?',n) and (directory/(n+'.traineddata')).is_file()]
    return directory,'+'.join(supported)


def extract(page, ocr, tessdata, languages, review):
    n=page.number+1
    flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES & ~fitz.TEXT_DEHYPHENATE
    tp=page.get_textpage(flags=flags)
    images=[]
    for img in page.get_image_info():
        box=rect(page,img['bbox'])
        if box and (box[2]-box[0])*(box[3]-box[1])>.003:images.append(box)
    chars=len(re.sub(r'\s','',tp.extractText()))
    scanned=any((b[2]-b[0])*(b[3]-b[1])>.20 for b in images) and chars<140
    mode='text'
    if scanned and ocr:
        folder,lang=tess_languages(tessdata,languages)
        if not lang:review.append(dict(page=n,code='ocr_data_unavailable'))
        elif page.rect.get_area()*(170/72)**2>18_000_000:review.append(dict(page=n,code='ocr_pixel_limit'))
        else:
            try:
                candidate=page.get_textpage_ocr(language=lang,dpi=170,full=True,tessdata=str(folder),flags=flags)
                if len(re.sub(r'\s','',candidate.extractText()))>chars:
                    tp=candidate;mode='ocr';review.append(dict(page=n,code='ocr_check'))
                else:review.append(dict(page=n,code='ocr_no_gain'))
            except (RuntimeError,ValueError,OSError,fitz.mupdf.FzErrorBase):review.append(dict(page=n,code='ocr_unavailable'))
    if scanned and not ocr:review.append(dict(page=n,code='ocr_suggested'))
    rows=[]
    for bi,block in enumerate(tp.extractRAWDICT()['blocks']):
        for li,line in enumerate(block.get('lines',[])):
            spans=line['spans'];glyphs=[c for s in spans for c in s['chars']];text=''.join(c['c'] for c in glyphs)
            if not text.strip():continue
            box=rect(page,line['bbox'])
            if not box:continue
            main=max(spans,key=lambda v:len(v['chars']))
            super_ranges=[];start=0
            for s in spans:
                end=start+len(s['chars'])
                if s.get('flags',0)&1:super_ranges.append((start,end))
                start=end
            # Retain compact point tuples only during the extraction pass. No
            # PyMuPDF object or raw character dictionary is serialized.
            rows.append(dict(id=f'p{n}b{bi}l{li}',page=n,block=bi,text=text,box=box,
                             size=round(main['size'],2),bold=bool(main.get('flags',0)&16),
                             super=super_ranges,chars=[c['bbox'] for c in glyphs],ocr=mode=='ocr'))
    if not rows:review.append(dict(page=n,code='empty_text'))
    internal=[]
    for link in page.get_links():
        dest=link.get('page',-1)
        if link.get('kind') not in (fitz.LINK_GOTO,fitz.LINK_NAMED) or type(dest)!=int or not 0<=dest<len(page.parent):continue
        box=rect(page,link['from'],displayed=True);to=link.get('to')
        if box:internal.append(dict(box=box,page=dest+1,name=str(link.get('nameddest',''))[:140],
                                    to=[float(to.x),float(to.y)] if hasattr(to,'x') else None))
    return dict(page=n,lines=rows,images=images,links=internal,mode=mode)


def margin(row):
    x,y,r,b=row['box'];v=row['text'].strip()
    if x>.955 or r<.045:return bool(re.search('downloaded from|copyright|wiley|terms and conditions',v,re.I))
    return len(v)<200 and (b<.085 or y>.913)


def ordered(rows):
    """Detect a gutter through overlapping left/right runs, then sweep each band."""
    key=lambda x:(round(x['box'][1],4),x['box'][0],x['block'])
    prose=[r for r in rows if len(r['text'].strip())>=14 and .14<r['box'][2]-r['box'][0]<.49]
    cuts=[]
    for i in range(42,59):
        cut=i/100
        left=[r for r in prose if r['box'][2]<=cut+.001];right=[r for r in prose if r['box'][0]>=cut-.001]
        if min(len(left),len(right))<2:continue
        overlap=min(max(r['box'][3] for r in side) for side in (left,right))-max(min(r['box'][1] for r in side) for side in (left,right))
        if overlap<=.012:continue
        crossing=sum(r['box'][0]<cut-.015 and r['box'][2]>cut+.015 for r in prose)
        score=min(len(left),len(right))-.5*crossing-abs(cut-.5)
        if score>1:cuts.append((score,cut))
    if not cuts:
        for r in rows:r['column']='full'
        return sorted(rows,key=key),1
    cut=max(cuts)[1];order=[];band=[]
    def emit():
        order.extend(sorted(band,key=lambda r:(r['column']=='right',*key(r))));band.clear()
    for row in sorted(rows,key=key):
        box=row['box']
        if box[0]<cut-.055 and box[2]>cut+.055:
            emit();row['column']='full';order.append(row)
        else:
            row['column']='left' if (box[0]+box[2])/2<cut else 'right';band.append(row)
    emit();return order,2


def separate(pages):
    seen=Counter()
    for page in pages:seen.update({norm(r['text']) for r in page['lines'] if margin(r)})
    active='';reference=False;prior=None
    for page in pages:
        rows=[]
        for row in page['lines']:
            text=row['text'].strip()
            if margin(row) and (re.fullmatch(r'\d{1,5}(?:\s+of\s+\d+)?',text,re.I) or
                    (len(norm(text))>3 and seen[norm(text)]>=max(2,math.ceil(len(pages)*.25)) and not HEAD.fullmatch(text)) or
                    re.match(r'(?i)^(?:https?://doi\.org/|downloaded from |www\.)',text)):
                row.update(kind='margin',column='margin');continue
            rows.append(row)
        page['order'],page['columns']=ordered(rows)
        for row in page['order']:
            text=row['text'].strip();kind='body'
            if HEAD.fullmatch(text) or (row['bold'] and len(text)<105 and re.match(r'^\d+(?:\.\d+){0,4}\.?\s+[A-Z]',text) and not END.search(text)):
                kind='heading';active=text;reference=bool(REF_HEAD.fullmatch(text))
            elif CAP.match(text):kind='caption';reference=False
            elif reference:kind='reference'
            elif len(text)<155 and (DISPLAY.search(text) or re.fullmatch(r'\([A-Z]?\d{1,3}\)',text)) and len(re.findall(r'[a-zA-Z]{3,}',text))<=5:kind='equation'
            elif re.match(r'(?i)^(?:e-?mail:|corresponding author|copyright|©|received:|accepted:|published online:|https?://doi.org/)',text):kind='metadata'
            elif prior and prior['block']==row['block'] and prior['page']==row['page'] and prior['kind'] in ('caption','metadata') and abs(prior['size']-row['size'])<1:kind=prior['kind']
            elif not reference and len(text)<28 and re.fullmatch(r'[\d.(),%+\-–− /]+',text):kind='table'
            row.update(kind=kind,section=active);prior=row


def ends(text):return bool(END.search(text.strip()) and not ABBR.search(text.strip()))


def continuation(a,b):
    """An explicit physical boundary decision. No interpretation of scientific values."""
    x,y=a['text'].rstrip(),b['text'].lstrip()
    if not x or not y:return None
    if a['kind']!=b['kind'] or a['kind'] not in ('body','reference'):return None
    if a['kind']=='reference' and (NUMBER.match(y) or AUTHOR.match(y)):return None
    if ends(x):return None
    if x.endswith(('[redacted]',']')) and a['kind']=='reference':return None
    hyphen=bool(re.search(r'[A-Za-z]{2,}[-\u00ad‐]$',x) and re.match('[a-z]',y))
    prose=bool(re.search(r'[a-zA-ZÀ-ž,;:)”–]$',x) and re.match(r'[a-zà-ž]',y) and (len(x.split())>=2 or len(y.split())>=3))
    if a['kind']=='reference' and not (prose or hyphen or re.search(r'^(?:\d+[:(]|https?://doi|doi:)',y,re.I)):return None
    high=(prose or hyphen) and not (a.get('confidence')=='review' or b.get('confidence')=='review')
    reason='跨行断词' if hyphen else '未结束的原句延续' if high else '边界证据不足，保留两处原文'
    return dict(kind='sentence',confidence='high' if high else 'review',reason=reason)


def compose(text,next_text):
    a,b=text.rstrip(),next_text.lstrip()
    if a.endswith('\u00ad'):return a[:-1]+b
    if re.search(r'[A-Za-z][-‐‑]$',a) and re.match('[a-z]',b):
        # Keep lexical hyphens with plausible complete prefixes or compounds.
        head=re.search(r'([A-Za-z]+)[-‐‑]$',a)[1].lower()
        if head in {'non','cross','high','low','large','small','long','short','multi','in','ice','snow','time','mass','area','well','mid','two','three','near','co','pre','post','self','land','sea','model','data','north','south','east','west'}:return a+b
        return a[:-1]+b
    return a+('' if re.search('[\u3400-\u9fff]$',a) and re.match('[\u3400-\u9fff]',b) else ' ')+b


def _pieces(text):
    start=0
    for m in BREAK.finditer(text):
        if ABBR.search(text[start:m.end()]):continue
        if m.end()<len(text) and re.match(r'\s+[a-z]',text[m.end():]) and text[m.start()]=='.':continue
        yield start,m.end();start=m.end()
    if start<len(text):yield start,len(text)


def raw_units(pages):
    """Join line wraps before sentence splitting. Every unit retains original line IDs."""
    groups=[]
    for page in pages:
        for row in page['order']:
            prev=groups[-1][-1] if groups else None
            same=prev and prev['kind']==row['kind'] and row['page']==prev['page'] and row['column']==prev['column']
            merge=same and row['block']==prev['block'] and row['kind'] not in ('heading','table')
            if same and row['kind']=='reference':merge=not (NUMBER.match(row['text']) or AUTHOR.match(row['text']))
            if same and row['kind']=='caption' and CAP.match(row['text']):merge=False
            if same and row['kind']=='body' and not merge and not ends(prev['text']) and row['text'].strip()[:1].islower():
                merge=abs(prev['size']-row['size'])<.75 and -.006<row['box'][1]-prev['box'][3]<.008 and abs(prev['box'][0]-row['box'][0])<.03
            if merge:groups[-1].append(row)
            else:groups.append([row])
    units=[]
    for group in groups:
        first=group[0];text='';ranges=[]
        for row in group:
            part=row['text'].strip();text=compose(text,part) if text else part
            ranges.append((len(text)-len(part),len(text),row))
        segments=_pieces(text) if first['kind']=='body' else [(0,len(text))]
        for start,stop in segments:
            piece=text[start:stop].strip()
            if not piece:continue
            source=[r for a,b,r in ranges if a<stop and b>start]
            if not source:continue
            units.append(dict(id='u'+str(len(units)),source_order=len(units),page=first['page'],pages=[first['page']],
                              paragraph=first['id'],section=first['section'],kind=first['kind'],text=piece,
                              spans=[r['id'] for r in source],boxes=[r['box'] for r in source],
                              confidence='review' if first['ocr'] else 'high'))
    return units
