"""Rebuild reader HTML while preserving the published PPT files and rasterizations."""
import os,sys,tempfile,json,shutil,hashlib,uuid
from pathlib import Path
from lxml import html
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from paperstudio import core,render,workspace,validation
def refresh(pid):
    p=core.archive(pid);pub=p/'published'
    with core.lock(p):
        if core.digest(pub/'analysis.json')!=core.digest(p/'paper.json'):raise ValueError('未发布的源稿有修改，无法仅更新阅读器')
        d=core.read(pub/'analysis.json')
        with tempfile.TemporaryDirectory(dir=p,prefix='.refresh-') as name:
            tmp=Path(name)
            doc=html.parse(str(pub/'reader.html'),parser=html.HTMLParser(encoding='utf-8',huge_tree=True))
            course=json.loads(doc.xpath('//*[@id="forty-course-data"]/text()')[0])
            render.build(d,p,tmp,course)
            shutil.copyfile(pub/'course.pptx',tmp/'course.pptx')
            issues=validation.inspect_outputs(tmp,d)
            if issues:raise ValueError(issues)
            shutil.copytree(tmp/'media',pub/'media',dirs_exist_ok=True)
            workspace.permitted(pid)
            for x in ['reader.html','online.html']:os.replace(tmp/x,pub/x)
            print(pid, 'HTML refreshed',flush=True)
if __name__=='__main__':
    for pid in sys.argv[1:]:refresh(pid)
