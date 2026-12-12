"""Matched time-by-width panel and a fresh, gated replication of a single policy."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_carry_cutoffs import analysis, build as builder, diagnostic
from benchmarks.v8_opening_taper import study as taper

field,grid,parent=taper.field,taper.grid,taper.parent


def make_roster(plan,stage,modes):
    panel=plan["panels"][stage]
    result=[]
    for i,opening in enumerate(panel["openings"]):
        seed=panel["firstSeed"]+i
        flip=(i//2)%2
        for color in field.SIDES:
            for mode in modes:
                result.append(dict(id=f"v7-{seed}-{mode}-{color}",stage=stage,seed=seed,
                    opening=opening,arm="challenger",opponent="v7",color=color,mode=mode,
                    whiteSeed=seed+100000*flip,blackSeed=seed+100000*(1-flip)))
    return result


def command(plan,spec,side,out,dest):
    if side!=spec["color"]:
        return grid.original_command(plan,spec,side,out,dest)
    args=field.jobs.actor(plan,dest/(side+".jsonl"),spec[side+"Seed"],out/"brain")
    args[1:1]=[f"{k}={v}" for k,v in diagnostic.flags(plan["cells"][spec["mode"]]).items()]
    return [*args,"--laboratory"]


def preflight(plan,dest,spec):
    parity=taper.census.native_probe(plan,dest,spec)
    trial=diagnostic.qualify(plan,ROOT/plan["output"]/"brain",ROOT/plan["stockfish"],ROOT/plan["modelPython"],
                             "w" if spec["white"] else "b")
    return dict(defaultParity=parity,cutoffs=trial)


def audit(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,"command",command):
        field.play(plan,dest)
    row=field.read(dest/"audited.json")
    side=row["color"];seat=field.SIDES.index(side)
    settings=plan["cells"][row["mode"]]
    with gzip.open(dest/"replay.json.gz","rt") as f:
        frames=json.load(f)["frames"]
    trace=dest/(side+".jsonl.gz")
    turns={}
    if trace.exists():
        with gzip.open(trace,"rt") as f:turns={t["decision"]:t for t in map(json.loads,f)}
    else:
        assert row["forfeit"]
    groups={name:Counter() for name in analysis.PHASES}
    banks=[]
    for ply in range(1+seat,len(frames),2):
        if ply<=len(row["opening"]):continue
        n=1+ply//2
        g=groups["1-8" if n<=8 else "9-16" if n<=16 else "17+"]
        before,after=frames[ply-1]["clocks"][seat],frames[ply]["clocks"][seat]
        banks.append(after)
        g.update(turns=1,charged=before+plan["clock"][1]-after)
        t=turns.get(n,{})
        search=t.get("decisionSource")=="search"
        if t:assert t["move"]==frames[ply]["move"]
        if ply+2<len(frames):
            ret=turns.get(n+1,{})
            actual=frames[ply+1]["move"]
            forecast=search and ret.get("decisionSource")=="search" and actual in ret.get("priorDeepReplyMoves","").split()
            g.update(returns=1,previouslySearched=int(forecast),searchedAndKept=int(forecast and settings["carry"]))
        if not search:
            g["fallbackOrMissing"]+=1
            continue
        wallet=diagnostic.verify(t,settings)
        g.update(searches=1,reusedActual=t["carriedWorlds"]-t["offPathWorlds"],reusedAll=t["carriedWorlds"],
                 eligibleForCarry=t["eligibleOldPaths"],fresh=t["freshWorlds"],iterations=t["iterations"],
                 construction=t["constructionSeconds"],freshWithChosenReply=t.get("freshRootsWithChosenReply",0),
                 rootStops=int(t["widthStop"]),timeStops=int(t["taperSoftStop"]),
                 fixedTimeStop=int(t["taperSoftStop"] and settings["seconds"]>0 and wallet>settings["seconds"]),
                 bothStops=int(t["taperSoftStop"] and t["widthStop"]),
                 memoryStops=int(t["censusMemoryStop"]),fullyCovered=int(t["censusComplete"]),
                 partialSolved=int((t["widthStop"] or t["taperSoftStop"]) and t["iterations"]>0),
                 carriedPastTarget=int(settings["roots"]>0 and t["compatibleBeforeRefill"]>settings["roots"]))
        if t["taperCensus"]:
            g.update(censusTurns=1,covered=t["censusCovered"],possible=t["censusTarget"])
    row.update(openingAudit={k:dict(v) for k,v in groups.items()}, minBank=min(banks,default=None))
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (not row["plies"] or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"),row)


def execute(plan,path,stage,specs,lanes):
    out=ROOT/plan["output"]
    def run(part,games):
        with patch.object(parent,"__file__",__file__):
            rows=parent.execute(plan,path,part,games,lanes)
        field.save(out/(part+"-startups.json"),grid.audit_starts(sorted((out/part).glob("*/startup.jsonl")),1))
        summary=analysis.summarize(plan,games,rows,part)
        field.save(out/(part+"-summary.json"),summary)
        return rows,summary
    assert stage=="match"
    rows,screen=run(stage,specs)
    nominee=screen["nominee"]
    if nominee:
        binary=grid.engine.digest(out/"brain")
        assert binary==field.read(out/"build.json")["brain"]
        field.save(out/"locked-candidate.json",dict(mode=nominee,settings=plan["cells"][nominee],
            brain=binary,flags=diagnostic.flags(plan["cells"][nominee]),release=plan["release"]))
        other=make_roster(plan,"confirmation",[analysis.ANCHOR,nominee])
        run("confirmation",other)
        assert grid.engine.digest(out/"brain")==binary
    return rows


def final_report(plan,specs,rows):
    out=ROOT/plan["output"]
    screen=field.read(out/"match-summary.json")
    receipt=out/"confirmation-summary.json"
    confirmed=field.read(receipt) if receipt.exists() else None
    return dict(screen=screen,confirmation=confirmed,
                qualifiesForIndependentReplication=bool(confirmed and confirmed["nominee"]==screen["nominee"]))


def main():
    path=Path(sys.argv[1]).resolve()
    p=field.read(path)
    out=ROOT/p["output"]
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda cls,d,n,log:limit(cls,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(p["id"]),patch.multiple(field.jobs,execute=execute,probe=preflight),
                  patch.multiple(grid,build=builder.build,roster=lambda p:make_roster(p,"match",p["cells"]),
                                 summarize=final_report,__file__=__file__)):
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
