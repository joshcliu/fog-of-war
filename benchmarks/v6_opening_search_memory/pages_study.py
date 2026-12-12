"""Measure an indexed reply page for every private observation on a frozen tree."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.overflow_fork.family import referee
from benchmarks.v6_live_forks.build import BASE


def run(path):
    p=json.loads(path.read_text())
    for filename,digest in (p["hashes"] | p["remoteHashes"]).items():
        assert shared.sha(ROOT/filename)==digest,filename
    src=Path(__file__).with_name("page_probe.cpp")
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    alloc=shared.hardware(p["resources"],1)
    shared.save(out/"allocation.json",alloc)
    shared.bounded.LANES=alloc["lanes"]
    subprocess.run(shared.bounded.pin(0,["c++","-O3","-std=c++17","-pthread","-I",BASE,src,"-o",out/"page-probe"]),check=True)
    with (out/"pages.jsonl").open("x") as f:
        subprocess.run(shared.bounded.pin(0,[out/"page-probe",p["image"],out,p["stockfish"],p["seed"]]),
                       stdout=f,check=True,timeout=300)
    summarize(p,out)


def summarize(p,out,*,fetched=False):
    rows=list(map(json.loads,(out/"pages.jsonl").read_text().splitlines()))
    header,*old=map(json.loads,Path(p["originalPanel"]).read_text().splitlines())
    board=referee.FowBoard();board.push_uci(header["move"])
    counts={}
    for move in referee.fow_moves(board):
        nxt=board.copy();nxt.push(move)
        view=referee.observation(nxt,True);counts[view]=counts.get(view,0)+1
    assert len(rows)==len(counts)
    assert {r["view"]:r["replies"] for r in rows}==counts
    native={r["view"]:r["actualRoots"]+r["offPath"] for r in old}
    for r in rows:
        assert r["move"]==header["move"] and r["ownView"]==referee.observation(board,True)
        assert r["exact"] and r["roots"]==native[r["view"]]
        assert (out/Path(r["file"]).name).stat().st_size==r["bytes"]
    shared.save(out/"result.json",dict(status="offline page qualification completed",imageSha256=shared.sha(Path(p["image"])),
                probeSha256=None if fetched else shared.sha(out/"page-probe"),summaryFromFetchedRows=fetched,
                opening=header["move"],fullBytes=header["bytes"],
                wholeLoadSeconds=header["loadSeconds"],allExact=True,legalReplies=sum(counts.values()),
                pageSha256={Path(r["file"]).name:shared.sha(out/Path(r["file"]).name) for r in rows},pages=rows, games=0))


if __name__=="__main__":
    with compute_slot("measure exact White reply pages on a frozen opening tree"):
        run(Path(sys.argv[1]).resolve())
