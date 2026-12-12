"""Transfer calibration of raw private king-loss estimates on actual chosen actions."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import fmean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/local-king-risk-calibration-2026-11-14-v1.json"


def load_games(folder, expected):
    games=[]
    for path in sorted(folder.glob("population-*/game/replay.json")):
        replay=read(path)
        s=read(path.with_name("summary.json"))
        side=s["color"]
        ply_end=len(replay["frames"])-1
        points=s["score"]
        assert s["failure"] is None and replay["result"] in ("1-0","0-1","1/2-1/2")
        entries=[]
        for r in map(json.loads,path.with_name("candidate.jsonl").read_text().splitlines()):
            a=r["move"]
            ply=r["ply"]
            assert replay["frames"][ply+1]["move"]==a and (ply%2==0)==(side=="white")
            g=r.get("kingGuard") or {}
            if r["source"]!="search" or not g.get("completed") or (g["endpoint"],g["digest"])!=(r["endpoint"],r["digest"]):
                continue
            n,h=g.get("counts",{}).get(a,[0,0])
            if n<=0 or n!=g["worlds"]:
                continue
            risk=h/n
            b=sum(risk>cut for cut in (0.,.02,.10,.25))
            loss=int(ply+1==ply_end and points==0 and replay["reason"]=="King capturable")
            entries.append([b,risk,loss])
        assert entries
        games.append(dict(id=replay["id"],opponent=s["opponent"],seed=s["seed"],rows=entries,traceSha=sha(path.with_name("candidate.jsonl"))))
    assert len(games)==expected
    return games


def aggregate(games):
    data=defaultdict(Counter)
    for g in games:
        for b,r,y in g["rows"]:
            data[b].update(dict(n=1,observed=y,expected=r))
    return data


def main():
    plan=read(PLAN)
    train=load_games(ROOT/plan["train"],72)
    t=aggregate(train)
    weights={b:(r["observed"]+40*r["expected"]/r["n"])/(r["n"]+40) for b,r in t.items()}
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    save(out/"fit.json",dict(rates=weights,training=t))
    test=load_games(ROOT/plan["evaluation"],48)
    totals=aggregate(test)
    raw=[]
    adjusted=[]
    pairs=defaultdict(list)
    for g in test:
        raw.append(fmean((r-y)**2 for _,r,y in g["rows"]))
        adjusted.append(fmean((weights.get(b,r)-y)**2 for b,r,y in g["rows"]))
        pairs[g["opponent"],g["seed"]].append(raw[-1]-adjusted[-1])
    assert len(pairs)==24 and all(len(v)==2 for v in pairs.values())
    rng=random.Random(11427701)
    diffs=[fmean(v) for v in pairs.values()]
    sims=sorted(fmean(rng.choices(diffs,k=len(diffs))) for _ in range(5000))
    interval=[sims[124],sims[4874]]
    events=sum(r["observed"] for r in totals.values())
    result=dict(trainingGames=len(train),evaluationGames=len(test),evaluationBins=totals,actualLosses=events,
                expectedLosses=sum(r["expected"] for r in totals.values()),rawBrier=fmean(raw),fitBrier=fmean(adjusted),
                improvement=fmean(diffs),pairedInterval=interval,passed=events>=15 and interval[0]>0,
                protocolSha=sha(PLAN),sourceSha=sha(Path(__file__)),fitSha=sha(out/"fit.json"))
    save(out/"cases.json",[dict(id=g["id"],traceSha=g["traceSha"]) for g in train+test])
    save(out/"result.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("transfer calibration of private immediate king risk on played moves"):
        main()
