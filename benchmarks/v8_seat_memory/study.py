"""Test a color-routed opening policy and its reciprocal on matched fresh starts."""
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v8_opening_architecture import study as arch

field, grid = arch.field, arch.grid
ROUTER = Path(__file__).with_name("route.sh")


def install_router(out):
    path = out/"seat-brain"
    shutil.copyfile(ROUTER, path)
    path.chmod(0o755)
    return path


def build(plan, out):
    archive = ROOT/plan["actorArchive"]
    receipt = field.read(archive/"build.json")
    shutil.copy2(archive/"brain", out/"brain")
    assert grid.engine.digest(out/"brain") == receipt["brain"] == plan["remoteHashes"][plan["actorArchive"]+"/brain"]
    router = install_router(out)
    assert grid.engine.digest(router) == plan["hashes"][str(ROUTER.relative_to(ROOT))]
    return dict(brain=receipt["brain"], seatRouter=grid.engine.digest(router), archive=plan["actorArchive"],
                selected=plan["roles"]["selected"])


def roster(plan):
    games = []
    for s in field.fixture(plan, "match"):
        if s["arm"] != "challenger":
            continue
        flip = ((s["seed"]-plan["firstSeed"])//2) % 2
        for route, seats in plan["roles"].items():
            games.append(dict(s, route=route, mode=seats[s["color"]], id=s["id"].replace("challenger",route),
                              whiteSeed=s["seed"]+100000*flip, blackSeed=s["seed"]+100000*(1-flip)))
    return games


def command(p, spec, side, out, dest):
    if side != spec["color"]:
        return grid.original_command(p, spec, side, out, dest)
    assert spec["mode"] == p["roles"][spec["route"]][side]
    routed = spec["route"] == "selected"
    args = field.jobs.actor(p, dest/(side+".jsonl"), spec[side+"Seed"], out/("seat-brain" if routed else "brain"))
    if not routed:
        args[1:1] = [f"{k}={v}" for k,v in arch.diagnostic.flags(spec["mode"]).items()]
    return [*args,"--laboratory"]


def route_check(plan, out, engine, python, seat):
    case = next(c for c in field.read(ROOT/"benchmarks/v8_opening_census/private.json")
                if c["side"] == seat and c["decision"] == 8)
    turns = case["turns"][:4]
    mode = plan["roles"]["selected"]["white" if seat == "w" else "black"]
    env = os.environ | dict(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0",
        FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
        FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"), FOW_PRIOR_PYTHON=str(python),
        OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    fingerprints = []
    for binary, flags in (("brain",arch.diagnostic.flags(mode)), ("seat-brain",{})):
        request = b"".join(wire(i,"-",t["forced"] if i<len(turns) else "-",180,time.monotonic()+178,t["views"])
                            for i,t in enumerate(turns,1))
        run = subprocess.run([out/binary,"candidate",seat,str(plan["probeSeed"]),engine,"8"],
                             input=request,env=env|flags,capture_output=True,check=True,timeout=90)
        ready,*lines = run.stdout.splitlines()
        rows = list(map(json.loads,lines))
        assert ready == b"READY" and len(rows) == len(turns)
        assert [r["choice"] for r in rows[:-1]] == [t["forced"] for t in turns[:-1]]
        assert rows[-1]["choice"] in rows[-1]["strategy"] and "folded" in rows[-1]
        assert ("memoryInherited" in rows[-1]) == (mode=="combined")
        fingerprints.append([{k:r[k] for k in ("choice","positions","rootWorlds","iterations","expansions","strategy")}
                             for r in rows])
    assert fingerprints[0] == fingerprints[1], (seat, fingerprints)
    return dict(mode=mode, fixedWork=fingerprints[0])


def preflight(plan, dest, spec):
    parity = arch.census.native_probe(plan,dest,spec)
    route = route_check(plan,ROOT/plan["output"],ROOT/plan["stockfish"],ROOT/plan["modelPython"],
                        "w" if spec["white"] else "b")
    return dict(releaseParity=parity, routed=route)


def summarize(plan, specs, rows):
    expected = {s["id"]:s for s in specs}
    cells = {(r["seed"],r["color"],r["route"]):r for r in rows}
    assert len(rows) == len(expected) == len(cells) == 400
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds = sorted({r["seed"] for r in rows})
    strata = [[s for s in seeds if bool(cells[s,"white","selected"]["opening"])==prescribed]
              for prescribed in (False,True)]
    assert list(map(len,strata)) == [50,50]
    for s in seeds:
        ref = cells[s,"white","selected"]
        for color in field.SIDES:
            for route in plan["roles"]:
                r = cells[s,color,route]
                assert all(r[k]==ref[k] for k in ("opening","whiteSeed","blackSeed","opponent"))
                assert r["mode"] == plan["roles"][route][color] and r["opponent"]=="v7"
    assignments = dict(plan["roles"], allMemory={"white":"combined","black":"combined"},
                       noMemory={"white":"decay","black":"decay"})
    scores, shares = {}, {}
    for name, seats in assignments.items():
        sample = [r for r in rows if r["mode"]==seats[r["color"]]]
        assert len(sample) == 200
        shares[name] = {s:sum(r["points"] for r in sample if r["seed"]==s)/2 for s in seeds}
        pts = [r["points"] for r in sample]
        scores[name] = dict(points=sum(pts), games=len(sample), wins=pts.count(1), draws=pts.count(.5), losses=pts.count(0),
            byColor={c:sum(r["points"] for r in sample if r["color"]==c) for c in field.SIDES},
            forfeits=[r["id"] for r in sample if r["forfeit"]])
    def interval(values):
        rng = random.Random(plan["bootstrapSeed"])
        sets = [[values[s] for s in group] for group in strata]
        draws = sorted(sum(sum(rng.choices(x,k=len(x))) for x in sets)/len(seeds) for _ in range(20000))
        return dict(mean=sum(values.values())/len(seeds), paired95=[draws[499],draws[19499]],
                    adjustedLower=draws[249])
    contrasts = {name:interval({s:shares["selected"][s]-values[s] for s in seeds})
                 for name,values in shares.items() if name!="selected"}
    primary = scores["selected"]
    score_interval = interval(shares["selected"])["paired95"]
    usage = {}
    for c in field.SIDES:
        sample = [r for r in rows if r["route"]=="selected" and r["color"]==c]
        usage[c] = {k:sum(r["openingAudit"].get(k,0) for r in sample)
                    for k in ("memoryTurns","foldedTurns","solverSkipTurns","openingSeconds")}
        usage[c]["fallbackTurns"] = sum(r["seats"].get(c,{}).get("fallbackTurns",0) for r in sample)
    actual = usage["white"]["memoryTurns"]>0 and usage["black"]["memoryTurns"]==0 and all(usage[c]["solverSkipTurns"]>0 for c in field.SIDES)
    return dict(scores=scores, selectedPaired95=score_interval, selectedMinus=contrasts, usage=usage,
        qualifiesForFreshReplication=bool(primary["points"]>=120 and score_interval[0]>.5 and actual
                                          and not any(r["forfeit"] for r in rows)),
        routingBeatsBothParents=all(contrasts[n]["adjustedLower"]>0 for n in ("allMemory","noMemory")))


def main():
    path = Path(sys.argv[1]).resolve()
    plan = field.read(path)
    out = ROOT/plan["output"]
    limited = field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda cls,d,n,log:limited(cls,d,1,log)):
        if len(sys.argv)==2:
            with (field.bank.compute_slot(plan["id"]),patch.object(arch.parent,"__file__",__file__),
                  patch.multiple(field.jobs,execute=arch.parent.execute,probe=preflight),
                  patch.multiple(grid,build=build,roster=roster,summarize=summarize,__file__=__file__)):
                grid.run(plan,path)
            assert grid.engine.digest(out/"seat-brain")==field.read(out/"build.json")["seatRouter"]
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((out/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup failures; hold admissions")
            with patch.object(arch,"command",command):
                arch.audit(plan,Path(sys.argv[2]))

if __name__=="__main__":
    main()
