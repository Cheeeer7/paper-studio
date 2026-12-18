"""Public MCP operations. Personal records are not part of this interface."""
from . import core, terms, lessons, workspace as w
from .validation import inspect
from .lookup import norm,search
from .sources import import_text
from pathlib import Path
from typing import Literal
import uuid,os,tempfile,shutil,collections

def draft(pid):return core.read(core.archive(pid)/'paper.json')

def documents(resource='documents',paper_id=None,query='',start=0,count=30):
    """Read only the redacted import metadata, never private notes, transfer credentials or directories."""
    from . import imports
    if resource not in ('sources','documents','collections','imports'):
        raise ValueError('未知资料类型')
    if start<0 or not 1<=count<=100:raise ValueError('Invalid bounds')
    with w.GUARD:
        if paper_id:
            source=core.archive(paper_id)
            if (source/'.standalone').exists():raise PermissionError()
        if resource=='imports' and (query or paper_id):raise ValueError('迁移历史不支持按论文或关键词筛选')
        public=imports.public(resource,dict(paper=paper_id,q=query,offset=start,limit=count))
        items=public['items'];total=public.get('total',len(items))
        if resource!='documents':items=items[start:start+count]
        # Source URLs may be expiring signed links. The original is accessed through paper_page/image.
        return dict(items=[{k:v for k,v in item.items() if k!='url'} for item in items],total=total,
                    next=start+count if start+count<total else None)

def explanation_page(pid,start=0,count=15,anchor='',paragraph='',scope='all'):
    if start<0 or not 1<=count<=50 or scope not in ('all','missing','complex','review'):
        raise ValueError('Invalid bounds or scope')
    with w.GUARD:
        p=core.archive(pid)
        d=core.read(p/'paper.json')
        revision=core.digest(p/'paper.json')
    rows={r['anchor']:r for r in d.get('explanations',[])}
    items=[]
    for u in d['units']:
        key=u['id'];x=rows.get(key)
        if anchor and key!=anchor:continue
        if paragraph and (x or {}).get('paragraph')!=paragraph:continue
        why=lessons.difficulty(u['en'])
        needs_syntax='长句' in why or (x or {}).get('depth')=='complex'
        missing_syntax=needs_syntax and not (x or {}).get('syntax','').strip()
        if scope=='missing' and x:continue
        if scope=='complex' and not why and (x or {}).get('depth') not in ('complex','core'):continue
        if scope=='review' and x and not missing_syntax:continue
        items.append(dict(anchor=key,section=u['section'],page=u['page'],en=u['en'],zh=u['zh'],
                          difficulty=why,explanation=x,legacy_note=u.get('note','') if not x else '',
                          missing_syntax=missing_syntax))
    return dict(items=items[start:start+count],total=len(items),revision=revision,
                next=start+count if start+count<len(items) else None)

def explanation_audit(pid):
    with w.GUARD:
        d=draft(pid)
        revision=core.digest(core.archive(pid)/'paper.json')
    report=lessons.report(d)
    by_id={r['anchor']:r for r in d.get('explanations',[])}
    report['needs_syntax']=[u['id'] for u in d['units'] if
        (len(u['en'].split())>=35 or by_id.get(u['id'],{}).get('depth')=='complex')
        and not by_id.get(u['id'],{}).get('syntax','').strip()]
    report['revision']=revision
    report['needs_review']=bool(report['missing'] or report['repeated'] or report['needs_syntax'] or report['errors'])
    return report

def submit_explanations(pid,items,revision):
    if not isinstance(items,list) or not 1<=len(items)<=50 or any(
        not isinstance(x,dict) or not isinstance(x.get('anchor'),str)
        or not isinstance(x.get('explanation'),str) for x in items):
        raise ValueError('每批提交1至50个完整释读记录，须包含anchor和explanation')
    if len(set(x['anchor'] for x in items))!=len(items):
        raise ValueError('同一批次内不得重复锚点')
    return lessons.publish_lessons(pid,items,revision)

