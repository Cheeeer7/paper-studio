"""Parse an untrusted, self-contained book-cover drawing into a static SVG subset.

Only the reconstructed document is rendered or exported. The retained vector is
also checked on read. No general CSS, DTD, fonts, scripts or external resources.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import io
import sys
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from PIL import Image, ImageColor

MAX_SVG=160_000
_NS='http://www.w3.org/2000/svg'
_XLINK='http://www.w3.org/1999/xlink'
_N=r'[-+]?(?:\d{1,7}(?:\.\d{0,10})?|\.\d{1,10})(?:[Ee][-+]?\d{1,2})?'
_ID=r'[A-Za-z_][A-Za-z0-9._-]{0,80}'
_SHAPES={'rect','circle','line','ellipse','path','polygon','polyline'}
_GRADS={'linearGradient','radialGradient'}
_TAGS=_SHAPES|_GRADS|{'defs','g','clipPath','use','stop','symbol'}
_LENGTHS=set('x y x1 y1 x2 y2 r rx ry cx cy fx fy fr width height stroke-width stroke-dashoffset stroke-miterlimit offset'.split())
_OPACITY={'opacity','fill-opacity','stroke-opacity','stop-opacity'}
_COLORS={'fill','stroke','stop-color','color'}
_CHOICES={'stroke-linecap':{'butt','square','round'},'stroke-linejoin':{'round','miter','bevel'},
          'fill-rule':{'evenodd','nonzero'},'clip-rule':{'evenodd','nonzero'},
          'gradientUnits':{'objectBoundingBox','userSpaceOnUse'},'clipPathUnits':{'objectBoundingBox','userSpaceOnUse'},
          'spreadMethod':{'pad','reflect','repeat'},'vector-effect':{'non-scaling-stroke','none'},
          'preserveAspectRatio':{'xMidYMid','xMidYMid slice','xMidYMid meet','none'}}
_STYLE=_COLORS|_OPACITY|{'stroke-width','stroke-dasharray','stroke-dashoffset','stroke-miterlimit','clip-path',
                         'fill-rule','clip-rule','stroke-linejoin','stroke-linecap','vector-effect'}
_TRANSFORM={'translate':(1,2),'scale':(1,2),'rotate':(1,3),'matrix':(6,),'skewX':(1,),'skewY':(1,)}


def _number(v,limit=100000):
    if not re.fullmatch(_N,v) or not abs(float(v))<=limit:raise ValueError('SVG数值超出范围。')
    return float(v)


def _numbers(v,max_size=10000):
    if len(v)>40000 or re.search(r'[^.0-9eE,\s+\-]',v):raise ValueError('SVG坐标格式无效。')
    parts=re.split(r'[\s,]+',v.strip())
    if len(parts)>max_size:raise ValueError('SVG坐标数量过多。')
    return [_number(a) for a in parts]


def _transform(v):
    parts=[];pos=0
    for m in re.finditer(r'([A-Za-z]+)\s*\(([^()]*)\)',v):
        kind=m[1];values=_numbers(m[2],6)
        if (v[pos:m.start()].strip(' \r\n\t,') or len(parts)>=10 or len(values) not in _TRANSFORM.get(kind,())
                or kind=='scale' and max(map(abs,values))>500):raise ValueError('SVG变换参数无效。')
        pos=m.end();parts.append(kind+'('+' '.join(map(str,values))+')')
    if not parts or v[pos:].strip():raise ValueError('SVG变换格式不完整。')
    return ' '.join(parts)


def _color(v):
    if v in ('none','currentColor','transparent'):return v
    if re.fullmatch(r'#[a-fA-F0-9]{3,4}|#[a-fA-F0-9]{6}|#[a-fA-F0-9]{8}',v):return v
    if re.fullmatch(r'[A-Za-z]{2,24}|rgba?\([0-9., %]+\)',v,re.I):
        rgba=re.fullmatch(r'rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*([.\d]+)\s*\)',v,re.I)
        try:
            if rgba:channels=(*map(int,rgba.groups()[:3]),round(_number(rgba[4],1)*255))
            else:channels=ImageColor.getrgb(v)
            if all(0<=x<=255 for x in channels):return '#'+bytes(channels).hex()
        except (ValueError,TypeError):pass
    raise ValueError('SVG颜色格式不受支持。')


def _geometry(k,v):
    if k in _LENGTHS|_OPACITY:
        value=v.removesuffix('px') if k in _LENGTHS else v
        number=_number(value.removesuffix('%'))
        if k in _OPACITY|{'offset'}:
            if not 0<=number<=(100 if value.endswith('%') else 1):raise ValueError('SVG透明度或渐变位置无效。')
        if k in ('r','rx','ry','width','height','stroke-width') and number<0:raise ValueError('SVG尺寸不能为负。')
        return value
    if k in ('transform','gradientTransform'):return _transform(v)
    if k in _CHOICES and v in _CHOICES[k]:return v
    if k=='d' and len(v)<=40000 and re.fullmatch(r'[Mm][MLHVCSQTAZmlhvcsqtazEe0-9,.\s+\-]+',v):
        if re.search(r'\d{12,}',v) or len(re.findall(r'[MLHVCSQTAZmlhvcsqtaz]',v))>2500:raise ValueError('SVG路径过长。')
        for num in re.findall(_N,v):_number(num)
        return v
    if k=='viewBox':
        coords=_numbers(v,4)
        if len(coords)==4 and min(coords[2:])>=1:return ' '.join(map(str,coords))
    if k=='stroke-dasharray' and v=='none':return v
    if k in ('points','stroke-dasharray'):
        nums=_numbers(v)
        if k=='points' and len(nums)%2==0 or k=='stroke-dasharray' and min(nums)>=0 and max(nums)>0:return v
    raise ValueError('SVG图形属性不符合规范。')


def _fragment(text):
    if not isinstance(text,str) or len(text.encode('utf8'))>MAX_SVG:raise ValueError('SVG为空或超过160KB。')
    text=text.strip().removeprefix('\ufeff')
    if text.startswith(('"','{')):
        try:
            envelope=json.loads(text)
            if isinstance(envelope,dict):envelope=envelope.get('svg')
            if isinstance(envelope,str):text=envelope
        except (ValueError,RecursionError):pass
    text=re.sub(r'<!--.*?-->','',text,flags=re.S)
    if '<svg' not in text and re.match(r'^<(?:defs|g|rect|path|circle)\b',text):text='<svg>'+text+'</svg>'
    if '<!' in text or '&' in text or '\x00' in text:raise ValueError('SVG不允许文档声明或外部实体。')
    first=text.find('<svg');last=text.rfind('</svg>')
    if first<0:raise ValueError('模型没有返回SVG封面。')
    part=text[first:last+6] if last>=first else text[first:].strip().removesuffix('```').strip()
    if '<?' in part:raise ValueError('SVG不允许处理指令。')
    if not part.endswith('</svg>') and part.endswith('>'):part+='</svg>'
    if 'xlink:href' in part and 'xmlns:xlink=' not in part:part=part.replace('<svg','<svg xmlns:xlink="'+_XLINK+'"',1)
    try:return ET.fromstring(part)
    except (ValueError,ET.ParseError,RecursionError):raise ValueError('SVG标签未正确闭合。') from None


def sanitize(text):
    source=_fragment(text)
    # Some relays mask URL-shaped namespace declarations, or rewrite HTTP to
    # HTTPS. Normalize only the outer SVG vocabulary, not arbitrary prefixed
    # attributes, child namespaces or links. Never render the input document.
    ns,sep,local=source.tag.rpartition('}')
    if sep and local=='svg' and ns.startswith('{') and ns[1:]!=_NS:
        uri=ns[1:].strip()
        if re.fullmatch(r'https?://(?:www\.)?w3\.org/2000/svg/?|\[(?:url[_ -]?)?(?:redacted|removed|masked)(?:[_ -]?url)?\]',uri,re.I):
            prefix=ns+'}'
            for element in source.iter():
                if element.tag.startswith(prefix):element.tag=element.tag[len(prefix):]
    if source.tag not in ('svg','{'+_NS+'}svg'):raise ValueError('无效的SVG画布。')
    ids={};references={};nodes=0;segments=0
    def clean(node,depth=0):
        nonlocal nodes,segments
        tag=node.tag.removeprefix('{'+_NS+'}');nodes+=1
        if depth>20 or nodes>1100 or (depth and tag not in _TAGS):raise ValueError('SVG仅允许静态图形。')
        if (node.text or '').strip() or (node.tail or '').strip():raise ValueError('封面不嵌入文字。')
        out=ET.Element(tag);attrs={}
        if 'style' in node.attrib:
            for decl in node.attrib['style'].split(';'):
                if not decl.strip():continue
                k,sep,v=decl.partition(':');k=k.strip()
                if not sep or k not in _STYLE:raise ValueError('不支持的SVG内联样式。')
                attrs[k]=v.strip()
        attrs.update({k:v for k,v in node.attrib.items() if k!='style'})
        for key,value in attrs.items():
            k='href' if key=='{'+_XLINK+'}href' else key;v=value.strip()
            if k in out.attrib:raise ValueError('SVG属性重复。')
            if tag=='svg' and k in ('version','role','aria-label','focusable','aria-hidden'):continue
            if k=='id':
                if not re.fullmatch(_ID,v) or v in ids:raise ValueError('SVG内部标识无效或重复。')
                ids[v]=out
            elif k=='href' and tag in _GRADS|{'use'}:
                if not re.fullmatch('#'+_ID,v):raise ValueError('只允许引用本图内部元素。')
                references.setdefault(out,[]).append((v[1:],_GRADS if tag in _GRADS else _SHAPES|{'g','symbol'}))
            elif k in ('clip-path','fill','stroke') and (m:=re.fullmatch(r'url\(\s*[\'\"]?#('+_ID+r')[\'\"]?\s*\)',v)):
                references.setdefault(out,[]).append((m[1],{'clipPath'} if k=='clip-path' else _GRADS));v=f'url(#{m[1]})'
            elif k=='clip-path' and v=='none':pass
            elif k in _COLORS:v=_color(v)
            else:v=_geometry(k,v)
            if k in ('d','points'):segments+=len(v)
            out.set(k,v)
        for child in node:
            if child.tag.removeprefix('{'+_NS+'}') in ('desc','title','metadata'):
                if len(child):raise ValueError('SVG元数据不允许嵌套活动内容。')
                continue
            out.append(clean(child,depth+1))
        return out
    svg=clean(source)
    if segments>120000:raise ValueError('SVG路径过于复杂。')
    # Bound expanded work as well as serialized size (use/gradient/clip references form a graph).
    count=cost=0
    def visit(node,stack):
        nonlocal count,cost
        count+=1;cost+=len(node.get('d',''))+len(node.get('points',''))
        if count>9000 or cost>400000 or len(stack)>40 or node in stack:raise ValueError('SVG存在循环或过度复用。')
        for ident,allowed in references.get(node,()):
            if ident not in ids or ids[ident].tag not in allowed:raise ValueError('SVG内部引用无效。')
            visit(ids[ident],stack|{node})
        for child in node:visit(child,stack|{node})
    visit(svg,set())
    if not svg.get('viewBox'):
        size=[svg.get(k,v) for k,v in [('width','900'),('height','1200')]]
        if '%' in ''.join(size):size=['900','1200']
        svg.set('viewBox',_geometry('viewBox','0 0 '+' '.join(size)))
    svg.attrib.update(xmlns=_NS,width='900',height='1200',preserveAspectRatio='xMidYMid slice')
    for element in svg.iter():element.attrib=dict(sorted(element.attrib.items()))
    result=ET.tostring(svg,encoding='utf-8',short_empty_elements=True)
    if len(result)>MAX_SVG:raise ValueError('净化后的SVG超过160KB。')
    return result


@lru_cache(maxsize=1)
def _engine():
    binary=Path(__file__).parent/'svg_runtime'/'resvg_py.pyd'
    if binary.exists():
        if binary.resolve()!=binary or hashlib.sha256(binary.read_bytes()).hexdigest()!='9bbd3bf155c211e9370db13610b004ad5ac45d2228388e7ea43e1b5587c095d9':
            raise RuntimeError('SVG渲染组件校验失败。')
        from .svg_runtime import resvg_py
    elif sys.platform!='win32':
        import resvg_py
    else:raise RuntimeError('SVG渲染组件缺失。')
    return resvg_py.svg_to_bytes


def render(raw):
    """Return a PNG and canonical, safe SVG. Never hand a model string to resvg."""
    svg=sanitize(raw)
    try:
        png=_engine()(svg_string=svg.decode('utf8'),skip_system_fonts=True,width=900,height=1200)
        with Image.open(io.BytesIO(png)) as image:
            if image.size!=(900,1200):raise ValueError('SVG画布尺寸无效。')
            small=image.convert('RGBA').resize((90,120),Image.Resampling.BOX)
            result=Image.new('RGB',small.size,'white');result.paste(small,mask=small.getchannel('A'))
            extrema=result.getextrema();colors=result.quantize(32).getcolors()
            if max(mx-mn for mn,mx in extrema)<12 or max(n for n,v in colors)>.995*90*120:
                raise ValueError('封面过于接近空白。')
    except (OSError,RuntimeError,ImportError) as exc:raise RuntimeError('本地SVG渲染组件未就绪。') from exc
    except BaseException as exc:
        if isinstance(exc,(KeyboardInterrupt,SystemExit,GeneratorExit)):raise
        raise ValueError('SVG无法渲染或过于接近空白。') from None
    return png,svg
