"""Freeze the qualified table and a fresh matched three-arm schedule."""
from datetime import datetime,timezone
from pathlib import Path
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha

def register():
    oldpath=ROOT/"benchmarks/plans/sketch5-elite-opening-games-2026-11-16-v1.json"
    old=read(oldpath)
    task="sketch5-observable-openings-2026-11-18-v1"
    src=ROOT/"benchmarks/private_openings/observability_design.json"
    source=ROOT/"results"/read(src)["id"]
    review=read(source/"review.json");seal=read(source/"seal.json")
    assert review["passed"] and review["seal"]==sha(source/"seal.json")
    tables={name:str((source/file).relative_to(ROOT)) for name,file in
            [("information","player.json"),("reference","reference.json")]}
    assert sha(ROOT/tables["information"])==seal["player"] and sha(ROOT/tables["reference"])==seal["reference"]
    seed=876432800
    runner="benchmarks/private_openings/observability_games.py"
    extra=[runner,str(Path(__file__).relative_to(ROOT)),str(src.relative_to(ROOT)),*tables.values(),
           str(oldpath.relative_to(ROOT)),str((source/"seal.json").relative_to(ROOT)),str((source/"review.json").relative_to(ROOT))]
    hashes={k:sha(ROOT/k) for k in [*old["hashes"],*extra]}
    games=[]
    for stage,pairs,base in (("safety",1,seed),("screen",12,seed+1000)):
        for oi,op in enumerate(("release","misty-resolve")):
            for pair in range(pairs):
                for white in (True,False):
                    arms=("information","reference","native") if stage=="screen" else ("information","reference")
                    for arm in arms:
                        s=base+100*oi+pair; color="white" if white else "black"
                        games.append(dict(id=f"{stage}-{arm}-{op}-{s}-{color}",arm=arm,
                            model="native" if arm=="native" else "opening",opponent=op,pair=pair,seed=s,stage=stage,white=white))
    assert len(games)==152 and len({g["id"] for g in games})==len(games)
    seeds={g["seed"] for g in games}
    for p in (ROOT/"benchmarks/plans").glob("*.json"):
        if str(seed)[:5] not in p.read_text():continue
        data=read(p)
        if isinstance(data,dict):
            for key in ("games","jobs"):
                rows=data.get(key,[])
                if isinstance(rows,list):
                    assert not any(isinstance(r,dict) and r.get("seed") in seeds for r in rows), p
    random.Random(seed).shuffle(games)
    plan={k:old[k] for k in ("python","nativePython","payload","rosterPlan","remoteHashes","clocks")}
    plan.update(id=task,runner=runner,output="results/"+task,parentProtocol=str(oldpath.relative_to(ROOT)),
                design=str(src.relative_to(ROOT)),status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
                resources={"maximumWorkers":24},seed=seed,games=games,tables=tables,hashes=hashes,
                gates=read(src)["games"],timeouts="Register internal deadline fallbacks separately. Audit game clocks, every applied suggestion, player isolation, source and process starts. Any forfeited or failed game stops admissions and drains running games. An internal error prevents confirmation; all ordinary clock-compliant emergency decisions are counted. Early mechanism estimates include terminal rewards and held-out model assumptions. No mid-batch changes.")
    save(ROOT/"benchmarks/plans"/(task+".json"),plan)
    print(task,len(games))
if __name__=="__main__":register()
