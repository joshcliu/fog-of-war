"""Equal-clock measurements of reply-disagreement allocation against submitted v7."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import statistics
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_fresh_growth import study as growth
from benchmarks.v7_reply_allocation.build import FLAG, MODES, build
from benchmarks.v7_reply_allocation.mechanics import COUNTERS, audit, check

field=growth.field
grid=growth.grid
growth_command=growth.command


def qualify(plan,out):
    receipt=build(out)
    field.save(out/"allocation-mechanics.json",check(out/"brain",ROOT/plan["stockfish"],ROOT/plan["modelPython"]))
    return receipt


def roster(plan):
    return [dict(r,id=r["id"].replace("challenger",mode),growth="joint",allocation=mode,freshFloor=128)
            for r in field.fixture(plan,"match") if r["arm"]=="challenger" for mode in plan["modes"]]


def command(plan,spec,side,out,dest):
    args=growth_command(plan,spec,side,out,dest)
    if side==spec["color"]:
        args.insert(1, FLAG+"="+spec["allocation"])
    return args


def game(plan,dest):
    with patch.object(growth,"command",command):
        growth.game(plan,dest)
    row=field.read(dest/"audited.json")
    totals=Counter()
    log=dest/(row["color"]+".jsonl.gz")
    if log.exists():
        with gzip.open(log,"rt") as f:
            for t in map(json.loads,f):
                if t["decisionSource"]!="search":
                    assert not t.get("allocationStarted",False)
                    continue
                audit(t,row["allocation"])
                totals.update({k:t[k] for k in COUNTERS})
                totals["activeTurns"]+=int(t["allocationFollows"]>0)
                totals["differentFinalMove"]+=int(bool(t["allocationFirst"]) and t["allocationFirst"]!=t["move"])
    else:
        assert row["forfeit"]
    row["allocationUsage"]=dict(totals)
    field.save(dest/"audited.json",row)


def summarize(plan,specs,rows):
    by_id={r["id"]:r for r in specs}
    assert len(rows)==len({r["id"] for r in rows})==len(by_id)==300
    assert all(all(r[k]==v for k,v in by_id[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    assert len(seeds)==len({tuple(r["opening"]) for r in rows})==50

    def interval(values):
        rng=random.Random(plan["bootstrapSeed"])
        draws=sorted(sum(rng.choices(values,k=50))/50 for _ in range(20000))
        return [draws[499],draws[19499]]

    arms,blocks={},{}
    for m in MODES:
        sample=[r for r in rows if r["allocation"]==m]
        cells={(r["seed"],r["color"]):r["points"] for r in sample}
        assert len(sample)==len(cells)==100
        blocks[m]=[statistics.mean(cells[s,c] for c in field.SIDES) for s in seeds]
        usage=Counter()
        for r in sample:
            for k in ("usage","growthUsage","allocationUsage"):
                usage.update(r[k])
            usage["fallbackTurns"]+=r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        arms[m]=dict(points=sum(cells.values()),games=100,score95=interval(blocks[m]),usage=dict(usage),
                     wdl=[sum(p==v for p in cells.values()) for v in (1,.5,0)],
                     forfeits=[r["id"] for r in sample if r["forfeit"]])
    contrasts={}
    for m in ("blind","joint"):
        delta=[a-b for a,b in zip(blocks["disagreement"],blocks[m])]
        contrasts[m]=dict(difference=statistics.mean(delta),paired95=interval(delta))
    candidate=arms["disagreement"]
    qualifies=(candidate["points"]>=60 and candidate["score95"][0]>.5 and contrasts["blind"]["paired95"][0]>0
               and contrasts["joint"]["difference"]>0 and all(not a["forfeits"] for a in arms.values())
               and candidate["usage"].get("allocationFollows",0)>0)
    return dict(games=300,arms=arms,disagreementMinus=contrasts,qualifiesForFurtherTesting=qualifies)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limit(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]),patch.multiple(grid,build=qualify,roster=roster,summarize=summarize,__file__=__file__):
                grid.run(plan,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; hold further admissions")
            game(plan,Path(sys.argv[2]))
