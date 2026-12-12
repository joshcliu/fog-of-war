"""Verify the combined native recovery under its original deadline and byte budget."""
import gzip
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
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_compact_reserve.build_dual import build
from benchmarks.v6_compact_reserve.endpoint_audit import ROOT, possibilities


def pair(c, plan, out):
    original=read(ROOT/plan["priorOutput"]/(c["id"]+"-private.json"))["siblings"]
    allowance=original["allowed"]
    modes=("dual","children") if c["firstMode"]=="siblings" else ("children","dual")
    row={"allowance":allowance}
    for mode in modes:
        r=subprocess.run([out/"probe",mode,c["side"],str(c["nativeSeed"]),str(allowance)],
                         input=(ROOT/c["wire"]).read_text(),text=True,capture_output=True,timeout=360)
        (out/(c["id"]+"-"+mode+".stderr")).write_text(r.stderr)
        r.check_returncode()
        a=json.loads(r.stdout)
        assert a["ownTurn"]==c["decision"] and len(set(a["fens"]))==len(a["fens"])<=256
        row[mode]=a
    assert row["dual"]["digest"]==row["children"]["digest"] and row["dual"]["generations"]==row["children"]["generations"]
    save(out/(c["id"]+"-private.json"),row)


def grade(c, out):
    d=read(out/(c["id"]+"-private.json"))
    with gzip.open((ROOT/c["receipt"]).parent/"replay.json.gz","rt") as stream:
        frames=json.load(stream)["frames"]
    side=c["side"]
    ply=2*(c["decision"]-1)+int(side=="black")
    b=referee.FowBoard()
    for f in frames[1:ply+1]:b.push_uci(f["move"])
    exact=b.fen(en_passant="fen",promoted=True)
    turns=[(frames[i+1]["move"],frames[i+1][side],frames[i+2][side]) for i in (ply,ply+2) if i+3<len(frames)]
    result={}
    for mode in ("children","dual"):
        v=d[mode]; boards=v["fens"]
        assert all(referee.observation(referee.FowBoard(f),side=="white")==frames[ply][side] for f in boards)
        counts=possibilities(boards,turns,side=="white")
        result[mode]=dict(count=len(boards),exact=exact in boards,twoTurns=len(counts)==2 and counts[-1]>0,
                          descendants=counts,parentAttempts=v["shots"],parentSuccess=v["additional"],
                          seconds=v["seconds"],bytes=v["payload"],intact=v["seconds"]<=d["allowance"]+.025 and v["payload"]<=24576000)
    return dict(case=c["id"],modes=result)


def playing_check(c, plan, out, mode, prefix_only):
    side=c["side"]; seat=int(side=="black")
    with gzip.open((ROOT/c["receipt"]).parent/"replay.json.gz","rt") as stream:
        frames=json.load(stream)["frames"]
    args=SimpleNamespace(brain=str(ROOT/plan["referenceBrain"] if mode=="reference" else out/"brain"),
                         engine=str(ROOT/plan["stockfish"]),seed=c["nativeSeed"],rounds=8 if prefix_only else 0)
    env={"FOGITOS_PACKED_RESERVE":"1","FOGITOS_RESERVE_SIBLINGS":"1","FOGITOS_PRECOMPRESSION_BACKUP":str(int(mode=="dual"))}
    with patch.dict(os.environ,env):
        worker=Worker(args,"candidate",side[0])
    turns=0; views=[]; rows=[]
    try:
        for ply,frame in enumerate(frames[:-1]):
            views.append(frame[side])
            if ply%2!=seat:continue
            turns+=1
            limit=6 if prefix_only else c["decision"]
            focal=turns==limit
            bank=frame["clocks"][seat]
            hard=time.monotonic()+(bank-min(2.,bank*.25) if focal else 90.)
            forced="-" if focal else frames[ply+1]["move"]
            worker.send(wire(turns,"-",forced,bank,hard,views));views=[]
            ans=worker.read(hard+1.)
            assert ans and ans["seq"]==turns and (focal or ans["choice"]==forced)
            rows.append({k:ans.get(k) for k in ("choice","strategy","rootWorlds","positions","iterations","expansions","empty",
                        "parentReserveCalls","parentReserveSuccesses","compactReserveBytes","reserveAttempts","beliefSeconds")})
            if focal:break
        assert turns==limit
    finally:
        worker.close()
    if not prefix_only and rows[-1]["choice"]!="-":
        board=referee.FowBoard()
        for f in frames[1:ply+1]:board.push_uci(f["move"])
        assert board.parse_uci(rows[-1]["choice"]) in referee.fow_moves(board)
    return rows


def run(path):
    plan=read(path)
    for n,pin in plan["pins"].items():
        if sha(ROOT/n)!=pin:raise ValueError("changed source "+n)
    assert read(ROOT/plan["codecGate"])["engineeringGate"]
    out=ROOT/plan["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    try:
        build(ROOT/plan["source"],out)
        save(out/"build.json",{k:sha(out/k) for k in ("brain","probe")})
        cases=[c for c in read(ROOT/plan["priorPlan"])["cases"] if c["split"]=="held-out"]
        saved={r:playing_check(cases[0],plan,out,r,True) for r in ("reference","children","dual")}
        for i in range(6):
            for k in ("choice","strategy","rootWorlds","positions","iterations","expansions"):
                assert saved["children"][i][k]==saved["reference"][i][k]==saved["dual"][i][k],(i,k)
        save(out/"opening-contract.json",saved)
        for c in cases:
            pair(c,plan,out)
            print("closed",c["id"],flush=True)
        rows=[grade(c,out) for c in cases]
        changes={}
        for metric in ("count","exact","twoTurns"):
            old=[bool(r["modes"]["children"][metric]) for r in rows]
            new=[bool(r["modes"]["dual"][metric]) for r in rows]
            changes[metric]=dict(children=sum(old),dual=sum(new),gains=sum(b and not a for a,b in zip(old,new,strict=True)),
                                 losses=sum(a and not b for a,b in zip(old,new,strict=True)))
        c=next(c for c in cases if c["id"]==plan["workerCase"])
        playing={m:playing_check(c,plan,out,m,False)[-1] for m in ("children","dual")}
        save(out/"playing-contract.json",playing)
        worker_ok=(playing["children"]["choice"]=="-" and playing["dual"]["parentReserveSuccesses"]==1 and
                   playing["dual"]["choice"]!="-" and playing["dual"]["rootWorlds"]>0)
        intact=all(a["intact"] for r in rows for a in r["modes"].values())
        passed=worker_ok and intact and min(v["losses"]==0 for v in changes.values()) and changes["twoTurns"]["gains"]>=2
        save(out/"summary.json",dict(cases=rows,changes=changes,workerPublished=worker_ok,invariants=intact,
            qualifiesFreshReplication=passed,scope="Development integration; standalone lab reconstruction plus one production worker check."))
        print(changes,worker_ok,passed,flush=True)
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)))
        raise


if __name__=="__main__":
    with compute_slot("Combined v6 dual-anchor native recovery, matched private cases"):
        run(Path(sys.argv[1]))
