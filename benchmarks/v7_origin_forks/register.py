"""Register the independent, outcome-blind decision selection before the match finishes."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
PLANS=ROOT/"benchmarks/plans"
JOB="sketch5-v7-origin-forks-96-2026-11-23-v2"
PARENT="sketch5-v7-origin-search-300-2026-11-23-v1"


def register():
    base=json.loads((PLANS/"sketch5-v7-expert-choice-forks-2026-11-22-v1.json").read_bytes())
    parent=PLANS/(PARENT+".json")
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    plan={k:base[k] for k in ("frozenExperiment","stockfish","modelPython","resources","remoteHashes")}
    plan["hashes"]={k:v for k,v in base["hashes"].items() if k.startswith(("benchmarks/","scripts/"))}
    for p in [*HERE.glob("*.py"),parent,ROOT/"scripts/remote_compute.py"]:
        plan["hashes"][str(p.relative_to(ROOT))]=sha(p)
    plan.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_origin_forks/study.py",
        parentStudy="results/"+PARENT,parentProtocolHash=sha(parent),firstSeed=4209140001,
        administrativeRevision="V1 was never uploaded or run. A local hash audit caught its obsolete transport-script digest. The selection and analysis are identical.",
        question="On turns where the window leader and final move differ, does playing the final move yield more terminal points?",
        selection="Hash-sort the parent's 50 opening seeds with the string origin-action-forks-v1/. Assign alternating seeds to white and black pools of 25. In each pool take the first 12 eligible origins, one per opening, without seeing the outcome. Take the first move at plies 4 to 49 where both cohorts preferred different actions, both actually verified both options, and the final played move differed from the leading unpurified policy action at the worker's cutoff. Stop without forks if either color cannot supply 12. No selection on move identity, referee position, evaluation or outcome.",
        design="Rebuild both submitted v7 private histories with archived moves and clocks, then clone both native states and the referee. Play the move leading at extra-window sampling (native in inherited code) or the archived final move (expert) from that identical rebuilt state. Both continuations use frozen v7, with the same post-decision clock and future RNG stream. Two streams per origin, randomized branch order. Fixed-work parity and equivalent-move fork first. The state is shared between branches; the archived challenger's original in-memory tree is not recovered.",
        interpretation="Diagnostic conditional on a move change with verified conflict. The cutoff leader measures current policy, not a counterfactual equal-time ordinary decision. Source outcome and original arrival order are excluded. Report both points, paired interval clustered by origin stratified by color, wins saved, wins reversed and forfeits. The independent whole-game comparison measures the playing strength and opportunity cost of the allocator.")
    output=PLANS/(JOB+".json")
    if output.exists():
        assert json.loads(output.read_bytes())==plan
    else:
        with output.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()
