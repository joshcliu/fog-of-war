"""Measure how well an existing spatial field policy predicts Greek Gift outside openings."""
from collections import defaultdict
from hashlib import sha256
import math
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.move_baseline import Policy, examples, phase
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, inventory, read, save
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.public_prior.inference import Prior


def main():
    base=ROOT/"results/sketch5-public-prior-foundation-2026-11-12-v2"
    converted=read(base/"conversion.json")
    nets=[]
    for r in converted["reports"]:
        path=base/f"current-{r['seed']}.json"
        assert sha256(path.read_bytes()).hexdigest()==r["convertedSha256"] and r["passed"]
        nets.append(Prior(path))
    assert len(nets)==2
    train, dev=inventory()
    simple=Policy()
    for r in train:
        for ex in examples(read(ROOT/r["file"]),r["side"]):
            simple.learn(ex)
    groups=defaultdict(list)
    for side,ids in dev.items():
        for gid in ids:
            g=read(DATA/"replays"/(gid+".json"))
            assert g["id"]==gid and g["createdAt"][:10]>="2026-11-17" and g[side]=="Greek Gift" and g[side+"Version"]==30
            game=defaultdict(list)
            paired=zip(export_actor(g,side),examples(g,side),strict=True)
            for turn,(row,ex) in enumerate(paired,1):
                probs=[n(row["features"]) for n in nets]
                legal=row["features"]["legal"]
                full={m:(probs[0][m]+probs[1][m])*.5 for m in legal}
                order=sorted(legal,key=lambda m:(-full[m],m))
                action=row["target"]
                q,_=simple.predict(ex)
                game[phase(turn)].append(dict(hit=float(order[0]==action),inThree=float(action in order[:3]),
                    neuralNll=-math.log(full[action]),countNll=-math.log(q[legal.index(action)]),
                    uniformNll=math.log(len(legal))))
            for band,items in game.items():
                groups[(side,band)].append(dict(id=gid,turns=len(items),
                   metrics={k:statistics.fmean(i[k] for i in items) for k in items[0]}))
    report={}
    for (side,band),games in groups.items():
        report[side+"-"+band]=dict(games=len(games),turns=sum(g["turns"] for g in games),
            **{k:statistics.fmean(g["metrics"][k] for g in games) for k in games[0]["metrics"]})
    passes=all(report[s+"-13+"]["inThree"]>=.60 for s in ("white","black"))
    save(OUT/"field-prior.json",dict(byPhase=report,lateTopThreeGate=passes,grouping="one vote per game within phase",
        frozenWeights=[r["convertedSha256"] for r in converted["reports"]],
        metric="Unweighted average of two frozen probability distributions. Descriptive phase slices. The inherited top-three gate is 60 percent for both colors after turn twelve. No fitting of neural weights or selection on the new games."))
    print({s:report[s+"-13+"] for s in ("white","black")})


if __name__=="__main__":
    with compute_slot("Score the frozen public field policy on independent Greek Gift v30 games"):
        main()
