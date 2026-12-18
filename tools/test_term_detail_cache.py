"""Non-destructive regression checks for exact-sense explanation reuse."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paperstudio import core, workspace as w
from paperstudio.lookup import passages, term_detail_lookup, term_detail_store
from paperstudio.terms import exact_lookup


def paper_record(pid, canonical_id):
    return {
        "id": pid,
        "short_code": pid.replace("paper-", "").upper(),
        "title": "Test paper",
        "title_zh": "测试论文",
        "authors": "Author",
        "year": "2025",
        "doi": "",
        "overview": {"lead": "", "limit": ""},
        "sections": [{"id": "s1", "title": "Testing"}],
        "terms": [{
            "id": "UA",
            "concept_id": canonical_id,
            "name": "用户精度",
            "en": "User's Accuracy",
            "aliases": ["UA", "地图精度"],
            "brief": "地图所标类别中实际正确的比例。",
            "formula": {"expression": "UA=TP/(TP+FP)", "variables": [
                {"symbol": "TP", "meaning": "正确归入目标类别的样本数", "unit": "样本"},
                {"symbol": "FP", "meaning": "错误归入目标类别的样本数", "unit": "样本"},
            ]},
            "derivation": [{
                "equation": "UA=TP/(TP+FP)",
                "reason": "用户精度的分母是地图标为目标类的全部样本。",
                "origin": "领域定义",
                "sources": ["u1"],
            }],
            "sources": ["u1"],
            "anchors": ["u1"],
            "usage": {"u1": "衡量地图标签可靠性。"},
        }],
        "units": [{"id": "u1", "section": "s1", "page": 1,
                    "en": "User accuracy measures map reliability.",
                   "zh": "用户精度衡量地图标签可靠性。"}],
        "assets": [],
        "slides": [],
        "references": [],
        "claims": [],
    }


def main():
    old_root, old_lib, old_home = core.ROOT, core.LIB, w.HOME
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            core.ROOT, core.LIB, w.HOME = root, root / "library", root / "workspace"
            pid = "paper-alpha"
            folder = core.LIB / pid
            folder.mkdir(parents=True)
            paper = paper_record(pid, "metrics:user-accuracy")
            (folder / "paper.json").write_text(json.dumps(paper, ensure_ascii=False), encoding="utf-8")

            compact = exact_lookup(paper, "UA", "u1")
            assert compact["items"][0]["canonical_id"] == "metrics:user-accuracy"
            assert "details" not in compact["items"][0]
            full = exact_lookup(paper, "地图精度", "u1", details=True)
            assert full["items"][0]["usage"]["u1"] == "衡量地图标签可靠性。"
            assert full["items"][0]["details"]["derivation"][0]["sources"] == ["u1"]
            indexed_term = next(row for row in passages(paper) if row[0] == "term-UA")
            assert "TP+FP" in indexed_term[4] and "用户精度的分母" in indexed_term[4]

            saved = term_detail_store(
                pid, "UA", "专业定义、统计分母与适用范围。",
                [{"type": "paper", "id": "u1"}], "test-model",
            )
            assert saved["cached"]
            loaded = term_detail_lookup("metrics:user-accuracy", pid)
            assert loaded["cached"] and loaded["detail"]["text"] == "专业定义、统计分母与适用范围。"
            assert loaded["detail"]["evidence"] == [{"type": "paper", "id": "u1"}]
            assert term_detail_lookup("metrics:user-accuracy")["cached"]

            (folder / "ingestion.json").write_text("{}", encoding="utf-8")
            w.flags(pid, True)
            try:
                term_detail_lookup("metrics:user-accuracy", pid)
            except PermissionError:
                pass
            else:
                raise AssertionError("restricted paper read was not rejected")

            other = paper_record("paper-beta", "statistics:user-accuracy")
            other_dir = core.LIB / "paper-beta"
            other_dir.mkdir()
            (other_dir / "paper.json").write_text(json.dumps(other, ensure_ascii=False), encoding="utf-8")
            assert not term_detail_lookup("statistics:user-accuracy", "paper-beta")["cached"]
            assert not term_detail_lookup("metrics:user-accuracy")["cached"]
        print("term detail cache checks passed")
    finally:
        core.ROOT, core.LIB, w.HOME = old_root, old_lib, old_home


if __name__ == "__main__":
    main()
