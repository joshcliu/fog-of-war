"""Measure frozen three-ply private strategies on disjoint hidden boards and independent histories."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import json
from pathlib import Path
import random
import sys
from time import perf_counter

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import scipy
from referee import FowBoard,position_key
from uniform_random import ObservationTracker
from benchmarks.branch_iteration.sequence_contracts import run as fixtures
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read,save,sha
from reference.evaluator import Stockfish
from research.observation_planner import Simulator,compatible_boards
from research.two_sided_planner import build


def case_result(case,plan):
    source=ROOT/case["directory"]
    out=ROOT/plan["output"]/case["id"]
    out.mkdir()
    replay=read(source/"replay.json")
    side,ply=case["white"],case["ply"]
    color="white" if side else "black"
    assert replay[color]=="release" and not replay.get("failedSide")
    frames=replay["frames"]
    if len(frames)<=ply+1:
        return dict(case=case,status="game-ended")
    tracker=ObservationTracker(side)
    for idx in range(ply+1):
        tracker.observe(frames[idx][color])
        if idx<ply and idx%2==int(not side):
            tracker.record_move(chess.Move.from_uci(frames[idx+1]["move"]))
    menu=tuple(sorted(m.uci() for m in tracker.legal_moves()))
    logs=[json.loads(line) for line in (source/"opponent.jsonl").read_text().splitlines()]
    row,=[r for r in logs if r["ply"]==ply]
    if row["source"]!="search" or row.get("error") or not row.get("roots"):
        return dict(case=case,status="no-search-roots")
    roots,excluded=compatible_boards(row["roots"],tracker.current,side,menu)
    if len(roots)<plan["roots"]+plan["validationRoots"]:
        return dict(case=case,status="insufficient-roots",distinct=len(roots),excluded=excluded)
    random.Random(case["sample"]).shuffle(roots)
    n=plan["roots"]
    engine=Stockfish(ROOT/plan["engine"])
    analyse=engine.engine.analyse
    def independent(board,*args,**kwargs):
        return analyse(board,*args,game=object(),**kwargs)
    engine.engine.analyse=independent
    try:
        sim=Simulator(RolloutOpponent(ROOT/plan["model"]),engine,ply)
        start=perf_counter()
        train=build(sim,roots[:n])
        built=perf_counter()
        strategic,gap=train.equilibrium()
        solve_seconds=perf_counter()-built
        forecast,_=train.respond(train.prior)
        native,_=train.respond(train.prior,forced=row["move"])
        policies=dict(strategic=strategic,forecast=forecast,native=native)
        save(out/"policies.json",{k:v.serial() for k,v in policies.items()})
        elapsed=perf_counter()
        held=build(sim,roots[n:n+plan["validationRoots"]])
        heldout={k:held.score(v) for k,v in policies.items()}
        actual=FowBoard()
        counts=Counter({position_key(actual):1})
        for f in frames[1:ply+1]:
            actual.push_uci(f["move"])
            counts[position_key(actual)]+=1
        actual_game=build(sim,[actual],counts)
        assert frames[ply+1]["move"]==row["move"]
        result=dict(case=case,status="complete",distinct=len(roots),excluded=excluded,
                    first={k:v.first for k,v in policies.items()}, heldout=heldout,
                    actual={k:actual_game.score(v) for k,v in policies.items()},
                    train={k:train.score(v) for k,v in policies.items()}, gap=gap,
                    buildSeconds=built-start,solveSeconds=solve_seconds,evaluationSeconds=perf_counter()-elapsed,
                    engineCalls=engine.calls,enemyInfosets=len(train.enemy),ownFollowupInfosets=len(train.own),
                    ownSequences=train.nseq,adversarySequences=train.nreplies,nonzeroPayoffs=train.pay.nnz)
        save(out/"case.json",result)
        return result
    finally:
        engine.close()


def summary(rows):
    done=[r for r in rows if r["status"]=="complete"]
    panels=Counter(r["case"]["panel"] for r in done)
    passed=min((panels[p] for p in ("opening","attack")))>=2 and len(done)>=6
    tests={}
    for phase in ("heldout","actual"):
        for metric in ("worst","forecast"):
            table={a:float(np.mean([r[phase][a][metric] for r in done])) for a in ("strategic","forecast","native")} if done else {}
            comparisons={}
            for arm in ("forecast","native"):
                families=defaultdict(list)
                for row in done:
                    families[row["case"]["seed"]].append(row[phase]["strategic"][metric]-row[phase][arm][metric])
                if not families:
                    continue
                blocks=list(families.values())
                sums=np.array([sum(b) for b in blocks]);sizes=np.array([len(b) for b in blocks])
                sample=np.random.default_rng(134110044).integers(0,len(blocks),size=(10000,len(blocks)))
                delta=sums.sum()/sizes.sum()
                interval=np.quantile(sums[sample].sum(1)/sizes[sample].sum(1),[.025,.975]).tolist()
                comparisons[arm]=dict(delta=float(delta),paired95=interval)
                if phase=="heldout" and metric=="worst":
                    passed &= interval[0]>0.
                if metric=="forecast":
                    passed &= delta>=0.
            tests[phase+"-"+metric]=dict(mean=table,comparisons=comparisons)
    return dict(counts=dict(Counter(r["status"] for r in rows)),panels=dict(panels),scores=tests,
                mixedFirstMoves=sum(sum(prob>1e-6 for prob in r["first"]["strategic"].values())>=2 for r in done),
                topChangesVsForecast=sum(max(r["first"]["strategic"],key=r["first"]["strategic"].get)!=next(iter(r["first"]["forecast"])) for r in done),
                maximumCertifiedGap=max((abs(r["gap"]) for r in done),default=None),
                medianBuildSeconds=float(np.median([r["buildSeconds"] for r in done])) if done else None,
                medianSolveSeconds=float(np.median([r["solveSeconds"] for r in done])) if done else None,
                earnsTerminalComparison=bool(passed))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    args=parser.parse_args()
    p=read(args.plan)
    out=ROOT/p["output"]
    with compute_slot(p["id"]):
        out.mkdir(exist_ok=False)
        for path,digest in p["hashes"].items():
            assert sha(ROOT/path)==digest,path
        save(out/"protocol.json",p)
        save(out/"implementation.json",dict(scipy=scipy.__version__,numpy=np.__version__,
             hashes={str(f.relative_to(ROOT)):sha(f) for f in [Path(__file__).resolve(),ROOT/"research/two_sided_planner.py",
             ROOT/"benchmarks/branch_iteration/sequence_contracts.py"]}))
        save(out/"fixtures.json",fixtures())
        with ProcessPoolExecutor(max_workers=p["workers"]) as pool:
            rows=list(pool.map(partial(case_result,plan=p),p["cases"]))
        save(out/"cases.json",rows)
        result=summary(rows)
        save(out/"result.json",result)
        print(json.dumps(result))


if __name__=="__main__":
    main()
