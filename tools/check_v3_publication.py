"""Exercise an original synthetic PDF, lazy page materialization and no-deck publication."""
from pathlib import Path
from tempfile import TemporaryDirectory
from fixture_public import isolated, edition

with TemporaryDirectory(prefix='ps-qa-publication-') as tmp:
    root=isolated(Path(tmp))
    from paperstudio import core, validation
    pid=edition(root,pages=1)
    folder=core.archive(pid)
    pub=folder/'published'
    assert (pub/'reader.html').exists() and not (pub/'course.pptx').exists()
    assert 'course.pptx' not in (core.DATA/'论文书架.html').read_text('utf8')
    assert core.digest(folder/'source.pdf')==core.digest(root/(pid+'.pdf'))
    assert not validation.inspect_outputs(pub,core.read(pub/'analysis.json'))
    print('PASS: lazy PDF and on-demand page; original checksum, standalone HTML without PowerPoint')
