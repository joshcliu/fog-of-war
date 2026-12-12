"""Private input only; the last archived turn is free to choose its own move."""
import json
import os
from pathlib import Path
import subprocess
import time
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v8_opening_architecture.build import ROOT

MODES={"control":(0,0),"memory":(1,0),"decay":(0,1),"combined":(1,1)}

def flags(mode):
    memory,decay=MODES[mode]
    return dict(FOGITOS_PRIVATE_MEMORY=str(memory),FOGITOS_RELEVANCE_DECAY=str(decay),
                FOGITOS_TARGET_256="1",FOGITOS_EXACT_BELIEF="1",FOGITOS_FRESH_GROWTH="joint",
                FOGITOS_ADD_128="0",FOGITOS_OPENING_CARRY="prepared")

def probe(plan,brain,engine,python,color):
    fixtures=json.loads((ROOT/"benchmarks/v8_opening_census/private.json").read_bytes())
    case=next(c for c in fixtures if c["side"]==color and c["decision"]==8)
    rows={}
    for mode in MODES:
        turns=case["turns"][:5]
        env=os.environ|flags(mode)|dict(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",
                FOW_PRIOR_MODEL=str(ROOT/plan["frozenExperiment"]/"model"),
                FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                FOW_PRIOR_PYTHON=str(python),OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
        payload=b"".join(wire(i,"-",t["forced"] if i<len(turns) else "-",180,time.monotonic()+178,t["views"])
                         for i,t in enumerate(turns,1))
        run=subprocess.run([brain,"candidate",color,str(plan["probeSeed"]),engine,"0"],input=payload,env=env,
                           capture_output=True,timeout=150)
        if run.returncode:raise RuntimeError(run.stderr.decode()[-1200:])
        ready,*lines=run.stdout.splitlines()
        assert ready==b"READY" and len(lines)==len(turns)
        log=list(map(json.loads,lines));last=log[-1]
        assert all(t["choice"]==v["forced"] for t,v in zip(log[:-1],turns[:-1]))
        assert last["openingActive"] and last["censusComplete"] and last["choice"] in last["strategy"]
        assert ("memoryInherited" in last)==bool(MODES[mode][0])
        assert ("folded" in last)==bool(MODES[mode][1])
        rows[mode]={k:last[k] for k in ("choice","positions","censusCovered","memoryPool","memoryInherited","memoryAmbiguous",
                    "decayScanned","decayDuplicates","folded","protected","decaySeconds","memorySeconds") if k in last}
    assert len({r["positions"] for r in rows.values()})==1
    return rows
