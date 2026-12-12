"""Run matched one-move counterfactual decisions with frozen, private Linux actors."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
from statistics import mean

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.correction_returns.branch import ResolveActor, qualify_resolve
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.misty_validation.contracts import command_for
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read,save,sha


def run_one(p, job, output):
    root=ROOT/p["output"]
    case=read(ROOT/p["queries"])[job["case"]]
    side=case["side"]
    admission=root/"startup-slots"
    if job["bot"]=="release":
        actor=Actor(dict(python=p["nativePython"],payload=p["payload"]),side,job["seed"],output/"actor",admission)
    else:
        roster=read(ROOT/p["rosterPlan"])
        args=command_for(ROOT/roster["opponentCheckout"],roster["bots"]["misty-resolve"],read(ROOT/roster["manifest"]),
                         job["seed"],output/"metrics.jsonl")
        actor=ResolveActor([args[0],"-I","-B",str(ROOT/"benchmarks/correction_returns/resolve_actor.py"),*args[1:]],
                           side,output/"actor",admission)
    try:
        private=case["private"]
        receipt=actor.call(dict(op="restore",seconds=120.,**private),125.)
        assert receipt["transcriptSha256"]==digest(private) and receipt["complete"]
        assert receipt["endpoint"]==receipt["ply"]==case["ply"] and receipt["side"]==side
        assert receipt["observation"]==private["observations"][-1] and receipt["legal"]==case["legal"]
        response=actor.call(dict(op="play",clock=case["clock"],increment=2.,iterations=None),min(9.,case["clock"]+.35))
        row=response["row"]
        assert response["move"] in case["legal"] and response["move"]==row["move"]
        assert response["observation"]==receipt["observation"] and response["legal"]==case["legal"]
        assert 0<=response["seconds"]<case["clock"] and response["seconds"]<=row["budgetSeconds"]+.35
        assert not str(row.get("error") or "").startswith("search integrity:")
        result=dict(job=job,historyHash=digest(private),move=response["move"],source=row["source"],error=row["error"],
                    elapsed=response["seconds"],budget=row["budgetSeconds"],restoredWorlds=receipt["worlds"],
                    iterations=row["iterations"])
    finally:
        actor.close()
    assert read(output/"actor"/"exit.json")["returncode"]==0
    save(output/"result.json",result)


def audit(p):
    root=ROOT/p["output"]
    cases=read(ROOT/p["queries"])
    chosen=defaultdict(dict)
    sources=Counter()
    elapsed=[]
    for j in p["jobs"]:
        case=cases[j["case"]]
        d=root/f"query-{j['index']:04d}"
        r=read(d/"result.json")
        assert r["job"]==j and r["historyHash"]==digest(case["private"])
        assert read(d/"execution"/"execution.json")["returncode"]==read(d/"actor"/"exit.json")["returncode"]==0
        rpc=list(viewrpc(d/"actor"))
        assert len(rpc)==4 and rpc[0][0]=={"side":case["side"]} and rpc[0][1]["ready"]
        assert rpc[1][0]==dict(op="restore",seconds=120.,**case["private"])
        assert rpc[1][1]["complete"] and rpc[1][1]["transcriptSha256"]==r["historyHash"]
        assert rpc[2][0]==dict(op="play",clock=case["clock"],increment=2.,iterations=None)
        assert rpc[2][1]["move"]==r["move"] and rpc[2][1]["legal"]==case["legal"] and r["move"] in case["legal"]
        assert rpc[2][1]["ply"]==case["ply"] and rpc[2][1]["observation"]==case["private"]["observations"][-1]
        assert rpc[3]==({"op":"close"},{"closed":True})
        cmd=read(d/"actor"/"command.json")
        assert str(j["seed"]) in cmd and any("actor_v3.py" in a for a in cmd) == (j["bot"]=="release")
        chosen[j["case"]][j["bot"],j["repeat"]]=r["move"]
        sources[r["source"]]+=1
        elapsed.append(r["elapsed"])
    groups=defaultdict(list)
    metrics=defaultdict(Counter)
    examples=[]
    for i,case in enumerate(cases):
        moves=chosen[i]
        assert len(moves)==4
        expected=case["behavior"]
        top=max(sorted(expected),key=expected.get)
        witness=case["witness"]
        votes=Counter(moves.values())
        for (bot,rep),actual in moves.items():
            other="misty-resolve" if bot=="release" else "release"
            cross=int(moves[other,1-rep]==actual)
            exact=int(actual==top)
            groups[case["origin"]].append(cross-exact)
            metrics[bot].update(n=1,behavior=exact,cross=cross,sameSeedIndependentRepeat=int(moves[bot,1-rep]==actual),
                                witnessPositions=bool(witness),witnessTaken=actual in witness)
        examples.append(dict(case=i,origin=case["origin"],choices=case["moves"],side=case["side"],votes=dict(votes),
            topBehavior=top,probabilities={m:expected.get(m,0.) for m in sorted(set(votes)|set(witness))},witness=witness,
            byBot={bot:[moves[bot,r] for r in (0,1)] for bot in metrics}))
    a=np.array([mean(v) for v in groups.values()])
    rng=np.random.default_rng(851177)
    lo,hi=np.quantile(a[rng.integers(len(a),size=(20000,len(a)))].mean(axis=1),[.025,.975])
    pass_gate=len(a)>=6 and a.mean()>=.10 and lo>0 and all(m["cross"]>m["behavior"] for m in metrics.values())
    return dict(queries=len(p["jobs"]),uniqueInputs=len(cases),origins=len(groups),scores=dict(metrics),sources=sources,
                medianMoveSeconds=float(np.median(elapsed)),meanOpeningGain=float(a.mean()),interval=[float(lo),float(hi)],
                passed=bool(pass_gate),cases=examples)


def run(p, path):
    out=ROOT/p["output"]
    with compute_slot(p["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        expected={**pins(p),**roster_pins(p)}
        verify(expected)
        save(out/"pins.json",expected)
        hw=hardware(p)
        save(out/"hardware.json",hw)
        execution.LANES=hw["lanes"]
        slots=out/"startup-slots"
        slots.mkdir()
        for i in range(2): (slots/str(i)).touch()
        parity=out/"parity"
        parity.mkdir()
        import os
        previous=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0])
            qualify_resolve(p,parity,slots)
        finally:
            os.sched_setaffinity(0,previous)
        def launch(index,lane):
            d=out/f"query-{index:04d}"
            d.mkdir(exist_ok=False)
            cmd=[ROOT/p["python"],"-B",Path(__file__).resolve(),"--plan",path,"--query",str(index)]
            run=execution.run_logged(cmd,d/"execution",lane,timeout=185,slot_fd=fd)
            return dict(index=index,ok=run["returncode"]==0 and (d/"result.json").is_file())
        try:
            for batch in [list(range(4)),list(range(4,len(p["jobs"])))]:
                if not batch:continue
                rows=schedule(batch,hw["lanes"][:len(batch)],launch,lambda r:save(out/f"done-{r['index']:04d}.json",r))
                assert len(rows)==len(batch) and all(r["ok"] for r in rows)
            verify(expected)
            save(out/"review.json",audit(p))
        except BaseException as e:
            save(out/"failure.json",dict(error=repr(e)))
            raise


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",required=True,type=Path)
    parser.add_argument("--query",type=int)
    args=parser.parse_args()
    p=read(args.plan)
    if args.query is None:run(p,args.plan.resolve())
    else:
        job=p["jobs"][args.query]
        run_one(p,job,ROOT/p["output"]/f"query-{args.query:04d}")
