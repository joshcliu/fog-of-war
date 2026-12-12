"""Independently score matched seed pairs and inspect the last private decision of each loss."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
import statistics
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

def review(run):
    p=read(run/"protocol.json")
    terminal=read(run/"review.json")
    assert terminal["completedGames"]==104 and terminal["forfeits"]==0
    by=defaultdict(list)
    losses=defaultdict(list)
    games={}; histories={}
    for g in p["games"]:
        folder=run/g["arm"]/g["id"]/"game"
        assert read(folder/"audit.json")["passed"] and read(folder/"reply-audit.json")["passed"]
        result=read(folder/"summary.json")
        assert not result["failure"]
        if g["stage"]!="population":continue
        replay=read(folder/"replay.json")
        side=g["color"];white=side=="white"
        score=.5 if replay["result"]=="1/2-1/2" else float(replay["result"]==("1-0" if white else "0-1"))
        assert score==result["score"]
        events=[json.loads(l) for l in (folder/"candidate.jsonl").read_text().splitlines()]
        frames=replay["frames"];b=FowBoard()
        records={e["ply"]:e for e in events}
        assert len(records)==len(events)
        for frame in frames[1:]:
            ply=frame["ply"]-1
            if b.turn==white:
                e=records[ply];assert frame["move"]==e["move"] and observation(b,white)==frames[ply][side]
                if e["roots"]:assert all(observation(FowBoard(f),white)==frames[ply][side] for f in e["roots"])
            b.push_uci(frame["move"])
        mode=(g["arm"],g["opponent"])
        games[(*mode,g["seed"],side)]=score
        histories[(*mode,g["seed"],side)]=[f["move"] for f in frames[1:]]
        searches=[e for e in events if e["source"]=="search"]
        by[mode].append(dict(decisions=len(events),empty=sum(e["currentWorlds"]==0 for e in events),
            used=sum(e.get("contextReplies",{}).get("used",0)>0 for e in events),
            iterations=statistics.median([e["iterations"] for e in searches] or [0]),
            budget=statistics.median(e["decisionSeconds"] for e in events),score=score))
        if not score:
            e=events[-1];view=frames[e["ply"]][side];guard=e.get("kingGuard") or {}
            evidence=(guard.get("counts") or {}).get(e["move"])
            attackers=[]
            if replay["reason"]=="King capturable" and frames[-1]["ply"]==e["ply"]+1 and b.king(white) is not None:
                for sq in b.attackers(not white,b.king(white)):
                    attackers.append(dict(square=chess.square_name(sq),piece=b.piece_at(sq).symbol(),seenBefore=view[sq]))
            losses[mode].append(dict(id=g["id"],ply=e["ply"],move=e["move"],reason=replay["reason"],
                source=e["source"],worlds=e["currentWorlds"],searchIterations=e["iterations"],kingGuard=evidence,
                modeledUses=e.get("contextReplies",{}).get("used"),attackersAfterDecision=attackers))
    rng=np.random.default_rng(222116055)
    totals={}
    for op in p["opponents"]:
        seeds=sorted({s for _,o,s,_ in games if o==op})
        assert len(seeds)==12
        differences=np.array([sum(games["replies",op,s,c]-games["release",op,s,c] for c in ("white","black"))
                              for s in seeds])/2.
        boot=differences[rng.integers(0,12,(20000,12))].mean(axis=1)
        arms={}
        for arm in ("release","replies"):
            rows=by[arm,op]; assert len(rows)==24
            totalscore=sum(r["score"] for r in rows);assert totalscore==terminal["pointsOutOf24"][op][arm]
            defeat=losses[arm,op]
            arms[arm]=dict(points=totalscore,wins=sum(r["score"]==1 for r in rows),draws=sum(r["score"]==.5 for r in rows),
                losses=len(defeat),emptyFinalLosses=sum(not r["worlds"] for r in defeat),
                searchedFinalLosses=sum(r["source"]=="search" for r in defeat),
                emptyTurns=sum(r["empty"] for r in rows),decisions=sum(r["decisions"] for r in rows),
                modeledDecisions=sum(r["used"] for r in rows),
                medianGameSearchIterations=statistics.median(r["iterations"] for r in rows),
                medianGameMoveSeconds=statistics.median(r["budget"] for r in rows))
        divergences=[]
        for seed in seeds:
            for side in ("white","black"):
                first=histories["release",op,seed,side];second=histories["replies",op,seed,side]
                ply=next((i for i,(a,b) in enumerate(zip(first,second)) if a!=b),None)
                if ply is not None:
                    divergences.append(dict(seed=seed,color=side,ply=ply,actor=(ply%2==int(side=="black")),
                        release=first[ply],replies=second[ply],pointsChange=games["replies",op,seed,side]-games["release",op,seed,side]))
        totals[op]=dict(arms=arms,pairedDifferencePointsPerGame=float(differences.mean()),
            firstDivergences=divergences,firstDifferenceByCandidate=sum(d["actor"] for d in divergences),
            seedPair95=np.quantile(boot,[.025,.975]).tolist(),pairedPoints=terminal["pairedDifferences"][op])
    return dict(scores=totals,eligible=terminal["eligible"],losses={a+"/"+o:v for (a,o),v in losses.items()},
                source=sha(run/"review.json"))

if __name__=="__main__":
    with compute_slot("independent private-reply game review"):
        run=ROOT/"results/sketch5-contextual-replies-2026-11-16-v1"
        result=review(run)
        save(ROOT/"results/local-contextual-reply-games-2026-11-16-v1/review.json",result)
        print(json.dumps(result["scores"],indent=2))

