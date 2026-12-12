"""Check private replay activation, clock admission and fixed-work equivalence."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v7_reply_allocation.build import FLAG, MODES, ROOT, HERE, build

FIXTURES = ROOT/"benchmarks/v7_fresh_growth/private.json"
COUNTERS = ("allocationComparable","allocationDiffering","allocationSelected","allocationSelectedDiffering",
            "allocationPanels","allocationProbes","allocationFollows")


def audit(t, mode):
    assert t["growthMode"] == "joint" and t["replyAllocation"] == mode
    assert 0 <= t["allocationSelectedDiffering"] <= t["allocationSelected"] <= t["allocationDiffering"] <= t["allocationComparable"]
    assert 0 <= t["allocationProbes"] + t["allocationFollows"] <= t["growthNodes"] <= t["expansions"]
    assert t["allocationFollows"] <= 2*t["allocationSelected"]
    if mode == "disagreement":
        assert t["allocationSelected"] == t["allocationSelectedDiffering"]
    if mode == "joint" or t["growthGrant"] == 0:
        assert not t["allocationStarted"]
    if not t["allocationStarted"]:
        assert not any(t[key] for key in COUNTERS)


def play(binary, engine, python, fixture, mode, bank=180, rounds=0):
    env = dict(os.environ, FOGITOS_FRESH_GROWTH="joint", FOGITOS_FRESH_FLOOR="128", FOGITOS_EXACT_BELIEF="1",
               FOGITOS_FRESH_DEPTH_AUDIT="1", FOW_TACTICAL32="tactical",
               FOW_PRIOR_MODEL=str(ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model"),
               FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
               FOW_PRIOR_PYTHON=str(python), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    if mode is None:
        env.pop(FLAG,None)
    else:
        env[FLAG]=mode
    with subprocess.Popen([binary,"candidate",fixture["side"],str(fixture["seed"]),engine,str(rounds)],
                          env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        assert proc.stdout.readline().strip()==b"READY"
        for seq,turn in enumerate(fixture["turns"],1):
            forced=turn["forced"]
            remaining=bank if forced=="-" else 180
            proc.stdin.write(wire(seq,"-",forced,remaining,time.monotonic()+remaining-2,turn["views"]))
            proc.stdin.flush()
            t=json.loads(proc.stdout.readline())
            assert t["combinedBelief"] and t["freshFloor"]==128
            audit(t, mode or "joint")
            if forced!="-":
                assert t["choice"]==forced and t["growthGrant"]==0
        proc.stdin.close()
        assert proc.wait(timeout=10)==0
    assert t["choice"] in t["strategy"]
    keys=(*COUNTERS,"choice","strategy","freshWorlds","iterations","expansions","growthGrant","growthNodes",
          "allocationStarted","allocationFirst","freshRootsWithChosenReply")
    return {k:t[k] for k in keys}


def check(binary,engine,python):
    fixtures=json.loads(FIXTURES.read_bytes())
    cases=[]
    for i,fixture in enumerate(fixtures):
        modes=MODES[i:]+MODES[:i]
        rows={m:play(binary,engine,python,fixture,m) for m in modes}
        assert all(t["growthGrant"]==1 and t["growthNodes"]>0 for t in rows.values())
        cases.append(dict(source=fixture["source"],runs=rows))
    for m in ("disagreement","blind"):
        assert sum(c["runs"][m]["allocationFollows"] for c in cases)>0, m
    assert any(c["runs"]["blind"]["allocationSelected"]>c["runs"]["blind"]["allocationSelectedDiffering"] for c in cases)
    fixed=[play(binary,engine,python,fixtures[1],m,rounds=24) for m in (None,*MODES)]
    assert all(t==fixed[0] for t in fixed) and fixed[0]["growthGrant"]==0
    low=play(binary,engine,python,fixtures[1],"disagreement",bank=18)
    assert low["growthGrant"]==0
    return dict(cases=cases,fixed=fixed,low=low)


if __name__=="__main__":
    from benchmarks.compute_slot import compute_slot
    with tempfile.TemporaryDirectory() as tmp, compute_slot("local reply allocation qualification"):
        out=Path(tmp)
        receipt=build(out)
        result=check(out/"brain",ROOT/"results/arena-openings-v1/reference/assets/stockfish14",ROOT/".venv/bin/python")
    with Path(sys.argv[1]).open("x") as f:
        json.dump(dict(build=receipt,mechanics=result),f,indent=2)
        f.write("\n")
