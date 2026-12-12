"""Build and qualify the White opening transfer, then run its paired continuations."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_opening_search_memory import build, check, forks


def read(path):
    return json.loads(path.read_text())


def study(plan):
    p=read(plan)
    for name,digest in (p["hashes"]|p["remoteHashes"]).items():
        if shared.sha(ROOT/name)!=digest:
            raise ValueError("Input digest mismatch: "+name)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan,out/"protocol.json")
    build.build(out)
    shared.save(out/"artifacts.json",{n:shared.sha(out/n) for n in ["brain","probe"]})
    alloc=shared.hardware(p["resources"],50)
    lanes=shared.bounded.LANES=alloc["lanes"]
    shared.save(out/"allocation.json",alloc)
    with (out/"panel.jsonl").open("x") as stdout, (out/"preparation.log").open("x") as stderr:
        subprocess.run(shared.bounded.pin(0,[out/"probe",p["stockfish"],out/"white.tree",
                       p["prepSeed"],12,1]),stdout=stdout,stderr=stderr,check=True,timeout=240)
    image_hash=shared.sha(out/"white.tree")
    # Exercise the same CPU allocation the playing seats will receive.
    subprocess.run(shared.bounded.pin(0,[sys.executable,"-Bu",__file__,plan,"check"]),check=True,timeout=360)
    gate=read(out/"check.json")
    if not (gate["passed"] and p["gamesEnabled"]):
        shared.save(out/"result.json",dict(status="qualification only: see both host gates",
                    gate=gate, imageSha256=image_hash, pairs=0, strengthGames=0))
        return
    specs=[dict(seed=p["firstSeed"]+i,stream=p["futureSeed"]+8*i) for i in range(50)]
    def one(spec,lane):
        d=out/"forks"/str(spec["seed"])
        d.mkdir(parents=True,exist_ok=False)
        shared.save(d/"spec.json",spec)
        execution=shared.bounded.run_logged([sys.executable,"-Bu",__file__,plan,d],
                                             d/"worker",lane,timeout=1800)
        if execution["returncode"]:
            raise RuntimeError((d/"worker/stderr.txt").read_text()[-1200:])
        return read(d/"result.json")
    def report(row):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(row),file=f)
        print(row["spec"],row.get("outcomes",row.get("error")),flush=True)
    rows=shared.schedule(specs,lanes,one,report)
    assert len(rows)==len(specs) and all(r["ok"] for r in rows)
    assert shared.sha(out/"white.tree")==image_hash
    shared.save(out/"result.json",dict(status="completed White continuation pairs",
                imageSha256=image_hash,gate=gate,lanes=len(lanes),**forks.grade(rows)))


if __name__=="__main__":
    plan=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:
        p=read(plan)
        out=Path(p["output"])
        if sys.argv[2]=="check":
            shared.save(out/"check.json",check.checks(out,p["stockfish"],p["prepSeed"],p["frozenBrain"]))
        else:
            dest=Path(sys.argv[2])
            shared.save(dest/"result.json",forks.pair(p,read(dest/"spec.json"),dest,read(out/"check.json")["opening"]))
    else:
        with compute_slot("White opening search handoff and 50 matched continuations"):
            study(plan)
