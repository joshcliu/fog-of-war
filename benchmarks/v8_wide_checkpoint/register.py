"""Seal the playable archive, openings, baseline and qualification decision."""
import json
from pathlib import Path
from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v8_color_sighting import register as parent
from benchmarks.v8_wide_checkpoint import package

ROOT = package.ROOT
JOB = "sketch5-v8-wide-sighting-checkpoint-2026-11-27-v1"
PLAN = openings.PLANS / (JOB+".json")
FIRST = 2362730101


def main():
    if PLAN.exists():
        raise FileExistsError(PLAN)
    original = json.loads(parent.PLAN.read_bytes())
    keep = ("clock","opponents","release","modelPython","stockfish","frozenExperiment","readinessAttempts","resources","hashes","remoteHashes")
    p = {k:original[k] for k in keep}
    for file in (*package.HERE.glob("*.py"),package.HERE/"route.sh",package.HERE/"player.md",
                 ROOT/"scripts/remote_compute.py",ROOT/"benchmarks/v8_color_sighting/study.py",parent.PLAN):
        p["hashes"][str(file.relative_to(ROOT))] = package.sha(file.read_bytes())
    for file in [*package.WORKERS.values(), *(f for folder in package.SOURCES.values() for f in folder.iterdir() if f.is_file())]:
        p["remoteHashes"][str(file.relative_to(ROOT))] = package.sha(file.read_bytes())
    prefixes = []
    for i in range(30):
        for line in openings.fresh_openings(FIRST-400+i):
            if line not in prefixes:
                prefixes.append(line)
        if len(prefixes)>=101:
            break
    assert len(prefixes)>=101
    panels = {}
    for i,(stage,lines,arms) in enumerate([("smoke",[[],prefixes[100]],["candidate"]),
                  ("direct",prefixes[:50],["candidate","v7"]),("repeat",prefixes[50:100],["candidate","v7"])]):
        panels[stage] = dict(firstSeed=FIRST+i*1000000, openings=lines, arms=arms, opponents=["v7"])
    p.update(id=JOB,runner="benchmarks/v8_wide_checkpoint/study.py",output="results/"+JOB,
             candidateSha=package.build(ROOT/"dist/fogitos-v7-tactical32.zip",ROOT/"dist/research"/package.NAME),
             probeSeed=FIRST-111,bootstrapSeed=FIRST-112,panels=panels,
             rationale="White wide sighting earned 122/200 against 110/200 for ordinary wide search on matched starts. Black ordinary wider search earned 99/200 against 94.5/200 for extra refill. The former did not clear its paired lower-bound gate; this new owner-requested combination is exploratory. Keep wider ordinary carry and two-second joint growth in both seats. Only White redirects expansion to sighting-sensitive replies. No inference that selected component scores add.",
             design="Actual release entry point and source-parity checks, fixed archive across stages, 4 full-game safety fixtures. Each subsequent stage has 100 new seed blocks, half natural, half previously unused four-ply openings. Candidate and frozen v7 control each play v7 once per color on every block at 180+2. Same openings and seat seeds across arms. Interleave fixture order, preserve all played outcomes and stop for integrity failures.",
             gate="Require actual sight-directed expansions on White and second-window nodes in each seat, zero forfeits across both arms, at least 120/200 candidate points with an opening-block bootstrap 95% lower bound above 50%, and positive matched difference versus v7 control. Fresh disjoint replication only after direct pass. No automatic release.")
    with PLAN.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")
    print(PLAN,p["candidateSha"])


if __name__=="__main__":
    main()
