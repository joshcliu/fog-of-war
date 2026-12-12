"""Verify the live reserve on the two overflow fixtures without regrading timing."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.v6_streamed_search.study import Worker, packets, save, wire


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(out, original, plan, index, workers):
    case = plan["cases"][index]
    seed, stream = packets(case)
    os.environ.update(FOW_STREAMED_SEARCH=str(workers), FOW_STREAM_FIRST=str(case["turn"]),
                      FOW_STREAM_LAST=str(case["turn"]), FOW_STREAM_AUDIT="1", FOW_STREAM_SHADOW="0")
    args = SimpleNamespace(brain=out/"brain", engine=ROOT/plan["stockfish"], rounds=24, seed=seed)
    bot = Worker(args, "candidate", case["side"][0])
    try:
        for seq, (previous, views, bank, legal) in enumerate(stream, 1):
            deadline = time.monotonic()+180
            bot.send(wire(seq, previous, "-", bank, deadline, views))
            row = bot.read(deadline+2)
            assert row and row["choice"] in legal and "strategy" in row
        assert row["streamWorkers"] == workers
        early = next(t for t in sorted((original/f"case-{index}").glob("trial-*.json"))
                     if (lambda r: r["workers"]==workers and not r["shadow"])(json.loads(t.read_bytes())))
        prior = json.loads(early.read_bytes())
        assert all(row[k] == prior[k] for k in ("activeDigest","rootDigest","positions","reserveBoards"))
        frozen = ROOT/"results/sketch5-v6-belief-parallel-probe-2026-11-21-v1"/str(index)
        records = [p.read_text().splitlines()[-1].split() for p in frozen.glob("*.txt")]
        assert len(records)==4 and all((int(r[7]),r[8])==(row["reserveBoards"],row["reserveDigest"]) for r in records)
        assert row["reserveBoards"]==262144 and row["reserveDigest"]!="1"
        save(out/f"case-{index}-workers-{workers}.json",
             {k: row[k] for k in ("seq","streamWorkers","activeDigest","rootDigest","reserveBoards","reserveDigest","positions")})
    finally:
        bot.close()


def main(protocol):
    audit = json.loads(protocol.read_bytes())
    original = ROOT/audit["parent"]
    out = ROOT/"results"/audit["id"]
    plan = json.loads((original/"protocol.json").read_bytes())
    for name, digest in (audit["hashes"] | audit["remoteHashes"]).items():
        assert sha(ROOT/name)==digest, name
    version = json.loads((original/"build.json").read_bytes())
    for name, expected in version["sources"].items():
        assert sha(original/"sources"/name)==expected
    if len(sys.argv)>2:
        return verify(out,original,plan,int(sys.argv[2]),int(sys.argv[3]))
    with compute_slot(audit["id"]):
        out.mkdir(exist_ok=False)
        shutil.copyfile(protocol,out/"protocol.json")
        source = (original/"sources/brain.cpp").read_text()
        old = 'digest(bot->belief.spare_boards)'
        assert source.count(old)==1
        (out/"brain.cpp").write_text(source.replace(old,'digest(bot->spare->anchor.states)'))
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",original/"sources",out/"brain.cpp","-o",out/"brain"],check=True)
        cases = [(i,n) for i in (0,1) for n in (0,1,2)]
        allocation = hardware(plan["resources"],len(cases))
        save(out/"allocation.json",allocation)
        lanes = allocation["lanes"]
        def run(task):
            idx,(i,n)=task
            cpus=",".join(map(str,lanes[idx%len(lanes)]))
            subprocess.run(["taskset","-c",cpus,sys.executable,"-Bu",__file__,protocol,str(i),str(n)],check=True)
        for offset in range(0,len(cases),len(lanes)):
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                list(pool.map(run,enumerate(cases[offset:offset+len(lanes)])))
        save(out/"verification.json",dict(verified=len(cases),engineSha256=sha(out/"brain"),
             parentEngineSha256=version["sha256"],purpose="held reserve identity only; excludes timing and playing strength"))


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
