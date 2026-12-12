"""Exercise an in-turn copy, then compare complete continuations from each native heap."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker,wire
from benchmarks.v6_live_forks.controller import ChildWorker
from benchmarks.v6_search_allocation.boundary_probe import digest, replay
from benchmarks.v6_search_allocation.build_midturn import build

KEYS=("choice","strategy","positions","rootWorlds","carriedWorlds","iterations","expansions")


def recv(worker):
    row=worker.read(time.monotonic()+60)
    if row is None:raise TimeoutError("missing native branch reply")
    return row


@contextmanager
def branch(parent,state):
    # Short socket path is required by sockaddr_un on both operating systems.
    with tempfile.TemporaryDirectory(dir="/tmp",prefix="fow-a-") as tmp, socket.socket(socket.AF_UNIX) as listener:
        path=tmp+"/b"
        listener.bind(path);listener.listen(1);listener.settimeout(10)
        parent.send(f"COPY {path}\n".encode())
        receipt=recv(parent)
        assert receipt["state"]==state
        conn,_=listener.accept()
        child=ChildWorker(conn,receipt["pid"])
        try:
            assert recv(child)==receipt
            yield child
            conn.shutdown(socket.SHUT_WR);conn.settimeout(10)
            assert not child.buf and conn.recv(1)==b""
        except BaseException:
            try:os.killpg(child.proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            raise
        finally:
            child.proc.stdin.close();child.proc.stdout.close();conn.close()
        parent.send(b"REAP\n");assert recv(parent)=={"reaped":True}


def turn_packets(data):
    views=[];seq=1
    for line in data["privateWire"]:
        if len(line)==64:views.append(line);continue
        actual=data["ownMoves"][seq-1] if seq<=len(data["ownMoves"]) else "-"
        yield seq,actual,float(line),views
        seq+=1;views=[]
    assert not views and seq==len(data["ownMoves"])+2


def compare_case(p,c,brain,rounds,seed):
    data=json.loads((ROOT/c["input"]).read_text())
    packets=list(turn_packets(data))
    args=SimpleNamespace(brain=brain,engine=ROOT/p["engine"],rounds=rounds,seed=seed)
    parent=Worker(args,"candidate",c["side"])
    try:
        for seq,actual,bank,views in packets[:-1]:
            parent.send(wire(seq,"-",actual,bank,time.monotonic()+120,views))
            row=recv(parent)
            assert row["seq"]==seq and row["choice"]==actual
        seq,actual,bank,views=packets[-1]
        assert actual=="-"
        parent.send(b"LABMID\n");assert recv(parent)=={"armed":True}
        parent.send(wire(seq,"-","-",bank,time.monotonic()+120,views))
        park=recv(parent);assert park["parked"]
        result={}
        # In a timed prefix, the first two copies take a deterministic final eight
        # iterations. Two independent wall-time tails are free to differ.
        control="native" if rounds else "fixed-tail"
        modes=[("AA1",control),("AA2",control),("leader","leader"),("challenger","challenger")]
        for tag,mode in modes:
            with branch(parent,park["state"]) as child:
                child.send(("RUN "+mode+"\n").encode())
                row=recv(child)
                assert row["allocationMode"]==mode and row["seq"]==seq
                result[tag]=row
        parent.send(b"RUN native\n");result["parent"]=recv(parent)
        assert result["parent"]["allocationMode"]=="native"
        keys=(*KEYS,"allocationDigest")
        assert all(result["AA1"][k]==result["AA2"][k] for k in keys),"identical branch diverged"
        if rounds:
            assert all(result["AA1"][k]==result["parent"][k] for k in keys),"parent differs from clone"
        assert len({x["prefixIterations"] for x in result.values()})==1
        assert len({x["remainingLoopAtFork"] for x in result.values()})==1
        assert result["leader"]["targetMove"]!=result["challenger"]["targetMove"]
        for x in result.values():
            assert x["positions"] and x["iterations"]>=x["prefixIterations"]>0
            assert x["choice"] in x["strategy"]
        details={tag:{k:r[k] for k in (*keys,"targetMove","targetAttempts","targetCompleted","prefixIterations","prefixLoopSeconds","remainingLoopAtFork","requestedSliceAvailable")} for tag,r in result.items()}
        return dict(case=c["id"],rounds=rounds,seed=seed,park=park["state"],branches=details)
    finally:parent.close()


def run(p,path):
    for name,h in p["hashes"].items():assert digest(ROOT/name)==h,name
    out=ROOT/p["output"];out.mkdir(exist_ok=False);shutil.copyfile(path,out/"protocol.json")
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp);build(ROOT/p["base"],work)
        release=work/"release"
        subprocess.run(["c++","-std=c++17","-O3","-pthread",ROOT/p["base"]/"brain.cpp","-o",release],check=True)
        reports=[];sha=digest(work/"brain")
        for index,c in enumerate(p["cases"]):
            data=json.loads((ROOT/c["input"]).read_text())
            parity=[]
            for binary in (release,work/"brain"):
                args=SimpleNamespace(brain=binary,engine=ROOT/p["engine"],seed=p["firstSeed"]+index,rounds=12)
                parity.append([{k:r[k] for k in KEYS} for r in replay(args,c["side"],data)])
            assert parity[0]==parity[1],"unarmed build drifted"
            (out/(c["id"]+"-parity.json")).write_text(json.dumps(parity[0])+"\n")
            for rounds in p["rounds"]:
                row=compare_case(p,c,work/"brain",rounds,p["firstSeed"]+index)
                (out/(c["id"]+"-"+str(rounds)+".json")).write_text(json.dumps(row,indent=2)+"\n")
                reports.append(row);print(c["id"],rounds,flush=True)
        def total(mode,field):
            return sum(r["branches"][mode][field] for r in reports)
        checks=dict(cases=len(reports),completedCloneTails=4*len(reports),equalControlPairs=len(reports),
                    targetedLeaderExpansions=total("leader","targetCompleted"),
                    targetedChallengerExpansions=total("challenger","targetCompleted"),
                    changesVsParent=sum(r["branches"][m]["choice"]!=r["branches"]["parent"]["choice"] for r in reports for m in ("leader","challenger")),
                    timedRoomSeconds=[r["branches"]["parent"]["remainingLoopAtFork"] for r in reports if not r["rounds"]],
                    binarySha256=sha)
        checks["passed"]=all(checks[k]>0 for k in ("targetedLeaderExpansions","targetedChallengerExpansions")) and all(v>0 for v in checks["timedRoomSeconds"])
        (out/"summary.json").write_text(json.dumps(checks,indent=2)+"\n")
        print(checks,flush=True)


if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("protocol",type=Path)
    path=a.parse_args().protocol
    protocol=json.loads(path.read_text());out=ROOT/protocol["output"]
    with compute_slot("v6 actual midturn branch contract"):
        if out.exists():raise FileExistsError(out)
        try:run(protocol,path)
        except BaseException as error:
            if out.exists():(out/"failure.json").write_text(json.dumps({"error":repr(error)})+"\n")
            raise
