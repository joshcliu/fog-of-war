"""Conditional terminal scores; the independent blocks are the eight shared seed streams."""
import json
from collections import Counter
from pathlib import Path
import random

def points(e):
    return {"1-0":1.0,"1/2-1/2":0.5,"0-1":0.0}[e["result"]]

def score(directory):
    p=json.loads((directory/"protocol.json").read_text())
    boards=json.loads((directory/"panel.json").read_text())
    rows=[json.loads(line) for line in (directory/"closed.jsonl").read_text().splitlines()]
    bykey={(row["id"],row["seed"]):row for row in rows}
    assert set(bykey)=={(b["id"],s) for b in boards for s in p["seeds"]} and len(rows)==len(bykey)==96
    mass=sum(b["prior"] for b in boards)
    board_rows=[]; paired=[]; seedstats=[]; basics={}; outcomes=Counter()
    for name in p["moves"]:
        ends=[row["arms"][name] for row in rows]
        basics[name]=dict(games=len(ends),points=sum(points(v["ending"]) for v in ends),
            WDL=dict(Counter(v["ending"]["result"] for v in ends)),forfeits=sum(v["ending"]["failedSide"] is not None for v in ends))
    def summarize(items):
        stats={"pairs":len(items),"pairedIdenticalBlackReply":sum(r["arms"]["rd8"]["blackReply"]==r["arms"]["rg1"]["blackReply"] and r["arms"]["rd8"]["blackReply"] is not None for r in items)}
        for name in p["moves"]:
            vs=[r["arms"][name] for r in items]
            stats[name]=dict(points=sum(points(v["ending"]) for v in vs),
                blackKingCapturable=sum(v["blackLeavesKingCapturable"] for v in vs),
                blackFirstReplies=dict(Counter(str(v["blackReply"]) for v in vs)))
        return stats
    for b in boards:
        vs=[bykey[b["id"],s] for s in p["seeds"]]
        sums=summarize(vs)
        board_rows.append(dict(id=b["id"],fen=b["fen"],weight=b["prior"]/mass,
            predictedImmediateWin=b["modelPredictsImmediateWin"],**sums,
            delta=(sums["rd8"]["points"]-sums["rg1"]["points"])/len(vs)))
    for seed in p["seeds"]:
        weighted={a:0. for a in p["moves"]}
        for b in boards:
            obs=bykey[b["id"],seed]["arms"]
            for name in weighted: weighted[name]+=b["prior"]/mass*points(obs[name]["ending"])
            delta=points(obs["rd8"]["ending"])-points(obs["rg1"]["ending"])
            outcomes["Rd8Higher" if delta>0 else "Rg1Higher" if delta<0 else "tied"]+=1
        seedstats.append(dict(seed=seed,**weighted))
        paired.append(weighted["rd8"]-weighted["rg1"])
    rng=random.Random(p["bootstrapSeed"])
    interval=sorted(sum(rng.choices(paired,k=len(paired)))/len(paired) for _ in range(20000))
    avg=sum(paired)/len(paired)
    predicted=[b for b in boards if b["modelPredictsImmediateWin"]]
    sub=[bykey[b["id"],s] for b in predicted for s in p["seeds"]]
    return dict(pairs=len(rows),raw=basics,pairedOutcomes=outcomes,conditionalPriorMass=mass,
        conditionalMeanPoints={arm:sum(r[arm] for r in seedstats)/len(seedstats) for arm in p["moves"]},
        conditionalDelta=avg,seedBootstrap95=[interval[499],interval[19499]],
        maxMagnitudeDangerBoardLossForBreakEven=mass*avg/(1-mass),restrictedWholeSpotBound=[mass*avg-(1-mass),mass*avg+(1-mass)],
        blackFirstReplyBySharedView={str(v):summarize([bykey[b["id"],s] for b in boards if b["identicalBlackView"]==v for s in p["seeds"]]) for v in (True,False)},
        sevenPredictedBoards={"ids":[b["id"] for b in predicted],"pairs":len(sub),"results":summarize(sub)},
        perSeed=seedstats,perBoard=board_rows)
