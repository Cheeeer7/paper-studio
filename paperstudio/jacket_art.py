"""Offline book jackets. No document content is rasterised or sent to a service.

All drawings use an 800-unit sheet; banners extend the same design to the left.
A private PRNG per layer keeps an edition's composition stable across aspect ratios.
"""
from __future__ import annotations

import colorsys
import hashlib
import io
import math
import random
import re
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, WebPImagePlugin  # Register WebP without loading all Pillow plugins.


# Rules run in order. A specific subject outranks terms like 'model' and 'satellite'.
_THEMES = (
    ('冰川与山地', r'冰川|冰盖|冰架|冰雪|积雪|雪线|冻土|消融|冰冻圈|冰厚|山地|高程|地形|坡向|南极|北极|极地|glaci|cryosph|ice[ -]?(?:sheets?|shel(?:f|ves)|caps?|loss|mass|flow|thickness)|permafrost|snow|antarct|arctic|alpine|mountain|topograph|elevation|co-?registration of dems|\bdems?\b'),
    ('森林与植被', r'林业|森林|林分|林木|造林|林冠|冠层|树木|树林|植被|生物量|碳汇|红树林|生态系统|草地|农作物|作物|forest|vegetation|biomass|woodland|reforesta|canop(?:y|ies)|mangrove|carbon sink|leaf area|ecosystem|grassland|cropland|\btrees?\b'),
    ('大气与气候', r'气候|大气|环流|风场|季风|对流层|水汽|台风|气象|气温|温室|降雨|降水|蒸散|干旱|温度|云层|气溶胶|climat|weather|atmospher|circulation|monsoon|tropo(?:sphere|spheric)|aerosol|precipitation|warming|temperature|cyclone|hurricane|drought|rainfall|\bwinds?\b'),
    ('海洋与水文', r'海洋|海面|海平面|海岸|海水|河流|江河|流域|洪水|径流|水文|水体|水资源|水质|海浪|湖泊|ocean|marine|sea[ -]?(?:level|surface|state)|coastal|shoreline|\btidal|hydrolo|groundwater|runoff|flood|estuar|watershed|\b(?:rivers?|lakes?|water)\b'),
    ('天文与空间', r'星系|恒星|行星|宇宙|天体|天文|黑洞|引力波|星际|系外|月球|火星|astronom|astrophys|galax|planet|cosmolo|black hole|exoplanet|supernova|nebula|\b(?:moon|mars|lunar|stars?)\b'),
    ('智能与计算', r'人工智能|神经网|机器学习|深度学习|决策树|支持向量机|梯度提升|计算机科学|卷积|大模型|注意力机制|生成式|扩散模型|强化学习|训练|预训练|自监督|多模态|语言模型|计算机视觉|目标检测|机器视觉|语义分割|\b(?:ai|ml|llms?|cnns?|rnn|lstm|svm|xgboost|lightgbm|gans?|vit|transformers?|bert|gpt[0-9-]*|diffusion models?)\b|multi[ -]?modal|deep learning|machine learning|neural|computer vision|attention mechanism|language models?|segmentation|reinforcement learning|contrastive learning|artificial intelligence'),
    ('地球与遥感', r'遥感|空间格局|空间分布|无人机|航空摄影|影像|地球|地质|地貌|地理|地表|卫星|雷达|土壤|空间自相关|成像|高光谱|光谱|测绘|地图|地震|地壳|重力|经纬|土地|城市|制图|remote sens|earth|geogra|geolog|geodes|geospat|satellite|land[ -]?(?:cover|use|surface)|spatial|mapping|topolog|seismic|hyperspectral|multispectral|\b(?:gis|sar|insar|grace|lidar|landsat|sentinel|modis|srtm|uav|gnss)\b'),
    ('生命与健康', r'生物|动物|物种|种群|医学|医疗|临床|遗传|蛋白|细胞|疾病|病理|生理|治疗|患者|健康|基因|药物|免疫|癌症|流行病|微生物|植物|细菌|biology|biological|biomed|species|biodiversity|wildlife|clinical|medicin|medical|protein|genom|disease|health|epidemiol|\b(?:cells?|dna|rna|patients?|genes?)\b'),
)
_RULES = tuple((name, re.compile(pattern, re.I)) for name,pattern in _THEMES)


