"""Recount the local branch-preparation field and quantify how much work was usable."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
from statistics import mean

ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/"results/local-v7-forecast-preparation-2026-11-22-v1"


def read(path):
    return json.loads(path.read_bytes())


def main():
    arms=("off","late","forecast")
    opponents=("v7","adaptive","capture")
    report=read(RUN/"match.json")
    rows=[json.loads(line) for line in (RUN/"match-closed.jsonl").read_text().splitlines()]
    expected={tuple(s) for s in read(RUN/"match-roster.json")}
    assert len(rows)==len(expected)==72
    groups=defaultdict(dict)
    cells=Counter()
    opportunities=Counter()
    relative_times=[]
    examples=[]
    for r in rows:
        key=r["seed"],r["side"],r["opponent"],r["arm"]
        assert key in expected
        expected.remove(key)
        folder=RUN/"match"/r["id"]
        assert read(folder/"audit.json")==r
        archive=folder/"replay.json.gz"
        assert hashlib.sha256(archive.read_bytes()).hexdigest()==r["replay"]
        with gzip.open(archive,"rt") as stream:
            game=json.load(stream)
        assert game["id"]==r["id"] and game["timeControl"]==dict(baseSeconds=180,incrementSeconds=2)
        score=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(r["side"]=="white"))
        assert score==r["points"] and game.get("failedSide")==r["forfeit"]
        groups[key[:3]][r["arm"]]=r
        cells[r["arm"],r["opponent"]]+=score
        if r["arm"]=="forecast":
            for g in r["grants"]:
                opportunities["total"]+=1
                opportunities["predicted"]+=int(g["prediction"]!="!")
                opportunities["matched"]+=int(g["correct"])
                opportunities["reused"]+=int(g["hits"]>0)
                assert not g["hits"] or g["correct"]
                span=g["seconds"]+g["deposit"]
                relative_times.append((g["seconds"],g["used"],span))
                if g["hits"]>0:
                    examples.append(dict(game=r["id"],turn=g["turn"],nodes=g["hits"],seconds=g["used"]))
    assert len(groups)==24 and not expected
    comparisons={}
    for comparator in ("off","late"):
        by_seed=defaultdict(lambda: defaultdict(list))
        for (seed,_,rival), group in groups.items():
            by_seed[rival][seed].append(group["forecast"]["points"]-group[comparator]["points"])
        assert all(len(gr)==2 for seeds in by_seed.values() for gr in seeds.values())
        panels={r:[mean(gr) for _,gr in sorted(seeds.items())] for r,seeds in by_seed.items()}
        rng=random.Random(2473763)
        draws=sorted(mean(mean(rng.choices(panels[r],k=len(panels[r]))) for r in opponents) for _ in range(10000))
        comparisons[comparator]=dict(gain=mean(mean(s) for s in panels.values()),interval=[draws[249],draws[9748]])
    totals={arm:sum(cells[arm,opp] for opp in opponents) for arm in arms}
    failures=[r["id"] for r in rows if r["forfeit"]]
    passed=(not failures and totals["forecast"]>=totals["off"]+2 and totals["forecast"]>=totals["late"]+1
            and cells["forecast","v7"]>cells["off","v7"]
            and all(cells["forecast",o]>=cells["off",o] for o in ("adaptive","capture")))
    assert bool(passed)==report["advance"]
    for arm in arms:
        assert report["arms"][arm]["points"]==totals[arm]
        assert all(report["arms"][arm]["styles"][o]["points"]==cells[arm,o] for o in opponents)
    spent,used,available=map(sum,zip(*relative_times))
    result=dict(games=len(rows),points=totals,opponents={o:{a:cells[a,o] for a in arms} for o in opponents},
                qualified=bool(passed),forfeits=failures,gainsPerAssignment=comparisons,
                forecast=dict(counts=dict(opportunities),secondsSpent=spent,secondsDirectlyReused=used,
                              availableAcrossGrants=available,fractionOfAllowanceSpent=spent/available,
                              fractionOfAllowanceDirectlyReused=used/available,
                              reusedSecondsPerGame=used/24,largestReuse=max(examples,key=lambda r:r["seconds"]) if examples else None))
    out=RUN/"independent-playing-audit.json"
    if out.exists():
        assert read(out)==result
    else:
        with out.open("x") as f:
            json.dump(result,f,indent=2)
    print(json.dumps(result))


if __name__=="__main__":
    main()
