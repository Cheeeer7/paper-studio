"""Synthetic, fully local PDF fixtures. No copies from a developer's personal library."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
IDS = ('sample-ridge', 'sample-valley')
COUNT = 36
sys.path.insert(0, str(ROOT))


def isolated(root):
    """Set all roots before importing the application; reject outbound IP connections."""
    root = Path(root).resolve()
    if 'paperstudio.core' in sys.modules or 'paperstudio.storage' in sys.modules:
        raise RuntimeError('Run each fixture suite in its own Python interpreter')
    if not root.is_dir() or any((root / k).exists() for k in ('data', 'profile', 'codex')):
        raise ValueError('A fresh disposable directory is required')
    os.environ.update(PAPERSTUDIO_DATA_DIR=str(root/'data'), LOCALAPPDATA=str(root/'profile'),
                      CODEX_HOME=str(root/'codex'), PYTHONDONTWRITEBYTECODE='1')
    for key in ('OPENAI_API_KEY', 'CODEX_API_KEY', 'OPENAI_BASE_URL'):
        os.environ.pop(key, None)
    def no_upstream(event, args):
        if event == 'socket.connect' and isinstance(args[1], tuple):
            target = args[1]
            if target[0] not in ('127.0.0.1', '::1') or target[1] == 8765:
                raise PermissionError('Network and the personal desktop are unavailable to fixtures')
    sys.addaudithook(no_upstream)
    from paperstudio import storage, core
    assert storage.DATA == root/'data' and core.LIB == root/'data/library'
    assert storage.initialize()
    return root


def series(index):
    name = ('Ridge', 'Valley')[index]
    zh = ('山脊', '河谷')[index]
    rows = [
        ('A digital elevation model represents terrain heights on a grid.',
         '数字高程模型用网格表示地形高程。','高程网格','每个像元都带有水平位置，两个栅格的行列号相同并不能保证空间位置相同。'),
        ('Even though the slope does not change between two surveys, a shift in the second grid can make the measured heights appear different because the two samples are no longer taken at the same physical position.',
         '虽然两次测量之间坡面不变，但第二张网格的偏移会使两次采样落到不同物理位置，从而产生表观高差。','控制采样位置','两期地表完全相同，测到的差异来自空间采样；应先估计相对位移，再解释地表变化。'),
        (r'The gradient is $m=\frac{a}{b}$ for rise $a$ and horizontal run $b$.',
         r'高差为 $a$、水平距离为 $b$ 时，坡度为 $m=\frac{a}{b}$。','坡度比','分子和分母都是长度，约分后得到无量纲比值。'),
        ('The signed elevation difference is $e=m d$.', '带符号的高差为 $e=m d$。','错位高差','直线坡面上单位水平距离的高程变化是常数，乘以带符号的偏移即可得到表观高差。'),
        ('The reference surface has a grade of 25%.','参考面的坡度为25%。','坡度百分比','水平前进四米，高程就增加一米。这个比值不是角度。'),
        ('The table lists the control sample.', '表格列出控制样点。','控制表','记录中的每个位置只计入一次。'),
    ]
    for i in range(COUNT-len(rows)):
        station = f'{name.lower()}probe{i+1:02d}'
        distance = i + 1
        height = distance / 4
        rows.append((f'{name} station {station} is {distance} m uphill, corresponding to a rise of {height:g} m.',
                     f'{zh}测点{station}向上坡水平移动{distance}米，对应高差{height:g}米。',
                     f'{zh}剖面测点{i+1}', f'取水平距离{distance}米乘以固定坡度四分之一，得到高程增量{height:g}米。这是合成剖面的几何值。'))
    return rows


def create_pdf(dest, index=0, pages=3):
    import pymupdf as fitz
    with fitz.open() as pdf:
        for k in range(pages):
            page = pdf.new_page()
            for i, (en, *_) in enumerate(series(index)[12*k:12*(k+1)]):
                assert page.insert_textbox((36, 36+62*i, 560, 94+62*i), en, fontsize=11) >= 0
            if k == 0:
                page.insert_text((38,805),f'Control    Elevation    Survey    {8301+index}')
        pdf.save(dest)


def edition(root, index=0, *, pages=3, publish=True):
    from paperstudio import core, validation
    pid=IDS[index]; source=root/(pid+'.pdf'); create_pdf(source,index,pages)
    core.ingest(source,pid);folder=core.archive(pid)
    assert not list((folder/'pages').iterdir()) and not (folder/'published').exists()
    assert core.ingest(source)['reused']
    for n in range(1,pages+1):assert Path(core.page(pid,n)['image']).is_file()
    raw=series(index)[:12*pages];units=[];explanations=[]
    sections=[dict(id='s'+str(i),title=title,en=title_en) for i,(title,title_en) in enumerate([
        ('地形采样','Terrain sampling'),('误差模型','Error model'),('剖面计算','Profiles'),('结果复核','Checks')]) if i*9<len(raw)]
    for i,(en,zh,gist,explanation) in enumerate(raw):
        k='u'+str(i);row=dict(id=k,en=en,zh=zh,note=explanation,section='s'+str(i//9),page=1+i//12,refs=[])
        if i==0:row['detail']='假设沿上坡方向每前进四米上升一米。即使真实地表没有变化，错移四米也会带来一米表观高差。'
        units.append(row)
        explanations.append(dict(anchor=k,paragraph='paragraph-'+str(i),depth='complex' if i==1 else 'standard',
            gist=gist,explanation=explanation,syntax='Even though 引出让步从句，because 引导原因。' if i==1 else '先定位主语和谓语，再区分表示条件的修饰语。',
            source_refs=[k],context_links=['u'+str(i-1)] if i else ['u1']))
    def step(eq,why,extra,uses=()):
        return dict(equation=eq,reason=why,between=[dict(equation=extra,reason='代入同一坡面上两个位置的表达式。')],
                    sources=['u3'],origin='编者推导',uses=list(uses))
    steps=[step('$e=h(x+d)-h(x)$','高差按后一位置减去前一位置计算。','$h(x)=mx+c$'),
           step('$e=m(x+d)+c-(mx+c)$','将线性剖面代入差分式。','$e=mx+md+c-mx-c$',['grade']),
           step('$e=md$','消去共同基准和共同起点。','$e=md+(mx-mx)+(c-c)$')]
    terms=[dict(id='GRID',name='数字高程模型',en='digital elevation model',aliases=['DEM'],brief='按空间位置记录地表高程的数字模型。',
                use='本例的两次观测在同一个水平坐标系中比较。',detail='同一个行列号在两个网格中可能对应不同的真实地点，必须先核对坐标原点和网格间距。',
                origin='编者解释',sources=['u0'],anchors=['u0']),
           dict(id='BIAS',name='错位高差',brief='水平错位在倾斜表面引起的高差。',use='计算由错位引起的几何偏差。',
                origin='编者解释',anchors=['u3'],sources=['u3'],derivation=steps,
                formula=dict(anchor='u3',label='错位高差',start='线性坡面',expression=steps[-1]['equation'],
                variables=[dict(symbol=s,meaning=m,unit=u) for s,m,u in [('e','高差','m'),('m','坡度','无量纲'),('d','位移','m')]],
                lemmas={'grade':dict(name='坡度比',start='比值',expression='$m=a/b$',steps=[step('$m=a/b$','按定义计算坡度。','$mb=a$')])}))]
    name=('山脊','河谷')[index];text=name+'合成测线上的水平错位能产生表观高差。'
    data=dict(metadata=dict(title=('Ridge','Valley')[index]+' sample profile',title_zh=name+'高差示例',authors='Paper Studio QA',
                            short_code=('RG','VL')[index],year='2026',overview=dict(lead=text,limit='只适用于此合成剖面。',metrics=[])),
              sections=sections,units=units,terms=terms,explanations=explanations,
              claims=[dict(id='c1',text=text,sources=['u0','u3'])],page_notes={str(n):name+'剖面计算与来源核对。' for n in range(1,pages+1)},
              assets=[dict(id='t1',kind='table',after='u5',page=1,title='控制测点',caption='Control sample',caption_zh='控制样点',refs=[],
                           rows=[['Control','Elevation'],['Survey',str(8301+index)]])])
    result=core.submit(pid,data,core.status(pid)['revision']);report=validation.inspect(pid);assert report['ok'],report
    if publish:
        out=core.publish(pid,result['revision']);assert out['published'] and not out['deck'],out
        assert core.digest(source)==core.digest(folder/'source.pdf')
        for task in threading.enumerate():
            if task.name=='concept-index':
                task.join(timeout=12)
                assert not task.is_alive(), 'Index did not release its temporary database'
    return pid


def pair(root):
    return [edition(root,i) for i in range(2)]


def main():
    root=isolated(Path(sys.argv[1]));ids=pair(root)
    from paperstudio import core,webapp
    webapp.api('guide',dict(dismiss=True))
    if len(sys.argv)>2:
        port=int(sys.argv[2]);assert 1024<port<=65535 and port!=8765
        webapp.serve(core.ROOT,root/'server',port)
    else:print(json.dumps(ids))


if __name__=='__main__':main()
