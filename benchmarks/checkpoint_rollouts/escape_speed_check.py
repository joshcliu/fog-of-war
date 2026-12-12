"""Check every response vector and time the same fixed workload in alternating order."""
from pathlib import Path
import json
import platform
import random
import statistics
import sys
import time
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,fow_moves,observation
from benchmarks.checkpoint_rollouts import escape_policy as original
from benchmarks.checkpoint_rollouts import escape_fast as fast
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    cases=read(ROOT/"results/local-king-escape-2026-11-14-rc1/choices.json")
    origins=read(ROOT/"results/local-survival-archive-expansion-2026-11-14-v1/parents.json")
    positions=[]
    ref=original.responses
    tested=0
    for fen in ("4k3/8/8/8/8/8/4r3/4K3 b - - 100 50","4k3/8/8/8/8/8/8/4K3 b - - 100 50",
                "8/8/8/8/8/8/8/4K3 b - - 0 50","4k3/8/8/8/8/8/8/4K3 b - - 2 50"):
        b=FowBoard(fen)
        t=original.points(b,True)
        assert fast.horizon(b,True)==(1. if t is None else t)
    for choice,case in zip(cases,origins,strict=True):
        base=("sketch5-recovery-confirmation-2026-11-13-v1" if case["opponent"]=="streaming-recovery"
              else "sketch5-private-openings-2026-11-14-v1")
        d=ROOT/"results"/base/case["game"]/"game"
        trace,=[p for p in d.glob("*.jsonl") if sha(p)==case["traceSha"]]
        r,=[v for v in map(json.loads,trace.read_text().splitlines()) if v["ply"]==case["ply"]]
        view=case["privateHistory"]["observations"][-1]
        side=case["side"]=="white"
        roots=sorted(set(r["roots"]))
        start=FowBoard(roots[0])
        menu={m.uci() for m in fow_moves(start)}
        assert observation(start,side)==view
        args=r,view,menu,side,case["seed"],float("inf")
        positions.append((args,choice["note"]))
        rng=random.Random(f"{case['seed']}/{r['digest']}/{r['ply']}/escape1")
        for fen in rng.sample(roots,min(8,len(roots))):
            b=FowBoard(fen)
            if observation(b,side)!=view or {m.uci() for m in fow_moves(b)}!=menu:
                continue
            for m in (r["move"],choice["note"]["alternative"]):
                assert ref(b,m,float("inf"))==fast.responses(b,m,float("inf"))
                tested+=1
    times={"original":[],"fast":[]}
    for block in range(3):
        for name in (("original","fast") if block%2==0 else ("fast","original")):
            with patch.object(original,"responses",ref if name=="original" else fast.responses):
                for args,expected in positions:
                    t=time.perf_counter()
                    note=original.compare(*args)
                    times[name].append(time.perf_counter()-t)
                    assert note==expected
    stats={n:dict(median=statistics.median(t),p95=sorted(t)[int(.95*(len(t)-1))],calls=len(t),
                  fit15ms=sum(v<=.015 for v in t),fit25ms=sum(v<=.025 for v in t),fit50ms=sum(v<=.05 for v in t))
           for n,t in times.items()}
    gain=stats["original"]["median"]/stats["fast"]["median"]
    save(ROOT/"results/local-escape-leaf-speed-foundation.json",dict(equivalentActionWorldTrees=tested,
          cases=len(positions),timings=stats,medianSpeedup=gain,architecture=platform.machine(),sourceSha=sha(Path(fast.__file__)),
          passed=gain>=1.5))
    print(tested,stats,gain)


if __name__=="__main__":
    with compute_slot("exact horizon payoff and paired fixed-work latency"):
        main()
