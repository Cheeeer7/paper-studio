import argparse
import json
import sys
from pathlib import Path
from . import core,__version__
from .validation import inspect

def live(op,payload):
    # Go through the serving process so pause/resume always address the owning worker.
    import httpx,shelf_server as service
    state,_=service.probe(service.runtime_dir())
    if state!='ours':raise ValueError("请先运行 paperstudio-cli service start")
    response=httpx.post(service.URL+'api/'+op,json=payload,timeout=30,trust_env=False,
                        headers={'Origin':service.URL.rstrip('/'),'X-Studio':'2'})
    data=response.json()
    if not response.is_success:raise ValueError(data.get('error','本机请求失败'))
    return data

def queue_import(pdf,pid,mode,story_map=False):
    from .jobs import MODES
    if mode not in MODES:raise ValueError('请明确选择 catalog、study 或 study_deck')
    live('jobs',{})
    result=core.ingest(pdf,pid)
    live('job-action',dict(action='start',mode=mode,papers=[result['id']],story_map=story_map))
    return {**result,'target':mode}

def export(pid,fmt,target):
    from .delivery import export_bytes
    from . import workspace as w
    with w.GUARD:
        core.archive(pid)
        path=Path(target).absolute()
        if path.suffix.lower()!='.'+fmt:raise ValueError('导出扩展名不匹配')
        blob,_=export_bytes(pid,fmt)
        with path.open('xb') as out:out.write(blob)
        return dict(file=str(path),bytes=len(blob))

