"""Register the first paired disagreement screen before reading any outcomes."""
import json
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_fresh_growth.build import sha
from benchmarks.v7_reply_allocation.build import ROOT, HERE, PARENT, MODES

JOB="sketch5-v7-reply-allocation-300-2026-11-23-v1"
TARGET=openings.PLANS/(JOB+".json")
FIRST=4189230001


def register():
    plan=json.loads((PARENT/"protocol.json").read_bytes())
    assert plan["id"]==PARENT.name
    for path in [*PARENT.joinpath("sources").iterdir(),PARENT/"build.json"]:
        if path.is_file():
            plan["remoteHashes"][str(path.relative_to(ROOT))]=sha(path)
    for path in [*HERE.glob("*.py"),HERE/"allocation.inc"]:
        plan["hashes"][str(path.relative_to(ROOT))]=sha(path)
    lines=[]
    with patch.object(openings,"TARGET",TARGET):
        for offset in range(5):
            for line in openings.fresh_openings(FIRST-1000+offset):
                if line not in lines:
                    lines.append(line)
    assert len(lines)>=50
    plan.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_reply_allocation/study.py",
        modes=list(MODES),openings=lines[:50],firstSeed=FIRST,openingSeed=FIRST-1000,probeSeed=FIRST+300001,
        bootstrapSeed=FIRST+400002,
        question="Does selecting compatible worlds on which the two leading moves induce distinct modeled opponent replies improve equal-clock play?",
        design="Three 100-game arms against frozen submitted v7, identical 50 fresh four-ply openings in both colors and matched seat seeds. Equal hardware and 180+2. All use the same Linux build, tactical 128 fresh refill, faster updater and joint expansion allowance up to one extra second. Only reply allocation varies.",
        intervention="In the extra window, joint uses the prior search. The other modes redirect only the first expansion worker, snapshot the top two moves by actual infoset strategy then utility, and draw current-history roots without replacement using group prior times within-group chance. In groups of eight, materialize both reply sets if needed and read each most probable opposing move from its own modeled infoset, breaking ties by opponent utility. Skip terminal or already completed pairs. Of N eligible roots, D predict different UCI replies. Probe the next ply under both best replies on D roots. Disagreement selects the D differing roots; blind takes D roots uniformly. Counts are matched within each observed panel. Different plays may encounter different panels. Return to ordinary expansion when panels exhaust. One in-flight expansion may finish after the soft cutoff. The solver, reserve, second worker, sampling, and final choice are unchanged.",
        qualification="Frozen source hash checks then three archived authentic actor-private prefixes. No directed work in fixed-round, forced or low-bank cases; exact fixed-work move, strategy and ordinary expansion parity. Both panel modes must perform follow-ups and blind must select at least one agreeing board. All guided selections must differ. No referee truth or opponent live observations. Failed qualification stops before matches; no trace reroll.",
        interpretation="Primary comparison is disagreement minus blind using paired opening-block bootstrap 95% intervals. Also report disagreement minus joint and scores against v7. Admit only after all 300 completed: at least 60/100 for disagreement, its 95% lower bound above 50%, positive lower bound vs blind, positive point delta vs joint, directed follow-ups and zero forfeits across arms. Then confirm independently and check other opponent families. Report work, clock, activation, selected replies, fallback and failures. No interim promotion or repeated seeds.")
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==plan
    else:
        with TARGET.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()
