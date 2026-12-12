"""Score both hypothetical observations on the recorded position after private choices are sealed."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.king_information.study import evaluate_game
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.correction_returns.shortlist_value import interval
from referee import FowBoard, fow_moves, observation, position_key

PLAN=ROOT/"benchmarks/plans/local-king-information-calibration-2026-11-14-v1.json"


def probability(view, white, actual_king, prior_counts, matches):
    symbol="k" if white else "K"
    if symbol in view:
        assert view.count(symbol)==1 and view.index(symbol)==actual_king
        return 1.
    hidden=[i for i,piece in enumerate(view) if piece=="?"]
    assert actual_king in hidden
    prior = (prior_counts[actual_king] + 1/len(hidden)) / (1+sum(prior_counts[k] for k in hidden))
    return (matches[actual_king]+prior)/(1+matches.total())


def labeled(root, choice):
    folder = ROOT/root/choice["source"]/"game"
    frames = read(folder/"replay.json")["frames"]
    t=choice["ply"]
    logs=map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())
    row=next(r for r in logs if r["ply"]==t)
    truth=FowBoard()
    for f in frames[1:t+1]:
        truth.push_uci(f["move"])
    actor=truth.turn
    assert actor==(choice["side"]=="white")
    true_square=truth.king(not actor)
    worlds=[FowBoard(fen) for fen in row["roots"]]
    included=any(position_key(board)==position_key(truth) for board in worlds)
    prior_counts=Counter(board.king(not actor) for board in worlds)
    out=[]
    for name in choice["actions"]:
        observations=defaultdict(Counter)
        for b in worlds:
            enemy=b.king(not actor)
            b.push_uci(name)
            observations[observation(b,actor)][enemy]+=1
            b.pop()
        assert name in {m.uci() for m in fow_moves(truth)}
        truth.push_uci(name)
        view=observation(truth,actor)
        matched=observations[view]
        physical=probability(view,actor,true_square,prior_counts,Counter())
        posterior=probability(view,actor,true_square,prior_counts,matched)
        symbol="k" if actor else "K"
        out.append(dict(actualKingProbability=posterior,physicalOnly=physical,
                        matchingRoots=matched.total(),kingVisible=symbol in view))
        truth.pop()
    return dict(game=choice["source"],seed=choice["seed"],opponent=choice["opponent"],
                side=choice["side"],ply=t,history=choice["history"],actions=choice["actions"],
                trueBoardInRoots=included,trueKingInRoots=true_square in prior_counts,
                expectedGainBits=choice["information"]["gainBits"],outcomes=out,
                actualGainBits=math.log2(out[1]["actualKingProbability"]/out[0]["actualKingProbability"]),
                visibleOnlyGainBits=math.log2(out[1]["physicalOnly"]/out[0]["physicalOnly"]))


def audit(rows):
    family_gains=defaultdict(list)
    for r in rows:
        family_gains[(r["opponent"],r["seed"])].append(r["actualGainBits"])
    means={k:statistics.mean(v) for k,v in family_gains.items()}
    return dict(choices=len(rows),families=len(means),meanPredictedBits=statistics.mean(r["expectedGainBits"] for r in rows),
        meanRealizedBits=statistics.mean(means.values()),paired95Bits=interval(means),
        lowerProbability=sum(r["actualGainBits"]<0 for r in rows),higherProbability=sum(r["actualGainBits"]>0 for r in rows),
        realBoardPresent=sum(r["trueBoardInRoots"] for r in rows),realKingRepresented=sum(r["trueKingInRoots"] for r in rows),
        unseenObservationByArm=[sum(r["outcomes"][i]["matchingRoots"]==0 for r in rows) for i in range(2)],
        directlySawKingByArm=[sum(r["outcomes"][i]["kingVisible"] for r in rows) for i in range(2)])


def main():
    p=read(PLAN)
    for f,h in p["hashes"].items():assert sha(ROOT/f)==h,f
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    roster=read(ROOT/p["replication"])
    replication=[]
    pins={}
    for spec in roster["games"]:
        if spec["stage"]!="population":
            continue
        folder=ROOT/roster["output"]/spec["id"]/"game"
        assert read(folder/"audit.json")["passed"]
        for name in ("replay.json","candidate.jsonl"):
            path=folder/name;pins[str(path.relative_to(ROOT))]=sha(path)
        choice,_=evaluate_game(folder,spec["color"])
        if choice:
            replication.append(dict(**choice,seed=spec["seed"],side=spec["color"],opponent=spec["opponent"]))
    save(out/"replication-choices.json",replication)
    save(out/"replication-pins.json",pins)
    dev=read(ROOT/p["developmentChoices"])
    seen={r["history"] for r in dev}
    reports={}
    for name,root,choices in [("discovery",p["developmentSources"],dev),("replication",roster["output"],replication)]:
        distinct=set()
        keep=[]
        for choice in choices:
            if choice["history"] in distinct or (name=="replication" and choice["history"] in seen):
                continue
            distinct.add(choice["history"])
            keep.append(labeled(root,choice))
        save(out/(name+"-scores.json"),keep)
        reports[name]=audit(keep) if keep else dict(choices=0)
        reports[name]["initialOccurrences"]=len(choices)
    save(out/"result.json",reports)
    print(json.dumps(reports))

if __name__=="__main__":
    with compute_slot("score real king probabilities after both moves across two private replay cohorts"):
        main()