def main():
    ap=argparse.ArgumentParser(prog="paperstudio-cli",description="Paper Studio • 本机论文工作台")
    ap.add_argument('--version',action='version',version='Paper Studio '+__version__)
    sub=ap.add_subparsers(dest="op",required=True)
    p=sub.add_parser("import");p.add_argument("pdf");p.add_argument("--id")
    p.add_argument('--mode',choices=('catalog','study','study_deck'),required=True)
    p.add_argument('--story-map',action='store_true',help='同时生成论文脉络图')
    for key in ('folders','topics','experiments','storage-audit','teaching-rules'):sub.add_parser(key)
    q=sub.add_parser('concept-graph');q.add_argument('paper');q.add_argument('sense')
    q=sub.add_parser('story-map');q.add_argument('paper');q.add_argument('--build',action='store_true')
    sub.add_parser('projects',help='已授权公开的研究项目与成果')
    c=sub.add_parser('concepts',help='分页查找概念');c.add_argument('--q',default='');c.add_argument('--offset',type=int,default=0);c.add_argument('--limit',type=int,default=48)
    sub.add_parser("list")
    for k in ["status","validate","publish","page","submit","ask"]:
        q=sub.add_parser(k);q.add_argument("id")
        if k=="page":q.add_argument("number",type=int)
        if k=="submit":q.add_argument("json");q.add_argument("--revision",required=True)
        if k=="publish":q.add_argument("--revision")
    sub.add_parser("set-key",help="兼容旧版Windows问读密钥")
    codex=sub.add_parser('codex',help='内置Codex版本、登录或检查登录状态')
    codex.add_argument('command',choices=['version','login','status'])
    svc=sub.add_parser('service',help='启动、停止、检查或重启本机服务')
    svc.add_argument('command',choices=['start','stop','status','restart'])
    for op in ('search','terms'):
        q=sub.add_parser(op,help='检索非秘论文' if op=='search' else '术语别名与词义')
        q.add_argument('query');q.add_argument('--paper');q.add_argument('--limit',type=int,default=20)
    q=sub.add_parser('export',help='导出已出版的非秘论文，不覆盖同名文件')
    q.add_argument('id');q.add_argument('format',choices=['html','pptx']);q.add_argument('target')
    q=sub.add_parser('jobs',help='查看和控制正在运行的工作台任务')
    q.add_argument('command',choices=['list','start','resume','pause','result'],default='list',nargs='?')
    q.add_argument('papers',nargs='*')
    q.add_argument('--story-map',action='store_true');online=q.add_mutually_exclusive_group()
    online.add_argument('--mode',choices=('catalog','study','study_deck'))
    online.add_argument('--online',action='store_true',help=argparse.SUPPRESS)
    online.add_argument('--deep',action='store_true',help=argparse.SUPPRESS)
    for resource in ('sources','documents','collections','imports'):
        q=sub.add_parser(resource,help='查看已迁入资料的非秘元数据或任务摘要')
        q.add_argument('--start',type=int,default=0);q.add_argument('--count',type=int,default=30)
        if resource!='imports':
            q.add_argument('--paper');q.add_argument('--query',default='')
    q=sub.add_parser('explanations',help='按自然段或句段查现有释读、待补与复杂句')
    q.add_argument('id');q.add_argument('--anchor',default='');q.add_argument('--paragraph',default='')
    q.add_argument('--start',type=int,default=0);q.add_argument('--count',type=int,default=15)
    q.add_argument('--scope',choices=('all','missing','complex','review'),default='all')
    sub.add_parser('audit-explanations',help='检查释读覆盖、句法与引用').add_argument('id')
    for name,help_text in [('submit-explanations','按锚点增量写入完整释读数组'),('append-deck','首次向已出版精读稿追加分镜数组'),('publish-html','只出版HTML；既有课件须与分镜一致')]:
        q=sub.add_parser(name,help=help_text);q.add_argument('id')
        if name!='publish-html':q.add_argument('json')
        q.add_argument('--revision',required=True)
    sub.add_parser('paths',help='当前本机资料目录')
    sub.add_parser('openapi',help='输出OpenAPI 3.1描述，默认兼容v1').add_argument('--v2',action='store_true')
    sub.add_parser('models',help='查询指定已保存服务的上游模型列表；不指定时列出本机已配模型').add_argument('--provider')
    sub.add_parser('providers',help='列出配置名称和模型，不读取或显示明文Key')
    a=ap.parse_args()
    try:
        if a.op=='codex':
            import subprocess
            from .jobs import CLI
            args={'version':['--version'],'login':['login'],'status':['login','status']}[a.command]
            return subprocess.call([str(CLI),*args])
        if a.op=='service':
            import shelf_server as service
            if a.command=='restart':
                rc=service.main(['stop'])
                if rc:return rc
            return service.main(['start','--no-browser'] if a.command in ('start','restart') else [a.command])
        from . import storage,developer,providers,research,lessons
        if a.op in ("ask","set-key"):
            from . import bridge
            if a.op=="set-key":return bridge.set_key(bridge.key_path())
            p=core.archive(a.id)/"published/reader.html"
            if not p.is_file():raise ValueError("No published reader")
            return bridge.launch(bridge.key_path(),p)
        f={"import":lambda:core.ingest(a.pdf,a.id),"list":core.list_papers,"status":lambda:core.status(a.id),"validate":lambda:inspect(a.id),"page":lambda:core.page(a.id,a.number),"submit":lambda:core.submit(a.id,core.read(a.json),a.revision),"publish":lambda:core.publish(a.id,a.revision)}
        if a.op=='import':result=queue_import(a.pdf,a.id,a.mode,a.story_map)
        elif a.op=='story-map' and a.build:result=live('story-map',{'paper':a.paper,'action':'build'})
        elif a.op in ('folders','topics','experiments','storage-audit','teaching-rules','story-map','concept-graph'):result=developer.v2read(a.op,vars(a))
        elif a.op=='projects':result=developer.v2read('projects',{})
        elif a.op=='concepts':result=developer.v2read('concepts',vars(a))
        elif a.op in ('sources','documents','collections','imports'):
            result=research.documents(a.op,getattr(a,'paper',None),getattr(a,'query',''),a.start,a.count)
        elif a.op=='explanations':
            result=research.explanation_page(a.id,a.start,a.count,a.anchor,a.paragraph,a.scope)
        elif a.op=='audit-explanations':result=research.explanation_audit(a.id)
        elif a.op=='submit-explanations':result=research.submit_explanations(a.id,core.read(a.json),a.revision)
        elif a.op=='publish-html':result=research.html_release(a.id,a.revision)
        elif a.op=='append-deck':result=lessons.append_deck(a.id,a.revision,core.read(a.json))
        elif a.op=='jobs':
            if (a.online or a.deep) and a.command!='start':raise ValueError('--deep/--online仅适用于jobs start')
            if a.command=='list':result=live('jobs',{})
            elif a.command=='result':
                if len(a.papers)!=1:raise ValueError('请指定一篇论文ID')
                result=live('job-results',dict(paper=a.papers[0]))
            else:
                if not a.papers:raise ValueError('请指定论文ID')
                result=live('job-action',dict(action=a.command,papers=a.papers,story_map=a.story_map,mode=a.mode or ('deep' if a.deep else 'codex' if a.online else 'reuse')))
        elif a.op in ('search','terms'):
            result=developer.read_api(a.op,dict(q=a.query,paper=a.paper,limit=a.limit))
        elif a.op=='export':result=export(a.id,a.format,a.target)
        elif a.op=='paths':result=storage.status()
        elif a.op=='openapi':result=developer.schema_v2() if a.v2 else developer.schema()
        elif a.op=='models':result=providers.handle({'action':'models','id':a.provider}) if a.provider else developer.v2read('models',{})
        elif a.op=='providers':result=providers.handle({'action':'list'})
        else:result=f[a.op]()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return int(isinstance(result,dict) and (result.get("ok") is False or
            (a.op in ("publish","publish-html","append-deck") and result.get("published") is False)
            or a.op=='audit-explanations' and bool(result.get('errors'))))
    except Exception as e:
        print(f"{type(e).__name__}: {e}",file=sys.stderr);return 1

if __name__=="__main__":sys.exit(main())
