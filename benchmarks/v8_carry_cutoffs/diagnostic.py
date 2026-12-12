"""Validate actual admissions, retained search and both independent cutoffs."""
import json
import os
import subprocess
import time
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v8_carry_cutoffs.build import ROOT
from benchmarks.v8_opening_taper.probe import flags as taper_flags


def flags(cell):
    spec=f"{cell['seconds']} {cell['roots']} {'carry' if cell['carry'] else 'discard'}"
    return taper_flags(True)|{"FOGITOS_CARRY_CUTOFFS":spec}


def verify(row,cell):
    assert (row["widthTimeCap"],row["widthBoardCap"],row["keepSubtrees"])==(cell["seconds"],cell["roots"],cell["carry"])
    b=row["taperBank"]
    wallet=.5*b*min(1.,b/180.)
    cap=cell["seconds"]
    assert abs(row["taperRootSeconds"]-(min(wallet,cap) if cap else wallet))<.002
    before=row["eligibleOldPaths"]
    assert row["carriedWorlds"]==(before if cell["carry"] else 0)
    if row["taperCensus"]:
        carried=row["compatibleBeforeRefill"]
        covered=row["censusCovered"]
        assert 0<=carried<=covered<=row["censusTarget"]==row["positions"]
        assert covered==carried+row["freshWorlds"]
        if cell["roots"]:
            assert covered<=max(cell["roots"],carried)
        if row["widthStop"]:
            assert cell["roots"]>0 and covered==max(cell["roots"],carried) and covered<row["positions"]
        if row["taperSoftStop"]:
            assert covered<row["positions"]
        assert row["censusComplete"]==(covered==row["positions"])
    else:
        assert row["freshWorlds"]<=256 and not row["widthStop"]
    return wallet


def private_case(plan,brain,engine,python,case,seconds,roots,carry,bank=180):
    cell=dict(seconds=seconds,roots=roots,carry=carry)
    env=os.environ|flags(cell)|dict(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",
        FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
        FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=str(python),
        OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    with subprocess.Popen([brain,"candidate",case["side"],str(plan["probeSeed"]),engine,"0"],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env) as proc:
        try:
            assert proc.stdout.readline().strip()==b"READY"
            for i,v in enumerate(case["turns"],1):
                final=i==len(case["turns"])
                seconds_left=bank if final else 180.
                msg=wire(i,"-",v["forced"],seconds_left,time.monotonic()+seconds_left-min(2.,seconds_left*.25),v["views"])
                proc.stdin.write(msg);proc.stdin.flush()
                row=json.loads(proc.stdout.readline())
                if not final:assert row["choice"]==v["forced"]
            proc.stdin.close()
            assert proc.wait(timeout=5)==0
        finally:
            if proc.poll() is None:proc.kill()
    assert row["choice"] in row["strategy"] and row["positions"]==case["positions"] and row["iterations"]>0
    verify(row,cell)
    return {k:row[k] for k in ("widthTimeCap","widthBoardCap","keepSubtrees","choice","positions","taperCensus",
        "censusCovered","eligibleOldPaths","carriedWorlds","compatibleBeforeRefill","freshWorlds","widthStop",
        "taperSoftStop","taperRootSeconds","constructionSeconds","iterations")}


def qualify(plan,brain,engine,python,side):
    cases=json.loads((ROOT/"benchmarks/v8_opening_census/private.json").read_bytes())
    case=next(x for x in cases if x["side"]==side and x["decision"]==8)
    def run(sec,roots,carry,bank=180):
        return private_case(plan,brain,engine,python,case,sec,roots,carry,bank)
    if side=="w":
        narrow=run(16,256,True)
        middle=run(16,4096,True)
        fresh=run(16,4096,False)
        high=run(0,16384,True)
        timed=run(4,0,True)
        assert narrow["widthStop"] and narrow["eligibleOldPaths"]>0
        assert middle["widthStop"] and fresh["widthStop"] and fresh["eligibleOldPaths"]>0
        assert high["widthStop"] or high["taperSoftStop"] or high["censusCovered"]==case["positions"]
        assert timed["taperRootSeconds"]==4 and not timed["widthStop"]
        return dict(narrow=narrow,middle=middle,discard=fresh,wide=high,timeOnly=timed)
    uncapped=run(0,0,True)
    low=run(4,256,True,6.)
    assert uncapped["censusCovered"]==case["positions"] and not low["taperCensus"]
    return dict(uncapped=uncapped,lowBank=low)
