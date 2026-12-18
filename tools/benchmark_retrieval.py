"""Offline exact-retrieval benchmark with 60 distinct synthetic control stations.

This evaluates bilingual lookup, not recall of an external embedding model.
"""
from pathlib import Path
import math, statistics, tempfile
from fixture_public import isolated, pair


def main():
    with tempfile.TemporaryDirectory(prefix='ps-qa-search-') as tmp:
        root=isolated(Path(tmp));ids=pair(root)
        from paperstudio.lookup import search
        cases=[]
        for j,name in enumerate(('ridge','valley')):
            for i in range(30):
                query=f'{name}probe{i+1:02d}'
                cases.append((query,ids[j],'u'+str(i+6)))
        times=[];missed=[]
        for text,pid,anchor in cases:
            result=search(text,semantic=False,limit=5);times.append(result['ms'])
            if not any(row['paper']==pid and row['anchor']==anchor for row in result['items']):missed.append(text)
        for query,pid,anchor in [('RG-C-GRID',ids[0],'term-GRID'),('VL-S4',ids[1],'u3'),('RG-T1',ids[0],'t1')]:
            hit=search(query,semantic=False)['items'][0]
            assert (hit['paper'],hit['anchor'])==(pid,anchor),query
        print(dict(cases=len(times),hits=len(times)-len(missed),median_ms=statistics.median(times),
                   p95_ms=sorted(times)[math.ceil(.95*len(times))-1],engine='local text and locator codes'))
        assert len(times)==60 and not missed,missed

if __name__=='__main__':main()
