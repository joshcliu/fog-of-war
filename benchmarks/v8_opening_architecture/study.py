"""Matched, four-arm evaluation against the submitted Linux v7 actor."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_opening_architecture import build as builder, probe as diagnostic
from benchmarks.v8_opening_census import study as census

parent,grid,field=census.parent,census.grid,census.field
MODES=diagnostic.MODES


def roster(plan):
    specs=[]
    for s in field.fixture(plan,"match"):
        if s["arm"]!="challenger":continue
        flip=((s["seed"]-plan["firstSeed"])//2)%2
        for mode in MODES:
            specs.append(dict(s,mode=mode,id=s["id"].replace("challenger",mode),
                              whiteSeed=s["seed"]+100000*flip,blackSeed=s["seed"]+100000*(1-flip)))
    return specs


def command(p,s,side,out,dest):
    if side!=s["color"]:
        return grid.original_command(p,s,side,out,dest)
    args=field.jobs.actor(p,dest/(side+".jsonl"),s[side+"Seed"],out/"brain")
    args[1:1]=[f"{k}={v}" for k,v in diagnostic.flags(s["mode"]).items()]
    return [*args,"--laboratory"]


def preflight(p,dest,spec):
    parity=census.native_probe(p,dest,spec)
    out=ROOT/p["output"]
    checks=diagnostic.probe(p,out/"brain",ROOT/p["stockfish"],ROOT/p["modelPython"],"w" if spec["white"] else "b")
    assert checks["memory"]["memoryInherited"] and checks["combined"]["memoryInherited"]
    return dict(releaseParity=parity,privateOpening=checks)


def audit(p,dest):
    grid.ready(p,dest)
    with patch.object(field,"command",command):field.play(p,dest)
    row=field.read(dest/"audited.json")
    color=row["color"];seat=field.SIDES.index(color);memory,decay=MODES[row["mode"]]
    with gzip.open(dest/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
    work=Counter()
    for side in field.SIDES:
        f=dest/(side+".jsonl.gz")
        if not f.exists():
            assert row["forfeit"];continue
        with gzip.open(f,"rt") as stream:
            for t in map(json.loads,stream):
                if side!=color:
                    assert "memoryInherited" not in t and "folded" not in t
                    continue
                ply=2*t["decision"]-1+seat
                if t["decisionSource"]!="search" or ply>=len(frames):continue
                assert frames[ply]["move"]==t["move"] and t["rootTarget"]==256
                assert ("memoryInherited" in t)==bool(memory) and ("folded" in t)==bool(decay)
                for key in ("memoryInherited","memoryAmbiguous","memorySeconds","folded","awoken","skippedPasses",
                            "decaySeconds","decayScanned","protected","decayDuplicates"):
                    work[key]+=t.get(key,0)
                work["memoryTurns"]+=bool(t.get("memoryInherited"))
                work["foldedTurns"]+=bool(t.get("folded"))
                work["solverSkipTurns"]+=bool(t.get("skippedPasses"))
                if t["decision"]<=8:
                    assert t["openingActive"] and t["censusCovered"]<=t["censusTarget"]
                    work["censusTargets"]+=t["censusTarget"];work["censusCovered"]+=t["censusCovered"]
                    work["openingSeconds"]+=frames[ply-1]["clocks"][seat]+p["clock"][1]-frames[ply]["clocks"][seat]
                    work["openingDecisions"]+=1;work["openingIterations"]+=t["iterations"]
                    if ply+1<len(frames):
                        work["forecastOpportunities"]+=1
                        if "openingReplyDistribution" in t:
                            q=t["openingReplyDistribution"]
                            assert abs(sum(q.values())+t["terminalReplyMass"]-1.)<1e-5
                            prob=q.get(frames[ply+1]["move"],0.)
                            work["forecasts"]+=1;work["misses"]+=prob==0
                            work["logLoss"]-=math.log(max(1e-6,prob))
                            work["modeledReplyMass"]+=t["modeledReplyMass"]
    row["openingAudit"]=dict(work)
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (row["plies"]==0 or "startup" in row["reason"].lower()):
        field.save(ROOT/p["output"]/"startup-failures"/(row["id"]+".json"),row)


def summarize(p,specs,rows):
    expected={s["id"]:s for s in specs}
    cells={(r["seed"],r["color"],r["mode"]):r for r in rows}
    assert len(expected)==len(cells)==len(rows)==400
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    report,blocks={},{}
    for mode in MODES:
        sample=[r for r in rows if r["mode"]==mode]
        work=Counter()
        for r in sample:work.update(r["openingAudit"])
        report[mode]=dict(games=len(sample),points=sum(r["points"] for r in sample),
            byColor={color:sum(r["points"] for r in sample if r["color"]==color) for color in field.SIDES},
            forfeits=[(r["id"],r["forfeit"],r["reason"]) for r in sample if r["forfeit"]],
            fallbacks=sum(r["seats"].get(r["color"],{}).get("fallbackTurns",0) for r in sample),work=dict(work),
            meanLogLoss=work["logLoss"]/work["forecasts"] if work["forecasts"] else None)
        blocks[mode]={s:sum(cells[s,c,mode]["points"] for c in field.SIDES)/2 for s in seeds}
    contrasts={}
    def contrast(label,terms):
        diffs={s:sum(mult*blocks[m][s] for mult,m in terms) for s in seeds}
        # Both colors stay in the same block and natural / prescribed proportions stay fixed.
        strata=[[diffs[s] for s in seeds if bool(cells[s,"white","control"]["opening"])==preset] for preset in (False,True)]
        rng=random.Random(p["bootstrapSeed"])
        draws=sorted(sum(sum(rng.choices(v,k=len(v))) for v in strata)/len(seeds) for _ in range(12000))
        contrasts[label]=dict(delta=sum(diffs.values())/len(seeds),paired95=[draws[299],draws[11699]],
                              simultaneousLower=draws[99])
    for m in ("memory","decay","combined"):contrast(m,[(1,m),(-1,"control")])
    contrast("interaction",[(1,"combined"),(-1,"memory"),(-1,"decay"),(1,"control")])
    for m in ("memory","decay","combined"):
        w=report[m]["work"];memory,decay=MODES[m]
        use=(not memory or w.get("memoryTurns",0)>0) and (not decay or w.get("solverSkipTurns",0)>0)
        report[m]["eligibleForReplication"]=bool(use and report[m]["points"]>=60 and
                   contrasts[m]["simultaneousLower"]>0 and not report[m]["forfeits"] and not report["control"]["forfeits"])
    return dict(arms=report,contrasts=contrasts)


def main():
    path=Path(sys.argv[1]).resolve()
    p=field.read(path);out=ROOT/p["output"]
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda cls,d,n,log:limited(cls,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(p["id"]),patch.object(parent,"__file__",__file__),
                  patch.multiple(field.jobs,execute=parent.execute,probe=preflight),
                  patch.multiple(grid,build=builder.build,roster=roster,summarize=summarize,__file__=__file__)):
                grid.run(p,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((out/"startup-failures").iterdir()))>=p["startupFailureHold"]:
                raise RuntimeError("Repeated startup failure; hold admissions")
            audit(p,Path(sys.argv[2]))

if __name__=="__main__":main()
