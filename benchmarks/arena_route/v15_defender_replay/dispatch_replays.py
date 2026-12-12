"""Run the fixed seats on four disjoint, two-core Sketch5 lanes."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import time

base = Path(__file__).resolve().parent
os.chdir(base)
lanes = [[80,81,208,209], [82,83,210,211], [124,125,252,253], [126,127,254,255]]
for tag in ("RC10", "RC17", "RC18"):
    previous = Path("../turn-bench")/tag/"manifest.jsonl"
    occupied = json.loads(previous.read_text().splitlines()[-1])["lanes"]
    if set(sum(occupied,[])) & set(sum(lanes,[])):
        raise RuntimeError("lanes overlap turn bench")
repeats = json.loads(Path("repeat-through.json").read_text())
Path("rows").mkdir(exist_ok=False)
Path("logs").mkdir(exist_ok=False)
work = queue.Queue()
cases = sorted(Path("private").glob("*.json"), key=lambda p:(p.stem not in repeats,len(json.loads(p.read_text())["turns"])))
for f in cases:
    work.put((str(f),0,0))
for replica in (1,2):
    for f in cases:
        if f.stem in repeats:
            work.put((str(f),replica,repeats[f.stem]))


def drive(cpus):
    while True:
        try:
            case,replica,ply = work.get_nowait()
        except queue.Empty:
            return
        name = Path(case).stem
        with open(f"logs/{name}-{replica}.log","xb") as log:
            cmd = ["taskset","-c",",".join(map(str,cpus)),sys.executable,"-B","replay.py",case,str(replica),str(ply)]
            print("start",name,replica,cpus,time.time(),flush=True)
            result=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=1200)
            print("end",name,replica,result.returncode,time.time(),flush=True)
            if result.returncode:
                raise RuntimeError(f"{name}-{replica} failed")
        diagnostic_log = Path(f"logs/{name}-{replica}.log").read_text()
        if "not loaded" in diagnostic_log or "playing without" in diagnostic_log:
            raise RuntimeError(f"{name}-{replica} missing package resources")


with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
    list(pool.map(drive,lanes))
Path("completed").touch()