def html_release(pid,revision):
    """Never generate or replace a slide deck while updating the reader."""
    with w.GUARD:
        p=core.archive(pid)
        if (p/'.standalone').exists():raise ValueError('独立档案请用paper_export，不自动上架')
        if draft(pid)['slides'] and not (p/'published/course.pptx').is_file():
            raise ValueError('已有尚未出版的课件分镜；请用paper_publish正式出版，或以独立稿制作无课件版')
        return core.publish(pid,revision,reuse_deck=True)

def register(mcp,READ):
    @mcp.tool(annotations=READ)
    def paper_documents(resource:Literal['documents','collections','sources','imports']='documents',paper_id:str|None=None,query:str='',start:int=0,count:int=30)->dict:
        """List migrated item versions, their source families, folders or aggregate import status. No notes, tokens or private material."""
        return documents(resource,paper_id,query,start,count)

    @mcp.tool(annotations=READ)
    def paper_explanations(paper_id:str,start:int=0,count:int=15,anchor:str='',paragraph:str='',scope:Literal['all','missing','complex','review']='all')->dict:
        """Read paired sentences and explanations by stable anchor or paragraph. review shows missing explanations or required syntax. Never substitutes the translation."""
        return explanation_page(paper_id,start,count,anchor,paragraph,scope)

    @mcp.tool(annotations=READ)
    def paper_explanation_audit(paper_id:str)->dict:
        """Find missing, repeated and structurally invalid explanations, syntactic gaps and candidate difficult sentences; not a scientific certification."""
        return explanation_audit(paper_id)

    @mcp.tool()
    def paper_explanation_submit(paper_id:str,items:list[dict],revision:str)->dict:
        """Upsert 1–50 complete sentence explanations by anchor, grouped by paragraph. No edits to English, translations or slides."""
        return submit_explanations(paper_id,items,revision)

    @mcp.tool()
    def paper_publish_html(paper_id:str,revision:str)->dict:
        """Publish a validated bilingual reader without creating slides; existing unchanged course files are reused. Does not shelve standalone papers."""
        return html_release(paper_id,revision)

    @mcp.tool()
    def paper_append_deck(paper_id:str,slides:list[dict],revision:str)->dict:
        """On explicit request, add the first editable course to the current HTML publication, retaining the original on failure."""
        return lessons.append_deck(paper_id,revision,slides)

    @mcp.tool(annotations=READ)
    def paper_term_inventory(paper_id:str,start:int=0,count:int=20)->dict:
        """Compact list of term senses and aliases; request context separately to keep outputs small."""
        ts=terms.inventory(draft(paper_id))
        if start<0 or not 1<=count<=50:raise ValueError('Invalid bounds')
        return dict(items=[terms.compact(t) for t in ts[start:start+count]],total=len(ts),next=start+count if start+count<len(ts) else None)

    @mcp.tool(annotations=READ)
    def paper_term_lookup(paper_id:str,query:str,anchor:str='',details:bool=False)->dict:
        """Exact alias-to-sense lookup in one paper. Use details=true only when a reader requests depth."""
        return terms.exact_lookup(draft(paper_id),query,anchor,details)

    @mcp.tool(annotations=READ)
    def paper_lexicon_lookup(query:str,paper_id:str|None=None,anchor:str='',details:bool=False,limit:int=20)->dict:
        """Search the local indexed public lexicon across published papers. Aliases map to distinct senses; secret and standalone papers are excluded."""
        from .lookup import lexicon_lookup
        return lexicon_lookup(query,paper_id,anchor,details,limit)

    @mcp.tool(annotations=READ)
    def paper_lexicon_detail_lookup(paper_id:str,canonical_id:str)->dict:
        """Load a previously saved deep explanation for the exact same canonical sense; aliases alone never merge meanings."""
        from .lookup import term_detail_lookup
        return term_detail_lookup(canonical_id,paper_id)

    @mcp.tool()
    def paper_lexicon_detail_store(paper_id:str,term_id:str,explanation:str,evidence:list[dict]|None=None,model:str='Codex')->dict:
        """Cache a completed, source-attributed explanation for reuse. Restricted and standalone papers are rejected."""
        from .lookup import term_detail_store
        return term_detail_store(paper_id,term_id,explanation,evidence,model)

    @mcp.tool(annotations=READ)
    def paper_term_context(paper_id:str,term_id:str,start:int=0,count:int=10,details:bool=False)->dict:
        """Read bounded original contexts for a sense. Set details=true for formal model, assumptions and sourced derivation."""
        d=draft(paper_id);t=next(t for t in terms.inventory(d) if t['id']==term_id);loc=dict(terms.locations(d))
        if start<0 or not 1<=count<=30:raise ValueError('Invalid bounds')
        usage=t.get('usage') if isinstance(t.get('usage'),dict) else {}
        result=dict(total=len(t['anchors']),items=[dict(anchor=k,text=loc.get(k,'')[:1400],use=usage.get(k,t.get('use',''))) for k in t['anchors'][start:start+count]])
        if details:result['sense']=terms.compact(t,details=True)
        return result

    @mcp.tool(annotations=READ)
    def paper_term_relations(paper_id:str,term_id:str)->dict:
        """List prerequisites, explicit relations and reverse links."""
        table={t['id']:t for t in terms.inventory(draft(paper_id))};t=table[term_id]
        return dict(requires=t.get('requires',[]),related=t.get('related',[]),incoming=[k for k,v in table.items() if term_id in v.get('related',[])+v.get('requires',[])])

    @mcp.tool()
    def paper_term_submit(paper_id:str,terms_batch:list[dict],revision:str)->dict:
        """Validate and submit complete layered term entries. Include linked entries in the same batch."""
        d=draft(paper_id);data={r['id']:r for r in d.get('terms',[])}
        if len({r['id'] for r in terms_batch})!=len(terms_batch):raise ValueError('Duplicate IDs')
        data.update({r['id']:r for r in terms_batch});d['terms']=list(data.values())
        report=terms.check(d)
        if not report['ok']:return report
        return {**core.submit(paper_id,{'terms':terms_batch},revision),**report}

    @mcp.tool(annotations=READ)
    def paper_term_validate(paper_id:str)->dict:
        """Check source IDs, overlaps, cycles and missing term fields."""
        return terms.check(draft(paper_id))

    @mcp.tool(annotations=READ)
    def paper_search(query:str,paper_id:str|None=None,kind:str='',semantic:bool=True)->dict:
        """Search non-confidential content, never personal notes or restricted documents."""
        return search(query,paper_id,human=False,semantic=semantic,kind=kind,limit=15)

    @mcp.tool(annotations=READ)
    def paper_context(paper_id:str,anchor:str)->dict:
        """Return unit, figure, table, reference or slide plus surrounding evidence."""
        d=draft(paper_id)
        rows={r['id']:r for k in ['units','assets','references','slides'] for r in d[k]}
        x=rows[anchor];ids=[r['id'] for r in d['units']]
        nearby=ids[max(0,ids.index(anchor)-1):ids.index(anchor)+2] if anchor in ids else []
        return dict(target=x,neighbors=[rows[k] for k in nearby if k!=anchor],relations=[r for r in d['relations'] if anchor in (r['from'],r['to'])],terms=[t['id'] for t in terms.inventory(d) if anchor in t['anchors']],references=[rows[k] for k in x.get('refs',[]) if k in rows],figures=[a['id'] for a in d['assets'] if a.get('after')==anchor])

    @mcp.tool(annotations=READ)
    def paper_evidence(paper_id:str,anchor:str='')->dict:
        """Read evidence, numeric bindings and linked claims."""
        d=draft(paper_id)
        return {k:[r for r in d.get(k,[]) if not anchor or anchor in r.get('sources',r.get('path',[]))] for k in ('claims','checks','bindings')}

    @mcp.tool(annotations=READ)
    def paper_quality(paper_id:str)->dict:
        """Report structural checks separately from editorial coverage."""
        d=draft(paper_id);ts=terms.inventory(d)
        notes={v['anchor']:v['explanation'] for v in d.get('explanations',[])}
        notes={u['id']:notes.get(u['id']) or u.get('note') for u in d['units']}
        counts=collections.Counter(s for s in notes.values() if s)
        return dict(validation=inspect(paper_id),term_report=terms.check(d),terms=len(ts),missing_notes=[k for k,v in notes.items() if not v],repeated=[(n[:120],v) for n,v in counts.most_common(12) if v>3],bibliography_only=[r['id'] for r in d['references'] if r.get('depth')=='bibliography'],unlinked=[c['name'] for c in ts if not c.get('mentions')])

    @mcp.tool(annotations=READ)
    def paper_history(paper_id:str)->list:
        """List retained published releases, including revision fingerprints."""
        p=core.archive(paper_id)
        return [dict(release=f.parent.name,revision=core.digest(f),slides=len(core.read(f)['slides'])) for f in sorted(p.glob('history/*/analysis.json'))+[p/'published/analysis.json'] if f.is_file()]

    @mcp.tool()
    def paper_import_source(doi:str='',text:str='',title:str='',pdf_path:str='',paper_id:str|None=None,standalone:bool=False,mode:Literal['catalog','study','study_deck']|None=None,story_map:bool=False)->dict:
        """Choose mode for any shelved source; non-secret content may be sent to AI. Only standalone skips processing. Resolve DOI only if text is absent."""
        if pdf_path and not standalone:
            from .cli import queue_import
            return queue_import(pdf_path,paper_id,mode,story_map)
        if standalone:
            return core.ingest(pdf_path,paper_id,standalone=True) if pdf_path else import_text(doi,text,title,paper_id,standalone=True)
        from .jobs import MODES
        from .cli import live
        if mode not in MODES:raise ValueError('请先选择处理方式')
        live('jobs',{});r=import_text(doi,text,title,paper_id)
        live('job-action',dict(action='start',papers=[r['id']],mode=mode,story_map=story_map));return {**r,'target':mode}

    @mcp.tool()
    def paper_export(paper_id:str,revision:str,format:Literal['html','pptx','both']='html')->dict:
        """Create independent files under exports, without publishing or rebuilding the shelf."""
        from .render import build
        from .validation import inspect_outputs
        p=core.archive(paper_id)
        with core.lock(p):
            if revision!=core.digest(p/'paper.json'):raise ValueError('Revision changed')
            rpt=inspect(paper_id)
            if not rpt['ok']:return rpt
            root=core.DATA/'exports';root.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                tmp=Path(tmp);d=draft(paper_id);current=p/'published'
                if not (current/'analysis.json').exists() or core.digest(current/'analysis.json')!=revision:
                    build(d,p,tmp);current=tmp
                    problems=inspect_outputs(tmp,d)
                    if problems:raise ValueError(problems[:5])
                w.permitted(paper_id)
                if format!='html' and not (current/'course.pptx').is_file():raise ValueError('尚未制作课件，可先导出HTML')
                dest=root/(paper_id+'-'+uuid.uuid4().hex[:8]);dest.mkdir()
                files=[]
                for ext,n in [('html','reader.html'),('pptx','course.pptx')]:
                    if format in ('both',ext):
                        file=dest/(paper_id+'.'+ext)
                        if ext=='html':
                            from .optimize import full_html
                            from .teaching import enhance
                            file.write_text(enhance(full_html(current),paper_id),encoding='utf8',newline='')
                        else:shutil.copyfile(current/n,file)
                        files.append(str(file))
                return dict(files=files,revision=revision)

    @mcp.tool(annotations=READ)
    def paper_preview(paper_id:str,anchor:str='fieldlab')->dict:
        """Get a direct link to the current publication and an offline path; annotate stale publication."""
        p=core.archive(paper_id);f=p/'published/reader.html'
        if not f.exists():return dict(published=False,draft=paper_context(paper_id,anchor) if anchor!='fieldlab' else draft(paper_id)['overview'])
        if not __import__('re').fullmatch(r'[\w.-]+',anchor):raise ValueError('Invalid anchor')
        return dict(published=True,url='http://127.0.0.1:8765/library/'+paper_id+'/published/reader.html#'+anchor,offline=str(f),stale=core.digest(p/'paper.json')!=core.digest(p/'published/analysis.json'))

    @mcp.resource('paperstudio://term-authoring')
    def term_rubric()->str:
        """Writing guide for scientific terms and worked examples."""
        return (core.ROOT/'skills/paper-studio/references/terms.md').read_text('utf8')

