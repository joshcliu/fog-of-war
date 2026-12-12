"""Verify world inclusion, king quotas and the bounded fallbacks of the exact packaged policy."""
from collections import Counter
import json
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.private_danger.build_balanced import build,OUT
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import save, sha


def check():
    digest=build()
    sys.path.insert(0,str(OUT))
    from balanced_roots import choose, select_indices
    distributions=0
    boards=0
    for n in range(64,257,32):
        step=n//32
        for k in range(1,65):
            squares=random.Random(n*64+k).choices(range(k),k=n)
            support=Counter(squares)
            inclusions=Counter()
            for offset in range(step):
                ix=select_indices(squares,32,offset)
                assert len(ix)==len(set(ix))==32
                inclusions.update(ix)
                subset=Counter(squares[i] for i in ix)
                assert all(abs(subset[s]-c/step)<1 for s,c in support.items())
            assert set(inclusions)==set(range(n)) and set(inclusions.values())=={1}
            distributions+=1
            boards+=n
    fen="4k3/8/8/8/8/8/8/4K3 w - - 0 1"
    fens=[fen]*32
    snap=SimpleNamespace(endpoint=12,digest="test")
    def validate(value):
        assert value is snap
    enum=SimpleNamespace(size=64,snapshot=snap,validate=validate,sample_root_fens=lambda n,rng:[fen]*n)
    engine=SimpleNamespace(perspective=True,enumerator=enum)
    turn=SimpleNamespace(search_deadline=time.monotonic()+5,endpoint=12,digest="test")
    runtime=SimpleNamespace(CURRENT=turn)
    assert choose(engine,runtime,fens,32) is fens and turn.king_balance["reason"]=="one king square"
    turn.search_deadline=time.monotonic()
    assert choose(engine,runtime,fens,32) is fens and turn.king_balance["reason"]=="reserve"
    enum.size=33
    assert choose(engine,runtime,fens,32) is fens
    from unittest.mock import patch
    import balanced_roots
    enum.size=256
    def diverse(n,rng):
        return [fen if x%2 else fen.replace("4k3","k7") for x in range(n)]
    enum.sample_root_fens=diverse
    turn.search_deadline=5.
    with patch.object(balanced_roots.time,"monotonic",side_effect=[0.,.020]):
        assert choose(engine,runtime,fens,32) is fens and turn.king_balance["reason"]=="sampling deadline"
    turn.search_deadline=time.monotonic()+5.
    selected=choose(engine,runtime,fens,32)
    assert turn.king_balance["applied"] and Counter(selected)=={fen:16,fen.replace("4k3","k7"):16}
    with zipfile.ZipFile(OUT) as archive:
        for n in ("balanced_roots.py","private_king_census.py","launch.py","correctness/source/src/fow_chess/engine_v2.py","benchmarks/misty_deadline_contract/adapter.py"):
            compile(archive.read(n),n,"exec")
    return dict(archiveSha256=digest,offsetDistributions=distributions,worldInclusions=boards,selectedEachDraw=32,
                fallbackCases=["one king square","short reserve","small belief","elapsed deadline"],passed=True)


if __name__=="__main__":
    with compute_slot("qualify the packaged equal-inclusion root sampler"):
        report=check()
        save(ROOT/"results/private-balanced-roots-rc1-contract.json",report)
        print(json.dumps(report))
