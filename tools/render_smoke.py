"""Exercise the actual PowerPoint/HTML path using two sections of a real article."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from lxml import html

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from paperstudio.render import build


def main(folder):
    p={
        "id":"renderer-check","title":"Co-registration and bias corrections of satellite elevation data sets for quantifying glacier thickness change",
        "title_zh":"卫星高程数据配准与偏差校正","authors":"C. Nuth and A. Kääb","year":"2011","doi":"10.5194/tc-5-271-2011","license":"CC BY 3.0","language":"en",
        "overview":{"lead":"把不同时期的高程数据放在同一空间基准下，再解释冰川表面高程差。","limit":"校正依赖稳定地形。","metrics":[]},
        "sections":[{"id":"s1","title":"摘要节选","en":"Abstract"}],
        "units":[{"id":"u4","section":"s1","page":1,"en":"There are an increasing number of digital elevation models (DEMs) available worldwide for deriving elevation differences over time, including vertical changes on glaciers.","zh":"全球可用于提取不同时期高程差的数字高程模型日益增多，也可用于测量冰川表面的垂直变化。","refs":[],"note":"高程差可能同时含有地表变化和几何偏移。","focus_en":["elevation differences over time"],"focus_zh":["不同时期高程差"]}],
        "assets":[],"references":[],"relations":[],"concepts":[],"slides":[
          {"id":"p1","module":"目标","title":"比较两期地表高程","lead":"地表高程差反映两次观测之间的差异。","notes":"不同时期的DEM应先配准，再计算差分。","body":["对齐同一地面位置"],"equation":"Δh = h₂ − h₁","symbols":"h₁、h₂：两期地表高程，单位米。","steps":["在统一基准上计算差值"],"anchors":["u4"]},
          {"id":"p2","module":"限制","title":"稳定地形提供参照","lead":"垂直变化和系统偏移不能混为一谈。","notes":"几何偏移会进入高程差。","body":["在稳定地形检查偏差，再解释冰川区的差值。"],"steps":[],"anchors":["u4"]}]}
    root=Path(folder)
    stats=build(p,root,root)
    h=html.fromstring((root/"reader.html").read_bytes().decode("utf8"))
    assert h.get_element_by_id("u4") is not None
    c=json.loads(h.get_element_by_id("forty-course-data").text)
    assert len(c["slides"])==2 and len(c["slides"][0]["frames"])==2
    assert c["slides"][0]["frames"][0]!=c["slides"][0]["frames"][1]
    with ZipFile(root/"course.pptx") as z:
        assert b":oMath" in z.read("ppt/slides/slide1.xml")
        assert len([n for n in z.namelist() if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml")])==2
    print(stats)


if __name__=="__main__":
    if len(sys.argv)>1:main(sys.argv[1])
    else:
        with tempfile.TemporaryDirectory() as d:main(d)
