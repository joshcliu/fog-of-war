"""Register and verify frozen Linux search on recorded top-five private histories."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
import json
import os
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.correction_returns.branch import position
from benchmarks.correction_returns.study import pins, verify
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read,save,sha
from referee import fow_moves

LOCAL="results/local-elite-precedents-2026-11-16-v1"
QUERY="sketch5-elite-action-reference-2026-11-16-v1"
GAMES="sketch5-elite-action-returns-2026-11-16-v1"
TEMPLATE="benchmarks/plans/sketch5-population-planner-returns-2026-11-16-v1.json"

def protocol(name):
    return ROOT/"benchmarks/plans"/(name+".json")

def register():
    parent=read(ROOT/TEMPLATE)
    reference=read(ROOT/LOCAL/"public-decisions.json")
    frozen=read(ROOT/LOCAL/"selection.json")["positions"]
    assert len(reference)==len(frozen)==60
    files={name for name in parent["hashes"] if name.startswith(("benchmarks/","scripts/"))}
    files.update({str(Path(__file__).resolve().relative_to(ROOT)),LOCAL+"/public-decisions.json",LOCAL+"/selection.json",
                  LOCAL+"/freeze.json","benchmarks/opponent_portfolio/review.py",parent["rosterPlan"]})
    p={k:parent[k] for k in ("python","payload","nativePython","rosterPlan","resourceProfile","branchWallSeconds","wallSeconds","maxSuffixPlies","gpus","opponents")}
    p.update(id=QUERY,status="registered",resources={"maximumWorkers":2},output="results/"+QUERY,
             discovery=LOCAL+"/origins",registeredAt=datetime.now(timezone.utc).isoformat(),
             seeds=[153191100,153194100],returnSeed=153200100,repeats=2,
             hypothesis="Can observed top-five movement serve as a useful source of imitation targets once Fogitos must take over the game? Measure the gap between the recorded elite move, frozen neural imitation and ordinary native search. Two independent normal-clock Linux native queries measure search repeatability. The first seed's move is the sole native reference regardless of the second.",
             sample="Exactly the frozen 60 outcome-blind public positions across five snapshot teams, both colors, and three playing phases, two distinct games per stratum. Excludes the prior teacher opening families. No replacement after observing a decision.",
             roles={"diverse":"actual recorded top-five move","one":"frozen Current neural prior top choice","native":"first restored Linux Fogitos recommendation"},
             gate="This measures teachers and individual first moves. To invest in a new teacher or distillation architecture, the actual elite action must earn a positive lower 95% paired game-family bound against native on each of two defenders. A transferable neural proposal also requires its own positive lower bound over native against each. Report all moves, agreements, wins/draws/losses and paired differences. No playing promotion. Restore both private histories with independent processes, equalize the first-move charge to the recorded arena charge, and finish terminal branches from every distinct action, using two common repeats per defender. An incomplete replay restoration, provenance/clock mismatch, censored branch or failed exit stops the study.")
    cases={}
    for i,(r,sel) in enumerate(zip(reference,frozen,strict=True)):
        assert all(r[k]==v for k,v in sel.items())
        c=dict(index=i,id=r["game"],side=r["side"],ply=r["ply"],team=r["team"],rank=r["rank"],originSeed=r["family"],
               rootSeconds=r["rootSeconds"],expert=r["actual"],prior=r["models"]["prior"]["first"])
        assert r["models"]["prior"]["first"] in {m.uci() for m in fow_moves(position(p,c)[0])}
        files.update(str(f.relative_to(ROOT)) for f in (ROOT/p["discovery"]/r["game"]).glob("*.json"))
        cases[str(i)]=c
    assert len({c["originSeed"] for c in cases.values()})==len(cases)
    p.update(cases=cases,hashes={f:sha(ROOT/f) for f in sorted(files)},
             remoteHashes={f:v for f,v in parent["remoteHashes"].items() if f.startswith(p["payload"]+"/") or "installation-manifest" in f})
    save(protocol(QUERY),p)
    print(QUERY,len(cases),"positions",len(p["hashes"]),"pinned inputs")

def query_one(p,c,seed,folder,slots):
    d=folder / "cases" / c["id"] / str(seed)
    d.parent.mkdir(parents=True,exist_ok=True)
    board,_,clocks,private=position(p,c)
    side=c["side"]
    history={k:private[side][k] for k in ("observations","ownMoves")}
    actor=Actor(dict(python=p["nativePython"],payload=p["payload"]),side,seed,d,slots)
    try:
        state=actor.call(dict(op="restore",seconds=120.,**history),125.)
        assert state["transcriptSha256"]==digest(history) and state["complete"]
        assert state["endpoint"]==state["ply"]==c["ply"] and state["observation"]==history["observations"][-1]
        assert state["legal"]==sorted(m.uci() for m in fow_moves(board))
        assert {c["expert"],c["prior"]}<=set(state["legal"])
        clock=clocks[int(side=="black")]
        move=actor.call(dict(op="play",clock=clock,increment=2.,iterations=None),min(clock+.35,9.))
        row=move["row"]
        assert move["move"]==row["move"] and move["move"] in state["legal"]
        assert move["observation"]==state["observation"] and move["legal"]==state["legal"]
        assert move["seconds"]<clock and move["seconds"]<=row["budgetSeconds"]+.35
        assert not str(row.get("error") or "").startswith("search integrity:")
        answer=dict(move=move["move"],source=row["source"],error=row.get("error"),worlds=state["worlds"],roots=row["roots"],iterations=row["iterations"],
                    elapsed=move["seconds"],budget=row["budgetSeconds"],side=side,seed=seed,historySha256=digest(history))
    finally:
        actor.close()
    assert read(d/"exit.json")=={"returncode":0}
    save(d/"decision.json",answer)
    return answer

def query(p):
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    artifacts=pins(p)
    verify(artifacts)
    save(out/"pins.json",artifacts)
    slots=out/"startup-slots"
    slots.mkdir()
    for i in range(2): (slots/str(i)).touch()
    save(out/"hardware.json",dict(lanes=2,affinity=sorted(os.sched_getaffinity(0)),gpus=[]))
    def run(c):
        return c["id"],[query_one(p,c,base+c["index"],out,slots) for base in p["seeds"]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=dict(pool.map(run,p["cases"].values()))
    verify(artifacts)
    save(out/"choices.json",rows)
    print("Completed",sum(map(len,rows.values())),"private Linux decisions",flush=True)

def audit_and_register_games(p):
    out=ROOT/p["output"]
    assert read(out/"protocol.json")==p
    records=read(out/"choices.json")
    assert set(records)=={c["id"] for c in p["cases"].values()}
    cases={};jobs=[];stats=Counter()
    for c in p["cases"].values():
        board,_,clocks,private=position(p,c)
        side=c["side"]
        inp={k:private[side][k] for k in ("ownMoves","observations")}
        for seedbase,rc in zip(p["seeds"],records[c["id"]],strict=True):
            seed=seedbase+c["index"]
            d=out/"cases"/c["id"]/str(seed)
            stream=viewrpc(d)
            q,r=next(stream)
            assert q=={"side":side} and r["ready"]
            q,r=next(stream)
            assert q==dict(op="restore",seconds=120.,**inp)
            assert r["transcriptSha256"]==digest(inp)==rc["historySha256"] and r["complete"] and r["ply"]==r["endpoint"]==c["ply"]
            menu=sorted(m.uci() for m in fow_moves(board))
            assert r["legal"]==menu and r["observation"]==inp["observations"][-1]
            q,r=next(stream)
            assert q==dict(op="play",clock=clocks[int(side=="black")],increment=2.,iterations=None)
            assert r["move"]==r["row"]["move"]==rc["move"] and rc["move"] in menu and r["ply"]==c["ply"]
            assert r["seconds"]==rc["elapsed"] and r["seconds"]<=rc["budget"]+.35
            assert r["row"]["source"]==rc["source"] and r["legal"]==menu and r["observation"]==inp["observations"][-1]
            q,r=next(stream)
            assert q=={"op":"close"} and r["closed"] and next(stream,None) is None
            assert read(d/"exit.json")=={"returncode":0} and read(d/"decision.json")==rc
            stats[rc["source"]]+=1
        m1,m2=(x["move"] for x in records[c["id"]])
        stats["nativeAgreesAcrossSeeds"]+=int(m1==m2)
        stats["nativeMatchesExpert"]+=int(m1==c["expert"])
        stats["priorMatchesExpert"]+=int(c["prior"]==c["expert"])
        stats["expertAbsentFromNativeAndPrior"]+=int(c["expert"] not in (m1,c["prior"]))
        policy=dict(native=m1,diverse=c["expert"],one=c["prior"])
        cases[str(c["index"])]=dict(**c,policy=policy,actions=sorted(set(policy.values())))
        for rep in range(p["repeats"]):
            for n,defender in enumerate(p["opponents"]):
                for act in range(len(set(policy.values()))):
                    jobs.append(dict(parent=c["index"],repeat=rep,opponent=defender,action=act,
                                     seed=p["returnSeed"]+32*c["index"]+4*rep+2*n))
    random.Random(p["returnSeed"]).shuffle(jobs)
    for i,j in enumerate(jobs): j["index"]=i
    g=dict(p,id=GAMES,output="results/"+GAMES,cases=cases,jobs=jobs,resources={"maximumWorkers":32},
           registeredAt=datetime.now(timezone.utc).isoformat(),runner="benchmarks/branch_iteration/planner_returns.py")
    g["hashes"]={**p["hashes"],str(protocol(QUERY).relative_to(ROOT)):sha(protocol(QUERY))}
    g["remoteHashes"]={**p["remoteHashes"],str((out/"choices.json").relative_to(ROOT)):sha(out/"choices.json")}
    check=dict(wireDecisions=120,exits=120,positions=len(cases),counts=stats,plannedBranches=len(jobs),
               querySha256=sha(protocol(QUERY)),choicesSha256=sha(out/"choices.json"))
    save(out/"independent-query-audit.json",check)
    save(protocol(GAMES),g)
    print(json.dumps(check))

if __name__=="__main__":
    stage=sys.argv[1]
    with compute_slot("top-five decision reference "+stage):
        if stage=="register": register()
        elif stage=="query": query(read(protocol(QUERY)))
        elif stage=="audit": audit_and_register_games(read(protocol(QUERY)))
        else: raise ValueError("Unknown stage")
