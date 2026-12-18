"""Exercise concurrency, validation failures and guarded publication in a disposable archive."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fixture_public import isolated, edition

def main():
    with tempfile.TemporaryDirectory(prefix='ps-qa-storage-') as work:
        root=isolated(Path(work))
        from paperstudio import core, validation
        pid=edition(root,publish=False);fake=core.archive(pid)
        st=core.status(pid)
        assert core.ingest(root/(pid+".pdf"))["reused"]
        original_json=core.read(fake/"paper.json")
        assert validation.inspect(st["id"])["ok"]
        unit={**original_json["units"][0],"zh":""}
        new=core.submit(st["id"],{"units":[unit]},st["revision"])
        assert new["revision"]!=st["revision"]
        try:core.submit(st["id"],{"units":[unit]},st["revision"])
        except ValueError as e:assert "Revision" in str(e)
        else:raise AssertionError("Stale writer accepted")
        pub=fake/"published";pub.mkdir();(pub/"reader.html").write_text("unchanged",encoding="utf-8")
        rep=core.publish(st["id"]);assert not rep["published"] and "u0.zh: missing" in rep["errors"]
        test={**original_json,"checks":[{"id":"invalid-figure","sources":["t1"],"values":["99999.98765%"]}]}
        core.save(fake/"paper.json",test);assert not validation.inspect(st["id"])["ok"]
        core.save(fake/"paper.json",original_json)
        with patch("paperstudio.render.build",side_effect=RuntimeError("deliberate test render failure")):
            try:core.publish(st["id"])
            except RuntimeError as e:assert str(e)=="deliberate test render failure"
            else:raise AssertionError("Did not reject failed render")
        assert (pub/"reader.html").read_text()=="unchanged"
        for unk in ["../other","C:\\Windows","con"]:
            try:core.archive(unk,False)
            except ValueError:pass
            else:raise AssertionError(unk)
        for unk in ["../source.pdf","C:\\Windows\\a.pdf","a:stream"]:
            try:core.bounded(fake,unk)
            except ValueError:pass
            else:raise AssertionError(unk)
    print("PASS: real PDF dedup, optimistic revision, missing translation, wrong numeric evidence, failed render leaves prior release, archive boundaries")
if __name__=="__main__":main()
