"""Equal-clock three-arm comparison of additional search on the fast belief engine."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_fresh_growth import study as growth
from benchmarks.v7_origin_search.build import build, FLAG
from benchmarks.v7_origin_search.mechanics import audit, check, COHORTS, COUNT

grid,field=growth.grid,growth.field
base_command=growth.command


def qualify(plan,out):
    receipt=build(out)
    field.save(out/"mechanics.json",check(out/"brain", ROOT/plan["stockfish"], ROOT/plan["modelPython"]))
    return receipt


def roster(plan):
    return [dict(r, id=r["id"].replace("challenger",method),originMethod=method,
                 growth="ordinary" if method=="ordinary" else "joint",freshFloor=128)
            for r in field.fixture(plan,"match") if r["arm"]=="challenger" for method in plan["modes"]]


def command(plan,spec,side,out,dest):
    args=base_command(plan,spec,side,out,dest)
    if side==spec["color"] and spec["originMethod"]=="origin":
        args.insert(1,FLAG+"=origin")
    return args


def game(plan,dest):
    with patch.object(growth,"command",command):
        growth.game(plan,dest)
    row=field.read(dest/"audited.json")
    usage=Counter()
    path=dest/(row["color"]+".jsonl.gz")
    if path.exists():
        with gzip.open(path,"rt") as stream:
            for t in map(json.loads,stream):
                if t["decisionSource"]!="search":
                    assert not t.get("originStarted",False)
                    continue
                audit(t,"origin" if row["originMethod"]=="origin" else "joint")
                for k in ("originStarted","originCompared","originConflict","originSeconds"):
                    usage[k]+=t[k]
                for c in COHORTS:
                    for k in COUNT:
                        usage[c+k]+=t[c+k]
                if t["originConflict"]:
                    usage["bothVerified"]+=all(t[c+"Verified"]>0 for c in COHORTS)
                    usage["differentFromWindowLeader"]+=t["originPolicyLeader"]!=t["move"]
    else:
        assert row["forfeit"]
    row["originUsage"]=dict(usage)
    field.save(dest/"audited.json",row)


def summarize(plan,specs,rows):
    expected={r["id"]:r for r in specs}
    size=len(plan["openings"])
    assert len(rows)==len({r["id"] for r in rows})==len(expected)==2*size*len(plan["modes"])
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    assert len(seeds)==len({tuple(r["opening"]) for r in rows})==size
    def interval(values):
        rng=random.Random(plan["bootstrapSeed"])
        draws=sorted(sum(rng.choices(values,k=size))/size for _ in range(20000))
        return [draws[499],draws[19499]]
    arms,blocks={},{}
    for method in plan["modes"]:
        games=[r for r in rows if r["originMethod"]==method]
        cells={(r["seed"],r["color"]):r["points"] for r in games}
        assert len(games)==len(cells)==2*size
        block=blocks[method]=[mean(cells[s,c] for c in field.SIDES) for s in seeds]
        usage=Counter()
        for r in games:
            for key in ("usage","growthUsage","originUsage"):
                usage.update(r[key])
            usage["fallbackTurns"]+=r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        arms[method]=dict(points=sum(cells.values()),games=len(games),score95=interval(block),usage=dict(usage),
                          wdl=[sum(p==v for p in cells.values()) for v in (1,.5,0)],
                          forfeits=[r["id"] for r in games if r["forfeit"]])
    contrasts={}
    for control in ("joint","ordinary"):
        diff=[a-b for a,b in zip(blocks["origin"],blocks[control])]
        contrasts[control]=dict(difference=mean(diff),paired95=interval(diff))
    candidate=arms["origin"]
    passes=(candidate["score95"][0]>.5 and contrasts["joint"]["paired95"][0]>0 and
            contrasts["ordinary"]["difference"]>0 and candidate["usage"].get("bothVerified",0)>0
            and not any(a["forfeits"] for a in arms.values()))
    return dict(arms=arms,originMinus=contrasts,games=len(rows),qualifiesForFieldTest=passes)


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
