"""Fresh families for the deployable fork; keep all failed prototype receipts."""
from pathlib import Path
from datetime import datetime,timezone
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,sha,save

def main():
    former="benchmarks/plans/sketch5-second-opinion-2026-11-14-v1.json"
    p=read(ROOT/former)
    groups=[("complete-small-pool-2026-11-14-rc1",["auxiliary","misty-opening"]),
            ("before-fog-opening-2026-11-14-rc1",["release","auxiliary"]),
            ("promotion-edge-origins-2026-11-14-rc1",["auxiliary","misty-resolve"])]
    cases=[]
    for source,opponents in groups:
        for opponent in opponents:
            homes=sorted((ROOT/"results"/("sketch5-"+source)).glob(f"population-{opponent}-*-white"))
            assert len(homes)>=8
            for j,home in enumerate(homes[:8]):
                side=("white","black")[j%2]
                folder=home.with_name(home.name[:-5]+side)/"game"
                cases.append(dict(folder=str(folder.relative_to(ROOT)),side=side,opponent=opponent,
                                  seed=117500001+len(cases),trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json")))
    assert len(cases)==48 and not {c["folder"] for c in cases}.intersection(c["folder"] for c in p["cases"])
    name="sketch5-second-opinion-checkpoint-2026-11-14-v1"
    p.update(id=name,output="results/"+name,runner="benchmarks/second_opinion/study2.py",cases=cases,wireSeed=117490001,
             registeredAt=datetime.now(timezone.utc).isoformat(),prototype="24 cold Stockfish startup timeouts, one empty restored ledger; keep all failures. No family or seed repeats.",
             design="Identical equal-weight private value/king-risk rule. Actual bundled live controller owns a single belief and private history, two sequential independent solvers, clears prior advisory root IDs, and preserves actual chosen action. Advisor requires completed current belief of 65..12000 worlds, ply >=16 and >45 seconds on the clock. Activate only if the full remaining time exceeds primary elapsed by 250ms. Reserve 120ms at cutoff. No hidden board input. Budget is shared from before the primary. Two real arena-protocol smoke tests followed by private replay stress; this is a candidate package only.",
             gate=p["gate"].replace("117300001","117700001"),resources={**p["resources"],"maximumWorkers":32})
    pins=p["hashes"]
    for f in ["benchmarks/continual_search/startup_admission.py","benchmarks/checkpoint_rollouts/build.py",former,
              *[str(path.relative_to(ROOT)) for path in Path(__file__).resolve().parent.glob("*.py")]]:
        pins[f]=sha(ROOT/f)
    save(ROOT/"benchmarks/plans"/(name+".json"),p)

if __name__=="__main__":
    main()
