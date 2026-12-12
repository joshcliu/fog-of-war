"""Qualify on-clock search handoff before paired, same-clock games."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_opening_search_memory import forks, page_build, page_match


def read(p):
    return json.loads(p.read_text())


def run(path):
    p=read(path)
    for f,h in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/f)==h,f
    out=Path(p["output"])
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    alloc=shared.hardware(p["resources"],50)
    lanes=shared.bounded.LANES=alloc["lanes"]
    shared.save(out/"allocation.json",alloc)
    if p.get("encoding") == "binary-v1":
        from benchmarks.v6_opening_search_memory import page_pack
        records = page_pack.prepare(p, out)
    else:
        page_build.build(Path(p["parent"]),out)
        records=page_match.index_pages(Path(p["pages"]),out)
    shared.save(out/"artifacts.json",dict(brain=shared.sha(out/"brain"),index=shared.sha(out/"lookup.txt"),
                nativePageProbe=shared.sha(Path(p["pages"])/"page-probe"),
                pages=[shared.sha(out/Path(r["file"]).name) for r in records]))
    subprocess.run(shared.bounded.pin(0,[sys.executable,"-Bu",__file__,path,"check"]),check=True,timeout=300)
    checks=read(out/"check.json")
    if not (p["localPassed"] and checks["passed"]):
        shared.save(out/"result.json",dict(status="stopped before games",localPassed=p["localPassed"],
                    linuxPassed=checks["passed"],games=0))
        return
    if p.get("encoding") == "binary-v1":
        subprocess.run(shared.bounded.pin(0,[sys.executable,"-Bu",__file__,path,"smoke"]),check=True,timeout=180)
    print(f"Private-wire qualification passed. Starting 50 pairs on {len(lanes)} lanes.", flush=True)
    specs=[dict(seed=p["firstSeed"]+i,stream=p["futureSeed"]+8*i) for i in range(50)]
    def play(spec,lane):
        d=out/"forks"/str(spec["seed"])
        d.mkdir(parents=True,exist_ok=False)
        shared.save(d/"spec.json",spec)
        ex=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=1800)
        if ex["returncode"]:
            raise RuntimeError((d/"worker/stderr.txt").read_text()[-1000:])
        return read(d/"result.json")
    def report(r):
        with (out/"closed.jsonl").open("a") as f:
            print(json.dumps(r),file=f)
        print(r["spec"]["seed"],r.get("error","complete"),flush=True)
    rows=shared.schedule(specs,lanes,play,report)
    assert len(rows)==50 and all(r["ok"] for r in rows)
    asserted=read(out/"artifacts.json")
    assert [shared.sha(out/Path(r["file"]).name) for r in records]==asserted["pages"]
    shared.save(out/"result.json",dict(status="complete",lanes=len(lanes),
                admitted=sum(bool(r["usage"]["replyPageNodes"]) for r in rows),**forks.grade(rows)))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:
        p=read(path);out=Path(p["output"])
        rows=list(map(json.loads,(Path(p["pages"])/"pages.jsonl").read_text().splitlines()))
        if sys.argv[2]=="check":
            checks=page_match.qualify(out,rows,p)
            if p.get("encoding") == "binary-v1":
                from benchmarks.v6_opening_search_memory import page_pack
                checks["truncatedImageParity"] = page_pack.damaged_check(p,out,rows)
            shared.save(out/"check.json",checks)
        elif sys.argv[2]=="smoke":
            dest=out/"clone-smoke"
            dest.mkdir()
            spec=dict(seed=p["checkSeed"]+200,stream=p["checkSeed"]+210)
            receipt=page_match.pair(p,spec,dest,rows[0]["move"],smoke=True)
            assert receipt["usage"]["replyPageNodes"] and all(
                arm["failedSide"] is None for arm in receipt["outcomes"].values()
            )
            shared.save(dest/"receipt.json",receipt)
        else:
            d=Path(sys.argv[2])
            shared.save(d/"result.json",page_match.pair(p,read(d/"spec.json"),d,rows[0]["move"]))
    else:
        with compute_slot("on-clock opening reply handoff and gated 50 paired continuations"):
            run(path)
