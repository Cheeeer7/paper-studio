"""No papers, no imports and no model access: empty DB, isolated graph controls and schema checks."""
from pathlib import Path
import tempfile,os,sys,json
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
with tempfile.TemporaryDirectory(dir=ROOT/'.qa') as td:
    tmp=Path(td).resolve();os.environ.update(LOCALAPPDATA=str(tmp/'profile'),PAPERSTUDIO_DATA_DIR=str(tmp/'empty'),CODEX_HOME=str(tmp/'codex'))
    from paperstudio import workspace as w, core, lessons, atlas,concept_index as ci
    from paperstudio.terms import identity_key
    from jsonschema import Draft202012Validator
    assert core.DATA==tmp/'empty' and not core.LIB.exists()
    for spec in (lessons.OUTPUT,lessons.story_output(),lessons.LEGACY_OUTPUT):Draft202012Validator.check_schema(spec)
    assert 'story' not in lessons.OUTPUT['required'] and 'story' in lessons.story_output()['required']
    with w.db() as c:
        assert c.execute('pragma quick_check').fetchone()[0]=='ok'
        assert all(c.execute('select 1 from sqlite_master where name=?',(name,)).fetchone() for name in ci.TABLES)
    for human in (False,True):
        for query in ('','x'):
            for group in (False,True):
                for favorites in (False,True):assert ci.page(dict(q=query,grouped=group,favorites=favorites),human)['total']==0
    # Isolated SQL graph controls, no imported files or real library access.
    with w.db() as c:
        c.execute('BEGIN')
        for pid in ('graph-1','graph-2'):
            c.execute('insert into concept_sources values(?,?,?,?,?,?)',(pid,'1',0,pid,'TEST',2))
            for k,name in [('A','起点'),('B','终点')]:
                values=dict(id=k,name=name,brief=name,code=k,sources=['one'],canonical_id=k)
                content=w.enc(values)
                c.execute('insert into concept_summaries values(?,?,?,?,?)',(pid,k,1,content,name))
                c.execute('insert into concept_details values(?,?,?)',(pid,k,content))
                c.execute('insert into concept_occurrences values(?,?,?)',(pid,k,w.enc(dict(anchors=['one']))))
                c.execute('insert into concept_evidence values(?,?,?) on conflict do nothing',(pid,'one',w.enc({'zh':name})))
                c.execute('insert into concept_keys values(?,?,?)',(pid,k,k))
            c.execute('insert into concept_edges values(?,?,?,?,?)',(pid,'A','B','related','{}'))
        graph=atlas._detail(c,[('graph-1','A'),('graph-2','A')],False,[])
        assert len(graph['sources'])==2 and len(graph['relations'])==1 and 'favorite' not in graph
        assert graph['sources'][1]['evidence'][0]['zh']=='起点' and graph['relations'][0]['name']=='终点'
        assert atlas._detail(c,[('graph-1','B')],True,[1])['relations'][0]['reverse'] is True
        c.rollback()
    assert not atlas.enhance('plain text').startswith('<script')
    for action in ('favorite','get','state'):
        try: atlas.concept(dict(paper='unavailable',sense='letters',action=action,value=True),False)
        except PermissionError:pass
        else:raise AssertionError(action)
    for action in ('build','get','status'):
        try: atlas.story(dict(paper='unavailable',action=action),False)
        except PermissionError:pass
        else:raise AssertionError(action)
    t={'name':'x','en':'x','id':'X'}
    assert identity_key('one',t)!=identity_key('two',t)
    t['canonical_id']='identical';assert identity_key('one',t)==identity_key('two',t)
    assert identity_key('one',t,True)!=identity_key('two',t,True)
    assert identity_key('one',t,True)!=identity_key('one',t)
    marker='const terms=PAPER.terms||[],index=new Map(terms.map(t=>[t.id,t]))'
    control='<script id="paper-data"></script><script id="studio-session"></script><script>'+marker+',states=[]</script>'
    embedded=atlas.enhance(control);assert embedded.count('window.PaperAtlas=')==1
    assert atlas.enhance(embedded)==embedded and '掌握程度' not in embedded
    assert '</script>' not in (ROOT/'static/atlas.vendor.js').read_text('utf8').lower()
    print('PASS: empty graph schema, private/write restrictions, identity, grouped pagination, favorites, opt-in schema')
