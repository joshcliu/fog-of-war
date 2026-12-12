"""Compile the existing prepared branches, preserving the audited source images."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_opening_search_memory import page_match
from benchmarks.overflow_fork.family import referee

HERE=Path(__file__).resolve().parent


def prepare(p,out):
    src=out/"sources"
    shutil.copytree(Path(p["textWorker"])/"sources",src)
    for name in ("packed_page.hpp","pack.cpp"):
        shutil.copyfile(HERE/name,src/name)
    brain=src/"brain.cpp"
    cpp=replace(brain.read_text(),'#include "reply_page.hpp"','#include "packed_page.hpp"')
    brain.write_text(replace(cpp,"opening_memory::read_page(staging","opening_memory::packed::load(staging"))
    for name in ("brain","pack"):
        subprocess.run(["c++","-O3","-std=c++17","-pthread",src/(name+".cpp"),"-o",out/name],check=True)
    source=Path(p["pages"])
    rows=list(map(json.loads,(source/"pages.jsonl").read_text().splitlines()))
    reports=[]
    with (out/"lookup.txt").open("x") as index:
        for i,row in enumerate(rows):
            name=f"reply-{i}.tree"
            assert Path(row["file"]).name==name
            cmd=[out/"pack",source/name,out/name,row["move"],row["ownView"],row["view"]]
            proc=subprocess.run(cmd,capture_output=True,text=True,check=False)
            if proc.returncode:raise RuntimeError(proc.stderr[-1000:])
            report=json.loads(proc.stdout)
            assert report["exact"] and report["wrongKeyRejected"] and report["nodes"]==row["nodes"]
            reports.append(dict(report,sourceBytes=(source/name).stat().st_size,packedBytes=(out/name).stat().st_size))
            print(row["move"],row["ownView"],row["view"],name,file=index)
    (out/"conversion.json").write_text(json.dumps(reports,indent=2))
    return rows


def damaged_check(p,out,rows):
    # Verify that a partial read leaves ordinary search available on the same private wire.
    bad=out/"damage-check";bad.mkdir()
    row=rows[0]
    shutil.copyfile(out/"lookup.txt",bad/"lookup.txt")
    with (out/"reply-0.tree").open("rb") as f:
        (bad/"reply-0.tree").write_bytes(f.read(100))
    board=referee.FowBoard();initial=referee.observation(board,True)
    env=dict(os.environ,FOW_OPENING_CONTROL_MOVE=row["move"])
    choices=[]
    for arm in (False,True):
        deadline=time.monotonic()+15
        msg=(f"LABPAGE {bad}\n".encode() if arm else b"")
        msg+=player.wire(1,"-","-",15,deadline,[initial])
        msg+=player.wire(2,row["move"],"-",15,deadline,[row["ownView"],row["view"]])
        proc=subprocess.run([out/"brain","candidate","w",str(p["checkSeed"]+100),p["stockfish"],"4"],
                            input=msg,env=env,capture_output=True,check=True,timeout=45)
        last=json.loads(proc.stdout.splitlines()[-1])
        if arm:assert last["replyPageRejected"]=="packed page checksum" and last["replyPageNodes"]==0
        choices.append([last[k] for k in ("choice","iterations","expansions","carriedWorlds","positions")])
    assert choices[0]==choices[1]
    return choices[0]


def local(p,out):
    out.mkdir(exist_ok=False)
    rows=prepare(p,out)
    record=page_match.qualify(out,rows,p)
    record["truncatedImageParity"]=damaged_check(p,out,rows)
    (out/"check.json").write_text(json.dumps(record,indent=2))
    return record
