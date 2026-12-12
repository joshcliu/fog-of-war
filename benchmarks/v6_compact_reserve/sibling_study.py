"""Test distinct current reconstructions from the same private recovery call."""
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.compute_slot import compute_slot
from benchmarks.overflow_fork.family import referee
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_compact_reserve.build_siblings import build
from benchmarks.v6_compact_reserve.endpoint_audit import ROOT, possibilities, save


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_probe(out, case):
    stream = (ROOT / case["wire"]).read_text()
    result = subprocess.run([out/"probe", case["side"], str(case["nativeSeed"]), str(case["bank"]), case["firstMode"]],
                            input=stream, text=True, capture_output=True, timeout=420)
    (out/(case["id"]+".stderr")).write_text(result.stderr)
    result.check_returncode()
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(rows) == 2 and {r["mode"] for r in rows} == {"ordinary", "siblings"}
    for r in rows:
        assert r["ownTurn"] == case["decision"] and len(set(r["fens"])) == len(r["fens"]) <= 256
        assert r["siblings"] <= 239 and r["allowed"] == rows[0]["allowed"]
    data = {r["mode"]: r for r in rows}
    save(out/(case["id"]+"-private.json"), data)


def audit(case, data):
    side = case["side"]
    ply = (case["decision"]-1)*2 + int(side=="black")
    with gzip.open((ROOT / case["receipt"]).parent/"replay.json.gz", "rt") as f:
        frames = json.load(f)["frames"]
    board = referee.FowBoard()
    for frame in frames[1:ply+1]:
        board.push(board.parse_uci(frame["move"]))
    exact = board.fen(en_passant="fen", promoted=True)
    mine = [(frames[i+1]["move"], frames[i+1][side], frames[i+2][side])
            for i in range(ply, min(ply+6, len(frames)-3), 2)]
    assert all(possibilities([exact], mine, side=="white"))
    metrics = {}
    for mode, r in data.items():
        fens = r["fens"]
        assert all(b.turn == (side=="white") and referee.observation(b, b.turn) == frames[ply][side]
                   for b in map(referee.FowBoard, fens))
        future = possibilities(fens, mine, side=="white")
        metrics[mode] = dict(count=len(fens), exact=exact in fens, futureCounts=future,
                             sustained=bool(future and future[-1]), deadlineOK=r["seconds"] <= r["allowed"]+.025,
                             seconds=r["seconds"], siblings=r["siblings"])
    old, new = data["ordinary"]["fens"], data["siblings"]["fens"]
    return dict(case=case["id"], split=case["split"], historicalResult=frames[-1].get("outcome"),
                sameFirst=(old[:1]==new[:1]), exactFEN=exact, metrics=metrics)


def summarize(rows):
    fresh = [r for r in rows if r["split"]=="held-out"]
    def changes(metric):
        delta = [int(bool(r["metrics"]["siblings"][metric]))-int(bool(r["metrics"]["ordinary"][metric]))
                 for r in fresh]
        return dict(gained=delta.count(1), lost=delta.count(-1))
    coverage = {k:changes(k) for k in ("count","exact","sustained")}
    intact = all(r["sameFirst"] and all(m["deadlineOK"] for m in r["metrics"].values()) for r in rows)
    qualifies = (intact and not any(r["lost"] for r in coverage.values())
                 and max(coverage["exact"]["gained"], coverage["sustained"]["gained"]) >= 2)
    return dict(heldOutCases=len(fresh), integrity=intact, heldOut=coverage, qualifiesForOutcomeForks=qualifies, cases=rows)


def opening_contract(p, out):
    c = next(r for r in p["cases"] if r["split"]=="development")
    rows = {}
    for role, binary, mode in [("reference",ROOT/p["referenceBrain"],"0"),("disabled",out/"brain","0"),
                                ("enabled",out/"brain","1")]:
        args = SimpleNamespace(brain=str(binary), seed=c["nativeSeed"], engine=str(ROOT/p["stockfish"]), rounds=6)
        with patch.dict(os.environ, {"FOGITOS_PACKED_RESERVE":"1","FOGITOS_RESERVE_SIBLINGS":mode}):
            actor = Worker(args, "candidate", c["side"][0])
        try:
            views=[]; turns=[]
            for line in (ROOT/c["wire"]).read_text().splitlines():
                if len(line)==64: views.append(line)
                if line.startswith("move "):
                    deadline=time.monotonic()+30
                    actor.send(wire(len(turns)+1, "-", line[5:], 180, deadline, views))
                    res=actor.read(deadline)
                    turns.append({k:res[k] for k in ("choice","strategy","positions","rootWorlds","iterations","expansions")})
                    views=[]
                    if len(turns)==6:break
            assert len(turns)==6
            rows[role]=turns
        finally:
            actor.close()
    assert rows["reference"]==rows["enabled"]==rows["disabled"]
    save(out/"opening-control.json",rows)


def run(path):
    p=json.loads(path.read_text())
    for name, pin in p["pins"].items():
        if digest(ROOT/name)!=pin:raise ValueError("Changed input "+name)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        build(ROOT/p["sources"],out)
        save(out/"build.json",{file:digest(out/file) for file in ("brain","probe")})
        opening_contract(p,out)
        for case in p["cases"]:
            run_probe(out,case)
            print("closed private recovery", case["id"],flush=True)
        rows=[audit(case,json.loads((out/(case["id"]+"-private.json")).read_text())) for case in p["cases"]]
        report=summarize(rows)
        save(out/"summary.json",report)
        print({k:v for k,v in report.items() if k!="cases"},flush=True)
    except BaseException as err:
        save(out/"failure.json",dict(error=repr(err)))
        raise


if __name__=="__main__":
    with compute_slot("Fogitos sibling recovery and held-out private histories"):
        run(Path(sys.argv[1]))
