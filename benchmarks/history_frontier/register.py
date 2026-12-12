"""Freeze components, admission checks, clock, matched controls and untouched seeds."""
import json
from datetime import datetime,timezone
from pathlib import Path
import random
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha

ID="sketch5-history-frontier-factorial-2026-11-17-v2"


def register():
    old=read(ROOT/"benchmarks/plans/sketch5-king-posterior-games-2026-11-17-rc1.json")
    component=read(ROOT/"benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json")
    plan={k:old[k] for k in ("resources","clocks","maxGameSeconds","wallSeconds","python","rosterPlan","archives")}
    plan["clocks"]["safety"]=dict(plan["clocks"]["population"])
    base=plan["archives"]["release"]
    files=[component["lookup"],component["head"],"native/belief.cpp","benchmarks/contextual_search/history.cpp",
           "benchmarks/king_posterior/build.py","benchmarks/king_posterior/runtime.py",
           "benchmarks/live_belief/panel.py","benchmarks/persistent_opponent/private_context.py",
           *[str(p.relative_to(ROOT)) for p in Path(__file__).resolve().parent.glob("*") if p.suffix in (".py",".cpp")]]
    pins={**old["hashes"],**{p:sha(ROOT/p) for p in files}}
    seeds=set(range(782117001,782117002))|set(range(782117101,782117113))
    for f in (ROOT/"benchmarks/plans").glob("*.json"):
        if re.search(r"(?<![a-zA-Z0-9])782117[0-9]{3}(?![a-zA-Z0-9])", f.read_text()):
            raise ValueError(f"previous seed namespace in {f}")
    labels={"release":old["labels"]["release"],"weight":"Fogitos history weighting A1",
            "deep":"Fogitos deep-first A1","both":"Fogitos history weighting and deep-first A1"}
    games=[dict(id=f"{stage}-{a}-{s}-{c}",stage=stage,arm=a,opponent="frozen",seed=s,color=c)
           for s in sorted(seeds) for stage in ["safety" if s<782117100 else "population"]
           for a in labels for c in ("white","black")]
    random.Random(782117999).shuffle(games)
    plan.update(priorBuild="v1 stopped before games: use independent ZIP entry metadata for each descendant archive",id=ID,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),output="results/"+ID,
                runner="benchmarks/history_frontier/study.py",rustBase=".build/misty-5ba2c31-v1",
                odds=component["lookup"],head=component["head"],labels=labels,games=games,hashes=pins,
                remoteHashes={base:old["remoteHashes"][base]},wireSeed=782117900,rootLimit=32,treeCap=8192,
                hypothesis="Learned full-history move probabilities can improve the allocation of equilibrium mass among the same 32 drawn roots. Depth-first service of a few old cohorts before bulk migration may avoid empty current outputs. Evaluate independent and interaction effects on scores.",
                weighting="From the public start, propagate the frozen private opponent policy with 5% legal-uniform floor, force own moves and filter every private observation and live rule including repetition. Systematic resampling at 96 particles. Half of the native uniform root prior remains; project the remainder by nearest enemy-piece layout among the actual drawn roots (maximum four differing squares); distribute ties equally. Partial/depleted filters preserve uniform weights. Spend at most 40ms or 5% of the turn before ordinary belief work, with a resumable parent cursor and charged clock.",
                scheduling="During lazy generation transfer admit four initial hash-diverse ancestors, then interleave new descendants and old work 7:1 until eight current boards and 1:1 after; the ordinary furthest-event queue retains its oldest-work share. Four times four backup ancestors at four-event intervals use reserved pending slots; if the truncated queue genuinely finishes empty, rewind once per endpoint. Same 262144+262144 total state slots and original search clock.",
                diagnostics="Private kernel versus independent referee + model, interrupted same-support scheduler parity, current-only publication, opening wire against release. Per-game root cap, mechanism use, verified move clocks, startup, replay and process audits. No referee truth enters play.",
                selection="Run eight full-clock safety then all 96 matched screen games. Count all failures, stop new admissions on a failed audit, no rerolls. For exploratory advancement require 15/24 against v5, zero forfeits and clean audits, and each enabled mechanism active in at least four normal games. Equal seed-pair bootstrap contrasts for each single arm and interaction. No promotion from this screen.")
    save(ROOT/"benchmarks/plans"/(ID+".json"),plan)


if __name__=="__main__":register()
