"""Exercise the real worker with archived private observations and actual clock input."""
import json
import os
from pathlib import Path
import subprocess
import time
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v8_opening_taper.build import ROOT


def flags(taper):
    return dict(FOGITOS_BANK_TAPER=str(int(taper)),FOGITOS_TRACE_RETURNS="1",FOGITOS_TARGET_256="1",
                FOGITOS_FRESH_GROWTH="joint",FOGITOS_EXACT_BELIEF="1",FOGITOS_ADD_128="0",
                FOGITOS_FRESH_DEPTH_AUDIT="1",FOGITOS_OPENING_CARRY="prepared")


def private_trial(plan, brain, engine, python, case, bank, taper):
    env=os.environ|flags(taper)|dict(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",
        FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
        FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=str(python),
        OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    clock=bank-min(2.,bank*.25)
    with subprocess.Popen([brain,"candidate",case["side"],str(plan["probeSeed"]),engine,"0"],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env) as proc:
        try:
            assert proc.stdout.readline().strip()==b"READY"
            for i,v in enumerate(case["turns"],1):
                final=i==len(case["turns"])
                proc.stdin.write(wire(i,"-",v["forced"],bank if final else 180,
                                      time.monotonic()+(clock if final else 180),v["views"]))
                proc.stdin.flush()
                row=json.loads(proc.stdout.readline())
                if not final:assert row["choice"]==v["forced"]
            proc.stdin.close()
            assert proc.wait(timeout=5)==0
        finally:
            if proc.poll() is None:proc.kill()
    assert row["positions"]==case["positions"] and row["choice"] in row["strategy"]
    if taper:
        assert 0<=row["taperBank"]<=bank and 0<=row["taperRootSeconds"]<=.5*bank
        assert abs(row["taperRootSeconds"]-.5*row["taperBank"]*min(1.,row["taperBank"]/180))<.0001
        if row["taperCensus"]:
            assert 0<row["censusCovered"]<=row["censusTarget"]==case["positions"]
    return {k:row[k] for k in ("choice","positions","openingActive","freshWorlds","iterations","censusCovered",
            "censusComplete","censusMemoryStop","taperBank","taperCensus","taperSoftStop","taperRootSeconds",
            "taperRefinement","constructionSeconds") if k in row}


def qualify(plan, brain, engine, python, seat):
    cases=json.loads((ROOT/"benchmarks/v8_opening_census/private.json").read_bytes())
    def run(turn,bank,taper):
        case=next(c for c in cases if c["side"]==seat and c["decision"]==turn)
        return private_trial(plan,brain,engine,python,case,bank,taper)
    if seat=="w":
        fixed=run(9,180,False)
        rich=run(9,180,True)
        partial=run(8,40,True)
        assert not fixed["openingActive"] and "taperBank" not in fixed
        assert rich["openingActive"] and rich["censusComplete"] and rich["censusCovered"]>256
        # The exact stopping point depends on host throughput. Explicitly test a
        # shorter wallet on this same fixture if the first wallet covered it all.
        if partial["censusComplete"]:
            partial=run(8,24,True)
        assert partial["taperSoftStop"] and not partial["censusComplete"] and partial["iterations"]>0
        assert partial["freshWorlds"]>0 and not partial["censusMemoryStop"]
        return dict(fixedNine=fixed,richNine=rich,partialEight=partial)
    fixed=run(8,180,False)
    lean=run(8,6,True)
    assert fixed["censusComplete"] and "taperBank" not in fixed
    assert not lean["taperCensus"] and lean["freshWorlds"]<=256 and lean["iterations"]>0
    return dict(fixedEight=fixed,lowBank=lean)
