"""Keep all qualifying private histories, including false positives from the referee audit."""
from datetime import datetime,timezone
from pathlib import Path
import json
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha

DIAGNOSTIC="results/local-hidden-defenses-2026-11-14-v1"
INPUT="results/local-hidden-defense-origins-2026-11-14-v1"
NAME="sketch5-hidden-defense-returns-2026-11-14-v1"
TEMPLATE="benchmarks/plans/sketch5-king-information-returns-2026-11-14-v1.json"


def run():
    assert read(ROOT/DIAGNOSTIC/"result.json")["passed"]
    choices=read(ROOT/DIAGNOSTIC/"private.json")
    protocol=read(ROOT/DIAGNOSTIC/"protocol.json")
    old=read(ROOT/TEMPLATE)
    plan={k:old[k] for k in ("payload","rosterPlan","nativePython","python","maxSuffixPlies","branchWallSeconds","wallSeconds","resourceProfile","gpus","runner")}
    hashes={k:v for k,v in old["hashes"].items() if k.endswith(".py") or k==plan["rosterPlan"]}
    for name in (TEMPLATE,DIAGNOSTIC+"/private.json",DIAGNOSTIC+"/result.json",DIAGNOSTIC+"/protocol.json",
                 "benchmarks/position_leverage/register_returns.py","benchmarks/position_leverage/mixture_review.py"):
        hashes[name]=sha(ROOT/name)
    remote={k:v for k,v in old["remoteHashes"].items() if k.startswith(plan["payload"]+"/") or "installation-manifest" in k}
    cases={};jobs=[]
    for source in protocol["sources"]:
        roster=read(ROOT/source)
        for chosen in choices[roster["id"]]:
            side=chosen["side"]
            ply=chosen["ply"]
            game=chosen["game"]
            directory=ROOT/roster["output"]/game/"game"
            for name in ("replay.json","candidate.jsonl","audit.json"):
                file=str((directory/name).relative_to(ROOT))
                assert sha(ROOT/file)==protocol["pins"][file]
                remote[file]=protocol["pins"][file]
            row=next(r for r in map(json.loads,(directory/"candidate.jsonl").read_text().splitlines()) if r["ply"]==ply)
            native=row["move"]
            frames=read(directory/"replay.json")["frames"]
            assert native==frames[ply+1]["move"] and frames[ply][side]==chosen["view"]
            def elapsed(i):
                return frames[i]["clocks"][i%2]+2.-frames[i+1]["clocks"][i%2]
            for alternate in chosen["actions"]:
                if alternate==native:
                    continue
                index=len(cases)
                ident=f"parent-{index:03d}"
                inputs=ROOT/INPUT/ident
                prefix=[dict(move=frames[i+1]["move"],elapsed=elapsed(i)) for i in range(ply)]
                save(inputs/"prefix.json",prefix)
                for seat,color in enumerate(("white","black")):
                    save(inputs/(color+"-private.json"),dict(side=color,observations=[f[color] for f in frames[:ply+1]],
                         ownMoves={str(i):prefix[i]["move"] for i in range(seat,ply,2)},clock=frames[ply]["clocks"][seat]))
                case=dict(index=index,id=ident,originGame=game,originSeed=chosen["family"][1],
                          originOpponent=chosen["family"][0],cohort=roster["id"],side=side,ply=ply,
                          actions=[native,alternate],mixture=chosen["actions"],rootSeconds=elapsed(ply))
                position(dict(discovery=INPUT),case)
                cases[str(index)]=case
                for f in inputs.iterdir():hashes[str(f.relative_to(ROOT))]=sha(f)
                for rep in range(2):
                    for opp in ("release","misty-resolve"):
                        for arm in (0,1):
                            jobs.append(dict(parent=index,repeat=rep,opponent=opp,action=arm,seed=120612100+16*index+4*rep))
    random.Random(120612099).shuffle(jobs)
    for i,j in enumerate(jobs):j["index"]=i
    plan.update(id=NAME,registeredAt=datetime.now(timezone.utc).isoformat(),status="registered",output="results/"+NAME,
                discovery=INPUT,cases=cases,jobs=jobs,resources=dict(maximumWorkers=32),hashes=hashes,remoteHashes=remote,
                diagnosticOnly=True,design="Use all 16 privately selected triggers regardless of the later actual-board label. For every distinct non-native member of the frozen two-move mix, play two paired repeats at the historical 180+2 clocks against both frozen release and Misty Resolve. The original native move is the matched control on an identical restored position and seed. If the native move is part of the mix its own contrast is identically zero, never rerun as an identical treatment. The expected 50/50 gain per originating game is half the sum of its distinct non-native contrasts; weight original games equally. Report component moves and paired intervals clustered by original game and stratified by cohort, keeping different repeats from a single family together. Require every branch terminal and audited, both opponent lower 95% bounds positive, and nonnegative mean per cohort/opponent before packaging a candidate for fresh full games. No cherry-picking, upload or default changes; these are conditional continuations.")
    save(ROOT/"benchmarks/plans"/(NAME+".json"),plan)
    print("origins",sum(map(len,choices.values())),"contrasts",len(cases),"branches",len(jobs))


if __name__=="__main__":
    with compute_slot("register mixed versus original continuation comparisons"):
        run()
