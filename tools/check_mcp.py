"""Verify the registered stdio entrypoint from a clean working directory."""
import asyncio
import json
import os
import sys
import subprocess
import tempfile
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

async def check():
    root=Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as foreign:
        from fixture_public import isolated, pair, COUNT
        base=isolated(Path(foreign));first,second=pair(base);data=base/'data'
        env=dict(os.environ)
        params=StdioServerParameters(command=sys.executable,args=['-B','-X','utf8',str(root/'run_mcp.py')],cwd=foreign,env=env)
        async with stdio_client(params) as channels:
            async with ClientSession(*channels) as client:
                await client.initialize()
                tools=await client.list_tools()
                assert {x.name for x in tools.tools}>={"paper_status","paper_publish","paper_submit","paper_image","paper_lexicon_lookup"}
                assert {x.name for x in tools.tools}>={"paper_documents","paper_explanations","paper_explanation_submit","paper_explanation_audit","paper_publish_html","paper_append_deck"}
                async def invoke(tool,ok=True,**kwargs):
                    value=await client.call_tool(tool,kwargs)
                    assert value.isError!=ok,(tool,str(value.content)[:350])
                    return (value.structuredContent or json.loads(value.content[0].text)) if ok else None
                assert (await client.read_resource("paperstudio://contract")).contents
                rubric=await client.read_resource("paperstudio://ppt-authoring")
                assert "每种重点方法走通一个完整的小例子。" in rubric.contents[0].text
                result=await client.call_tool("paper_status",{"paper_id":second})
                assert not result.isError and (result.structuredContent or json.loads(result.content[0].text))["counts"]["units"]==COUNT
                alias=await client.call_tool("paper_lexicon_lookup",{"query":"DEM","paper_id":second})
                alias_data=alias.structuredContent or json.loads(alias.content[0].text)
                assert not alias.isError and any(x.get("name")=="数字高程模型" for x in alias_data["items"])
                img=await client.call_tool("paper_image",{"paper_id":first,"page_number":3})
                assert not img.isError and img.content[0].mimeType=="image/png"
                assert (await invoke('paper_documents'))['total']==0
                assert (await invoke('paper_explanation_audit',paper_id=first))['total']==COUNT
                item=(await invoke('paper_explanations',paper_id=first,anchor='u1'))['items'][0]
                assert item['anchor']=='u1' and '长句' in item['difficulty']
                (data/'library'/first/'.restricted').touch()
                await invoke('paper_explanations',False,paper_id=first)
                await invoke('paper_documents',False,paper_id=first)
                pid='lecture-test'
                await invoke('paper_import_source',False,paper_id=pid,text='Mode not selected.')
                detached=await invoke('paper_import_source',standalone=True,paper_id='standalone-qa',title='Slope and height',text='Isolated teaching abstract.')
                assert detached['id']=='standalone-qa'
                from paperstudio import sources
                paper=sources.import_text(paper_id=pid,title='Slope and height',text='A displacement along a slope can produce a height difference.')
                assert paper['id']==pid
                paper=await invoke('paper_status',paper_id=pid)
                initial=await invoke('paper_submit',paper_id=pid,revision=paper['revision'],batch={
                    'metadata':{'title_zh':'坡面位移与高差','authors':'Paper Studio QA','overview':{'lead':'坡面上错位可以产生虚假高差。','limit':'仅依据所给摘要。'}},
                    'sections':[{'id':'s1','title':'摘要','en':'Abstract'}],
                    'units':[{'id':'u0','page':1,'section':'s1','en':'A displacement along a slope can produce a height difference.','zh':'沿坡位移可产生高差。','note':'','refs':[]}],
                    'claims':[{'text':'沿坡错位可产生高差。','sources':['u0']}],'page_notes':{'1':'摘要给出局部坡面上的几何现象。'}})
                assert (await invoke('paper_explanations',paper_id=pid,scope='missing'))['total']==1
                lesson={'anchor':'u0','paragraph':'a','depth':'standard','gist':'测到的高差不一定来自地表升降','explanation':'两次观测取到坡面上两个位置时，即使坡面不变，原有的地形起伏也会进入差值。'}
                await invoke('paper_explanation_submit',False,paper_id=pid,items=[lesson,lesson],revision=initial['revision'])
                await invoke('paper_explanation_submit',False,paper_id=pid,items=[dict(lesson,context_links=['u404'])],revision=initial['revision'])
                new=await invoke('paper_explanation_submit',paper_id=pid,items=[lesson],revision=initial['revision'])
                await invoke('paper_explanation_submit',False,paper_id=pid,items=[lesson],revision=initial['revision'])
                assert not (await invoke('paper_explanation_audit',paper_id=pid))['needs_review']
                assert (await invoke('paper_read',paper_id=pid,collection='explanations'))['items'][0]['source_refs']==['u0']
                assert (await invoke('paper_explanations',paper_id=pid,paragraph='a'))['items'][0]['explanation']['gist']==lesson['gist']
                publication=await invoke('paper_publish_html',paper_id=pid,revision=new['revision'])
                assert publication['published'] and not publication['deck'] and Path(publication['reader']).exists()
                await invoke('paper_append_deck',False,paper_id=pid,revision=new['revision'],slides=[])
                assert (await invoke('paper_status',paper_id=pid))['revision']==new['revision']
                if '--powerpoint' in sys.argv:
                    slides=[dict(id='p1',module='坡面几何',title='水平错位如何改变观测高差',
                                 lead='把两次取样位置标在同一坡面上。',anchors=['u0'],
                                 body=['先确认平面位置是否一致，再解释垂直变化。'],
                                 notes=lesson['explanation'],steps=[])]
                    release=await invoke('paper_append_deck',paper_id=pid,revision=new['revision'],slides=slides)
                    assert release['published'] and Path(release['deck']).stat().st_size>2000
                    original=Path(release['deck']).read_bytes()
                    await invoke('paper_append_deck',False,paper_id=pid,revision=release['revision'],slides=slides)
                    updated=await invoke('paper_publish_html',paper_id=pid,revision=release['revision'])
                    assert updated['published'] and Path(updated['deck']).read_bytes()==original
                    print('PASS: PowerPoint first append, duplicate refusal and byte-identical slide preservation on HTML refresh')
                for args in (['explanations',pid,'--anchor','u0'],['audit-explanations',pid],['documents'],['sources'],['collections'],['imports']):
                    output=subprocess.run([params.command,'-X','utf8',str(root/'paper.py'),*args],cwd=foreign,env=env,check=True,capture_output=True)
                    assert isinstance(json.loads(output.stdout),dict)
                print(f"PASS: foreign cwd, MCP initialize, {len(tools.tools)} tools, contract, real archive, real page image")
                print("PASS: protected archives, paragraph revision, source checks, HTML-only publication, empty deck rejection, CLI reads")
if __name__=="__main__":asyncio.run(check())
