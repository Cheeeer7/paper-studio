"""Offline checks for 3.6. Pass a read-only snapshot and a library to replay retained drafts."""
from pathlib import Path
import argparse,contextlib,hashlib,json,os,shutil,sqlite3,sys,tempfile,time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def verify():
    from paperstudio import jobs,study_review as review, recovery, lessons, page_repair as r,workspace as w, core
    jobs.startup(recover=True)
    assert all(0<recovery.delay(k,i)<=300 for i in range(1,20) for k in ('offline','review','local','response','rate'))
    assert jobs.settings36({'action':'get'})==dict(papers=3,units=2,requests=4,retry_max=300)
    assert jobs.settings36(dict(action='set',papers=2,units=1,requests=2,retry_max=60))['units']==1
    for k,v in [('units',3),('requests',0),('papers',20),('retry_max',301)]:
        try:jobs.settings36({'action':'set',k:v})
        except ValueError:pass
        else:raise AssertionError(k)
    jobs.settings36(dict(action='set',papers=3,units=2,requests=4,retry_max=300))
    def proof(eq):return dict(start='Count',steps=[dict(equation=eq,reason='Count',between=[],uses=[])],lemmas=[],variables=[])
    lessons.validate_proof(proof('2019 − 2003 + 1 = 17'))
    for eq in ('23-5=20','x = 2 + 3','2 - y = 1'):
        try:lessons.validate_proof(proof(eq))
        except ValueError:pass
        else:raise AssertionError('missing variable or arithmetic error admitted')
    step=dict(equation='a=b',reason='前提',between=[],uses=['引理']);entry=dict(start='等式',steps=[step],variables=[],lemmas=[dict(id='引理',start='初始',steps=[])])
    r.local(dict(pairs=[dict(proof=entry)]));assert step['uses']==[entry['lemmas'][0]['id']] and step['uses']!=['引理']
    blocks=[(245,160,'1Department of Earth Science, University of Geosciences, China'),(502,520,'Abstract. '+('Velocity increased under low pressure by 12 percent. '*23)),(500,960,'Published by Copernicus Publications')]
    page=dict(page=1,text='\n'.join(x[2] for x in blocks),_blocks=blocks)
    sample=dict(pairs=[dict(en=blocks[1][2])],assets=[])
    assert r.coverage(sample,page)[-3:]==(162,162,162) or r.coverage(sample,page)[-3]==r.coverage(sample,page)[-2]
    sample['pairs'][0]['en']=blocks[0][2]
    try:r.check_coverage(sample,page)
    except ValueError:pass
    else:raise AssertionError('missing abstract accepted')
    page=dict(page=2,text=' '.join('station %d measurement %d'%(k,k+1000) for k in range(60)))
    data=dict(pairs=[dict(en=page['text'])],assets=[dict(kind='table',rows=[['station '+str(k),'measurement '+str(k+1000)] for k in range(60)])])
    assert len(set(r.coverage(data,page)[-3:]))==1
    data['assets'][0]['rows'][2][1]='measurement 99888'
    assert '99888' in (r.coverage(data,page)[2]-r.coverage(data,page)[1])
    pid='unit-test';key=pid,'run','a'*64
    path=core.LIB/pid;path.mkdir();core.save(path/'ingestion.json',dict(id=pid,sha256=key[2],page_count=1))
    with w.db() as c:
        c.execute('INSERT INTO study_jobs VALUES(?,?,?,?,?,?,?,?,?,?)',(*key,'study','running',0,1,'',w.stamp(),0))
        c.execute('INSERT INTO study_recovery(pid,run,source,due,kind,failures) VALUES(?,?,?,?,?,?)',(*key,w.stamp()+21600000,'review',6))
        owner=jobs.Worker(dict(c.execute('SELECT * FROM study_jobs WHERE pid=?',(pid,)).fetchone()))
    record=review.call_id(owner,dict(page=1),'raw','覆盖','diagnose')
    assert review.reserve(owner,record,1) and not review.reserve(owner,record,2)
    review.record(owner,1,'不得泄露的任意文本','字段修补','待核对',2,defect=True)
    assert '不得泄露' not in w.enc(jobs.diagnostics36({})) and jobs.diagnostics36({})['total']==1
    jobs.shutdown(recover=True);jobs.startup(recover=True)
    with w.db() as c:
        assert c.execute('SELECT due FROM study_recovery WHERE pid=?',(pid,)).fetchone()[0]==0
        c.execute('INSERT INTO study_limits VALUES(?,?,?,?)',(*key,w.stamp()+900000))
        jobs._limit_due(c);due=c.execute('SELECT due FROM study_recovery WHERE pid=?',(pid,)).fetchone()[0]
        assert 0<due-w.stamp()<=300000
    (path/'.restricted').touch();assert jobs.diagnostics36({})['items']==[];jobs.restrict(pid)
    with w.db() as c:
        for table in ('study_limits','study_diagnosis','study_tool_calls'):assert not c.execute('select * from '+table).fetchall()
    jobs.shutdown();print('PASS: deadlines, Retry-After, settings, math, source and duplicated table counts, recovery journal and privacy')


