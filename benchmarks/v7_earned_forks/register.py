"""Freeze all switched moves, both clock banks, original actors, and four future continuations."""
import json
from benchmarks.v7_earned_forks.selection import ROOT,PARENT,read,digest,cases_from_logs
from pathlib import Path

HERE=Path(__file__).resolve().parent
JOB="sketch5-v7-earned-forks-208-2026-11-23-v1"
SEED=4239230001
TARGET=ROOT/"benchmarks/plans"/(JOB+".json")


def register():
    base=read(ROOT/"benchmarks/plans/sketch5-v7-origin-forks-96-2026-11-23-v3.json")
    plan={k:base[k] for k in ("frozenExperiment","stockfish","modelPython","resources","remoteHashes","hashes")}
    cases,pins=cases_from_logs(SEED)
    registered=ROOT/"benchmarks/plans"/(PARENT.name+".json")
    assert read(registered)==read(PARENT/"protocol.json")
    assert read(PARENT/"result.json")["arms"]["directed"]["usage"]["changedTurns"]==len(cases)
    pins.update({str(f.relative_to(ROOT)):digest(f) for f in [PARENT/"protocol.json",PARENT/"result.json",PARENT/"brain",
                 PARENT/"build.json",*sorted((PARENT/"sources").iterdir())] if f.is_file()})
    plan["remoteHashes"].update(pins)
    for f in [registered,*HERE.glob("*.py"),HERE/"ledger_control.inc"]:
        plan["hashes"][str(f.relative_to(ROOT))]=digest(f)
    assert plan["modelPython"]==read(registered)["modelPython"]
    for name,pin in (plan["hashes"]|plan["remoteHashes"]).items():
        if (ROOT/name).is_file():assert digest(ROOT/name)==pin,name
    quals=[min((i for i,c in enumerate(cases) if c["side"]==side),key=lambda i:cases[i]["ply"]) for side in ("white","black")]
    plan["resources"]["maximumWorkers"]=26
    plan.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_earned_forks/study.py",cases=cases,
        firstSeed=SEED,bootstrapSeed=4239271301,qualificationIndices=quals,
        question="At every archived turn where paid search switched the intended move, how did forcing the played move change terminal results?",
        design="Use all 26 switches in 21 directed-arm games across 17 openings. Reconstruct original actor seeds, settings, four forced plies, subsequent recorded moves, private views, repetition history and clocks. Validate archived belief counts and restore the directed actor's archived timing account at each turn. The historic search tree was not serialized. Reconstructed board and clocks match the archive; the exact same reconstructed search trees, models and auxiliary states are cloned within each pair. At the fork force the original intended or the new played move. Both pay the archived focal cost. Continue with the same fast-128 directed candidate against frozen v7, on matched new random streams, random branch order and 180+2 clocks.",
        analysis="Four paired streams per decision, 208 terminal continuations. Report the first preregistered stream separately (26 pairs), all four (104 pairs), full outcome transition table, net points per decision, and all forfeits. Primary advantage is the mean paired change in game points with a 95% percentile bootstrap resampling the 17 opening families; keep both colors, all repeat decisions and all streams from a family together. Do not add up forks as distinct historical wins. Diagnostic only.",
        checks="Fixed-work parity with both archived binaries and equivalent-action cloned rollouts on the shortest archived prefix for each seat before any scored fork. Verify whole private prefixes, original legal actions, equal clone signatures, directed balance and future RNG probes, equal clocks, and all terminal frames. Hold on execution errors or mismatches. No selection on results, retries or seed replacement.")
    if TARGET.exists():
        assert read(TARGET)==plan
    else:
        with TARGET.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()
