"""Restore the submitted v7 process configuration before checking or playing games."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model import play_opening
from benchmarks.misty_thp.launch import state

INTERPRETER=".build/misty-system-allocator-v1/venv/bin/python"
OLD="sketch5-v7-greek-opening-response-2026-11-21-v1"
NEW="sketch5-v7-greek-opening-response-2026-11-21-v2"


def register():
    old_path=ROOT/"benchmarks/plans"/(OLD+".json")
    plan=play_opening.read(old_path)
    failure=play_opening.read(ROOT/plan["output"]/"result.json")
    assert failure["status"]=="stopped on safety" and failure["safety"]["forfeits"]==4
    plan.update(id=NEW,output="results/"+NEW,firstSeed=2422873000,safetySeed=2422871000,
                runtimeRepair=dict(previous=OLD,interpreter=INTERPRETER,thpDisable=1,
                    evidence="All four previous safety starts failed before the first move. Three recorded Stockfish deadline. Restore the same process settings and Python runtime as the submitted v7 strength run. Check v7 on both seats before starting four new safety games."))
    plan["hashes"].update({str(p.relative_to(ROOT)):play_opening.shared.sha(p) for p in (Path(__file__).resolve(),old_path)})
    dest=ROOT/"benchmarks/plans"/(NEW+".json")
    with dest.open("x") as f:
        json.dump(plan,f,indent=2,sort_keys=True);f.write("\n")


def check_startups(plan,dest):
    if os.path.abspath(sys.executable)!=str(ROOT/INTERPRETER) or state()!=1:
        raise RuntimeError("Expected the verified v7 Python runtime with process-level THP disabled")
    result=dict(interpreter=sys.executable,thpDisable=state(),seats={})
    play_opening.shared.save(dest,result)
    with TemporaryDirectory() as temp:
        for seat in ("white","black"):
            actor=play_opening.command(dict(plan,output=plan["frozenExperiment"]),"candidate",
                       plan["safetySeed"]+int(seat=="black"),Path(temp)/(seat+".jsonl"))
            argv=["env","FOW_STREAMED_SEARCH=0","FOW_TACTICAL32=tactical",
                  "FOW_PRIOR_MODEL="+str(ROOT/plan["frozenExperiment"]/"model"),
                  "FOW_PRIOR_PYTHON="+str(ROOT/plan["modelPython"]),
                  "FOW_PRIOR_SCRIPT="+str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                  "OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1","OMP_NUM_THREADS=1",*actor]
            start=time.monotonic()
            try:
                bot=play_opening.matches.referee.Bot(argv,seat=="white",180,2)
                elapsed=time.monotonic()-start
                bot.close()
                result["seats"][seat]=dict(ready=True,seconds=elapsed)
            except Exception as e:
                result["seats"][seat]=dict(ready=False,error=str(e),stderr=getattr(e,"private_diagnostics",""))
                raise
            finally:
                play_opening.shared.save(dest,result)
    return result


if __name__=="__main__":
    if sys.argv[1:]==["--register"]:
        register()
    else:
        path=Path(sys.argv[1]).resolve()
        p=play_opening.read(path)
        assert p["id"]==NEW
        with compute_slot("Greek Gift opening response with the verified v7 startup environment"):
            for name,h in (p["remoteHashes"]|p["hashes"]).items():
                assert play_opening.shared.sha(ROOT/name)==h,name
            dest=ROOT/"results/remote-jobs"/NEW/"launch-preflight.json"
            result=check_startups(p,dest)
            print("Verified native startup on both seats",result,flush=True)
            play_opening.run(p,path)
            play_opening.shared.save(ROOT/p["output"]/"launch-preflight.json",result)
