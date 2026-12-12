"""Register terminal interventions at the first changed, traced emergency in each Linux seed."""
from datetime import datetime, timezone
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-emergency-choice-returns-2026-11-15-v1"
ORIGINS = "results/local-emergency-policy-origins-2026-11-15-v1"
CHOICES = "results/local-archived-emergency-choices-2026-11-15-v1/private.json"
TEMPLATE = "benchmarks/plans/sketch5-forcing-attack-returns-2026-11-15-v1.json"


def register():
    template = read(ROOT / TEMPLATE)
    path = ROOT / "benchmarks/plans" / (ID + ".json")
    assert not path.exists()
    plan = {k: template[k] for k in (
        "payload", "rosterPlan", "nativePython", "python", "maxSuffixPlies", "branchWallSeconds",
        "wallSeconds", "resourceProfile", "gpus", "runner", "resources")}
    pins = {k: v for k, v in template["hashes"].items() if
            k.startswith(("benchmarks/correction_returns/", "benchmarks/second_opinion/", "scripts/"))
            or k == plan["rosterPlan"]}
    for k in ("benchmarks/continuation_value/actor_v3.py", "benchmarks/continuation_value/worker_v3.py",
              str(Path(__file__).relative_to(ROOT)), "benchmarks/scouting_value/archived_emergencies.py",
              "benchmarks/misty_resilience/emergency.py"):
        pins[k] = sha(ROOT / k)
    remote = {k: v for k, v in template["remoteHashes"].items() if
              k.startswith(plan["payload"] + "/") or "installation-manifest" in k}

    first = {}
    for row in sorted(read(ROOT / CHOICES), key=lambda r: (r["ply"], r["path"])):
        if row["group"] != "linux" or row["route"] != "traced" or row["moves"][0] == row["moves"][2]:
            continue
        assert row["complete"][1]
        seed = int(re.search(r"-(\d+)-(?:white|black)$", row["game"])[1])
        first.setdefault(seed, row)
    assert first
    (ROOT / ORIGINS).mkdir(exist_ok=False)
    cases, jobs = {}, []
    for i, (seed, row) in enumerate(sorted(first.items())):
        game = Path(row["path"]).parent
        for filename in ("replay.json", "audit.json", "candidate.jsonl", "commands.json"):
            key = str(game / filename)
            remote[key] = sha(ROOT / key)
        frames = read(ROOT / row["path"])["frames"]
        ply = row["ply"]
        assert frames[ply+1]["move"] == row["moves"][0]
        def elapsed(j):
            seat = j % 2
            return frames[j]["clocks"][seat] + 2. - frames[j+1]["clocks"][seat]
        ident = f"parent-{i:03d}"
        folder = ROOT / ORIGINS / ident
        prefix = [dict(move=frames[j+1]["move"], elapsed=elapsed(j)) for j in range(ply)]
        save(folder / "prefix.json", prefix)
        for seat, color in enumerate(("white", "black")):
            save(folder / (color + "-private.json"), dict(side=color,
                 observations=[f[color] for f in frames[:ply+1]],
                 ownMoves={str(j): prefix[j]["move"] for j in range(seat, ply, 2)},
                 clock=frames[ply]["clocks"][seat]))
        for f in folder.iterdir():
            pins[str(f.relative_to(ROOT))] = sha(f)
        case = dict(index=i, id=ident, originGame=row["game"], originSeed=seed,
                    originOpponent=game.parts[1], side=row["side"], ply=ply,
                    folder=str(game), actions=[row["moves"][0], row["moves"][2]],
                    rootSeconds=elapsed(ply)+.020)
        position(dict(discovery=ORIGINS), case)
        cases[str(i)] = case
        for repeat in range(2):
            for o, opp in enumerate(("release", "misty-resolve")):
                for action in (0, 1):
                    jobs.append(dict(parent=i, repeat=repeat, opponent=opp, action=action,
                                     seed=126820100 + 16*i + 4*repeat + 2*o))
    random.Random(126820099).shuffle(jobs)
    for index, job in enumerate(jobs):
        job["index"] = index
    plan.update(id=ID, status="registered", output="results/"+ID, discovery=ORIGINS,
                registeredAt=datetime.now(timezone.utc).isoformat(), diagnosticOnly=True,
                parentPrivateChoicesSha256=sha(ROOT / CHOICES),
                design="Take every independent Linux seed with a traced emergency at which the archived material-aware move differs. Earliest ply per seed, tie by path. Compare both actions twice against each defender. Restore both players from private history. Both arms pay the original elapsed time plus 20 ms. Require every branch to finish and pass replay/clock/provenance checks, and the lower paired 95% seed-bootstrap bound above zero against each opponent before a new from-opening strength test. Preserve any failure, no rerolls. Qualifies only a first-move intervention.",
                cases=cases, jobs=jobs, hashes=pins, remoteHashes=remote)
    save(path, plan)
    print(ID, len(cases), len(jobs))


if __name__ == "__main__":
    with compute_slot("register emergency choice continuations"):
        register()
