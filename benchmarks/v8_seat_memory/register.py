"""Freeze the seat assignment, both parent actors and untouched testing openings."""
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as starts
from benchmarks.v8_opening_architecture import register as parent
from benchmarks.v8_opening_architecture.study import grid

ROOT = parent.ROOT
HERE = Path(__file__).resolve().parent
JOB = "sketch5-v8-seat-memory-400-2026-11-26-v1"
PARENT = parent.JOB
BRAIN = "46d6f2d5d73cf844f8f6cfe9be86a37d1222b85396cce69344ce43528e7d5aa4"
RECEIPT = "18b56acff48c8ed3aaee6661999e8fe1918956b624a7d8578a143b89510095c3"


def register():
    target = starts.PLANS / (JOB + ".json")
    source = starts.PLANS / (PARENT + ".json")
    plan = json.loads(source.read_bytes())
    del plan["diagnostic"]
    for path in (source, HERE/"study.py", HERE/"route.sh", HERE/"register.py"):
        plan["hashes"][str(path.relative_to(ROOT))] = grid.engine.digest(path)
    archive = "results/" + PARENT
    plan["remoteHashes"].update({archive+"/brain": BRAIN, archive+"/build.json": RECEIPT})
    lines = []
    with patch.object(starts, "TARGET", target):
        seed = 982140019
        while len(lines) < 50:
            for line in starts.fresh_openings(seed):
                if line not in lines and len(lines) < 50:
                    lines.append(line)
            seed += 1
    plan.update(id=JOB, output="results/"+JOB, runner="benchmarks/v8_seat_memory/study.py",
        queuedAfter=PARENT, actorArchive=archive, firstSeed=982810037, openingSeed=982140019,
        probeSeed=982720011, bootstrapSeed=982720043, openings=[o for line in lines for o in ([],line)],
        roles={"selected":{"white":"combined","black":"decay"}, "reverse":{"white":"decay","black":"combined"}},
        rationale="Exploratory matched snapshot of the in-progress, four-arm opening study: on White's 19 common blocks combined scored 12 vs decay 8.5; on Black's 14 common blocks combined scored 5.5 vs decay 7. Some games were still running. No discovery game enters this screen. The earlier wide color rule fell from 124/200 retrospectively to 200.5/400 on fresh starts.",
        design="Frozen common native engine, original tactical model, eight-own-move opening census and reversible depth reduction in both seats. Enable private opponent-history witnesses on White alone. Test this standalone seat router and the reversed assignment against submitted v7 on 100 fresh seed blocks in both colors at 180+2. Half natural starts with independent seeds and half previously unused four-ply lines. Same seat seeds across assignments, alternating within each start stratum. All 400 games shuffled together.",
        preflight="Check archived Linux brain and build receipt, release parity, routed versus direct fixed-work private transcripts in both seats, observable feature flags, 400 unique fixtures and lane isolation. Audit actual mechanism use, traces, forfeits and startup health.",
        outcomes="Primary is selected candidate points vs v7. Reverse assignment supplies same-color controls and permits both uniform parents to be reconstructed from actual games with each opening/seat counted once. Report score and paired differences by two-color opening block; stratify by natural versus prescribed. Show White and Black effects separately. Do not pool discovery games.",
        gate="Require >=120/200 with lower two-sided 95% block bootstrap score bound above 50%, zero forfeits on either side across the experiment, verified witness use on White and skipped passes in both colors of the candidate. For evidence that routing itself helps, require positive paired differences against both uniform parents with positive Bonferroni-adjusted lower bounds. Any strength qualification requires independent fresh replication.",
        stopping="Complete all 400 games. Stop on the inherited infrastructure or provenance holds. Preserve partial scores and failures; never reroll starts or promote automatically.")
    if target.exists():
        assert json.loads(target.read_bytes()) == plan
    else:
        with target.open("x") as stream:
            json.dump(plan, stream, indent=2)
            stream.write("\n")


if __name__ == "__main__":
    register()