def theme(subject: str) -> str:
    text = ' '.join(str(subject or '')[:2600].replace('_',' ').split())
    # Classifier names are not vegetation; keep independent subject keywords usable.
    text=re.sub(r'随机森林|\brandom[ -]forests?\b|\bdecision[ -]trees?\b',' neural ',text,flags=re.I)
    return next((name for name,pattern in _RULES if pattern.search(text)), '抽象与方法')


# Each row: zenith, horizon, ink, shadow, midtone, reflected light, paper, accent.
_PALETTES = (
    '386781 e7e5ce 102a42 23546b 468e9d 9cced0 eff6eb f5aa56',
    '59719a e7bec1 1c2a4c 354972 6581a2 bbc8d6 f9f0df ff9c52',
    '75a4ad f3ddac 103542 285667 498d93 a6cfbf f8f3dc e86e3d',
    '477d83 e0d19b 0d3034 18504f 508771 9cb68a f6efca f39b3e',
    '9baba2 fce4b6 1c342d 385343 6e8960 b9c78e f8f0d5 e26938',
    'd08b64 f9d9a9 242e3b 544047 a35743 e4a55d fcf0cc fecc68',
    '143248 458788 071f32 134657 329a9a 8cd9c0 f0efcb f4b657',
    '282648 726788 13182f 37426b 827bb5 c8b6e1 f9edcf f79261',
    '15426c 6eabc0 0b2445 15528a 298cc7 94d7dc f4efcf f67d4d',
    '356e7b a3c2a6 11343d 295c60 438f80 9cd5b4 f3ebbe ed8c44',
    '674a5d eaa28a 30253e 603951 9f5364 e99674 ffeacd ffc95b',
    '3c4d76 b3bfc6 151e36 2a4770 5e84a7 a5c8ce fdf4dc e6a24a',
    'c0a476 f8e3be 273b41 336467 628a80 abbb93 fff0cb bd5438',
    'ba6751 fbdab4 372936 663838 b65a41 e59861 feebbd edc748',
    '102440 2f5687 080f24 1a2851 4956a0 99a6d5 f3ecda f2a671',
    '23535e 9bb7bb 102535 184b5a 348d95 8bc6ba f5f1d6 e8865a',
)
_SUITES = ((0,1,2,8,11,15),(3,4,9,12,5),(0,5,8,10,15),(0,2,6,8,9,15),(6,7,10,14,11),
           (6,7,8,14,10,15),(2,5,9,12,13,15),(3,9,10,7,13),(0,6,7,10,12,13,14,15))


def _mix(a,b,t):
    return tuple(round(x+(y-x)*t) for x,y in zip(a,b))


@lru_cache(maxsize=1)
def _grain():
    # A small tile of stable, zero-centred paper grain; no mutable module RNG.
    tex=Image.frombytes('L',(317,293),random.Random(39821).randbytes(317*293))
    return tex.point([128+round((x-127.5)*.020) for x in range(256)])


def _gradient(w,h,a,b):
    s=Image.new('RGB',(1,h));s.putdata([_mix(a,b,y/(h-1)) for y in range(h)])
    return s.resize((w,h),Image.Resampling.NEAREST)


@lru_cache(maxsize=1)
def _veil():
    row=Image.new('L',(2400,1))
    row.putdata([min(243,max(0,round(250-(x/2399)**2.15*368))) for x in range(2400)])
    return row.resize((2400,800),Image.Resampling.NEAREST)


