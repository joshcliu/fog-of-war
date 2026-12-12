"""Verify single-turn CPU inference independently with Torch and the move-entry interface."""
import json
from pathlib import Path
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
import torch
from benchmarks.slider_rays.evaluate import TRAINED, OUT, MODES, read, sha, save
from benchmarks.slider_rays.network import RayNet, planes
from benchmarks.slider_rays.features import PrivateMemory
from benchmarks.slider_rays.policy import Predictor, choose, shortlist, select
from benchmarks.compute_slot import compute_slot


def verify():
    torch.set_num_threads(1)
    models = {m:Predictor(TRAINED/(m+".npz"),m=="history") for m in MODES}
    native = {}
    for mode in MODES:
        model=RayNet().eval()
        with np.load(TRAINED/(mode+".npz")) as archive:
            model.load_state_dict({k:torch.from_numpy(archive[k]) for k in archive.files})
        native[mode]=model
    results=read(OUT/"historical-audit.json")
    calibration=read(OUT/"calibration.json")["coefficients"]
    count=changes=0
    errors={m:0. for m in MODES}
    latency=[]
    with torch.no_grad():
        for game in results["records"][::4]:
            folder=ROOT/"results"/game["study"]/game["id"]/"game"
            frames=read(folder/"replay.json")["frames"]
            mem=PrivateMemory(game["color"]=="white")
            previous=-1
            for line in (folder/"candidate.jsonl").read_text().splitlines():
                row=json.loads(line)
                for ply in range(previous+1,row["ply"]+1):
                    mem.observe(frames[ply][game["color"]])
                previous=row["ply"]
                moves=shortlist(row)
                if not moves:
                    assert choose(row,mem,models["history"],calibration["history"])==row["move"]
                    continue
                raw=np.array([row["kingGuard"]["counts"][m][1]/row["kingGuard"]["worlds"] for m in moves])
                if raw[0]==0:
                    assert choose(row,mem,models["history"],calibration["history"])==row["move"]
                    continue
                x,squares=map(np.stack,zip(*(mem.encode(m) for m in moves)))
                t, l=torch.from_numpy(x),torch.from_numpy(squares)
                values=[row["kingGuard"]["values"][m] for m in moves]
                for m in MODES:
                    reference=native[m](planes(t,l,m=="history"),l).sigmoid().numpy()
                    actual=models[m](x,squares)
                    errors[m]=max(errors[m],float(np.max(np.abs(actual-reference))))
                    scores=raw+calibration[m]*(reference[:,0]-raw)
                    expected=moves[select(moves,values,raw,scores)]
                    start=time.perf_counter()
                    action=choose(row,mem,models[m],calibration[m])
                    elapsed=time.perf_counter()-start
                    assert expected==action
                    if m=="history":
                        latency.append(elapsed)
                        changes+=action!=moves[0]
                count+=1
    assert len(latency)==count and max(errors.values())<.0001
    save(OUT/"independent-cpu.json",dict(games=len(results["records"][::4]),positiveRiskTurns=count,
         exactMoveComparisons=2*count,historyChanges=changes,maxProbabilityError=errors,
         medianSeconds=statistics.median(latency),p95Seconds=float(np.quantile(latency,.95)),
         note="Portable NumPy vs independent CPU Torch at batch size one turn. Latency measured on the development Mac.",
         historicalAudit=sha(OUT/"historical-audit.json")))


if __name__=="__main__":
    with compute_slot("independent single-turn numerical and move parity for ray checkpoints"):
        verify()
