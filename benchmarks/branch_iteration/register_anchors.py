"""Freeze absolute search benchmarks for both learned policies and their starting weights."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save, sha


def main():
    job = "sketch5-private-policy-anchors-2026-11-15-v1"
    league = "benchmarks/plans/sketch5-paired-rollouts-2026-11-14-rc1.json"
    first = "benchmarks/plans/sketch5-private-policy-iteration-2026-11-15-v1.json"
    source, training = read(ROOT / league), read(ROOT / first)
    fits = read(ROOT / training["output"] / "fits.json")
    models = {"start": training["models"]["start"]}
    models.update({"K" + str(row["k"]): row["checkpoint"] for row in fits["fits"]})
    expected = {row["checkpoint"]: row["sha256"] for row in fits["fits"]}
    expected[models["start"]] = training["remoteHashes"][models["start"]]
    assert all(sha(ROOT / path) == h for path,h in expected.items())
    roster = read(ROOT / source["rosterPlan"])
    archive = "results/sketch5-fogitos-v5-release-2026-11-07-v1/fogitos-v5.zip"
    remote = dict(source["remoteHashes"])
    remote.update(expected)
    assert remote[roster["bots"]["auxiliary"]["binary"]] == roster["bots"]["auxiliary"]["binarySha256"]
    paths = [league, first, source["rosterPlan"], "benchmarks/branch_iteration/anchors.py",
             "benchmarks/branch_iteration/anchor_wire.py", "benchmarks/branch_iteration/register_anchors.py",
             "scripts/learning/policy_anchor_worker.py", "scripts/remote_policy_anchors.py",
             "scripts/learning/process_tree.py", "scripts/remote_worker.py", "benchmarks/belief_value/data.py",
             "benchmarks/selfplay_foundation/audit_wire.py", "benchmarks/selfplay_foundation/audit_training.py",
             "benchmarks/misty_validation/contracts.py", "benchmarks/misty_rules_baselines/turn_isolation.py",
             "benchmarks/continual_search/startup_admission.py", "benchmarks/continuation_value/study_v3.py",
             "benchmarks/guard_monotonic_games/run.py", "benchmarks/misty_issue_combination/parallel_remainder.py",
             "benchmarks/submission_composition/study.py", "benchmarks/compute_slot.py",
             "research/selfplay/bot.py","research/selfplay/model.py","research/selfplay/private.py"]
    for name in ("vendor/mit-starter/uniform_random.py","vendor/mit-starter/referee.py"):
        remote[name] = training["remoteHashes"][name]
    games = []
    for pair in range(12):
        for index, opponent in enumerate(("release","misty-resolve","auxiliary")):
            seed = 132500000 + pair * 3 + index
            for candidate in models:
                for white in (True,False):
                    color = "white" if white else "black"
                    games.append(dict(id=f"{candidate}-{opponent}-{seed}-{color}", candidate=candidate,
                                      opponent=opponent, seed=seed, white=white, pair=pair))
    random.Random(132501100).shuffle(games)
    # First check complete wire games for all three opponents and checkpoints at normal clock.
    selected = [next(g for g in games if g["candidate"] == c and g["opponent"] == o)
                for c,o in zip(models, ("release","misty-resolve","auxiliary"))]
    games = selected + [g for g in games if g not in selected]
    assert len({g["id"] for g in games}) == len(games) == 216
    plan = dict(id=job,status="registered",registeredAt=datetime.now(timezone.utc).isoformat(),
                runner="benchmarks/branch_iteration/anchors.py", resourceProfile="learning-rss-v1", resources={"maximumWorkers":24},
                wallSeconds=14400, gpus=[], python=training["python"], driverPython=source["python"],
                nativePython=source["python"], archive=archive, rosterPlan=source["rosterPlan"], startupSlots=2,
                output="results/"+job, models=models, games=games, hashes={name:sha(ROOT/name) for name in paths},
                remoteHashes=remote, role="Absolute diagnostic benchmark of all three locked weights, including unsuccessful arms. No selection or promotion. This supplements the original failed advancement gate.",
                evaluation="24 games per model per opponent, paired by seed and color across models. Fresh starts, 180 seconds + 2 seconds per move. First three official games check wire integration and count. Stop and retain all started results on infrastructure, clock, replay or model integrity error; never reroll. Report all forfeits. Separately summarize each opponent.")
    save(ROOT / "benchmarks/plans" / (job + ".json"), plan)


if __name__ == "__main__":
    main()
