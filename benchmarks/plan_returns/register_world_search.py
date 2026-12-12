"""Seal the hybrid and both controls after the private-history qualification."""
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def register():
    previous=read(ROOT/"benchmarks/plans/sketch5-apprentice-native-games-2026-11-16-v1.json")
    ancestor=read(ROOT/"benchmarks/plans/sketch5-elite-opening-games-2026-11-16-v1.json")
    design="benchmarks/plans/apprentice-world-search-2026-11-16-v1.json"
    local="results/local-apprentice-world-search-2026-11-16-v1/qualification.json"
    spec,qualified=read(ROOT/design),read(ROOT/local)
    assert qualified["passed"] and qualified["plan"]==sha(ROOT/design)
    assert qualified["checkpoint"]==spec["sha256"]==sha(ROOT/spec["weights"])
    assert all(sha(ROOT/k)==h for k,h in qualified["code"].items())
    run="benchmarks/plan_returns/world_search_games.py"
    files=set(k for k in ancestor["hashes"] if k.startswith(("research/","benchmarks/","scripts/","vendor/")))
    files.update(k for k in previous["hashes"] if k.startswith(("research/","benchmarks/","scripts/","vendor/")))
    files.update([*qualified["code"],design,local,run,"research/observation_planner.py",
                  "benchmarks/plan_returns/world_search_qualify.py",str(Path(__file__).resolve().relative_to(ROOT))])
    name="sketch5-apprentice-world-search-2026-11-16-v1"
    p={k:previous[k] for k in ("python","nativePython","payload","rosterPlan")}
    p.update(id=name,design=design,registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+name,
             resources=dict(maximumWorkers=32),runner=run,weights=spec["weights"],
             hashes={k:sha(ROOT/k) for k in sorted(files)},remoteHashes=ancestor["remoteHashes"].copy())
    p["remoteHashes"][spec["weights"]]=spec["sha256"]
    games=[]
    for i in range(spec["pairs"]):
        for name in spec["arms"]:
            for opponent in spec["opponents"]:
                for white in (True,False):
                    seed=spec["seedBase"]+i
                    games.append(dict(id=f"{name}-vs-{opponent}-{seed}-"+("white" if white else "black"),
                                      model=name,opponent=opponent,pair=i,seed=seed,white=white))
    pilots=(games[0],games[3])
    assert pilots[0]["white"] and not pilots[1]["white"] and pilots[0]["opponent"]!=pilots[1]["opponent"]
    p["games"]=[*pilots,*[g for g in games if g not in pilots]]
    assert len({g["id"] for g in p["games"]})==144
    save(ROOT/"benchmarks/plans"/(p["id"]+".json"),p)


if __name__=="__main__":
    with compute_slot("seal hybrid full-game screen and matched controls"):
        register()
