"""Paired full games against submitted v7 comparing the opening schedule."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_opening_taper import build as builder, probe
from benchmarks.v8_opening_census import study as census

field,grid,parent=census.field,census.grid,census.parent
MODES=("eight","taper")


def roster(plan):
    games=[]
    for s in field.fixture(plan,"match"):
        if s["arm"]!="challenger":
            continue
        flip=((s["seed"]-plan["firstSeed"])//2)%2
        for mode in MODES:
            games.append(dict(s,mode=mode,id=s["id"].replace("challenger",mode),
                              whiteSeed=s["seed"]+100000*flip,blackSeed=s["seed"]+100000*(1-flip)))
    return games


def command(plan,spec,side,out,dest):
    if side!=spec["color"]:
        return grid.original_command(plan,spec,side,out,dest)
    cmd=field.jobs.actor(plan,dest/(side+".jsonl"),spec[side+"Seed"],out/"brain")
    cmd[1:1]=[f"{k}={v}" for k,v in probe.flags(spec["mode"]=="taper").items()]
    return [*cmd,"--laboratory"]


def preflight(plan,dest,spec):
    parity=census.native_probe(plan,dest,spec)
    private=probe.qualify(plan,ROOT/plan["output"]/"brain",ROOT/plan["stockfish"],ROOT/plan["modelPython"],
                          "w" if spec["white"] else "b")
    return dict(defaultParity=parity,privateTurns=private)


def audit(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,"command",command):
        field.play(plan,dest)
    row=field.read(dest/"audited.json")
    side=row["color"]
    seat=field.SIDES.index(side)
    with gzip.open(dest/"replay.json.gz","rt") as f:
        frames=json.load(f)["frames"]
    path=dest/(side+".jsonl.gz")
    turns={}
    if path.exists():
        with gzip.open(path,"rt") as f:
            turns={t["decision"]:t for t in map(json.loads,f)}
    else:
        assert row["forfeit"]
    buckets={k:Counter() for k in ("1-8","9-16","17+")}
    banks=[]
    for ply in range(1+seat,len(frames),2):
        if ply<=len(row["opening"]):
            continue
        n=1+ply//2
        group=buckets["1-8" if n<=8 else "9-16" if n<=16 else "17+"]
        before,after=frames[ply-1]["clocks"][seat],frames[ply]["clocks"][seat]
        banks.append(after)
        group.update(turns=1,charged=before+plan["clock"][1]-after)
        turn=turns.get(n,{})
        search=turn.get("decisionSource")=="search"
        if turn:
            assert turn["move"]==frames[ply]["move"]
        if ply+2<len(frames):
            reply=frames[ply+1]["move"]
            ret=turns.get(n+1,{})
            hit=search and ret.get("decisionSource")=="search" and reply in ret.get("priorDeepReplyMoves","").split()
            group.update(opportunities=1,replyPrepared=int(hit))
        if not search:
            group["fallbackOrMissing"]+=1
            continue
        taper=row["mode"]=="taper"
        assert ("taperBank" in turn)==taper and turn["openingActive"]==(taper or n<=8)
        active=turn.get("taperCensus") if taper else n<=8
        if active:
            assert 0<turn["censusCovered"]<=turn["censusTarget"]==turn["positions"]
            assert turn["censusComplete"]==(turn["censusCovered"]==turn["positions"])
            group.update(broadSearches=1,fullyCovered=int(turn["censusComplete"]),
                         covered=turn["censusCovered"],available=turn["positions"],
                         above256=int(turn["censusCovered"]>256),memoryStops=int(turn["censusMemoryStop"]))
        if taper:
            b=turn["taperBank"]
            assert abs(turn["taperRootSeconds"]-.5*b*min(1.,b/180.))<.002
            group["partialUsed"]+=int(turn["taperSoftStop"] and turn["iterations"]>0)
            group["tacticalRefills"]+=int(not active)
        group.update(iterations=turn["iterations"],construction=turn["constructionSeconds"])
    row["openingAudit"]={k:dict(v) for k,v in buckets.items()}
    row["minBankAfterMove"]=min(banks,default=None)
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (row["plies"]==0 or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"),row)


def summarize(plan,specs,rows):
    expected={s["id"]:s for s in specs}
    cells={(r["seed"],r["color"],r["mode"]):r for r in rows}
    assert len(cells)==len(expected)==len(rows)==400
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    strata=[[s for s in seeds if bool(cells[s,"white","eight"]["opening"])==forced] for forced in (False,True)]
    assert list(map(len,strata))==[50,50]
    for s in seeds:
        ref=cells[s,"white","eight"]
        for c in field.SIDES:
            for m in MODES:
                r=cells[s,c,m]
                assert all(ref[k]==r[k] for k in ("opening","whiteSeed","blackSeed","opponent")) and r["opponent"]=="v7"
    def interval(values):
        sets=[[values[s] for s in group] for group in strata]
        rng=random.Random(plan["bootstrapSeed"])
        samples=sorted(sum(sum(rng.choices(x,k=len(x))) for x in sets)/len(seeds) for _ in range(20000))
        return [samples[499],samples[19499]]
    shares,report={},{}
    for m in MODES:
        group=[r for r in rows if r["mode"]==m]
        points=[r["points"] for r in group]
        shares[m]={s:sum(cells[s,c,m]["points"] for c in field.SIDES)/2 for s in seeds}
        bins={}
        for name in ("1-8","9-16","17+"):
            totals=Counter()
            for r in group:totals.update(r["openingAudit"][name])
            bins[name]=dict(totals)
        low={}
        for threshold in (30,10,5):
            subset=[r for r in group if r["minBankAfterMove"] is not None and r["minBankAfterMove"]<threshold]
            low[str(threshold)]=dict(games=len(subset),points=sum(r["points"] for r in subset))
        report[m]=dict(points=sum(points),games=len(points),wins=points.count(1),draws=points.count(.5),losses=points.count(0),
            byColor={c:sum(r["points"] for r in group if r["color"]==c) for c in field.SIDES},
            byStart={k:sum(r["points"] for r in group if bool(r["opening"])==bool(i)) for i,k in enumerate(("natural","fourPly"))},
            paired95=interval(shares[m]),phases=bins,underSeconds=low,
            forfeits=[(r["id"],r["forfeit"],r["reason"]) for r in group if r["forfeit"]])
    diffs={s:shares["taper"][s]-shares["eight"][s] for s in seeds}
    ci=interval(diffs)
    later=report["taper"]["phases"]["9-16"]
    realized=later.get("above256",0)>0 and any(b.get("partialUsed",0)>0 for b in report["taper"]["phases"].values())
    return dict(arms=report,pairedDifference=sum(diffs.values())/len(seeds),pairedDifference95=ci,
                eligibleForFreshReplication=bool(realized and report["taper"]["points"]>=120 and
                    report["taper"]["paired95"][0]>.5 and ci[0]>0 and not any(r["forfeit"] for r in rows)))


def main():
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    out=ROOT/p["output"]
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
                raise RuntimeError("Repeated startup failures; hold admissions")
            audit(p,Path(sys.argv[2]))

if __name__=="__main__":
    main()