def replay(snapshot,library,publish):
    from paperstudio import jobs,core,lessons,workspace as w,validation
    assert snapshot.is_file() and library.is_dir() and not core.DATA.is_relative_to(library)
    w.HOME.mkdir(parents=True,exist_ok=True)
    with contextlib.closing(sqlite3.connect(snapshot.as_uri()+'?mode=ro',uri=True)) as src,contextlib.closing(sqlite3.connect(w.HOME/'studio.sqlite')) as dst:
        src.backup(dst)
    jobs.startup();assert w.HOME.is_relative_to(core.DATA)
    with w.db() as c:
        ids=[r[0] for r in c.execute('SELECT DISTINCT pid FROM study_drafts ORDER BY pid')]
        draft_count=c.execute('select count(*) from study_drafts').fetchone()[0]
    passed=0;editions=0
    for pid in ids:
        original=library/w.ident(pid);p=core.LIB/pid
        if (original/'.standalone').exists() or (original/'.restricted').exists() or (library.parent/'workspace/restricted'/pid).exists():raise PermissionError()
        assert original.resolve()==original and p.resolve()==p and not p.exists()
        p.mkdir();(p/'pages').mkdir();(p/'assets').mkdir()
        for name in ('ingestion.json','source.pdf','paper.json','catalog.json'):
            if (original/name).is_file():shutil.copyfile(original/name,p/name)
        with w.db() as c:
            row=dict(c.execute('SELECT * FROM study_jobs WHERE pid=?',(pid,)).fetchone())
            c.execute("UPDATE study_jobs SET state='running' WHERE pid=?",(pid,))
            completed={i:json.loads(body) for i,body in c.execute('SELECT n,data FROM study_pages WHERE pid=?',(pid,))}
            pending=[r[0] for r in c.execute('SELECT n FROM study_drafts WHERE pid=?',(pid,))]
        info=core.read(p/'ingestion.json');assert info['sha256']==row['source']
        for n in (range(1,row['total']+1) if publish else pending):
            for ext in ('txt','png'):
                name=f'pages/{n:04}.{ext}'
                if (original/name).is_file():shutil.copyfile(original/name,p/name)
        worker=jobs.Worker(row);worker.local_only=True;before=set(completed);after=before.copy();start=time.monotonic()
        worker._recheck(p,after);passed+=len(after-before)
        with w.db() as c:
            assert c.execute('SELECT tokens FROM study_jobs WHERE pid=?',(pid,)).fetchone()[0]==row['tokens']
            for n,body in c.execute('SELECT n,data FROM study_pages WHERE pid=?',(pid,)):
                if n in before:
                    old=completed[n];new=json.loads(body);old.pop('memory',None);new.pop('memory',None);assert old==new
        print(info['original_name'].split('_')[0],len(after-before),'of',len(pending),'rechecked;',len(after),'/',row['total'],'pages,',round((time.monotonic()-start)*1000),'ms',flush=True)
        if publish and len(after)==row['total']:
            result=jobs.results(pid)
            if core.read(p/'paper.json')['units']:
                # The live library may have published after the snapshot. Only start
                # from a clean first-publication source; never erase an edited draft.
                print('existing release, not rebuilt');continue
            v=lessons.build_release(pid,result['pages'],result['memory']);assert v['published']
            d=core.read(p/'published/analysis.json');assert not lessons.check(d) and not validation.inspect_outputs(p/'published',d)
            assert len(d['units'])==sum(len(v['pairs']) for v in result['pages'])
            editions+=1
    print('OFFLINE:',passed,'/',draft_count,'retained drafts accepted;',editions,'new isolated releases; no calls to the model')
    jobs.shutdown()



