"""Compare fresh and carried reply depth after the selected move on archived private prefixes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v7_fresh_growth.build import once, sha
from benchmarks.v7_reply_allocation.build import PARENT

HERE=Path(__file__).resolve().parent
FIXTURES=ROOT/"benchmarks/v7_fresh_growth/private.json"


def probe(binary,fixture,rounds):
    env=dict(os.environ,FOGITOS_EXACT_BELIEF="1",FOGITOS_FRESH_FLOOR="128",FOW_TACTICAL32="tactical",
             FOW_PRIOR_MODEL=str(ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model"),
             FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
             FOW_PRIOR_PYTHON=str(ROOT/".venv/bin/python"),OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
    cmd=[binary,"candidate",fixture["side"],str(fixture["seed"]),ROOT/"results/arena-openings-v1/reference/assets/stockfish14",str(rounds)]
    with subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        assert proc.stdout.readline().strip()==b"READY"
        for seq,turn in enumerate(fixture["turns"],1):
            proc.stdin.write(wire(seq,"-",turn["forced"],180,time.monotonic()+178,turn["views"]))
            proc.stdin.flush()
            row=json.loads(proc.stdout.readline())
            if turn["forced"]!="-":
                assert row["choice"]==turn["forced"]
        proc.stdin.close()
        assert proc.wait(timeout=10)==0
    assert row["choice"] in row["strategy"] and row["combinedBelief"] and row["tacticalEnabled"]
    result={k:row[k] for k in ("choice","iterations","positions")}
    for cohort in ("fresh","carried"):
        keys=("Eligible","Terminal","Reply","Continuation","Mass","ReplyMass","ContinuationMass")
        x={k:row[cohort+k] for k in keys}
        assert 0<=x["Continuation"]<=x["Reply"]<=x["Eligible"]
        assert x["ContinuationMass"]<=x["ReplyMass"]+1e-9<=x["Mass"]+2e-9
        result[cohort]=x
    return dict(source=fixture["source"],side=fixture["side"],rounds=rounds,**result)


def main(path):
    fixtures=json.loads(FIXTURES.read_bytes())
    with compute_slot("v7 fresh and carried reply coverage audit"),tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        src=folder/"sources"
        shutil.copytree(PARENT/"sources",src)
        h=src/"search.hpp"
        parent=sha(h)
        assert parent==json.loads((PARENT/"build.json").read_bytes())["search"]
        marker='        m.text("growthMode",growthMode);'
        h.write_text(once(h.read_text(),marker,(HERE/"audit.inc").read_text()+"\n"+marker))
        subprocess.run(["c++","-O3","-std=c++17","-pthread",src/"brain.cpp","-o",folder/"brain"],check=True)
        rows=[probe(folder/"brain",case,n) for case in fixtures for n in (24,96,0)]
        evidence=dict(parentSearch=parent,probeSearch=sha(h),binary=sha(folder/"brain"),fixtures=sha(FIXTURES),
            environment="Mac private-prefix diagnostic. Zero rounds means one timed second; positive rounds are deterministic work.",
            rows=rows)
    with path.open("x") as f:
        json.dump(evidence,f,indent=2); f.write("\n")


if __name__=="__main__":
    main(Path(sys.argv[1]))
