"""Run the unchanged wider-root Linux executable on held-out private histories."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_root_width import study as wide
from benchmarks.v5_deadline_reserve.player import wire
field,grid=wide.field,wide.grid


def measure(p,brain,engine,python,receipt):
    fixtures=field.read(ROOT/p["privateWidthFixtures"])
    summary={}
    for mode,config in p["variants"].items():
        target,extra,window=(config[k] for k in ("target","extra","window"))
        env=dict(os.environ,FOW_TACTICAL32="tactical",FOGITOS_EXACT_BELIEF="1",FOGITOS_FRESH_DEPTH_AUDIT="1",
            FOW_PRIOR_MODEL=str(ROOT/p["frozenExperiment"]/"model"),
            FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),FOW_PRIOR_PYTHON=str(python),
            OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",
            FOW_STREAMED_SEARCH="0")
        env.update({wide.TARGET:"1",wide.EXTRA:str(int(extra==128)),wide.WINDOW:"joint" if window==2 else "ordinary"})
        total=Counter()
        publications=[]
        all_full=True
        for i,fx in enumerate(fixtures):
            cases=[(0,180)]
            if i==0:
                cases.extend([(4,180),(0,18)])
            for rounds,bank in cases:
                proc=subprocess.Popen([brain,"candidate",fx["side"],str(fx["seed"]),engine,str(rounds)],stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,env=env)
                try:
                    assert proc.stdout.readline().strip()==b"READY"
                    for seq,t in enumerate(fx["turns"],1):
                        allowance=bank if t["forced"]=="-" else 180
                        proc.stdin.write(wire(seq,"-",t["forced"],allowance,time.monotonic()+allowance-2,t["views"]))
                        proc.stdin.flush()
                        row=json.loads(proc.stdout.readline())
                        with receipt.open("a") as f:
                            print(json.dumps(dict(mode=mode,fixture=i,seq=seq,bank=allowance,rounds=rounds,forced=t["forced"],
                                metrics=row)),file=f)
                        assert row["choice"]==t["forced"] if t["forced"]!="-" else row["choice"] in row["strategy"]
                        total.update(wide.search_counts(row,target,extra,window))
                        if t["forced"]!="-" or rounds or bank==18 or window==1:
                            assert row["growthNodes"]==row["growthGrant"]==0
                        else:
                            all_full &= row["growthGrant"]==1
                            publications.append(row["growthNodes"])
                    proc.stdin.close()
                    assert proc.wait(timeout=15)==0
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.wait()
        summary[mode]=dict(usage=dict(total),fullGrants=bool(all_full),latePublications=publications)
    field.save(receipt.with_suffix(".json"),summary)
    for mode,s in summary.items():
        cfg=p["variants"][mode]
        assert s["usage"]["widerThan32"] and bool(s["usage"]["additionalBoards"])==bool(cfg["extra"])
        if cfg["window"]==2:
            assert s["fullGrants"] and len(s["latePublications"])==4
            assert sum(n>0 for n in s["latePublications"])>=3,(mode,s["latePublications"])
    return summary


def qualify(p,out):
    prior=ROOT/p["archivedWidth"]
    sha=p["remoteHashes"][p["archivedWidth"]+"/brain"]
    assert grid.engine.digest(prior/"brain")==sha
    shutil.copy2(prior/"brain",out/"brain")
    alloc=field.bank.shared.hardware(p["resources"],p["resources"]["maximumWorkers"])
    lanes=field.bank.shared.bounded.LANES=alloc["lanes"]
    field.save(out/"mechanics-allocation.json",alloc)
    dest=out/"mechanics-worker"
    dest.mkdir()
    check=field.bank.shared.bounded.run_logged([sys.executable,"-Bu",__file__,ROOT/"benchmarks/plans"/(p["id"]+".json"),
        "--timed-probes"],dest,0,timeout=600)
    assert check["returncode"]==0,"Timed mechanics failed; see mechanics-rows.jsonl and mechanics-worker/stderr.txt"
    field.save(out/"root-mechanics.json",field.read(out/"mechanics-rows.json"))
    return dict(brain=sha,sourceParent=p["archivedWidth"],qualificationLane=lanes[0])


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,"limited_bot",lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(plan["id"]),patch.multiple(grid,build=qualify,roster=wide.roster,summarize=wide.summarize,__file__=__file__):
                grid.run(plan,path)
        elif sys.argv[2]=="--timed-probes":
            out=ROOT/plan["output"]
            measure(plan,out/"brain",ROOT/plan["stockfish"],ROOT/plan["modelPython"],out/"mechanics-rows.jsonl")
        elif sys.argv[2]=="--lane":
            with patch.object(field.prior.isolated_bank_study,"ObservedStops",field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            if len(list((ROOT/plan["output"]/"startup-failures").iterdir()))>=plan["startupFailureHold"]:
                raise RuntimeError("Repeated startup forfeits; fixture unplayed")
            wide.game(plan,Path(sys.argv[2]))