def check_verdict(root):
    """Exercise a genuine failed heuristic through the exact-candidate decision API."""
    from paperstudio import jobs,study_review as review,lessons,page_repair as repair,workspace as w,core,validation
    jobs.startup(recover=True)
    pdf=root/'audited.pdf';pid='audited';sentence=' '.join(['A field measurement was recorded.']*24)
    with core.fitz.open() as doc:
        doc.new_page().insert_textbox((25,30,550,760),sentence);doc.save(pdf)
    folder=core.LIB/pid;folder.mkdir();(folder/'pages').mkdir();(folder/'assets').mkdir();shutil.copyfile(pdf,folder/'source.pdf')
    source=core.digest(pdf);core.save(folder/'ingestion.json',dict(id=pid,sha256=source,page_count=1,pages=[dict(page=1)]))
    core.save(folder/'paper.json',dict(schema_version=1,id=pid,source_sha256=source,title='Study',title_zh='',authors='Author',year='',doi='',license='',language='en',overview={'lead':'','limit':'','metrics':[]},pages_reviewed=[],page_notes={},**{k:[] for k in core.COLLECTIONS}))
    page=core.page(pid,1);repair.coordinates(folder,page)
    pair=dict(en=sentence,zh='测量记录。',section='观测',paragraph='1',gist='现场观测',explanation='相同字段按原位置顺序记录。',syntax='',depth='brief',relates_previous=False,proof=None,concepts=[])
    candidate=dict(summary='观测',lesson='按位置对应记录',memory='观测主线',limit='观测时段',terms='',math='',meta=dict(title='Study',title_zh='观测',authors='Author',year='',doi='',keywords=[]),pairs=[pair],assets=[],phrases=[],bibliography=[],connections=[])
    raw=w.enc(candidate);key=pid,'review-test',source
    with w.db() as c:
        c.execute('INSERT INTO study_jobs VALUES(?,?,?,?,?,?,?,?,?,?)',(*key,'study','running',0,1,'',w.stamp(),0))
        owner=jobs.Worker(dict(c.execute('SELECT * FROM study_jobs WHERE pid=?',(pid,)).fetchone()))
    owner.save_draft(1,False,raw,3,'复杂句缺句法')
    def reject(f):
        try:f()
        except (ValueError,PermissionError,InterruptedError,KeyError):return
        raise AssertionError('invalid editorial verdict accepted')
    reject(lambda:repair.checked(raw,page,False))
    data,digest,published,errors=review._candidate(raw,page,False);assert errors==[('complex_syntax:1','复杂句缺句法')]
    v=dict(decision='accept_false_positive',candidate=digest,page=1,tools=[],diagnosis='validator',judgments=[dict(rule='complex_syntax:1',category='editorial')])
    def accept(value=v,body=raw):return review.adjudicate(owner,body,page,False,value,3)
    for x in [None,{},dict(v,decision='repair'),dict(v,decision='insufficient_evidence'),dict(v,page=2),dict(v,candidate='mismatch'),dict(v,judgments=[]),dict(v,judgments=[dict(rule='pdf_coverage:0',category='layout')]),dict(v,judgments=[dict(rule='complex_syntax:1',category='layout')])]:reject(lambda:accept(x))
    assert review.accepted(owner,raw,page,False) is None
    broken=dict(candidate,assets=[{'at':3,'kind':'figure','box':[0,0,999,999],'rows':[],'title':'图'}]);reject(lambda:accept(body=w.enc(broken)))
    reject(lambda:accept(body='{bad JSON'))
    hard=dict(candidate,pairs=[dict(pair,proof={'steps':[],'lemmas':[],'start':'','variables':[]})]);assert review._candidate(w.enc(hard),page,False) is None
    mismatch=dict(candidate,pairs=[dict(pair,en='A field measurement.',syntax='主干')]);assert review._candidate(w.enc(mismatch),page,False)[3][0][0]=='pdf_coverage:0'
    deriv=dict(candidate,pairs=[dict(pair,syntax='主干',depth='core',en=sentence+' $$x=y$$')]);assert review._candidate(w.enc(deriv),page,False)[3][0][0]=='proof_required:1'
    (folder/'.restricted').touch();reject(lambda:accept());(folder/'.restricted').unlink()
    (folder/'source.pdf').write_bytes(b'changed');reject(lambda:accept());shutil.copyfile(pdf,folder/'source.pdf')
    assert accept().data==candidate and review.accepted(owner,raw,page,False)==candidate
    assert review.accepted(owner,w.enc(dict(candidate,lesson='changed')),page,False) is None
    assert review.accepted(owner,raw,dict(page,page=2),False) is None
    logged=w.enc(jobs.diagnostics36({}));assert sentence not in logged and 'accept_false_positive' in logged and 'complex_syntax:1' in logged
    owner._commit_unit(1,candidate,set());results=jobs.results(pid);review.verify_publication(owner,results['pages'])
    reject(lambda:review.verify_publication(owner,[dict(results['pages'][0],lesson='changed')]))
    assert lessons.build_release(pid,results['pages'],results['memory'])['published']
    assert validation.inspect(pid)['ok'] and not validation.inspect_outputs(folder/'published',core.read(folder/'published/analysis.json'))
    jobs.shutdown();print('PASS: explicit editorial verdict, scoped hashes/page/rule, denial paths, privacy, redacted evidence and actual publication')


