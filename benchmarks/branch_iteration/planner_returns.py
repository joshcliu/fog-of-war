"""Play frozen first moves once per distinct action and independently score by seed family."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import os
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position, qualify_resolve
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save
from referee import outcome, position_key, fow_moves


def audit(p, folder):
    terminal_scores = {}
    sources = Counter()
    ends = Counter()
    receipts = {}
    for job in p["jobs"]:
        branch = folder / f"branch-{job['index']:04d}"
        row = read(branch / "result.json")
        assert row["job"] == job and row["status"] == "complete"
        key = job["parent"],job["opponent"],job["repeat"]
        assert receipts.setdefault(key,row["receipt"]) == row["receipt"]
        case = p["cases"][str(job["parent"])]
        board,reps,clocks,_ = position(p,case)
        events = [json.loads(s) for s in (branch/"moves.jsonl").read_text().splitlines()]
        assert len(events) == row["plies"] and events
        assert events[0]["move"] == case["actions"][job["action"]] and events[0]["elapsed"] == case["rootSeconds"]
        for e in events:
            assert outcome(board,reps) is None and e["move"] in {m.uci() for m in fow_moves(board)}
            i=int(not board.turn)
            assert 0<=e["elapsed"]<clocks[i]
            clocks[i]+=2.-e["elapsed"]
            assert all(abs(x-y)<1e-6 for x,y in zip(clocks,e["clocks"],strict=True))
            board.push_uci(e["move"]);reps[position_key(board)]+=1
            sources[e["source"]]+=1
        assert tuple(outcome(board,reps)) == (row["result"],row["reason"]) and clocks==row["clocks"]
        points = .5 if row["result"]=="1/2-1/2" else float((row["result"]=="1-0")== (case["side"]=="white"))
        action_key = key + (case["actions"][job["action"]],)
        assert action_key not in terminal_scores
        terminal_scores[action_key]=points;ends[row["reason"]]+=1
    scores = {}
    passed = True
    for opp in p["opponents"]:
        totals=Counter()
        gaps=defaultdict(lambda:defaultdict(list))
        for c in p["cases"].values():
            for rep in range(p["repeats"]):
                points={arm:terminal_scores[c["index"],opp,rep,move] for arm,move in c["policy"].items()}
                totals.update(points)
                for arm in ("one","native"):
                    gaps[arm][c["originSeed"]].append(points["diverse"]-points[arm])
        comparisons={}
        for arm, groups in gaps.items():
            rng=random.Random(133550077)
            families=list(groups.values())
            draws=[]
            for _ in range(10000):
                g=rng.choices(families,k=len(families))
                draws.append(sum(sum(v) for v in g)/sum(len(v) for v in g))
            draws.sort()
            comparisons[arm]=dict(delta=sum(map(sum,families))/sum(map(len,families)),paired95=[draws[249],draws[9749]])
            passed &= draws[249]>0
        scores[opp]=dict(points=dict(totals),denominator=len(p["cases"])*p["repeats"],comparisons=comparisons)
    return dict(distinctTerminalGames=len(terminal_scores),reasons=dict(ends),legalPlies=sum(sources.values()),
                sources=dict(sources),scores=scores,qualifiesForLiveBudgetStudy=bool(passed))


def study(p,path):
    with compute_slot(p["id"]) as fd:
        base = ROOT/p["output"]
        base.mkdir(exist_ok=False)
        save(base/"protocol.json",p)
        artifacts=pins(p);artifacts.update(roster_pins(p));verify(artifacts)
        save(base/"pins.json",artifacts)
        hw=hardware(p);save(base/"hardware.json",hw);execution.LANES=hw["lanes"]
        slots=base/"startup-slots";slots.mkdir()
        for i in range(2):(slots/str(i)).touch()
        pre=base/"parity";pre.mkdir()
        affinity=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0]);qualify_resolve(p,pre,slots)
        finally:
            os.sched_setaffinity(0,affinity)
        def run(index,lane):
            branch=base/f"branch-{index:04d}";branch.mkdir(exist_ok=False)
            cmd=[ROOT/p["python"],"-B",ROOT/"benchmarks/correction_returns/branch.py",path,str(index)]
            receipt=execution.run_logged(cmd,branch/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=fd)
            ok=receipt["returncode"]==0 and read(branch/"result.json")["status"]=="complete"
            return dict(index=index,ok=ok)
        def record(row):
            with (base/"progress.jsonl").open("a") as f:f.write(json.dumps(row)+"\n")
        rows=schedule(range(len(p["jobs"])),hw["lanes"],run,record)
        save(base/"attempts.json",rows)
        assert len(rows)==len(p["jobs"]) and all(r["ok"] for r in rows)
        verify(artifacts)
        save(base/"review.json",audit(p,base))


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--plan",type=Path,required=True)
    args=ap.parse_args()
    study(read(args.plan),args.plan.resolve())
