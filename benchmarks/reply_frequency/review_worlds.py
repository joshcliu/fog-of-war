"""Inspect terminal results for one private opening under four fixed beliefs."""
from collections import Counter
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.second_opinion.review_branches import review as replay_all
from benchmarks.submission_composition.study import read, save, sha

STUDY="sketch5-eight-queen-worlds-2026-11-14-v1"


def review():
    base=ROOT/"results"/STUDY
    plan=read(base/"protocol.json")
    for f,h in plan["hashes"].items():
        assert sha(ROOT/f)==h
    if not (base/"independent-review.json").is_file():
        replay_all(base)
    branch_audit=read(base/"independent-review.json")
    assert branch_audit["branches"]==64
    original=read(ROOT/"results/hidden-queen-opening-evidence.json")
    prop=read(ROOT/"results/local-reply-propensity-2026-11-14-v1/development.json")
    dev_counts=Counter(x["move"] for x in original["moves"])
    weights={"uniform":{}, "neural":{}, "propensity":{}, "public12":{}}
    by_move={}
    for s in plan["cases"].values():
        reply=s["hiddenReply"]
        weights["uniform"][reply]=1/8
        weights["neural"][reply]=original["worlds"][reply]["conditionalProbability"]
        weights["public12"][reply]=dev_counts[reply]/sum(dev_counts.values())
        sq=chess.parse_square(reply[2:4])
        (weights["propensity"][reply],)=[w for fen,w in prop["belief"] if
            chess.Board(fen).piece_at(sq)==chess.Piece(chess.QUEEN,chess.BLACK)]
        by_move[reply]={}
    assert all(abs(math.fsum(p.values())-1)<1e-9 for p in weights.values())
    results={}; totals=Counter()
    for opponent in ("release","misty-resolve"):
        r={}
        for case in plan["cases"].values():
            diff=[]
            for a,action in enumerate(case["actions"]):
                sample=[x for x in branch_audit["stories"] if x["opponent"]==opponent and x["action"]==action and
                        plan["jobs"][x["index"]]["parent"]==case["index"]]
                assert len(sample)==2
                pts=[1 if x["result"]=="1-0" else 0 if x["result"]=="0-1" else .5 if x["result"]=="1/2-1/2" else None for x in sample]
                lower=sum(p if p is not None else 0 for p in pts)/2
                upper=sum(p if p is not None else 1 for p in pts)/2
                diff.append((lower,upper))
                totals[opponent+"/"+action]+=lower*2
            name=case["hiddenReply"]
            by_move[name][opponent]=dict(be3=diff[0],bd2=diff[1])
            r[name]=(diff[1][0]-diff[0][1],diff[1][1]-diff[0][0])
        scores={}
        for name,p in weights.items():
            bounds=[math.fsum(r[k][i]*w for k,w in p.items()) for i in (0,1)]
            estimate=None
            if all(lo==hi for lo,hi in r.values()):
                qa="d5a5"
                other=math.fsum(p[k]*r[k][0] for k in r if k!=qa)/(1-p[qa])
                denominator=r[qa][0]-other
                threshold=-other/denominator if denominator else None
                if threshold is not None and 0<=threshold<=1:
                    estimate=dict(queenA5Probability=threshold,bd2Preferred="above" if denominator>0 else "below")
            scores[name]=dict(bd2MinusBe3=bounds,breakEvenA5ConditionalOnOtherWorldShares=estimate)
        results[opponent]=scores
    complete=all(x["result"]!="*" for x in branch_audit["stories"])
    robust=complete and all(v["bd2MinusBe3"][0]>0 for by in results.values() for v in by.values())
    save(base/"world-review.json", dict(worlds=by_move,priors=weights,alternativeGain=results,points=totals,
         numberOfPrivateDecisions=1,settingsPerMovePerWorld=4,fullGamesFromInitialPosition=False,
         protocolSha=sha(base/"protocol.json"),branchAuditSha=sha(base/"independent-review.json"),
         terminal=complete,robustDevelopmentPreferenceForBd2=robust))
    print(results)


if __name__=="__main__":
    with compute_slot("verify private histories, legal moves, clocks and all eight hidden-world returns"):
        review()
