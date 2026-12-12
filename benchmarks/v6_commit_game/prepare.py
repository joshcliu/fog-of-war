"""Rebuild the reference game and an independently sampled game from each private transcript."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.rc1_solver_frontier.study import policy
from benchmarks.v5_deadline_reserve.player import wire

BASE = ROOT / "results/local-rc1-timed-solver-frontier-2026-11-19-v1"
OUT = ROOT / "results/local-v6-commit-game-2026-11-21-v1"
BUILD = ROOT / ".build/v6-commit-game-2026-11-21-v1"
HERE = Path(__file__).resolve().parent
SHA = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def save(p, data):
    with p.open("x") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def capture(case, snapshot):
    seat = case["seat"]
    side = ("white", "black")[seat]
    with gzip.open(ROOT/case["game"]/"replay.json.gz", "rt") as src:
        frames = json.load(src)["frames"]
    packets = []
    for turn in range(1, case["turn"]+1):
        ply = 2*(turn-1)+seat
        last = "-" if turn == 1 else frames[ply-1]["move"]
        views = [frames[i][side] for i in range(0 if turn == 1 else ply-1, ply+1)]
        packets.append(wire(turn, last, "-", 1200., time.monotonic()+900., views))
    env = dict(os.environ,FOW_FRONTIER_TURN=str(case["turn"]),FOW_FRONTIER_FILE=str(snapshot))
    seed = case["seed"] + 3000000
    proc = subprocess.run([BASE/"capture","candidate",side[0],str(seed),ROOT/"reference/assets/stockfish14","0"],
                          env=env, input=b"".join(packets), capture_output=True, timeout=900, check=True)
    lines = proc.stdout.splitlines()
    assert lines[0] == b"READY" and len(lines) == case["turn"]
    previous = [json.loads(line) for line in lines[1:]]
    assert all(row["positions"] > 0 and row["choice"] != "-" for row in previous)
    return dict(seed=seed, privatePrefix=hashlib.sha256(json.dumps(
        [[f[side],f.get("move") if i>0 and (i-1)%2==seat else None] for i,f in enumerate(frames[:ply+1])]
        ).encode()).hexdigest())


def one(case):
    name = case["panel"]+"-"+str(case["family"])
    out = OUT/name
    out.mkdir()
    temp = BUILD/name
    temp.mkdir()
    original = BASE/name
    records = {}
    for arm in ("source","independent"):
        snapshot = temp/(arm+".txt")
        if arm == "source":
            with gzip.open(original/"frontier.txt.gz","rb") as src, snapshot.open("xb") as dest:
                shutil.copyfileobj(src,dest)
            assert SHA(snapshot) == read(original/"report.json")["snapshot"]
            reference = original/"warm"
            start = dict(seed=case["seed"])
        else:
            start = capture(case,snapshot)
            reference = Path(str(snapshot)+".reference")
        solved = temp/(arm+"64.txt")
        proc = subprocess.run([BUILD/"export",snapshot,solved],check=True,text=True,capture_output=True)
        played = list(map(float,proc.stdout.split()))
        oracle = policy(reference)[64]["play"]
        assert played == list(oracle.values())
        archive = out/(arm+".gz")
        with solved.open("rb") as src, gzip.open(archive,"wb",compresslevel=1) as dest:
            shutil.copyfileobj(src,dest)
        records[arm]=dict(**start, native=oracle, initialHash=SHA(snapshot), solvedHash=SHA(solved),
                          archiveHash=SHA(archive), header=solved.open().readline().strip())
        solved.unlink()
        snapshot.unlink()
    assert list(records["source"]["native"]) == list(records["independent"]["native"])
    save(out/"receipts.json",records)
    return name


def main():
    OUT.mkdir(exist_ok=False)
    BUILD.mkdir(exist_ok=False)
    source = BASE/"sources"
    subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",source,HERE/"export.cpp","-o",BUILD/"export"],check=True)
    cases = read(BASE/"selection.json")
    pins = {str(p.relative_to(ROOT)):SHA(p) for p in [*source.iterdir(),BASE/"capture",BASE/"selection.json",
            ROOT/"reference/assets/stockfish14",HERE/"export.cpp",HERE/"prepare.py",HERE/"design.md"]}
    save(OUT/"inputs.json",dict(pins=pins,roster=cases))
    with ThreadPoolExecutor(max_workers=2) as pool:
        for name in pool.map(one,cases):
            print(name,flush=True)


if __name__=="__main__":
    with compute_slot("Prepare twelve independent commitment-game replays"):
        main()
