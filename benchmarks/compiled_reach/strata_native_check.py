"""Differentially test king-square masks on authentic private roots, for both sides."""
from pathlib import Path
import json
import random
import sys
import time

src,fixture=map(Path,sys.argv[1:])
sys.path.insert(0,str(src))
from fow_chess import root_strata, strata_native
from strata_qualification import checks
from types import SimpleNamespace

points=[json.loads(s) for s in fixture.read_text().splitlines()]
fens=list(dict.fromkeys(f for r in points for f in r["roots"]))[:2048]
assert len(fens)>=512
start=time.monotonic()
for side in (True,False):
    actual=strata_native.batch(fens,side)
    assert actual==[root_strata.features(f,side) for f in fens]
report=checks(root_strata)
class Pool:
    size=len(fens)
    def sample_root_fens(self,*,n,rng):
        return [fens[i] for i in rng.sample(range(self.size),n)]
pool=Pool()
rng=random.Random(631117)
turn=SimpleNamespace(search_deadline=time.monotonic()+.45)
ordinary=pool.sample_root_fens(n=128,rng=random.Random(631117))
assert root_strata.sample(pool,128,rng,True,turn)==ordinary and turn.root_strata["mode"]=="reserve"
print(json.dumps(dict(**report,positions=len(fens),bothColors=True,matchedShortClock=True)))
