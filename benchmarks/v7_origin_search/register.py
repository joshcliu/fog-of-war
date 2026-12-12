"""Seal one experiment comparing three ways to use the faster updater's clock."""
import json
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_fresh_growth.build import sha
from benchmarks.v7_origin_search.build import ROOT, HERE, PARENT

JOB="sketch5-v7-origin-search-300-2026-11-23-v1"
TARGET=openings.PLANS/(JOB+".json")
FIRST=4199230001


def register():
    plan=json.loads((PARENT/"protocol.json").read_bytes())
    assert plan["id"]==PARENT.name
    for path in [*PARENT.joinpath("sources").iterdir(),PARENT/"build.json"]:
        if path.is_file():
            plan["remoteHashes"][str(path.relative_to(ROOT))]=sha(path)
    for path in [*HERE.glob("*.py"),HERE/"origin.inc",ROOT/"benchmarks/v7_reply_allocation/build.py"]:
        plan["hashes"][str(path.relative_to(ROOT))]=sha(path)
    lines=[]
    with patch.object(openings,"TARGET",TARGET):
        for offset in range(5):
            for line in openings.fresh_openings(FIRST-1000+offset):
                if line not in lines:
                    lines.append(line)
    assert len(lines)>=50
    plan.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_origin_search/study.py",
        modes=["ordinary","joint","origin"],openings=lines[:50],firstSeed=FIRST,openingSeed=FIRST-1000,
        probeSeed=FIRST+300001,bootstrapSeed=FIRST+400002,
        question="Can we spend banked time more profitably when fresh boards and retained boards favor different moves?",
        design="Three 100-game arms against submitted v7 on the same 50 new four-ply openings, both colors and common seat seeds. Faster exact updater, 128 fresh refill on carry, identical Linux binary and 180+2. Ordinary retains its base time. Joint buys up to one extra second for both workers and equilibrium passes. Origin uses the same grant and redirects one worker on disagreement. The grant depends on bank/reserve; it is not a per-move measurement of time saved.",
        intervention="At extra-window entry inspect every legal move on actual-infoset roots with positive solver reach times within-group chance. Average the original one-ply child evaluation separately in carried and fresh cohorts, normalizing each by its own mass. Compare on that common horizon regardless of work inherited. Require both cohorts to have strictly opposing preferences by more than 1e-6. Alternate origins with a random first seat and weighted random order without replacement within each. Investigate both winning moves on each board, expanding the opponent and then its highest-strategy reply, breaking ties by opponent utility. Finish matched numbers from each origin subject to the window. The other worker and solver continue normally; final choice uses the ordinary equilibrium policy and original masses. No conflict or no more pairs returns the worker to ordinary expansion.",
        qualification="Source pins, three archived private prefixes, positive-reach comparison on at least one, fixed-round default-off move, strategy and work parity; forced and low-bank turns disable the pass. Count conflicts, terminal shortcuts, verified pairs and realized work during live matches; agreement in an individual prefix is valid. No referee truth to either search.",
        interpretation="Primary origin minus joint terminal-point difference, bootstrapped over common openings and both colors, 95%. Also report origin minus ordinary, each score vs frozen v7, both colors, fallback, forfeit and search costs. Consider field replication only if origin score and origin-minus-joint 95% lower bounds exceed .5 and zero respectively, point delta vs ordinary is positive, some conflicts verified on both cohorts, and no forfeits in any arm. No checkpoint from this field of one. Post-hoc leader changes are diagnostics only; they are not causal move counterfactuals.")
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==plan
    else:
        with TARGET.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()
