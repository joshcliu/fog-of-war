"""Build on Linux, qualify provenance and opening parity, then play the registered population."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.compiled_small_pool.package import NAME,OUT,SOLVER,package
from benchmarks.misty_goal_roster import match as roster
from benchmarks.small_pool import preflight
from benchmarks.small_pool.games import closed_audit
from benchmarks.submission_composition import study as base


def review(plan):
    out=ROOT/plan["output"]
    gate=base.read(out/"gate.json")
    counts=Counter()
    examples={}
    for spec in plan["games"]:
        d=out/spec["id"]/"game"
        assert base.read(d/"candidate.launch.json")["candidate"]==NAME and base.read(d/"audit.json")["passed"]
        if spec["stage"]!="population":
            continue
        rows=list(map(json.loads,(d/"candidate.jsonl").read_text().splitlines()))
        widened=[r for r in rows if r.get("smallPool") and r["source"]=="search" and r["iterations"]>0]
        counts["games"]+=1
        counts["decisions"]+=len(rows)
        counts["widened"]+=len(widened)
        counts["gamesWithWidening"]+=bool(widened)
        counts["emergency"]+=sum(r["source"]=="emergency" for r in rows)
        if widened:
            category=spec["opponent"],base.read(d/"summary.json")["score"]
            examples.setdefault(str(category),dict(game=spec["id"],ply=widened[0]["ply"],move=widened[0]["move"],
                               worlds=widened[0]["currentWorlds"],iterations=widened[0]["iterations"]))
    base.save(out/"mechanism.json",dict(counts=counts,examples=examples,passed=gate["populationThresholdPassed"] and counts["widened"]>0))

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",required=True,type=Path)
    ap.add_argument("--game",type=int)
    a=ap.parse_args()
    p=base.read(a.plan)
    if a.game is not None:
        with patch.object(roster,"closed_audit",closed_audit):
            base.play(p,a.game)
    else:
        with compute_slot("qualify compiled small-pool archive"), patch.multiple(preflight,NAME=NAME,OUT=OUT,PARENT=ROOT/SOLVER,build=package):
            preflight.qualify(p)
        with patch.object(base,"__file__",__file__):
            base.study(p,a.plan)
        review(p)
