"""Replicate the frozen generator on independent games with byte-verified v5 in the candidate seat."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.strategic_options import full_history_study as original
from benchmarks.strategic_options.sighting_study import private_segment,summary
from benchmarks.submission_composition.study import read,save,sha

DESIGN=Path(__file__).with_name("sighting_replication.json")
JOB="sketch5-full-history-sighting-replication-2026-11-17-v1"


def games(source):
    return [g for g in read(ROOT/source/"protocol.json")["games"] if g["stage"]=="population" and
            g["arm"]=="release" and g["opponent"] in ("auxiliary","misty-opening")]


def avoid():
    previous,cold=original.cohorts()
    ids=set();openings=set()
    for source in [*previous,*cold]:
        if source in previous:
            group=[g for g in read(ROOT/source/"protocol.json")["games"] if g["stage"]=="population"]
        else:
            completed=original.recorded_games(source)
            group=[g for g in original.population(source) if g["id"] in completed]
        for g in group:
            f=original.game_folder(source,g)
            ids.add(g["seed"]);openings.add(original.opening(read(f/"replay.json")["frames"]))
    return ids,openings


def gather(design):
    banned,banned_openings=avoid()
    seeds=set();openings=set();cases=[];counts=Counter()
    for source in design["cohorts"]:
        source="results/"+source
        assert sha(ROOT/source/"release/package/package-manifest.json")==design["frozenManifest"]
        for g in sorted(games(source),key=lambda s:original.digest(s["arm"]+"/"+s["id"])):
            counts["gamesInspected"]+=1
            folder=original.game_folder(source,g);fp=folder/"replay.json";side=g["color"]
            frames=read(fp)["frames"]
            op=original.opening(frames)
            launch=read(folder/"candidate.launch.json")
            assert launch["candidate"]=="Fogitos v5 — combined correctness repair" and launch["seed"]==g["seed"]
            commands=read(folder/"commands.json");command=commands[0 if side=="white" else 1]
            assert any(str(s).endswith(source+"/release/package/launch.py") for s in command)
            if g["seed"] in banned or op in banned_openings:
                counts["previousOpeningOrSeed"]+=1
                continue
            log=folder/"candidate.jsonl"
            with log.open() as stream:rows=[(r["ply"],r["currentWorlds"],r["inputClockSeconds"]) for r in map(json.loads,stream)]
            first=next(((t,clk) for t,n,clk in rows if n==0),None)
            if first is None:
                counts["noZeroBoardDecision"]+=1
                continue
            if (g["seed"],side) in seeds or op in openings:
                counts["duplicateOnset"]+=1
                continue
            seeds.add((g["seed"],side));openings.add(op)
            t,clock=first
            seen={ply for ply,_,_ in rows}
            cases.append(dict(id=source+"/"+g["arm"]+"/"+g["id"],source=str(folder.relative_to(ROOT)),side=side,opponent=g["opponent"],
                        seed=g["seed"],opening=op,begin=0,end=t,clock=clock,roots=[chess.STARTING_FEN],split="holdout",
                        initial=private_segment(frames,0,t,side),future=[private_segment(frames,s,s+2,side) for s in (t,t+2) if s+2 in seen],
                        replayHash=sha(fp),logHash=sha(log)))
    counts["eligible"]=len(cases)
    return cases,dict(counts)


def evaluate(cases,binary,resources,out):
    hw=hardware(resources,min(len(cases),24))
    save(out/"hardware.json",hw)
    cores=[l[0] for l in hw["lanes"]]
    with ProcessPoolExecutor(max_workers=len(cores)) as pool:
        groups=list(pool.map(original.lane,[cases[i::len(cores)] for i in range(len(cores))],[str(binary)]*len(cores),cores))
    rows=[r for group in groups for r in group]
    save(out/"sealed.json",rows)
    review=summary(cases,rows)["holdout"]
    review["budgetErrors"]=sum(int(a["initial"]["processSeconds"]>a["budget"]+.02)+
             sum(f["processSeconds"]>.52 for f in a["follow"]) for r in rows for a in r["arms"].values())
    arms=review["arms"]
    review["passed"]=review["fullFollowup"]>=12 and not review["budgetErrors"] and arms["guided"]["initial"]>arms["unguided"]["initial"] and arms["guided"]["twoTurns"]>=arms["unguided"]["twoTurns"]+3
    return review,len(cores)


def register():
    d=read(DESIGN);prior=read(ROOT/d["prior"])
    resource=dict(prior["resources"])
    local={**prior["hashes"],str(DESIGN.relative_to(ROOT)):sha(DESIGN),
           d["prior"]:sha(ROOT/d["prior"]),str(Path(__file__).resolve().relative_to(ROOT)):sha(Path(__file__))}
    remote={**prior["remoteHashes"],d["binary"]:d["binarySha256"]}
    for s in d["cohorts"]:
        src="results/"+s
        files=[ROOT/src/name for name in ("protocol.json","review.json","release/package/package-manifest.json")]
        assert sha(files[-1])==d["frozenManifest"]
        for g in games(src):
            folder=original.game_folder(src,g)
            files.extend(folder/n for n in ("replay.json","candidate.launch.json","commands.json","candidate.jsonl"))
        remote.update({str(f.relative_to(ROOT)):sha(f) for f in files})
    plan=dict(id=JOB,registeredAt=datetime.now(timezone.utc).isoformat(),python=prior["python"],runner=str(Path(__file__).resolve().relative_to(ROOT)),
              resources=resource,output="results/"+JOB,hashes=local,remoteHashes=remote)
    with (ROOT/"benchmarks/plans"/(JOB+".json")).open("x") as stream:
        json.dump(plan,stream,indent=2);stream.write("\n")
    print(JOB,len(remote),"pinned files")


def run(p):
    out=ROOT/p["output"]
    with compute_slot(p["id"]):
        out.mkdir(exist_ok=False);save(out/"protocol.json",p)
        try:
            files={**p["hashes"],**p["remoteHashes"]}
            for name,h in files.items():assert sha(ROOT/name)==h,name
            d=read(DESIGN);binary=ROOT/d["binary"]
            cases,supply=gather(d);save(out/"cases.json",cases)
            data=dict(supply=supply,inputs=sha(out/"cases.json"),binary=sha(binary),
                      uncensored=sum(len(c["future"])==2 for c in cases))
            if data["uncensored"]>=12:
                review,workers=evaluate(cases,binary,p["resources"],out)
                data.update(bySplit=dict(holdout=review),sealed=sha(out/"sealed.json"),workers=workers)
            else:data.update(status="private cases sealed; more independent supply required; no algorithm scored")
            for name,h in files.items():assert sha(ROOT/name)==h,name
            save(out/"review.json",data)
        except BaseException as e:
            save(out/"failure.json",dict(error=repr(e)));raise


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path)
    ap.add_argument("--register",action="store_true")
    args=ap.parse_args()
    if args.register:
        with compute_slot("seal the independent frozen-kernel replication"):
            register()
    else:run(read(args.plan))