class _Sheet:
    def __init__(self,seed,subject,wide):
        self.digest=hashlib.sha256(('jacket-1:'+str(seed)).encode()).digest()
        kind=theme(subject)
        self.idx=next((i for i,(k,_) in enumerate(_RULES) if k==kind),len(_RULES))
        self.wide=wide;self.size=(1440,480) if wide else (480,640)
        self.w,self.h=(2400,800) if wide else (600,800)
        self.left=-1800 if wide else -300;self.right=self.left+self.w
        self.origin=-self.left
        r=self.rng(1);palette=r.choice(_SUITES[self.idx]);p=[tuple(bytes.fromhex(v)) for v in _PALETTES[palette].split()]
        # Small, continuous hues and luminance offsets distinguish siblings from the same series.
        hue=self.rng(35).uniform(-.043,.043);lift=self.rng(36).uniform(-.065,.044)
        for i,col in enumerate(p):
            h,l,s=colorsys.rgb_to_hls(*(v/255 for v in col))
            l=min(.954,max(.058,l+lift*(.34 if i in (2,6) else 1)))
            p[i]=tuple(round(v*255) for v in colorsys.hls_to_rgb(h+hue,l,s))
        self.sky,self.horizon,self.ink,self.shadow,self.mid,self.light,self.paper,self.hot=p
        self.mirror=r.choice((-1,1));self.shape=r.randrange(3)
        if self.idx<4:self.base(self.sky,self.horizon)

    def rng(self,n):return random.Random(self.digest+bytes([n]))
    def pt(self,x,y):return (int(x+self.origin),int(y))
    def points(self,pts):return [self.pt(x,y) for x,y in pts]
    def poly(self,pts,c):self.d.polygon(self.points(pts),fill=c)
    def line(self,pts,c,w=1):self.d.line(self.points(pts),fill=c,width=w,joint='curve' if w>3 else None)
    def circle(self,x,y,r,c,stroke=0):
        coords=[self.pt(x-r,y-r),self.pt(x+r,y+r)]
        if stroke:self.d.ellipse(coords,outline=c,width=stroke)
        else:self.d.ellipse(coords,fill=c)
    def floor(self,pts,c):self.poly([*pts,(pts[-1][0],820),(pts[0][0],820)],c)
    def base(self,a,b):self.img=_gradient(self.w,self.h,a,b);self.d=ImageDraw.Draw(self.img)
    def sun(self,r,low=140,high=285):
        x=r.randint(-185,185);y=r.randint(low,high);radius=r.randint(50,125)
        col=r.choice((self.paper,self.hot,_mix(self.paper,self.hot,.65)))
        ambient=_mix(self.sky,self.horizon,y/800)
        for i in (1.48,1.31,1.18):self.circle(x,y,i*radius,_mix(ambient,col,.34),1)
        self.circle(x,y,radius,col)
        return x,y,radius
    def mist(self,r):
        for _ in range(10):
            x=r.randint(-420,395);y=r.randint(115,360);s=r.randint(26,205)
            col=_mix(_mix(self.sky,self.horizon,y/800),self.paper,r.uniform(.14,.36))
            self.poly([(x,y+3),(x+s*.5,y-r.randint(0,9)),(x+s,y+4)],col)

    def ridge(self,y,amp,scale,r,dx=9):
        phases=[r.uniform(-math.pi,math.pi) for _ in range(4)]
        pts=[]
        for x in range(self.left-8,self.right+dx+8,dx):
            z=y+amp*sum(math.sin(x/scale*k+p)*a for p,k,a in zip(phases,(1,2.6,5.1,15),(.75,.32,.10,.05)))
            pts.append((x,z+r.uniform(-.043,.043)*amp))
        return pts

    def alpine(self):
        r=self.rng(3);sx,sy,_=self.sun(r,135,270);self.mist(r)
        for i in range(3):
            line=self.ridge(330+37*i,68+11*i,95,self.rng(i+44))
            self.floor(line,_mix(self.horizon,self.mid,.38+.15*i))
        # Cleaved rock faces and an oblique, broken snow line.
        for x in (-1320,-790,-490,555):self.peak(x,r.randint(180,370),r.randint(320,490),r,False)
        mainx=(-1 if sx>0 else 1)*r.randint(18,122)
        for x in (mainx-238,mainx+265):self.peak(x,r.randint(246,330),r.randint(263,385),r,False)
        self.peak(mainx,r.randint(105,234),r.randint(388,508),r,True)
        y=r.randint(514,588);self.floor(self.ridge(y-10,40,153,self.rng(51)),self.shadow)
        if self.shape==2:
            # Flowing tongues of ice cover the lower slope, split by moraines.
            for i,c in enumerate((self.ink,self.mid,self.light,self.paper)):
                self.floor(self.ridge(570+82*i,86-i*10,120,self.rng(41+i)),c)
            for nk in range(15):
                dx=4+nk*7
                self.line([(self.mirror*(13+142*math.sin(y*.018+.6)+dx*(y-500)/80),y) for y in range(520,824,6)],self.shadow if nk in (4,8) else self.light,2)
            return
        water=_mix(self.light,self.paper,.18)
        self.floor([(self.left,y),(self.right,y)],water)
        for i in range(32):
            a=r.uniform(-380,380);b=y+r.random()**1.8*(790-y)
            self.line([(a,b),(a+r.uniform(15,185),b)],r.choice((self.light,self.paper,_mix(water,self.mid,.4))),r.randint(1,4))
        for i in range(5):
            s=self.mirror*(-1 if i%2 else 1);z=y+14+i**1.52*23;t=r.uniform(14,205)-i*32
            self.poly([(s*2000,z-200),(s*360,z-90),(s*210,z-65),(s*100,z-22),(-s*t,z),(s*380,z+5),(s*2000,z+25)],_mix(self.shadow,self.ink,.22+i*.17))
        self.floor(self.ridge(802,66,80,r),self.ink)

    def peak(self,x,y,span,r,major):
        ink=self.ink if major else self.shadow;lit=self.mid if major else _mix(self.mid,self.light,.32)
        snow=self.paper if major else _mix(self.paper,self.light,.3);ice=self.light
        h=span*.86;split=r.uniform(-.2,.28)*span
        apex=(x,y);bottom=(x+split,y+h)
        for s in (-1,1):
            face=ink if s==self.mirror else lit
            path=[apex];end=(x+s*span,y+h);seam=[apex]
            for j in range(1,13):
                f=j/12;path.append((x+s*span*(f+r.uniform(-.033,.033)),y+h*(f+r.uniform(-.037,.037))))
                seam.append((x+split*f+r.uniform(-.035,.035)*span,y+h*f))
            self.poly(path+[end,bottom]+seam[:0:-1],face)
            for j in (2,4,7,9):
                a,b=path[j],path[j+1];p=(a[0]-s*span*r.uniform(.07,.48),y+h*r.uniform(.83,1.14))
                self.poly([a,b,p],_mix(face,ice,r.uniform(.09,.33)))
            cap=path[:r.randint(5,8)];ax,ay=cap[-1]
            for j in range(1,10):
                f=j/10;cap.append((ax+(x-ax)*f,y+h*r.uniform(.25,.45)+h*(.08 if j%2 else -.045)+s*self.mirror*16))
            cap+=seam[r.randint(3,5):0:-1];self.poly(cap,ice if face==ink else snow)
            for j in (1,3):
                a,b=seam[j],seam[j+1];self.poly([a,(a[0]+s*span*r.uniform(.03,.16),a[1]+h*r.uniform(.15,.35)),b],_mix(face,ice,.5))

    def forest(self):
        r=self.rng(4);self.sun(r,167,324);self.mist(r)
        if self.shape==0:
            for i in range(3):self.peak((i-1)*388,r.randint(251,352),r.randint(288,400),self.rng(63+i),False)
        for i in range(5):
            y=(350 if self.shape==0 else 295)+79*i;h=14+i**2*3.2;ridge=self.ridge(y,72+i*11,143+i*9,self.rng(51+i),12)
            c=_mix(self.horizon,self.ink,.22+i*.172)
            if i==0 and self.shape==0:continue
            self.floor(ridge,c)
            if i:
                t=self.rng(20+i)
                for x,z in ridge:
                    if abs(x)>650 and t.random()<.55:continue
                    self.fir(x,z+13,t.uniform(.55,1.9)*h,c,t)
        r=self.rng(24);sx=self.mirror
        for x in (-340,-205,-65,166,304,470,-611,-950,-1450):
            n=r.randint(0,92);h=r.randint(147,428)
            self.fir(x*sx+r.randint(-50,50),865+n,h+n,self.ink,r)
        if self.shape==1:
            for x in (-252,-158,180,254):self.fir(x,849,r.randint(362,745),self.ink,r)
        else:self.fir(r.randint(122,232)*sx,867,r.uniform(478,698),self.ink,r)
        self.floor(self.ridge(759,40,81,r),self.ink)

    def fir(self,x,y,h,c,r):
        width=h*r.uniform(.114,.21);layers=4 if h<130 else 9
        self.poly([(x-h*.014,y),(x,y-h),(x+h*.014,y)],c)
        for s in (-1,1):
            path=[(x,y-h)]
            for j in range(1,layers+1):
                d=.8*j/layers;ww=width*(.18+.92*d)*s*r.uniform(.86,1.14)
                path.extend([(x+ww,y-h*(1-d)),(x+ww*.38,y-h*(1-d+.27/layers))])
            self.poly([*path,(x,y-h*.18)],c)

    def wind(self):
        r=self.rng(5);self.sun(r,126,236);self.mist(r)
        center=r.uniform(-130,100);k=r.uniform(80,145);phase=r.uniform(0,5);amp=r.uniform(55,115)
        inks=[self.paper,self.light,self.mid,self.shadow,self.ink]
        for j,c in enumerate(inks):
            curve=[]
            for x in range(self.left-8,self.right+14,7):
                t=(x-center)/k;dy=amp*math.sin(t+j*.58+phase)+41*math.sin(t*.57-j*.4)
                curve.append((x,300+j*100+dy))
            self.floor(curve,c)
            for n in range(1,8):
                points=[(x,y+n*9+n*3.7*math.sin(x/71+phase)) for x,y in curve]
                self.line(points,_mix(c,inks[(j+1)%len(inks)],.22+n*.04))
        for _ in range(14):
            x=r.randrange(-235,400);y=r.randrange(70,240);s=r.randrange(3,21)
            self.line([(x-s,y),(x,y-3),(x+s*1.5,y-1)],_mix(self.ink,self.sky,.51),2)

    def ocean(self):
        r=self.rng(7);sx,_,_=self.sun(r,175,344);self.mist(r)
        horizon=r.randint(345,448)
        if self.shape!=1:
            for i in (0,1,2):
                wave=self.ridge(horizon+4,56+i*8,69,self.rng(69+i))
                self.floor([(x,y+abs(x-self.mirror*248)*.13) for x,y in wave],_mix(self.light,self.shadow,.18+i*.31))
        self.floor([(self.left,horizon),(self.right,horizon)],self.mid)
        for i in range(52):
            y=horizon+r.random()**1.55*254;d=(y-horizon)*.4+10;x=r.gauss(sx,d*.6)
            self.line([(x-d*r.random(),y),(x+d*r.random(),y)],r.choice((self.paper,self.horizon,self.light)),r.randint(1,5))
        for i in range(5):
            p=self.ridge(horizon+96+i*67,30+i*9,123,self.rng(72+i));c=_mix(self.mid,self.ink,(i+1)/5)
            self.floor(p,c);self.line(p,_mix(self.light,self.paper,r.random()),r.randint(2,5))
            for n in (10,25,35):self.line([(x,y+n) for x,y in p],_mix(c,self.light,.25),1)

    def night(self,r):
        self.base(self.ink,_mix(self.ink,self.sky,.78))
        for i in range(120 if self.wide else 65):
            x=r.randint(self.left,self.right);y=r.randint(0,795);sz=r.choice((.45,.7,.85,1.,1.5,2.))
            self.circle(x,y,sz,_mix(self.sky,self.paper,r.uniform(.2,.95)))

    def space(self):
        self.night(self.rng(12));r=self.rng(8);x=r.randint(-78,80);y=r.randint(258,452);radius=r.randint(138,243);angle=r.uniform(-.48,.48)
        def orbit(n,back):
            arc=[];rad=radius*n;sa,ca=math.sin(angle),math.cos(angle)
            for i in range(96):
                a=(1 if back else -1)*math.pi*i/95;u,v=rad*math.cos(a),rad*.25*math.sin(a)
                arc.append((x+ca*u-sa*v,y+sa*u+ca*v))
            self.line(arc,self.light if back else self.paper,1 if n<1.45 else 3)
        rings=((1.24,1.45,1.51,1.6,2.15),(.98,1.15,1.68,1.7),(1.21,1.25,1.28,1.38,1.43,1.46,1.8))[self.shape]
        for k in rings:orbit(k,False)
        self.circle(x,y,radius,self.hot);self.circle(x+radius*.1,y-radius*.09,radius*.86,_mix(self.hot,self.paper,.27))
        self.circle(x+self.mirror*radius*.19,y+radius*.06,radius*r.uniform(.58,.8),_mix(self.ink,self.mid,.23))
        for k in rings:orbit(k,True)
        self.circle(x+radius,y+radius*1.3,19,self.paper)

    def neural(self):
        self.night(self.rng(13));r=self.rng(9);shift=r.randrange(-90,90);angle=r.uniform(-.48,.48)
        # A woven manifold passes through a sparse lattice of illuminated points.
        paths=[];phase=r.uniform(0,6);s=r.uniform(80,172);amp=r.uniform(108,180)
        for n in range(25):
            u=n/24;path=[]
            for x in range((self.left//23-1)*23,self.right+54,23):
                t=(x-shift)/s;z=405+angle*x+amp*math.sin(t+phase+u*2.95)+(u-.5)*184
                path.append((x,z))
            paths.append(path)
        for i,(a,b) in enumerate(zip(paths,paths[1:])):
            if i%6==0:
                self.poly([*a,*reversed(paths[i+6])],_mix(self.ink,self.mid,.30+i*.018))
        grid=_mix(self.mid,self.light,.24)
        for n in range(len(paths[0])):self.line([p[n] for p in paths],grid,1)
        for j,path in enumerate(paths):
            color=_mix(self.light,self.paper,math.cos(math.pi*j/24)**2)
            self.line(path,color,2 if j%6==0 else 1)
            if j%4==0:
                for n,(x,y) in enumerate(path):
                    if (n//2+j)%3==0:self.circle(x,y,3 if n%4==0 else 2,self.hot if j%8 else self.paper)
        for j,u in ((4,-150),(11,20),(19,155)):
            target=u+r.randint(-58,58);x,y=min(paths[j],key=lambda pt:abs(pt[0]-target))
            for n in (19,33,45):self.circle(x,y,n,_mix(self.light,self.paper,.34),1)
            self.circle(x,y,10,self.hot)

    def geo(self):
        r=self.rng(10);self.base(self.shadow,self.ink)
        # Long contour lines surrounding nested, asymmetric elevation islands.
        for x,y,a in ((-1250*self.mirror,580,630),(-660*self.mirror,195,400),(420,690,365),(120,155+self.shape*39,280),(-175,635,332)):
            x=x*self.mirror+r.randint(-65,65);y+=r.randint(-90,90);p=r.uniform(0,6);q=r.uniform(0,6)
            if x-a*1.4>self.right or x+a*1.4<self.left:continue
            outline=[]
            for j in range(81):
                t=j*math.tau/80;v=a*(1+.11*math.cos(3*t+p)+.15*math.cos(2*t+q)+.047*math.sin(5*t+q))
                outline.append((v*math.cos(t),.89*v*math.sin(t)))
            for i in range(22,0,-1):
                f=i/22;points=[(x+f*xx,y+f*yy) for xx,yy in outline]
                col=_mix(self.mid,self.paper,(22-i)*.041)
                if i in (22,17,12,7,3):self.poly(points,_mix(self.shadow,col,.33+(22-i)*.03))
                self.line(points,_mix(col,self.paper,.3),2 if i%5==2 else 1)
        river=[];w=r.randrange(72,200);h=r.randint(65,142)
        for y in range(-10,825,5):
            x=self.mirror*(math.cos(y/w)*h+27*math.sin(y/36))
            river.append((y-413,x+412) if self.shape==2 else (x+(y-410)*self.shape*.18,y))
        self.line(river,self.ink,r.randint(22,53));self.line(river,self.hot,6);self.line(river,self.paper,2)

    def life(self):
        self.night(self.rng(18));r=self.rng(11);n=r.choice((7,9,12,15));phase=r.uniform(0,math.pi);x=r.randint(-66,66);y=r.randint(294,407)
        for i in reversed(range(7)):
            a=phase+.18*i;rad=70+i*46
            pts=[]
            for j in range(361):
                t=j*math.tau/360;rr=rad*(.76+.23*math.cos(n*(t+a)))
                pts.append((x+rr*math.cos(t),y+rr*math.sin(t)))
            c=_mix(self.mid,self.paper,(7-i)/8);self.poly(pts,_mix(self.ink,c,.26+i*.013));self.line(pts,c,2)
        for j in range(180):
            a=j*math.pi*(3-math.sqrt(5));rr=4.5*math.sqrt(j)
            self.circle(x+rr*math.cos(a),y+rr*math.sin(a),2.7,self.hot if j<137 else self.paper)

    def abstract(self):
        r=self.rng(14);self.base(self.ink,self.shadow);tilt=r.uniform(-.95,.95);k=r.choice((1.2,2.6,3.5,5.4));radius=r.uniform(157,278)
        x0=r.randint(-80,84);y0=r.randint(310,440)
        unit=[(radius*math.cos(j*math.tau/112),radius*math.sin(j*math.tau/112)) for j in range(113)]
        for i in range(46):
            a=math.tau*i/46;phase=math.sin(a*k);pts=[]
            c=tilt+math.cos(a)*1.45;ca=math.cos(c);sa=math.sin(c);rx=1+.27*phase;ry=.25+.42*math.cos(a)
            cx,cy=x0,y0
            if self.shape==1:
                cx+=143*math.cos(a);cy+=182*math.sin(a);rx=.51;ry=.36+.19*phase
            elif self.shape==2:
                cx+=(i-22.5)*5;cy-=i*7-157;rx=.71+.3*math.sin(a);ry=.3
            for u,v in unit:
                x,y=u*rx,v*ry;pts.append((cx+x*ca-y*sa,cy+x*sa+y*ca))
            color=_mix(self.light,self.hot,(1+math.sin(a))/2);self.line(pts,color,1 if i%7 else 3)
        if self.shape!=2:
            self.circle(x0,y0,26,self.paper);self.circle(x0,y0,13,self.hot)

    def finish(self):
        if self.wide:
            mask=_veil()
            self.img.paste(self.ink,mask=mask)
        result=self.img.resize(self.size,Image.Resampling.BILINEAR)
        grain=Image.new('L',self.size);tex=_grain()
        for x in range(0,result.width,tex.width):
            for y in range(0,result.height,tex.height):grain.paste(tex,(x,y))
        result=ImageChops.add(result,grain.convert('RGB'),offset=-128)
        out=io.BytesIO();result.save(out,format='WEBP',quality=81,method=1)
        return out.getvalue()


def render(seed: str, subject: str, wide: bool=False) -> bytes:
    """Create an original offline illustration; seed should be the immutable source hash."""
    sheet=_Sheet(seed,subject,wide)
    (sheet.alpine,sheet.forest,sheet.wind,sheet.ocean,sheet.space,sheet.neural,
     sheet.geo,sheet.life,sheet.abstract)[sheet.idx]()
    return sheet.finish()
