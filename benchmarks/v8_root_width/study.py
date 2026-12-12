"""Compare wide search and an additional per-search refill against submitted v7."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v7_fresh_grid import study as grid
from benchmarks.v8_root_width.build import EXTRA, TARGET, WINDOW, build

field = grid.field


def search_counts(turn, target, extra, window):
    assert turn["tacticalEnabled"] and turn["combinedBelief"]
    assert (turn["rootTarget"],turn["extraRootBudget"]) == (target,extra)
    carried = turn["carriedWorlds"] - turn["offPathWorlds"]
    base = max(0, min(target,turn["positions"]) - carried)
    fresh = turn["freshWorlds"]
    unique = turn["distinctCarried"]
    requested = turn["requestedFresh"]
    assert 0 <= unique <= carried and turn["rootWorlds"] == carried + fresh
    assert requested == min(turn["positions"],base+extra) or (
        requested == base == 0 and unique >= turn["positions"])
    assert 0 <= fresh <= requested
    assert 0 <= turn["freshRootsWithChosenReply"] <= turn["freshRootsWithReply"] <= turn["expandedFreshRoots"] <= fresh
    assert turn["growthMode"] == ("joint" if window==2 else "ordinary")
    assert 0 <= turn["growthGrant"] <= window-1 and 0 <= turn["growthNodes"] <= turn["expansions"]
    assert not turn["growthNodes"] or turn["growthGrant"]>0
    return Counter(searches=1,carryPaths=carried,distinctCarry=unique,ordinaryRefill=base,
                   requestedFresh=requested,freshBoards=fresh,additionalBoards=max(0,fresh-base),
                   additionalTurns=int(fresh>base),distinctRootBoards=unique+fresh,
                   widerThan32=int(turn["rootWorlds"]>32),atLeast256=int(turn["rootWorlds"]>=256),
                   samplerTimeouts=int(turn["samplerExpired"]), freshExpanded=turn["expandedFreshRoots"],
                   freshWithChosenReply=turn["freshRootsWithChosenReply"],iterations=turn["iterations"],
                   constructionSeconds=turn["constructionSeconds"],searchSeconds=turn["searchSeconds"],
                   expansions=turn["expansions"],extraWindowNodes=turn["growthNodes"],
                   extraWindowSecondsGranted=turn["growthGrant"],extendedTurns=int(turn["growthGrant"]>0))


def mechanics(plan, brain, engine, python):
    fixtures = json.loads((ROOT/"benchmarks/v7_fresh_growth/private.json").read_bytes())
    result = {}
    for mode, settings in plan["variants"].items():
        target,extra,window = settings["target"],settings["extra"],settings["window"]
        counts = Counter()
        env = dict(os.environ,FOW_TACTICAL32="tactical",FOGITOS_EXACT_BELIEF="1",FOGITOS_FRESH_DEPTH_AUDIT="1",
                   FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
                   FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=str(python),
                   OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
        env[TARGET],env[EXTRA] = str(int(target==256)),str(int(extra==128))
        env[WINDOW] = "joint" if window==2 else "ordinary"
        # Also exercise a real timed decision. Fixed work deliberately disables
        # any time extension, so it cannot prove that expansion gets the grant.
        for fixture,rounds,bank in [(f,4,180) for f in fixtures] + [(fixtures[0],0,180),(fixtures[0],0,18)]:
            turns = fixture["turns"]
            data = b"".join(wire(i,"-",t["forced"],bank,time.monotonic()+bank-2,t["views"]) for i,t in enumerate(turns,1))
            proc = subprocess.run([brain,"candidate",fixture["side"],str(fixture["seed"]),engine,str(rounds)],
                                  input=data,env=env,capture_output=True,timeout=180,check=True)
            lines = proc.stdout.splitlines()
            assert lines[0]==b"READY" and len(lines)==len(turns)+1
            for turn, raw in zip(turns,lines[1:]):
                row=json.loads(raw)
                assert row["choice"] in row["strategy"] or (turn["forced"]!="-" and row["choice"]==turn["forced"])
                counts.update(search_counts(row,target,extra,window))
                if rounds or bank<=18 or turn["forced"]!="-":
                    assert row["growthGrant"]==0
            if not rounds and bank==180 and window==2:
                assert row["growthGrant"]==1 and row["growthNodes"]>0
        assert counts["widerThan32"]>0 and (counts["additionalBoards"]>0)==bool(extra)
        result[mode]=dict(counts)
    return result


def qualify(plan,out):
    receipt=build(plan,out)
    field.save(out/"root-mechanics.json",mechanics(plan,out/"brain",ROOT/plan["stockfish"],ROOT/plan["modelPython"]))
    return receipt


def roster(plan):
    return [dict(row,mode=mode,id=row["id"].replace("challenger",mode))
            for row in field.fixture(plan,"match") if row["arm"]=="challenger" for mode in plan["variants"]]


def command(plan,spec,side,out,dest):
    if side!=spec["color"]:
        return grid.original_command(plan,spec,side,out,dest)
    config=plan["variants"][spec["mode"]]
    args=field.jobs.actor(plan,dest/(side+".jsonl"),spec[side+"Seed"],out/"brain")
    args[1:1]=["FOGITOS_EXACT_BELIEF=1","FOGITOS_FRESH_DEPTH_AUDIT=1",
               TARGET+"="+str(int(config["target"]==256)),EXTRA+"="+str(int(config["extra"]==128)),
               WINDOW+"="+("joint" if config["window"]==2 else "ordinary")]
    return [*args,"--laboratory"]


def game(plan,dest):
    grid.ready(plan,dest)
    with patch.object(field,"command",command):
        field.play(plan,dest)
    row=field.read(dest/"audited.json")
    settings=plan["variants"][row["mode"]]
    usage=Counter()
    for side in field.SIDES:
        log=dest/(side+".jsonl.gz")
        if not log.exists():
            assert row["forfeit"]
            continue
        with gzip.open(log,"rt") as stream:
            for turn in map(json.loads,stream):
                if side!=row["color"]:
                    assert "rootTarget" not in turn and not turn.get("combinedBelief")
                elif "beliefSeconds" in turn:
                    assert turn["combinedBelief"]
                if side==row["color"] and turn["decisionSource"]=="search":
                    usage.update(search_counts(turn,settings["target"],settings["extra"],settings["window"]))
    row["usage"]=dict(usage)
    field.save(dest/"audited.json",row)
    if row["forfeit"] and (row["plies"]==0 or "startup" in row["reason"].lower()):
        field.save(ROOT/plan["output"]/"startup-failures"/(row["id"]+".json"),row)


def summarize(plan,specs,rows):
    expected={r["id"]:r for r in specs}
    assert len(expected)==len({r["id"] for r in rows})==len(rows)==800
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    assert len(seeds)==len({tuple(r["opening"]) for r in rows})==100
    def interval(values):
        rng=random.Random(plan["bootstrapSeed"])
        means=sorted(sum(rng.choices(values,k=100))/100 for _ in range(20000))
        return [means[499],means[19499]]
    scores,blocks={},{}
    for mode,settings in plan["variants"].items():
        group=[r for r in rows if r["mode"]==mode]
        cells={(r["seed"],r["color"]):r["points"] for r in group}
        assert len(cells)==len(group)==200 and all(r["opponent"]=="v7" for r in group)
        pairs=blocks[mode]=[sum(cells[seed,side] for side in field.SIDES)/2 for seed in seeds]
        ci=interval(pairs)
        usage=Counter()
        for r in group:
            usage.update(r["usage"])
            usage["fallbackTurns"]+=r["seats"].get(r["color"],{}).get("fallbackTurns",0)
        failures=[dict(game=r["id"],side=r["forfeit"],reason=r["reason"]) for r in group if r["forfeit"]]
        points=sum(cells.values())
        scores[mode]=dict(games=200,points=points,pairedScore95=ci,
            wdl={label:sum(v==n for v in cells.values()) for label,n in (("W",1),("D",.5),("L",0))},
            byColor={side:sum(cells[seed,side] for seed in seeds) for side in field.SIDES},forfeits=failures,
            usage=dict(usage),meanExpansionsPerSearch=usage["expansions"]/usage["searches"] if usage["searches"] else None,
            qualifiesForReplication=bool(points>=120 and ci[0]>.5 and not failures and usage["widerThan32"]
                and (not settings["extra"] or usage["additionalBoards"]) and (settings["window"]==1 or usage["extraWindowNodes"])))
    contrasts={}
    for name,(plus,minus) in plan["contrasts"].items():
        delta=[a-b for a,b in zip(blocks[plus],blocks[minus])]
        contrasts[name]=dict(difference=sum(delta)/len(delta),paired95=interval(delta))
    interaction=[(b2-b1)-(a2-a1) for a1,a2,b1,b2 in zip(*(blocks[k] for k in plan["interactionOrder"]))]
    contrasts["extraTimeByExtraBoards"]=dict(difference=sum(interaction)/100,paired95=interval(interaction))
    return dict(scores=scores,contrasts=contrasts)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]),patch.multiple(
                    grid,build=qualify,roster=roster,summarize=summarize,__file__=__file__):
                grid.run(plan,path)
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; fixture unplayed")
            game(plan,Path(sys.argv[2]))
