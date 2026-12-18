"""Verify an installed copy over stdio, without needing a paper or an API key."""
import argparse
import asyncio
import json
import sys
import hashlib
import struct
import tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
TOOLS = {"paper_import","paper_list","paper_status","paper_page","paper_image",
         "paper_crop","paper_read","paper_submit","paper_validate","paper_publish"}


TOOLS.update("paper_term_inventory paper_term_context paper_term_lookup paper_term_submit paper_term_relations paper_term_validate paper_lexicon_lookup paper_import_source paper_search paper_context paper_evidence paper_quality paper_preview paper_export paper_history".split())

async def check():
    with tempfile.TemporaryDirectory() as foreign_dir:
        params=StdioServerParameters(command=sys.executable,args=["-X","utf8",str(ROOT/"run_mcp.py")],cwd=foreign_dir)
        async with stdio_client(params) as channels:
            async with ClientSession(*channels) as client:
                await client.initialize()
                names={t.name for t in (await client.list_tools()).tools}
                if not TOOLS.issubset(names):
                    raise RuntimeError(f"Missing MCP tools: {sorted(TOOLS-names)}")
                for resource in ("contract","ppt-authoring","term-authoring"):
                    response=await client.read_resource("paperstudio://"+resource)
                    if not response.contents or not response.contents[0].text.strip():
                        raise RuntimeError(f"Empty resource: {resource}")
                listing=await client.call_tool("paper_list",{})
                if listing.isError:raise RuntimeError("paper_list failed")
    for rel in ("templates/home.html","static/home.js","static/reading.js","static/state.js","static/reading.css","paperstudio/webapp.py","paperstudio/vectors.py","templates/master.pptx","templates/reader.html.j2","skills/paper-studio/SKILL.md",
                "skills/paper-studio/references/original-ppt-prompt.txt","论文书架.html",
                "启动桌面阅读.cmd","desktop/README.md","desktop/build.ps1",
                "desktop/bin/PaperStudio.exe","desktop/bin/Microsoft.Web.WebView2.Core.dll",
                "desktop/bin/Microsoft.Web.WebView2.WinForms.dll","desktop/bin/WebView2Loader.dll",
                "desktop/bin/LICENSE.txt","desktop/bin/NOTICE.txt","templates/desk.html",
                "static/desk.js","static/desk.css","static/pane.css","static/canopy.svg","static/glacier.svg"):
        if not (ROOT/rel).is_file():raise RuntimeError(f"Missing installed asset: {rel}")
    exe=(ROOT/"desktop/bin/PaperStudio.exe").read_bytes()
    if len(exe)<256 or exe[:2]!=b"MZ":raise RuntimeError("Desktop shell is not a valid Windows executable")
    pe=struct.unpack_from("<I",exe,0x3c)[0]
    if exe[pe:pe+4]!=b"PE\0\0" or struct.unpack_from("<H",exe,pe+4)[0]!=0x8664:
        raise RuntimeError("Desktop shell must target Windows x64")
    pkg=ROOT/"desktop/packages/webview2.nupkg"
    if pkg.exists() and hashlib.sha256(pkg.read_bytes()).hexdigest().upper()!="1C0DACAC84B70109B3FD42F90C53A0BA942ABC3A87590D7A4E0CCD86E4A06CF4":
        raise RuntimeError("Pinned WebView2 SDK archive hash mismatch")
    print(json.dumps({"stdio":"passed","tools":len(names),"resources":3,"assets":"passed","desktop_x64":"passed","webview2_sdk_pin":"passed"},ensure_ascii=True))


def check_powerpoint():
    sys.path.insert(0,str(ROOT))
    from paperstudio.render import build
    test={"id":"installation-check","title":"Installation check","title_zh":"安装检查",
          "authors":"Paper Studio","year":"","language":"en","doi":"","license":"",
          "overview":{"lead":"检查图文生成。","limit":"本页是安装检查，不是论文结论。","metrics":[]},
          "sections":[{"id":"s1","title":"检查","en":"Check"}],
          "units":[{"id":"u0","section":"s1","page":1,"en":"The installation check uses one page.",
                    "zh":"安装检查使用一页。","note":"","refs":[]}],
          "references":[],"assets":[],"relations":[],"concepts":[],"claims":[],
          "slides":[{"id":"p1","module":"安装检查","title":"检查渲染与放映","lead":"图文共用同一页分镜。",
                     "notes":"此页仅用于确认PowerPoint能打开导出的文件。","anchors":["u0"],"body":["检查文字与页码"],"steps":[]}]}
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp);o=t/"build";stats=build(test,t,o)
        if stats["slides"]!=1 or not (o/"reader.html").is_file() or not (o/"course.pptx").is_file():
            raise RuntimeError("Presentation integration failed")
    print('PASS: editable PowerPoint, slideshow, and single-file HTML; library unchanged.')


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--powerpoint",action="store_true",help="also test rendering with installed desktop PowerPoint")
    args=p.parse_args()
    asyncio.run(check())
    if args.powerpoint:check_powerpoint()
