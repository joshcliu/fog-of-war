"""Play and audit continuations charging each sealed policy its measured first decision."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import random
import sys
import threading

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position, qualify_resolve, run
from benchmarks.correction_returns.study import execution, hardware, pins, read, replace, roster_pins, save, verify
from referee import fow_moves, outcome, position_key

ARMS=("cheap","portfolio","full")


def audit(plan,rows):
    table={}
    counts=Counter()
    for row in rows:
        j=row["job"]
        c=plan["cases"][str(j["parent"])]
        assert j==plan["jobs"][j["index"]]
        folder=ROOT/plan["output"]/f"branch-{j['index']:04d}"
        assert read(folder/"result.json")==row
        board,reps,clocks,_=position(plan,c)
        events=[json.loads(s) for s in (folder/"moves.jsonl").read_text().splitlines()]
        arm=j["action"]
        assert events[0]["move"]==c["actions"][arm] and events[0]["elapsed"]==c["charges"][arm]
        assert len(events)==row["plies"]
        for e in events:
            assert outcome(board,reps) is None
            i=int(not board.turn)
            assert e["move"] in {m.uci() for m in fow_moves(board)} and 0<=e["elapsed"]<clocks[i]
            clocks[i]+=2-e["elapsed"]
            assert all(abs(x-y)<1.e-6 for x,y in zip(clocks,e["clocks"],strict=True))
            board.push_uci(e["move"]); reps[position_key(board)]+=1
            counts[e["source"]]+=1
        assert clocks==row["clocks"]
        terminal=outcome(board,reps)
        if row["status"]=="complete":
            assert tuple(terminal)==(row["result"],row["reason"])
        else:
            assert row["status"]=="censored" and terminal is None and row["plies"]==plan["maxSuffixPlies"]
        key=j["parent"],j["opponent"],j["repeat"],arm
        assert key not in table
        table[key]=row
    assert len(table)==len(plan["jobs"])
    policies={}
    intervals={}
    for opp in ("release","misty-resolve"):
        totals=[0.,0.,0.]
        paired=defaultdict(list)
        for c in plan["cases"].values():
            gains=[0.,0.]
            for rep in range(2):
                arms=[table[c["index"],opp,rep,a] for a in range(3)]
                assert all(r["receipt"]==arms[0]["receipt"] for r in arms)
                points=[.5 if r["result"] in ("1/2-1/2","*") else float((r["result"]=="1-0")==(c["side"]=="white")) for r in arms]
                for i,val in enumerate(points):totals[i]+=val
                for i,other in enumerate((0,2)):gains[i]+=(points[1]-points[other])/2
            for i,control in enumerate(("cheap","full")):paired[control].append(gains[i])
        policies[opp]=dict(zip(ARMS,totals))
        intervals[opp]={}
        for control,g in paired.items():
            rng=random.Random(129310099)
            means=sorted(sum(rng.choices(g,k=len(g)))/len(g) for _ in range(10000))
            intervals[opp][control]=dict(delta=sum(g)/len(g),paired95=[means[249],means[9749]])
    statuses=Counter(r["status"] for r in rows)
    return dict(branches=len(rows),statuses=statuses,legalPlies=sum(counts.values()),sources=counts,
                points=policies,comparisons=intervals,passed=statuses["complete"]==len(rows) and
                all(v["paired95"][0]>0 for opp in intervals.values() for v in opp.values()))


def main(path):
    p=read(path); out=ROOT/p["output"]
    with compute_slot(p["id"]) as fd:
        out.mkdir(exist_ok=False);save(out/"protocol.json",p)
        hashes=pins(p); hashes.update(roster_pins(p));verify(hashes);save(out/"pins.json",hashes)
        hw=hardware(p);save(out/"hardware.json",hw);execution.LANES=hw["lanes"]
        slots=out/"startup-slots";slots.mkdir()
        for i in range(2):(slots/str(i)).touch(exist_ok=False)
        pre=out/"parity";pre.mkdir()
        affinity=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0]);qualify_resolve(p,pre,slots)
        finally:
            os.sched_setaffinity(0,affinity)
        state=threading.Lock();stop=threading.Event();jobs=iter(p["jobs"]);rows=[]
        def lane(i):
            while True:
                with state:
                    j=None if stop.is_set() else next(jobs,None)
                if j is None:return
                d=out/f"branch-{j['index']:04d}";d.mkdir(exist_ok=False)
                try:
                    cmd=[str(ROOT/p["python"]),"-B",str(Path(__file__).resolve()),"--plan",str(path),"--branch",str(j["index"])]
                    receipt=execution.run_logged(cmd,d/"execution",i,timeout=p["branchWallSeconds"],slot_fd=fd)
                    if receipt["returncode"]:raise RuntimeError(f"branch exited {receipt['returncode']}")
                    row=read(d/"result.json")
                except Exception as error:
                    stop.set()
                    row=dict(status="failed",job=j,error=repr(error));save(d/"failure.json",row)
                with state:
                    rows.append(row)
                    replace(out/"progress.json",dict(completed=len(rows),total=len(p["jobs"]),statuses=Counter(r["status"] for r in rows)))
        with ThreadPoolExecutor(hw["workers"]) as executor:list(executor.map(lane,range(hw["workers"])))
        verify(hashes)
        rows.sort(key=lambda r:r["job"]["index"]);save(out/"rows.json",rows)
        assert not stop.is_set() and len(rows)==len(p["jobs"])
        save(out/"review.json",audit(p,rows))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--plan",type=Path,required=True);ap.add_argument("--branch",type=int)
    a=ap.parse_args();path=a.plan.resolve()
    if a.branch is None:main(path)
    else:
        p=read(path);j=p["jobs"][a.branch];assert j["index"]==a.branch
        c=p["cases"][str(j["parent"])]
        d=ROOT/p["output"]/f"branch-{a.branch:04d}"
        save(d/"result.json",run(p,dict(c,rootSeconds=c["charges"][j["action"]]),j,d))
