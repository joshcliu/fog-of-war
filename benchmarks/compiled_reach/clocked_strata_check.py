"""Exercise both the compressed and ordinary draw at actual low and normal allowances."""
import json
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace

src,arm,fixture=sys.argv[1:]
sys.path.insert(0,src)
from fow_chess import root_strata, strata_native

fens=list(dict.fromkeys(f for row in Path(fixture).read_text().splitlines() for f in json.loads(row)["roots"]))[:2048]
assert len(fens)>=1024
for side in (True,False):
    assert strata_native.batch(fens,side)==[root_strata.features(f,side) for f in fens]
class Pool:
    size=len(fens)
    snapshot=object()
    def validate(self,s):
        assert s is self.snapshot
    def get_by_index(self,indices):
        return [fens[i] for i in indices]
    def sample_root_fens(self,*,n,rng):
        return self.get_by_index(rng.sample(range(self.size),min(n,self.size)))
pool=Pool()
pool.native=pool
for size,seconds in [(1,.45),(32,.45),(70,.45),(1024,.45),(1024,4.)]:
    pool.size=size
    k=min(size,32 if seconds<1 else 128)
    turn=SimpleNamespace(search_deadline=time.monotonic()+seconds)
    rng=random.Random(6311401)
    baseline=random.Random(6311401)
    ordinary=pool.sample_root_fens(n=k,rng=baseline)
    roots=root_strata.sample(pool,128,rng,True,turn)
    assert len(roots)==len(set(roots))==k and rng.getstate()==baseline.getstate()
    if arm=="release" or seconds<1:assert roots==ordinary
    else:assert turn.root_strata["mode"]=="stratified"
print(json.dumps(dict(matchedBudgets=5,nativeBoards=len(fens),kingMasksBothColors=True,arm=arm)))
