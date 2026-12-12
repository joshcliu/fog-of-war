"""Freeze both private histories, three moves, and measured debits before branch outcomes."""
from datetime import datetime,timezone
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha

ID="sketch5-emergency-clock-returns-2026-11-15-v1"
BASE="results/local-emergency-clock-origins-2026-11-15-v1"
STUDY="results/sketch5-emergency-portfolio-2026-11-15-v1"
TEMPLATE="benchmarks/plans/sketch5-emergency-choice-returns-2026-11-15-v1.json"


def register():
    t=read(ROOT/TEMPLATE)
    p={k:t[k] for k in ("python","payload","nativePython","resources","rosterPlan","resourceProfile","branchWallSeconds","wallSeconds","maxSuffixPlies","gpus")}
    pins={k:v for k,v in t["hashes"].items() if k.startswith(("scripts/","benchmarks/correction_returns/","benchmarks/continuation_value/")) or k==p["rosterPlan"]}
    remote={k:v for k,v in t["remoteHashes"].items() if k.startswith(p["payload"]+"/") or "installation-manifest" in k}
    for f in ("benchmarks/emergency_portfolio/register_returns.py","benchmarks/emergency_portfolio/returns.py","scripts/remote_emergency_clock.py","scripts/learning/emergency_clock_worker.py"):
        pins[f]=sha(ROOT/f)
    p["runner"]="benchmarks/emergency_portfolio/returns.py"
    parent=read(ROOT/STUDY/"protocol.json")
    choices=read(ROOT/STUDY/"choices.json")
    audit=read(ROOT/STUDY/"independent-review.json")
    assert audit["passed"]
    for f in ("protocol.json","choices.json"):
        remote[STUDY+"/"+f]=sha(ROOT/STUDY/f)
    base=ROOT/BASE;base.mkdir(exist_ok=False)
    save(base/"diagnostic-eligibility.json",dict(passed=True,auditSha256=sha(ROOT/STUDY/"independent-review.json")))
    cases={};jobs=[]
    for i,(spec,row) in enumerate(zip(parent["cases"],choices,strict=True)):
        assert spec["id"]==row["id"]
        req=read(ROOT/spec["private"]);ply=len(req["observations"])-1
        frames=read(ROOT/spec["sourceReplay"])["frames"]
        remote[spec["sourceReplay"]]=sha(ROOT/spec["sourceReplay"])
        def elapsed(j):
            return frames[j]["clocks"][j%2]+2-frames[j+1]["clocks"][j%2]
        prefix=[dict(move=frames[j+1]["move"],elapsed=elapsed(j)) for j in range(ply)]
        b=base/spec["id"];save(b/"prefix.json",prefix)
        for seat,side in enumerate(("white","black")):
            save(b/(side+"-private.json"),dict(side=side,observations=[f[side] for f in frames[:ply+1]],
                 ownMoves={str(j):prefix[j]["move"] for j in range(seat,ply,2)},clock=frames[ply]["clocks"][seat]))
        arms=("cheap","portfolio","full")
        charges=[elapsed(ply)+row[a+"Seconds"] for a in arms]
        assert all(0<debit<frames[ply]["clocks"][ply%2] for debit in charges)
        c=dict(id=spec["id"],index=i,originGame=spec["originGame"],originSeed=spec["originSeed"],cohort=spec["cohort"],
               side=req["side"],ply=ply,actions=[row[a] for a in arms],charges=charges,commonSeconds=elapsed(ply))
        position(dict(discovery=BASE),c)
        cases[str(i)]=c
        for rep in range(2):
            for o,opp in enumerate(("release","misty-resolve")):
                for a in range(3):
                    jobs.append(dict(parent=i,repeat=rep,opponent=opp,action=a,seed=129310100+16*i+4*rep+2*o))
    for f in base.rglob("*.json"):pins[str(f.relative_to(ROOT))]=sha(f)
    random.Random(129310099).shuffle(jobs)
    for i,j in enumerate(jobs):j["index"]=i
    p.update(id=ID,output="results/"+ID,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
             design="All 24 registered crises, including unchanged actions. Charge the recorded incident move time (common triggering and protocol cost) plus each independently measured policy time, then apply normal 180+2 accounting. Force the selected move once. Continue using frozen actors with normal search against release and Resolve, two matched seed repeats per opponent. Audit every ply, endpoint, clock and matched private receipt. Require all 288 terminal outcomes and a positive lower 95% game-family bootstrap gain over both controls against both opponents before any from-opening strength experiment. Conditioning on having reached a first crisis estimates performance only there. Subsequent moves use the frozen engine. Qualify restored actors with the existing parity test. Stage failures stop and are preserved.",
             discovery=BASE,cases=cases,jobs=jobs,hashes=pins,remoteHashes=remote)
    save(ROOT/"benchmarks/plans"/(ID+".json"),p)
    print(ID,len(jobs))


if __name__=="__main__":
    with compute_slot("register three clock-charged emergency controls"):register()
