"""Run each opening census and give its 256-root control the observed turn charges."""
import gzip
import json
import os
from collections import Counter
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_opening_census.build import build, HERE
from benchmarks.v8_opening_reply_carry import study as parent
from benchmarks.v5_deadline_reserve.player import wire

field,grid=parent.field,parent.grid
native_probe=field.jobs.probe

def charges(plan,spec):
    match=spec["id"].replace("-ordinary-","-prepared-")
    row=field.read(ROOT/plan["output"]/"coverage"/match/"audited.json")
    assert row["id"]==match and all(row[k]==spec[k] for k in ("seed","whiteSeed","blackSeed","color","opening"))
    return row["openingCharges"]

def command(plan,spec,side,out,dest):
    args=parent.command(plan,spec,side,out,dest)
    if side==spec["color"] and spec["mode"]=="ordinary":
        grants=charges(plan,spec)
        args.insert(1,"FOGITOS_OPENING_GRANTS="+" ".join(str(4. if n is None else n) for n in grants))
    return args

def mechanics(plan,brain,engine,python,case,mode="prepared"):
    env=dict(os.environ,FOW_TACTICAL32="tactical",FOGITOS_EXACT_BELIEF="1",FOGITOS_TARGET_256="1",
        FOGITOS_FRESH_GROWTH="joint", FOGITOS_OPENING_CARRY=mode,FOGITOS_ADD_128="0",
        FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
        FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=str(python),
        OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    if mode=="ordinary":env["FOGITOS_OPENING_GRANTS"]="7 7 7 7 7 7 7 7"
    payload=b"".join(wire(i,"-",t["forced"],180,time.monotonic()+178,t["views"]) for i,t in enumerate(case["turns"],1))
    run=subprocess.run([brain,"candidate",case["side"],str(plan["probeSeed"]),engine,"0"],
        input=payload,env=env,capture_output=True,timeout=190)
    if run.returncode:
        raise RuntimeError(run.stderr.decode()[-1500:])
    ready,*lines=run.stdout.splitlines()
    assert ready==b"READY" and len(lines)==len(case["turns"])
    turns=list(map(json.loads,lines))
    assert all(row["choice"]==t["forced"] and not row["openingActive"] for t,row in zip(case["turns"][:-1],turns[:-1]))
    row=turns[-1]
    assert row["choice"] in row["strategy"] and row["positions"]==case["positions"]
    if mode=="ordinary":
        assert case["decision"]==8 and row["openingActive"] and "censusTarget" not in row
        assert row["freshWorlds"]<=256 and abs(row["openingAllowance"]+row["beliefSeconds"]-7.)<.001
        assert row["openingSearchElapsed"]+row["beliefSeconds"]>=6.8
    elif case["decision"]==8:
        assert row["censusComplete"] and row["censusTarget"]==row["censusCovered"]==case["positions"]>512
        assert row["freshWorlds"]>512 and row["openingAllowance"]>=row["constructionSeconds"]+3.99
    else:
        assert case["decision"]==9 and not row["openingActive"] and "censusTarget" not in row
        assert row["requestedFresh"]<=256
    return dict(source=case["source"],turn=case["decision"],choice=row["choice"],positions=row["positions"],
                fresh=row["freshWorlds"],covered=row.get("censusCovered"),seconds=row["constructionSeconds"],
                mode=mode,searchSeconds=row["openingSearchElapsed"])

def probe(plan,dest,spec):
    parity=native_probe(plan,dest,spec)
    checks=[]
    for case in field.read(HERE/"private.json"):
        if case["side"]!=("w" if spec["white"] else "b"):continue
        for mode in (("prepared","ordinary") if case["side"]=="b" else ("prepared",)):
            checks.append(mechanics(plan,ROOT/plan["output"]/"brain",ROOT/plan["stockfish"],ROOT/plan["modelPython"],case,mode))
    return dict(parity=parity,privateChecks=checks)

def game(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,"command",command):
        field.play(plan,dest)
    row=field.read(dest/"audited.json")
    side=row["color"]
    seat=field.SIDES.index(side)
    with gzip.open(dest/"replay.json.gz","rt") as f:
        frames=json.load(f)["frames"]
    trace=dest/(side+".jsonl.gz")
    turns={}
    if trace.exists():
        with gzip.open(trace,"rt") as f:
            turns={t["decision"]:t for t in map(json.loads,f)}
    counts=Counter()
    clock=[None]*8
    paired=charges(plan,row) if row["mode"]=="ordinary" else None
    for n in range(1,10):
        i=2*n-1+seat
        accepted=i<len(frames)
        returning=accepted or (i==len(frames) and row["forfeit"]==side)
        if not returning:break
        t=turns.get(n,{})
        if accepted and t:assert t["move"]==frames[i]["move"]
        if i>len(row["opening"]) and n<=8:
            counts["openingTurns"]+=1
            if accepted:
                clock[n-1]=max(0.,frames[i-1]["clocks"][seat]+plan["clock"][1]-frames[i]["clocks"][seat])
                counts["clockSeconds"]+=clock[n-1]
                if paired is not None and paired[n-1] is not None:
                    counts["pairedClockTurns"]+=1
                    counts["absoluteClockMismatch"]+=abs(clock[n-1]-paired[n-1])
                elif paired is not None:counts["unmatchedClockTurns"]+=1
            elif row["forfeit"]==side and "time" in row["reason"].lower():
                clock[n-1]=frames[i-1]["clocks"][seat]
            if t.get("decisionSource")=="search":
                assert t["openingActive"]
                counts.update(searchSeconds=t["openingSearchElapsed"],preparedNew=t.get("preparedNew",0),iterations=t["iterations"])
                if row["mode"]=="prepared":
                    covered=t["censusCovered"]
                    assert covered<=t["positions"]==t["censusTarget"] and t["censusComplete"]==(covered==t["positions"])
                    counts.update(coverageRefillTurns=int(t["freshWorlds"]>max(0,min(256,t["positions"])-(t["carriedWorlds"]-t["offPathWorlds"]))),
                                  completeUpdates=int(t["censusComplete"]),above512=int(covered>512),memoryStops=int(t["censusMemoryStop"]),
                                  coveredBoards=covered,availableBoards=t["positions"],constructionSeconds=t["constructionSeconds"])
            else:counts["openingFallbackOrMissing"]+=1
        if n==9 and t.get("decisionSource")=="search":assert not t["openingActive"]
        if n==1 or i-2<=len(row["opening"]):continue
        counts["opportunities"]+=1
        if not t:counts["missingReturnTelemetry"]+=1
        if t.get("decisionSource")!="search" or turns.get(n-1,{}).get("decisionSource")!="search":continue
        seen=set(t["priorReplyMoves"].split())
        deep=set(t["priorDeepReplyMoves"].split())
        assert deep<=seen and bool(deep)==bool(t["priorResponsePaths"])
        reply=frames[i-1]["move"]
        counts.update(viewHit=int(bool(seen)),responseHit=int(bool(deep)),actualMoveHit=int(reply in seen),actualMoveDeep=int(reply in deep))
    row.update(openingCharges=clock,openingAudit=dict(counts))
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (row["plies"]==0 or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"),row)

def execute(plan,path,stage,specs,lanes):
    rows=[]
    with patch.object(parent,"__file__",__file__):
        for phase,mode in (("coverage","prepared"),("matched","ordinary")):
            rows.extend(parent.execute(plan,path,phase,[s for s in specs if s["mode"]==mode],lanes))
    return rows

def main():
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    out=ROOT/plan["output"]
    limited=field.bank.shared.limited_bot
    audit=grid.audit_starts
    def audit_both(_paths,limit):
        logs=[p for phase in ("coverage","matched") for p in (out/phase).glob("*/startup.jsonl")]
        return audit(sorted(logs),limit)
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(plan["id"]),patch.object(field.jobs,"execute",execute),
                  patch.object(field.jobs,"probe",probe),patch.multiple(grid,build=build,roster=parent.roster,
                  summarize=parent.summarize,audit_starts=audit_both,__file__=__file__)):
                grid.run(plan,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((out/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failures")
            game(plan,Path(sys.argv[2]))

if __name__=="__main__":main()