def check_mixed_draft():
    """Optional noise must not hide mandatory syntax or discard a partial patch."""
    from paperstudio import core,jobs,page_repair as repair,workspace as w
    jobs.startup()
    pid='mixed-draft';folder=core.LIB/pid;folder.mkdir()
    missing=(2,8,43)
    pairs=[]
    for n in range(1,54):
        en=f'Station {n:02} recorded a 12% increase.'
        if n==43:
            en+=(' Although the measurements were collected at the same location, the comparison '
                 'only includes records acquired during the same season and with the same instrument '
                 'because both sampling time and instrument calibration can affect the result.')
        pairs.append(dict(en=en,zh=f'测站{n}记录到12%的增长。',section='观测',paragraph=str(n),
                          gist='观测变化',explanation='相对增幅以该站基期观测值为分母。',
                          depth='complex' if n in (2,8) else 'standard',syntax='',
                          proof=None,concepts=[],relates_previous=False))
    page=dict(page=3,text='\n'.join(p['en'] for p in pairs))
    source=hashlib.sha256(page['text'].encode()).hexdigest()
    core.save(folder/'ingestion.json',dict(id=pid,sha256=source,page_count=14))
    valid=dict(at=1,quote=pairs[0]['en'],pattern='Station X recorded a Y% increase.',
               function='报告增幅',meaning='相对变化',caution='明确基期')
    invalid=[dict(valid,at=i,quote=pairs[i-1]['en'],pattern='') for i in missing]
    bad_link=dict(at=54,subject='观测值',target='基期',kind='related',why='范围错误',tradeoff='')
    data=dict(summary='观测',lesson='逐站比较',memory='逐站记录',limit='仅限观测期',terms='',math='',
              meta=dict(title='',title_zh='',authors='',year='',doi='',keywords=[]),pairs=pairs,
              assets=[],phrases=[valid,*invalid],bibliography=[],connections=[bad_link,dict(bad_link,at=1,why='')])
    raw=w.enc(data)
    key=pid,'mixed-review',source
    with w.db() as c:
        c.execute('INSERT INTO study_jobs VALUES(?,?,?,?,?,?,?,?,?,?)',(*key,'study','running',13,14,'',w.stamp(),0))
        owner=jobs.Worker(dict(c.execute('SELECT * FROM study_jobs WHERE pid=?',(pid,)).fetchone()))
    def save(body,attempts,issue=''):owner.save_draft(3,False,body,attempts,issue)
    def saved():
        with w.db() as c:
            return json.loads(c.execute('SELECT body FROM study_drafts WHERE pid=? AND n=3',(pid,)).fetchone()[0])
    calls=[]
    def respond(purpose,prompt,shape,image,n):
        assert purpose=='study' and n==3 and image is None
        expected=missing if not calls else (43,)
        assert len(calls)<2 and list(shape['properties'])==[f'f{i}' for i in range(len(expected))]
        assert all(field['type']=='string' for field in shape['properties'].values())
        assert all(pairs[i-1]['en'] in prompt for i in expected)
        if calls:
            prior=saved()
            assert all(prior['pairs'][i-1]['syntax']==syntax[i] for i in (2,8))
            assert not prior['pairs'][42]['syntax'].strip()
            assert prior['phrases']==[valid] and not prior['connections']
        calls.append(expected)
        return w.enc({f'f{j}':syntax[i] if i!=43 or len(calls)==2 else '' for j,i in enumerate(expected)})
    owner.generate=respond
    syntax={i:f'Station {i:02} 为主语，recorded 为谓语，a 12% increase 为宾语。' for i in missing}
    syntax[43]+='Although 引出让步从句，because 从句说明限制比较范围的原因。'
    complete=[dict(p,syntax=syntax.get(i,'')) for i,p in enumerate(pairs,1)]
    expected=dict(data,pairs=complete,phrases=[valid],connections=[])
    # Local cleanup is sufficient when all required fields are present.
    assert owner._review(page,False,w.enc(dict(data,pairs=complete)),0,save)==expected and not calls
    for bad in (data,dict(data,pairs=[dict(complete[0],zh='增长了21%。'),*complete[1:]])):
        try:repair.checked(w.enc(bad),page,False)
        except ValueError:pass
        else:raise AssertionError('Missing syntax or a changed percentage was silently accepted')
    save(raw,0)
    assert owner._review(page,False,raw,0,save)==expected
    assert saved()==expected and calls==[missing,(43,)]
    # A legacy review job has spent its original budget. Resume its stored
    # draft, not a new full-page prompt. Simulate loss of the first connection.
    from paperstudio import recovery, chunks37
    with w.db() as c:
        for n in range(1,15):
            if n!=3:c.execute('INSERT INTO study_pages VALUES(?,?,?)',(pid,n,w.enc({'summary':str(n),**({'memory':'全文主线'} if n==14 else {})})))
        intact=list(map(tuple,c.execute('SELECT n,data FROM study_pages WHERE pid=? ORDER BY n',(pid,))))
    save(raw,3,'写作表达缺少原句依据')
    attempts=[]
    def fallback(purpose,prompt,shape,image,n):
        assert owner.role=='review' and n==3 and image is None
        assert list(shape['properties'])==['f0','f1','f2'] and pairs[20]['en'] not in prompt
        assert saved()['phrases']==[valid] and not saved()['connections']
        attempts.append(n)
        if len(attempts)==1:raise recovery.Retry('offline','合成离线')
        return w.enc({f'f{j}':syntax[i] for j,i in enumerate(missing)})
    owner.generate=fallback
    try:owner.analyse(page,'')
    except recovery.Retry:pass
    else:raise AssertionError('transport interruption lost')
    assert owner.analyse(page,'')==expected and attempts==[3,3]
    owner._commit_unit(3,expected,set(range(1,15))-{3})
    with w.db() as c:
        # The existing final-commit routine moves rolling memory out of the last page.
        assert [(n,json.loads(v)['summary']) for n,v in c.execute('SELECT n,data FROM study_pages WHERE pid=? AND n<>3 ORDER BY n',(pid,))]==[(n,json.loads(v)['summary']) for n,v in intact]
        assert c.execute('SELECT data FROM study_memory WHERE pid=?',(pid,)).fetchone()[0]=='全文主线'
        assert c.execute('SELECT done FROM study_jobs WHERE pid=?',(pid,)).fetchone()[0]==14
    # Complete translated rows must survive malformed optional arrays on the
    # logical-chunk path, too, even when syntax was omitted rather than blank.
    unit=dict(id='u1',text=pairs[0]['en'],paragraph='1',section='观测')
    row={k:v for k,v in pairs[0].items() if k not in ('en','paragraph','section','syntax')}
    chunk=dict(part=1,units=[unit])
    body=dict(data,pairs=[dict(row,id='u1',depth='complex')],phrases=[None,valid,dict(valid,pattern=None)],connections=42)
    state=chunks37.absorb({},w.enc(body),chunk,False)
    assert chunks37._form(state,chunk,False)==([], {})
    restored=chunks37.canonical(state,chunk,False)
    assert restored['phrases']==[valid] and not restored['connections'] and restored['pairs'][0]['syntax']==''
    assert repair.syntax_gaps(w.enc(restored),dict(page=3,text=unit['text']),False)[1]==[1]
    jobs.shutdown()
    print('PASS: 53 pairs, syntax-only 3 → 1, reviewer after disconnect, 13 untouched pages and chunk recovery')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--snapshot',type=Path);parser.add_argument('--library',type=Path);parser.add_argument('--publish',action='store_true');args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='ps-review-') as name:
        root=Path(name);os.environ.update(PAPERSTUDIO_DATA_DIR=str(root/'data'),LOCALAPPDATA=str(root/'profile'),CODEX_HOME=str(root/'codex'))
        from paperstudio import core
        assert core.DATA==root/'data'
        if args.snapshot:replay(args.snapshot.resolve(),args.library.resolve(),args.publish)
        else:verify();check_verdict(root);check_mixed_draft()


if __name__=='__main__':main()
