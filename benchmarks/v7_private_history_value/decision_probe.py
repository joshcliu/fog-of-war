"""Replay paired private histories into the frozen native Tactical 32 player."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.paper_clock import study as shared

FIELDS=("choice","strategy","positions","iterations","expansions","rootWorlds","sampleCandidates","tacticalSwaps","samplerExpired","tacticalEnabled")


def decision(prefix,side,bank,worker):
    board=referee.FowBoard()
    views=[]
    seq=0
    for uci in prefix:
        views.append(referee.observation(board,side))
        if board.turn==side:
            seq+=1
            end=time.monotonic()+60
            worker.send(wire(seq,"-",uci,bank,end,views))
            row=worker.read(end)
            if row is None or row["choice"]!=uci:
                raise RuntimeError("private prefix failed")
            views=[]
        board.push(board.parse_uci(uci))
    assert board.turn==side
    views.append(referee.observation(board,side))
    end=time.monotonic()+60
    worker.send(wire(seq+1,"-","-",bank,end,views))
    r=worker.read(end)
    if not r or not all(k in r for k in FIELDS):
        return dict(status="no current search")
    assert r["choice"] in {m.uci() for m in referee.fow_moves(board)} and r["tacticalEnabled"]
    return dict(status="scored",fen=board.fen(en_passant="fen"),view=views[-1],values={k:r[k] for k in FIELDS})


def run(path):
    p=json.loads(path.read_text())
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    for name,pin in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==pin,name
    release=json.loads((ROOT/p["qualification"]).read_text())
    assert release["sha256"]==p["archiveSha256"]
    data=json.loads((ROOT/p["roster"]).read_text())
    cases=[]
    for color in ("white","black"):
        ordered=sorted((c for c in data["cases"] if c["seat"]==color),
                       key=lambda c:hashlib.sha256(c["opening"].encode()).hexdigest())
        cases.extend(ordered[:6])
    assert len({r["opening"] for r in cases})==12
    shared.save(out/"assignments.json",cases)
    lanes=shared.hardware(p["resources"],12)
    shared.save(out/"allocation.json",lanes)
    os.environ.update(FOW_TACTICAL32="tactical",FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_MODEL=str(ROOT/p["frozen"]/"model"),FOW_PRIOR_PYTHON=str(ROOT/p["modelPython"]),
                      FOW_STREAMED_SEARCH="0")
    def inspect(z):
        i,c=z
        os.sched_setaffinity(0,lanes["lanes"][i])
        args=SimpleNamespace(brain=str(ROOT/p["frozen"]/"brain"),engine=str(ROOT/p["stockfish"]),
                             seed=p["firstSeed"]+i,rounds=24)
        rows=[]
        record=dict(id=i,game=c["game"],opening=c["opening"],side=c["seat"],rows=rows)
        for history in ("original","reordered","original"):
            worker=Worker(args,"candidate",c["seat"][0])
            try: rows.append(decision(c[history],c["seat"]=="white",180,worker))
            finally: worker.close()
        eligible=all(r["status"]=="scored" and r["values"]["positions"]>0 and not r["values"]["samplerExpired"] for r in rows)
        for r in rows:
            if r["status"]=="scored": assert r["fen"]==c["endpointFEN"]
        eligible=eligible and rows[0]==rows[2]
        changed=eligible and rows[0]["values"]["choice"]!=rows[1]["values"]["choice"]
        record.update(eligible=eligible,changed=changed)
        shared.save(out/f"case-{i:02d}.json",record)
        return eligible,changed
    assert len(lanes["lanes"])>=len(cases)
    with ThreadPoolExecutor(len(cases)) as pool: counts=list(pool.map(inspect,enumerate(cases)))
    eligible,changed=map(sum,zip(*counts))
    report=dict(origins=len(cases),eligible=eligible,changed=changed,qualifiesForTerminalLabels=eligible>=8 and changed>=3)
    shared.save(out/"result.json",report)
    print(json.dumps(report),flush=True)


if __name__=="__main__":
    with compute_slot("Fixed-work private-history transpositions in Tactical 32"):
        run(Path(sys.argv[1]).resolve())
