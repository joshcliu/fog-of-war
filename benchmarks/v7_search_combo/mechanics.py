"""Charge both phases to one clock while replaying only the actor's private views."""
import json
import os
from pathlib import Path
import subprocess
import time

from benchmarks.v5_deadline_reserve.player import wire

ROOT=Path(__file__).resolve().parents[2]


def check(plan,binary,stockfish,python):
    fixture=json.loads((ROOT/"benchmarks/v7_search_work/fixture.json").read_bytes())
    checks=[]
    for ms,bank in ((2250,180),(2500,180),(2500,40),(2250,18)):
        env=dict(os.environ,FOGITOS_EXACT_BELIEF="1",FOGITOS_EXTRA_MODE="combo",FOGITOS_EXTRA_MS=str(ms),
                 FOW_TACTICAL32="tactical",FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
                 FOW_PRIOR_PYTHON=str(python),FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                 OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
        packets=[]
        for i,t in enumerate(fixture["turns"],1):
            b=bank if t["forced"]=="-" else 180
            packets.append(wire(i,"-",t["forced"],b,time.monotonic()+b-2,t["views"]))
        proc=subprocess.run([binary,"candidate",fixture["side"],str(plan["probeSeed"]),stockfish,"0"],
                            input=b"".join(packets),capture_output=True,env=env,timeout=60)
        if proc.returncode:
            raise RuntimeError(proc.stderr.decode(errors="replace")[-1200:])
        ready,*lines=proc.stdout.splitlines()
        assert ready==b"READY" and len(lines)==len(fixture["turns"])
        for turn,line in zip(fixture["turns"],lines):
            r=json.loads(line)
            assert r["tacticalEnabled"] and r["combinedBelief"] and r["extraMs"]==ms and r["extraMode"]=="combo"
            if turn["forced"]!="-":
                assert r["choice"]==turn["forced"] and r["extraSeconds"]==r["tailPasses"]==0
        assert r["choice"] in r["strategy"]
        if bank==18:
            assert r["extraBudget"]==r["replyPhaseSeconds"]==r["tailSeconds"]==r["tailPasses"]==0
        else:
            if bank==180:
                assert abs(r["extraBudget"]-ms/1000)<1e-7
            else:
                assert 0<r["extraBudget"]<ms/1000
            assert abs(r["replyPhaseBudget"]-r["extraBudget"]*2000/ms)<1e-6
            assert abs(r["replyPhaseBudget"]+r["tailBudget"]-r["extraBudget"])<1e-7
            assert r["extraPasses"]>r["tailPasses"]>0
        checks.append({k:r[k] for k in ("choice","extraMs","extraBudget","extraOpponentNodes","extraAnswerNodes",
                       "extraPasses","replyPhaseBudget","tailBudget","replyPhaseSeconds","tailSeconds","tailPasses")} | {"bank":bank})
    return checks
