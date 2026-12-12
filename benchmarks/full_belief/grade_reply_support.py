"""Compare sealed all-world reply priors with the actual next opponent event."""
from collections import Counter,defaultdict
import gzip
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard,observation,outcome,position_key,fow_moves
from benchmarks.full_belief.grade_rollout_budget import estimate
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def grade(plan):
    p=read(plan); out=ROOT/p["output"];s=read(out/"seal.json")
    assert s["plan"]==sha(plan) and sha(out/"forecasts.json")==s["forecasts"]
    assert all(sha(ROOT/f)==h for f,h in p["hashes"].items())
    source=read(ROOT/p["inputs"])
    cases={(c["id"],c["ply"]):c for c in source["cases"]}
    results=read(out/"forecasts.json")
    assert len(results)==len(cases)==s["cases"]
    rows=[]; skipped=[]; visited=set()
    for pred in results:
        label=pred["id"],pred["ply"]
        assert label not in visited;visited.add(label)
        c=cases[label]
        if "skipped" in pred:
            skipped.append(label);continue
        game=read(ROOT/c["game"]/"replay.json")
        frames=game["frames"]
        ply=c["ply"]
        board=FowBoard();v=Counter([position_key(board)])
        for frame in frames[1:ply+2]:
            m=chess.Move.from_uci(frame["move"])
            assert not outcome(board,v) and m in fow_moves(board)
            board.push(m);v[position_key(board)]+=1
        assert frames[ply+1]["move"]==c["own"] and observation(board,not board.turn)==frames[ply+1]["white" if not board.turn else "black"]
        if ply+2>=len(frames):
            assert outcome(board,v)==(game["result"],game["reason"])
            key="terminal"
        else:
            key=frames[ply+2]["move"]
            assert not outcome(board,v) and chess.Move.from_uci(key) in fow_moves(board)
        prob={}
        for arm,dist in pred["predictions"].items():
            assert min(dist.values())>=0 and abs(sum(dist.values())-1)<1e-7
            prob[arm]=dist.get(key,0.)
        rows.append(dict(id=c["id"],ply=ply,seed=c["seed"],opponent=c["opponent"],size=c["size"],matched=c["matched"],
                         own=c["own"],event=key,game=c["game"],prob=prob,times=pred["times"]))
    def summarize(rs):
        arms={}
        common=set.intersection(*(set(r["prob"]) for r in rs))
        def per_seed(vals):
            g=defaultdict(list)
            for r,val in zip(rs,vals):g[r["seed"]].append(val)
            return estimate([np.mean(v) for v in g.values()],p["method"]["seed"])
        def delta(first,second):
            def gain(r):return math.log(max(1e-8,r["prob"][first])/max(1e-8,r["prob"][second]))
            return dict(**per_seed([gain(r) for r in rs]),
                        opponentMeans={op:float(np.mean([gain(r) for r in rs if r["opponent"]==op])) for op in {r["opponent"] for r in rs}})
        for arm in sorted(common):
            arms[arm]=dict(hit=sum(r["prob"][arm]>0 for r in rs),
                           nll=per_seed([-math.log(max(1e-8,r["prob"][arm])) for r in rs])["mean"])
        overhead=[r["times"]["cheap512"] for r in rs if r["size"]>512]
        return dict(count=len(rs),families=len({r["seed"] for r in rs}),terminal=sum(r["event"]=="terminal" for r in rs),
                    arms=arms,vsNative=delta("blend512","neural32"),vsSame32=delta("blend512","blend32"),
                    vsFull=delta("blend512","blendFull"),median512Ms=float(np.median(overhead)*1000) if overhead else None)
    groups={g:summarize([r for r in rows if r["matched"]==flag]) for g,flag in [("matched",True),("reconstructed",False)]}
    primary=groups["matched"]
    passed=all(primary[k]["ci95"][0]>0 and min(primary[k]["opponentMeans"].values())>=0 for k in ("vsNative","vsSame32")) and primary["median512Ms"]<=120
    result=dict(groups=groups,passed=passed,nonempty=len(rows),skipped=skipped,overlappingGames=source["excluded"],unreached=source["unreached"],
                worldEvaluations=sum(r["size"] for r in rows),seal=sha(out/"seal.json"),grader=sha(Path(__file__)),records=rows)
    save(ROOT/"results/local-all-world-reply-coverage-review-2026-11-18-v1.json",result)
    print("passed",passed,"total boards",result["worldEvaluations"])
    for k,v in groups.items():print(k,v)


def missing(plan):
    p=read(plan);out=ROOT/p["output"];s=read(out/"receipt.json")
    assert s["protocol"]==sha(plan) and s["completed"]==s["planned"]==len(p["cases"])
    mem=read(ROOT/"results/local-opponent-memory-support-audit-2026-11-18-v1.json")
    actual=read(ROOT/"results/local-opponent-memory-inputs-2026-11-18-v1/comparison.json")
    analyses=[]
    for c in p["cases"]:
        key=c["original"]
        folder=out/c["id"]
        assert sha(folder/"capture.json")==s["captures"][c["id"]+"/capture.json"]
        r,=read(folder/"capture.json")
        assert sha(folder/r["pool"])==r["sha256"]
        with gzip.open(folder/r["pool"],"rt") as f:boards=[FowBoard(s.strip()) for s in f]
        n=len(boards);assert n==r["size"]
        true=FowBoard(actual[key]["fen"])
        actual_state=position_key(true)
        truth=sum(position_key(b)==actual_state for b in boards)
        for a in [x for x in mem["misses"] if x["id"]==key]:
            first=chess.Move.from_uci(a["action"]); reply=chess.Move.from_uci(a["reply"])
            hits=0;survive=0
            for b in boards:
                assert first in fow_moves(b)
                b.push(first)
                if not outcome(b,Counter([position_key(b)])):
                    survive+=1;hits+=reply in fow_moves(b)
                b.pop()
            analyses.append(dict(original=key,ply=r["ply"],action=a["action"],reply=a["reply"],n=n,hits=hits,
                                liveSize=r["liveSize"],coverage=r["traceCoverage"],nonterminal=survive,truth=truth,
                                liveRootCount=r["liveDraw"],matched=r["matchesRecordedWork"],missingRoots=r["missingLoggedFens"],
                                divergent=r["divergentPlies"],zeroIn32Approx=(1-hits/n)**32 if n else None))
    save(ROOT/"results/local-missing-reply-reconstruction-2026-11-18-v1.json",dict(rows=analyses,seal=sha(out/"receipt.json"),audit=sha(Path(__file__))))
    print(analyses)


if __name__=="__main__":
    with compute_slot("verify reply evidence against archived trajectories"):
        (missing if sys.argv[1]=="missing" else grade)(Path(sys.argv[2]))
