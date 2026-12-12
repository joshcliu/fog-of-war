"""Matched terminal games for four uses of a calibrated belief-time account."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_fresh_grid import study as grid
from benchmarks.v7_fresh_growth.mechanics import play
from benchmarks.v7_earned_search.build import build,FLAG,HERE,PARENT
from benchmarks.v7_earned_search.calibrate import calibrate

field=grid.field
actor=grid.command
MODES=("off","immediate","gated","directed")


def qualify(plan,out):
    evidence=calibrate()
    assert evidence["ratesNs"]==[110,363] and evidence==plan["calibration"]
    receipt=build(plan,out)
    subprocess.run(["c++","-O2","-std=c++17","-pthread","-I",out/"sources",HERE/"contract.cpp","-o",out/"contract"],check=True)
    contract=subprocess.check_output([out/"contract"],text=True)
    cases=json.loads((HERE.parent/"v7_fresh_growth/private.json").read_bytes())
    args=(ROOT/plan["stockfish"],ROOT/plan["modelPython"],cases[1],"ordinary",180,24)
    parent=play(PARENT/"brain",*args)
    for setting in ("off","directed"):
        with patch.dict("os.environ",{FLAG:setting}):
            row=play(out/"brain",*args)
        assert all(row[k]==parent[k] for k in row if k!="searchSeconds")
    field.save(out/"qualification.json",dict(contract=contract,reference=parent,calibration=evidence))
    return receipt


def roster(plan):
    return [dict(r,id=r["id"].replace("challenger",mode),earnedMethod=mode,freshFloor=128)
            for r in field.fixture(plan,"match") if r["arm"]=="challenger" for mode in MODES]


def command(plan,spec,side,out,dest):
    args=actor(plan,spec,side,out,dest)
    if side==spec["color"] and spec["earnedMethod"]!="off":
        args.insert(1,FLAG+"="+spec["earnedMethod"])
    return args


def game(plan,dest):
    with patch.object(grid,"command",command):
        grid.game(plan,dest)
    row=field.read(dest/"audited.json")
    mode=row["earnedMethod"]
    usage=Counter()
    log=dest/(row["color"]+".jsonl.gz")
    if not log.exists():
        assert row["forfeit"]
    else:
        credit=debit=0.
        with gzip.open(log,"rt") as f:
            for t in map(json.loads,f):
                if mode=="off":
                    assert "earnedMode" not in t
                    continue
                if "earnedMode" not in t:
                    assert t["decisionSource"]!="search"
                    continue
                assert t["earnedMode"]==mode
                assert t["earnedDeposit"]>=0 and t["earnedDebit"]>=0
                assert t["earnedCreditTotal"]>=credit and t["earnedDebitTotal"]>=debit
                credit,debit=t["earnedCreditTotal"],t["earnedDebitTotal"]
                assert abs(t["earnedBalance"]-(credit-debit))<1e-6
                grant=t.get("earnedAllowance",0.)
                assert 0<=grant<=1. and grant<=max(0.,t["earnedBalance"]+t["earnedDebit"])+1e-6
                extended=t.get("earnedExtended",False)
                if extended:
                    assert grant>=.1
                    assert mode=="immediate" or (t["earnedMeasured"] and
                        min(t["earnedGapA"],t["earnedGapB"])<-.01 and max(t["earnedGapA"],t["earnedGapB"])>.01)
                if t.get("earnedDirectedEdges"):
                    assert mode=="directed" and extended and t["earnedDirectedEdges"]<=t["earnedExtraEdges"]
                if grant and t["decisionSource"]=="search" and not extended:
                    assert t["move"]==t["earnedIntended"]
                usage["fundedTurns"]+=grant>0
                usage["measuredTurns"]+=t.get("earnedMeasured",False)
                usage["extendedTurns"]+=extended
                usage["changedTurns"]+=extended and t["earnedIntended"]!=t["move"]
                usage["extraEdges"]+=t.get("earnedExtraEdges",0)
                usage["directedEdges"]+=t.get("earnedDirectedEdges",0)
                for key in ("earnedFreshDirectedEdges","earnedPanelFresh","earnedPanelCarried"):
                    usage[key]+=t.get(key,0)
                usage["solverPasses"]+=t.get("earnedPasses",0)
        usage["creditSeconds"]=credit
        usage["spentSeconds"]=debit
    row["earnedUsage"]=dict(usage)
    field.save(dest/"audited.json",row)


def summarize(plan,specs,rows):
    expected={r["id"]:r for r in specs}
    assert len(rows)==len({r["id"] for r in rows})==len(expected)==400
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    assert len(seeds)==len({tuple(r["opening"]) for r in rows})==50
    def interval(vals):
        rng=random.Random(plan["bootstrapSeed"])
        boot=sorted(sum(rng.choices(vals,k=len(vals)))/len(vals) for _ in range(20000))
        return [boot[499],boot[19499]]
    blocks,arms={},{}
    for m in MODES:
        group=[r for r in rows if r["earnedMethod"]==m]
        cells={(r["color"],r["seed"]):r["points"] for r in group}
        assert len(cells)==len(group)==100
        block=blocks[m]=[mean(cells[c,s] for c in field.SIDES) for s in seeds]
        totals=Counter()
        for r in group:
            totals.update(r["earnedUsage"])
        arms[m]=dict(points=sum(cells.values()),wdl=[sum(v==a for v in cells.values()) for a in (1,.5,0)],
            byColor={c:sum(cells[c,s] for s in seeds) for c in field.SIDES},score95=interval(block),
            usage=dict(totals),forfeits=[r["id"] for r in group if r["forfeit"]])
    contrasts={}
    for a,b in (("directed","gated"),("gated","immediate"),("directed","immediate"),("directed","off")):
        diffs=[x-y for x,y in zip(blocks[a],blocks[b])]
        contrasts[a+"Minus"+b]=dict(delta=mean(diffs),paired95=interval(diffs))
    d=arms["directed"]
    passes=(sum(blocks["directed"][:12])*2>=15 and d["points"]>=60 and d["score95"][0]>.5 and
            contrasts["directedMinusgated"]["paired95"][0]>0 and contrasts["directedMinusoff"]["delta"]>0 and
            d["usage"].get("directedEdges",0)>0 and not any(a["forfeits"] for a in arms.values()))
    return dict(games=len(rows),arms=arms,contrasts=contrasts,qualifiesForIndependentTest=passes)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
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
