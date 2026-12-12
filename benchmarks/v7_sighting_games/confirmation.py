"""Register, dispatch or audit the independent sighting-score rematch."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_fresh_grid import register as sampler

JOB = "sketch5-v7-sighting-confirm-400-2026-11-24-v1"
PARENT = "sketch5-v7-reveal-and-sighting-300-2026-11-24-v1"
PLAN = sampler.PLANS / (JOB + ".json")
FIRST = 4248100001


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register():
    original = sampler.PLANS / (PARENT + ".json")
    p = read(original)
    source = ROOT / p["output"]
    live = read(sampler.PLANS / "sketch5-v7-overnight-field-2026-11-24-v3.json")
    p["hashes"]["scripts/remote_compute.py"] = live["hashes"]["scripts/remote_compute.py"]
    for name, digest in p["hashes"].items():
        assert sha(ROOT / name) == digest, name
    for path in (source/"brain", source/"build.json", source/"protocol.json", source/"result.json"):
        p["remoteHashes"][str(path.relative_to(ROOT))] = sha(path)
    p["hashes"][str(original.relative_to(ROOT))] = sha(original)
    assert sha(source/"brain") == read(source/"build.json")["brain"] == live["parentBrain"]
    assert read(source/"result.json")["arms"]["score"]["points"] == 111.5
    opponent = ROOT / p["frozenExperiment"] / "brain"
    assert sha(opponent) == p["remoteHashes"][str(opponent.relative_to(ROOT))]
    assert b"FOGITOS_PRICE_SIGHTING" in (source/"brain").read_bytes()
    assert b"FOGITOS_PRICE_SIGHTING" not in opponent.read_bytes()
    lines = []
    with patch.object(sampler, "TARGET", PLAN):
        batch = 0
        while len(lines) < 200:
            for line in sampler.fresh_openings(FIRST - 3000 + batch):
                if line not in lines:
                    lines.append(line)
            batch += 1
    p.update(id=JOB, output="results/" + JOB, previousStudy="results/" + PARENT,
             runner="benchmarks/v7_belief_tail/rematch.py", openings=lines[:200],
             firstSeed=FIRST, openingSeed=FIRST-3000, probeSeed=FIRST+200025,
             bootstrapSeed=FIRST+300003, playingEnvironment={"FOGITOS_PRICE_SIGHTING": "1"},
             question="Does the screened faster updater plus opponent-sighting score earn more than half the points against frozen submitted v7 on independent openings?",
             design="400 additional games, 200 distinct held-out four-ply openings in both colors, 180+2. Copy the screened executable byte-for-byte. The existing rematch runner enables FOGITOS_EXACT_BELIEF=1 only on the challenger. The sighting variable is inherited by workers; only the challenger binary implements it. Both seats retain their ordinary 32-root tactical policy and native one-second refinement.",
             qualification="Verify all input hashes, both fixed-round parity probes and per-lane isolation. Score-directed expansion runs only in timed parallel search. Audit traces for the combined updater, reveal filter, tactical sampler and sightings on the candidate and their absence on the original opponent where applicable. Check meaningful directed expansion before interpreting strength.",
             interpretation="Count all 400 results including forfeits. Report both colors, W/D/L and the 95% paired opening-block bootstrap interval (20,000 resamples). Also report forfeit-free pairs and activation separately. A direct advantage is supported when the primary lower endpoint exceeds 0.5 and playing and provenance audits pass. This comparison measures the complete package against v7; the separate field experiment supplies matched filter-only controls. No interim selection or automatic promotion.")
    p["resources"]["maximumWorkers"] = 28
    if PLAN.exists():
        assert read(PLAN) == p
    else:
        with PLAN.open("x") as stream:
            json.dump(p, stream, indent=2)
            stream.write("\n")


def queue():
    p = read(PLAN)
    # Only protocol data needs staging. The stock rematch harness, both bots
    # and the referee already live on Sketch5. The source lock guards execution.
    remote_plan = f"results/remote-jobs/{JOB}/protocol.json"
    start = '''set -euC
printf '%s' "$1" > "$2"
python3 -c 'import hashlib, pathlib, sys; sys.exit(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest() != sys.argv[2])' "$2" "$3"
exec env FOGITOS_PRICE_SIGHTING=1 "$4" -Bu "$5" "$2"'''
    command = [sys.executable, "scripts/remote_compute.py", "run", "--id", JOB,
               "--managed-lock", "--", "sh", "-c", start, "sighting-confirm",
               PLAN.read_text(), remote_plan, sha(PLAN), p["modelPython"], p["runner"]]
    subprocess.run(command, cwd=ROOT, check=True)


def audit(output):
    """Verify feature activation on both seats of every recorded full game."""
    rows = [json.loads(line)["row"] for line in (output/"match-closed.jsonl").read_text().splitlines()]
    eligible = [r for r in rows if r.get("mode", "score") == "score"]
    expected = 200 if output.name == PARENT else 400
    assert len({r["id"] for r in eligible}) == len(eligible) == expected
    totals = {"searchTurns": 0, "directed": 0, "gamesWithDirectedWork": 0}
    for r in eligible:
        directed = 0
        for side in ("black", "white"):
            trace = output/"match"/r["id"]/(side + ".jsonl.gz")
            if not trace.exists():
                assert r["forfeit"]
                continue
            focus = side == r["color"]
            with gzip.open(trace, "rt") as stream:
                for t in map(json.loads, stream):
                    if "beliefSeconds" in t:
                        assert ("revealRejectedTotal" in t) == focus
                        assert bool(t.get("combinedBelief")) == focus
                    if t["decisionSource"] == "search":
                        assert t["tacticalEnabled"] and ("sightCalls" in t) == focus
                        if focus:
                            totals["searchTurns"] += 1
                            directed += t["sightDirected"]
        totals["directed"] += directed
        totals["gamesWithDirectedWork"] += int(directed > 0)
    pairs = {}
    for r in eligible:
        pairs.setdefault(r["seed"], []).append(r)
    assert len(pairs) == expected//2 and all({r["color"] for r in pair} == {"white", "black"} for pair in pairs.values())
    clean = [r for pair in pairs.values() if all(not x["forfeit"] for x in pair) for r in pair]
    assert totals["directed"] > 0
    print(json.dumps(dict(games=expected, cleanPairedGames=len(clean),
                          cleanPairedPoints=sum(r["points"] for r in clean), **totals), indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["register", "queue", "audit"])
    parser.add_argument("--output", type=Path, default=ROOT/"results"/JOB)
    args = parser.parse_args()
    if args.action == "register":
        register()
    elif args.action == "queue":
        queue()
    else:
        audit(args.output)
