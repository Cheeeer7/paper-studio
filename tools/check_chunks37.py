"""Synthetic, offline checks for logical 3.7 study chunks."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def row(uid, text):
    return dict(id=uid, zh='中文释义', gist='本句判断', explanation='这句话说明研究方法与证据的关系。',
                syntax='', depth='standard', relates_previous=False, concepts=[], proof=None)


def check():
    from paperstudio import chunks37
    evidence={
      'units':[
        dict(id='u0',page=1,pages=[1],paragraph='p1',section='s0',text='A multi-',kind='body',confidence='high',spans=['p1-a']),
        dict(id='u1',page=2,pages=[2],paragraph='p2',section='s0',text='modal model was tested.',kind='body',confidence='high',spans=['p2-a']),
        dict(id='u2',page=2,pages=[2],paragraph='p3',section='s0',text='A separate result was confirmed.',kind='body',confidence='high',spans=['p2-b']),
      ],
      'spans':[
        dict(id='p1-a',page=1,box=[0,.1,.5,.12],text='A multi-',kind='body'),
        dict(id='p2-a',page=2,box=[0,.1,.5,.12],text='modal model was tested.',kind='body'),
        dict(id='p2-b',page=2,box=[0,.2,.5,.22],text='A separate result was confirmed.',kind='body'),
      ],
      'targets':{},'links':{},
      'joins':[dict(left='u0',right='u1',kind='sentence',confidence='high',reason='visible hyphen')],
      'review':[]
    }
    planned=chunks37.plan(evidence,2)
    assert len(planned['chunks'])==1, planned['chunks']
    assert planned['chunks'][0]['units'][0]['text']=='A multi-modal model was tested.'
    assert planned['chunks'][0]['units'][0]['pages']==[1,2]
    assert planned['by_page'][1]==[1] and planned['by_page'][2]==[1]
    unit=planned['chunks'][0]['units'][0]
    state={'rows':{u['id']:row(u['id'],u['text']) for u in planned['chunks'][0]['units']},'fields':{}}
    fields=chunks37._fields(False,True)
    state['fields']={
      'summary':'摘要','lesson':'主线推进','terms':'','math':'','memory':'主线','limit':'适用条件',
      'meta':dict(title='Paper',title_zh='论文',authors='Author',year='2026',doi='',keywords=[]),
      'phrases':[],'connections':[]
    }
    # The second source unit is merged; all complete rows are required.
    canonical=chunks37.canonical(state,planned['chunks'][0],False)
    assert canonical['pairs'][0]['en']==unit['text']
    assert canonical['pairs'][0]['paragraph']==unit['paragraph']
    projected=chunks37.project(planned,{1:canonical},1,False)
    assert projected['pairs'][0]['en']==unit['text']
    assert chunks37.project(planned,{1:canonical},2,False)['pairs'][0]['en']==planned['chunks'][0]['units'][1]['text']
    print('PASS: stable IDs, explicit cross-page join, chunk checkpoint shape and page projection')


if __name__=='__main__':
    check()
