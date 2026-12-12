"""Check missing-mass king posterior and prospective decision rule against frozen comparators."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.king_filter import KingFilter
from benchmarks.private_danger.king_study import square_error
from benchmarks.private_danger.missing_mass import distribution,choose
from benchmarks.submission_composition.study import read,save,sha
import json

SOURCE=ROOT/"results/sketch5-public-shortlist-origins-2026-11-14-v1"
OUT=ROOT/"results/private-king-missing-mass-v1"


def evaluate(job):
    spec,rates=job
    folder=SOURCE/spec["id"]/"game"
    assert read(folder/"audit.json")["passed"] and not read(folder/"summary.json")["failure"]
    frames=read(folder/"replay.json")["frames"]
    turns={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    tracker=KingFilter(spec["color"]=="white",rates)
    board=FowBoard()
    totals=Counter()
    bins=defaultdict(Counter)
    changes=[]
    for i,frame in enumerate(frames):
        tracker.accept(frame[spec["color"]])
        r=turns.get(i)
        if r:
            pred=distribution(r,tracker)
            if pred is not None:
                native,combined,weight,missing=pred
                assert abs(sum(combined.values())-1.)<1e-8
                proposal=choose(r,tracker,weight,missing)
                enemy=board.king(not tracker.white)
                assert enemy in tracker.mass
                if tracker.view[enemy]=="?":
                    totals["hidden"]+=1
                    for n,p in (("native",native),("combined",combined),("tracker",tracker.mass)):
                        totals[n]+=square_error(p,enemy)
                    bin_id=(0 if weight==0 else 1 if weight<=.05 else 2 if weight<=.15 else 3 if weight<=.30 else 4)
                    b=bins[bin_id]
                    b["n"]+=1
                    b["mass"]+=weight
                    b["missing"]+=enemy not in native
                    b["recoveredSupport"]+=enemy not in native and combined.get(enemy,0.)>0
                    b["lostSupport"]+=enemy in native and combined.get(enemy,0.)<=0
                if proposal:
                    original,alt,scores=proposal
                    live=[]
                    for m in (original,alt):
                        board.push_uci(m)
                        live.append(not board.is_attacked_by(not tracker.white,board.king(tracker.white)))
                        board.pop()
                    changes.append(dict(ply=i,original=original,alternative=alt,weight=weight,
                                    scores=scores,alive=live,delta=int(live[1])-int(live[0])))
            elif r["source"]=="search" and r["roots"]:
                totals["unsupportedPrivateRoots"]+=1
            else:
                totals["otherTurn"]+=1
                enemy=board.king(not tracker.white)
                if not r["roots"] and tracker.view[enemy]=="?":
                    totals["hiddenNoRoots"]+=1
                    totals["noRootsTrackerBrier"]+=square_error(tracker.mass,enemy)
        if i+1<len(frames):
            board.push_uci(frames[i+1]["move"])
    assert totals["hidden"]>0
    return dict(game=spec["id"],seed=spec["seed"],op=spec["opponent"],color=spec["color"],totals=totals,bins=bins,
                changes=changes,trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json"))


def main():
    OUT.mkdir(exist_ok=False)
    frozen=ROOT/"results/private-enemy-king-filter-v1/model.json"
    p=read(SOURCE/"protocol.json")
    jobs=[(s,read(frozen)["rates"]) for s in p["games"] if s["stage"]=="population"]
    assert len(jobs)==72
    with ProcessPoolExecutor(10) as pool:
        games=list(pool.map(evaluate,jobs))
    pairs=defaultdict(dict)
    bins=defaultdict(Counter)
    totals=Counter()
    gain=Counter()
    briers=Counter()
    for g in games:
        t=g["totals"]
        for n in ("native","combined","tracker"):
            briers[n]+=t[n]/t["hidden"]/len(games)
        totals.update(t)
        for b,v in g["bins"].items():
            bins[b].update(v)
        pairs[g["op"],g["seed"]][g["color"]]=(t["native"]-t["combined"])/t["hidden"]
        gain[g["op"]]+=sum(e["delta"] for e in g["changes"])
    groups=defaultdict(list)
    for (op,_),v in pairs.items():
        assert set(v)=={"white","black"}
        groups[op].append(sum(v.values())/2)
    rng=np.random.default_rng(114370001)
    draws=sum(rng.choice(v,size=(5000,len(v))).sum(axis=1)/len(pairs) for v in groups.values())
    ci=np.quantile(draws,[.025,.975]).tolist()
    ok=ci[0]>0 and briers["combined"]<briers["tracker"] and sum(gain.values())>0 and min(gain.values())>=0
    report=dict(passed=bool(ok),squareBrier=briers,nativeMinusCombined95=ci,netRescuesByOpponent=gain,
         changes=sum(len(g["changes"]) for g in games),totals=totals,bins=bins,model=sha(frozen),
         plan=sha(ROOT/"benchmarks/plans/private-king-missing-mass-v1.json"),games=games)
    save(OUT/"evaluation.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("games","bins","model","plan")}))


if __name__=="__main__":
    with compute_slot("test missing-root king mass on other whole-game cohort"):
        main()
