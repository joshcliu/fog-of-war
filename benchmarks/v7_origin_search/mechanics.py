"""Check that fresh and carried evidence controls allocation only in the granted window."""
import json
import os
import subprocess
import time

from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v7_origin_search.build import ROOT, FLAG

COHORTS = ("carryOrigin", "freshOrigin")
COUNT = ("Roots", "Verified", "Replies", "Answers")


def audit(t, mode):
    assert t["originMode"] == mode and (not t["originCompared"] or t["originStarted"])
    assert not t["originStarted"] or (mode == "origin" and t["growthGrant"] > 0)
    conflict = t["originConflict"]
    assert conflict == (t["originCompared"] and t["carryOriginMove"] != t["freshOriginMove"]
                        and min(t[c+"Gap"] for c in COHORTS) > 1e-6)
    for c in COHORTS:
        assert 0 <= t[c+"Verified"] <= t[c+"Roots"]
        if t["originCompared"]:
            assert t[c+"Roots"] > 0 and len(t[c+"Move"]) in (4,5)
        if not conflict:
            assert all(t[c+k] == 0 for k in ("Replies","Answers","Verified"))
    assert sum(t[c+k] for c in COHORTS for k in ("Replies","Answers")) <= t["growthNodes"]


def play(binary, sf, python, case, mode, bank=180, rounds=0):
    env = dict(os.environ, FOGITOS_FRESH_GROWTH="joint", FOGITOS_FRESH_FLOOR="128",
               FOGITOS_EXACT_BELIEF="1", FOGITOS_FRESH_DEPTH_AUDIT="1", FOW_TACTICAL32="tactical",
               FOW_PRIOR_MODEL=str(ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model"),
               FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
               FOW_PRIOR_PYTHON=str(python), OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    env.pop(FLAG,None)
    if mode:
        env[FLAG]=mode
    with subprocess.Popen([binary,"candidate",case["side"],str(case["seed"]),sf,str(rounds)],
                          env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        assert proc.stdout.readline().strip()==b"READY"
        for seq,turn in enumerate(case["turns"],1):
            forced=turn["forced"]
            remaining=bank if forced=="-" else 180
            proc.stdin.write(wire(seq,"-",forced,remaining,time.monotonic()+remaining-2,turn["views"]))
            proc.stdin.flush()
            t=json.loads(proc.stdout.readline())
            audit(t, mode or "joint")
            if forced!="-":
                assert t["choice"]==forced and t["growthGrant"]==0
        proc.stdin.close()
        assert proc.wait(timeout=10)==0
    assert t["choice"] in t["strategy"]
    return {k:v for k,v in t.items() if k.startswith(("origin","carryOrigin","freshOrigin")) or
            k in ("choice","strategy","growthGrant","growthNodes","freshWorlds","iterations","expansions")}


def check(binary,sf,python):
    cases=json.loads((ROOT/"benchmarks/v7_fresh_growth/private.json").read_bytes())
    fixed=[play(binary,sf,python,cases[1],m,rounds=24) for m in (None,"joint","origin")]
    assert all(all(t[k]==fixed[0][k] for k in t if k!="originMode") for t in fixed)
    low=play(binary,sf,python,cases[1],"origin",bank=18)
    assert low["growthGrant"]==0
    live=[dict(source=c["source"],trial=play(binary,sf,python,c,"origin")) for c in cases]
    assert any(r["trial"]["originCompared"] for r in live)
    return dict(fixed=fixed,low=low,live=live)
