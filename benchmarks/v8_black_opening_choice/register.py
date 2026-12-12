"""Seal the most frequent historical Black move-two information set and three observed actions."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from benchmarks.v8_black_defense.tempo_audit import read_games

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOB = "sketch5-v8-black-opening-choice-2026-11-25-v1"


def main():
    plans = ROOT/"benchmarks/plans"
    target = plans/(JOB+".json")
    if target.exists():
        raise FileExistsError(target)
    prior = json.loads((plans/"sketch5-v8-black-cover-forks-2026-11-24-v2.json").read_bytes())
    histories = defaultdict(Counter)
    for i, g in read_games(ROOT/"results/sketch5-v8-quiet-defense-2026-11-24-v1"):
        f = g["frames"]
        if i%2 == 0 and f[2]["move"] == "d7d5":
            histories[tuple(x["black"] for x in f[:4])][f[4]["move"]] += 1
    key = max(histories, key=lambda h:sum(histories[h].values()))
    assert histories[key] == {"e7e6":26, "d5c4":15, "c7c6":12}
    remote = prior["remoteHashes"] | prior["hashes"]
    brain = Path(prior["output"])/"brain"
    for file in (brain, Path("benchmarks/v8_black_defense/study.py")):
        remote[str(file)] = hashlib.sha256((ROOT/file).read_bytes()).hexdigest()
    p = {k:prior[k] for k in ("clock","example","frozenExperiment","modelPython","opponent","release","stockfish")}
    p.update(id=JOB, output="results/"+JOB, runner="benchmarks/v8_black_opening_choice/study.py",
             sourceBrain=str(brain), remoteHashes=remote, qualificationSeed=516000091, bootstrapSeed=516000093,
             hashes={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(HERE.glob("*.py"))},
             resources=dict(prior["resources"],maximumWorkers=48),
             privateViews=key, previousOwnMove="d7d5", alternatives=["e7e6","d5c4","c7c6"],
             origins=[dict(seed=516010077+4096*i,opening=[]) for i in range(48)],
             design="48 natural v7-v7 starts, independent fresh seeds, 180+2. No forced opening prefix. Use the same frozen v7 lab binary. Enroll on Black's second move only when the four Black observations and its first action exactly match the frozen key and both seats are quiescent after ordinary search. Nothing else in the selection sees referee truth or the White actions. End ineligible origins at the decision as designed; count separately from terminal continuations.",
             interventions="Play all three original development moves e7e6, d5c4, c7c6 plus the native choice whenever distinct; deduplicate equal moves and reuse their score exactly. Randomize branch order. Clone both complete seats, equal clocks after the focal move, shared future streams; ordinary v7 plays both sides for the rest of the game. All clocks, failures and terminal outcomes included.",
             analysis="Primary paired Black game points of d5c4 minus e7e6. c7c6 comparisons descriptive. Compute all three paired effects versus the actual v7 choice with 98.33 percent Bonferroni bootstrap intervals. Require >=16 origins with a fork, no forfeits and a positive adjusted lower bound for one alternative vs native to justify testing the frozen override on fresh full-game v7 starts. Never infer broad Black strength from a single information set. No tuning or additional seeds.")
    with target.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")
    print(target)


if __name__ == "__main__":
    main()
