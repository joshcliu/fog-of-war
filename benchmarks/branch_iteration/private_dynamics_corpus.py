"""Export player-view trajectories from the independently replayed planner experiments."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import observation, position_key, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha

PARENTS = (
    "sketch5-observation-planner-returns-2026-11-15-v1",
    "sketch5-population-planner-returns-2026-11-16-v1",
)
OUT = ROOT / "results/local-private-dynamics-corpus-2026-11-16-v1"
SIDES = ("white", "black")


def family_keys(plan, case):
    prefix = read(ROOT / plan["discovery"] / case["id"] / "prefix.json")
    assert len(prefix) >= 8
    return {str(case["originSeed"]), " ".join(row["move"] for row in prefix[:8])}


def grouped_origins(plans):
    components = []
    keys = {}
    for plan in plans:
        for case in plan["cases"].values():
            key = plan["id"], case["id"]
            original = family_keys(plan, case)
            keys[key] = original
            linked = [c for c in components if c & original]
            components = [c for c in components if c not in linked]
            components.append(original.union(*linked))
    result = {}
    for comp in components:
        group = hashlib.sha256(json.dumps(sorted(comp)).encode()).hexdigest()
        for key, values in keys.items():
            if values <= comp:
                result[key] = group
    assert set(result) == set(keys)
    return result


def export():
    plans = [read(ROOT / "benchmarks/plans" / (name + ".json")) for name in PARENTS]
    groups = grouped_origins(plans)
    totals, by_group, audits = Counter(), Counter(), {}
    if OUT.exists():
        raise FileExistsError(OUT)
    with TemporaryDirectory(dir=OUT.parent) as tmp:
        staging = Path(tmp) / "corpus"
        staging.mkdir()
        histories = {}
        shard = staging / "private-trajectories.jsonl.gz"
        with shard.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as sink:
            for plan in plans:
                folder = ROOT / plan["output"]
                receipt = read(folder / "wire-review.json")
                assert receipt["privateBranches"] == len(plan["jobs"])
                audits[plan["id"]] = sha(folder / "wire-review.json")
                origins = {}
                for key, c in plan["cases"].items():
                    board, reps, _, private = position(plan, c)
                    origins[key] = board, reps
                    for side in SIDES:
                        h = private[side]
                        histories[f"{plan['id']}/{key}/{side}"] = dict(
                            observations=h["observations"], ownMoves=h["ownMoves"], side=side)
                for job in plan["jobs"]:
                    key = str(job["parent"])
                    c = plan["cases"][key]
                    branch = folder / f"branch-{job['index']:04d}"
                    result = read(branch / "result.json")
                    assert result["status"] == "complete" and result["job"] == job
                    board, reps = origins[key]
                    board, reps = board.copy(stack=False), reps.copy()
                    steps = {s: [] for s in SIDES}
                    with (branch / "moves.jsonl").open() as moves:
                        for line in moves:
                            move = json.loads(line)["move"]
                            mover = SIDES[int(not board.turn)]
                            board.push_uci(move)
                            reps[position_key(board)] += 1
                            for side in SIDES:
                                steps[side].append([move if side == mover else None,
                                                    observation(board, side == "white")])
                    assert outcome(board, reps) == (result["result"], result["reason"])
                    group = groups[plan["id"], c["id"]]
                    for side in SIDES:
                        assert len(steps[side]) == result["plies"]
                        prefix = f"{plan['id']}/{key}/{side}"
                        points = 0.5 if result["result"] == "1/2-1/2" else float(
                            (result["result"] == "1-0") == (side == "white"))
                        # Group, branch identity and points are metadata or targets.
                        # Each actor input is its prefix plus only preceding private events.
                        row = dict(prefix=prefix, group=group, branch=job["index"],
                                   events=steps[side], points=points)
                        sink.write((json.dumps(row, separators=(",", ":")) + "\n").encode())
                    totals["branches"] += 1
                    totals["actorTrajectories"] += 2
                    totals["plies"] += result["plies"]
                    by_group[group] += 1
        save(staging / "private-prefixes.json", histories)
        # Future group splits must assign the same group together across both studies.
        summary = dict(**totals, origins=len(groups), independentGroups=len(by_group),
                       branchesByGroup=dict(by_group), parentWireAudits=audits,
                       trajectoriesSha256=sha(shard), prefixesSha256=sha(staging / "private-prefixes.json"),
                       runnerSha256=sha(Path(__file__)))
        save(staging / "manifest.json", summary)
        staging.rename(OUT)
        print({k: summary[k] for k in (*totals, "origins", "independentGroups")})


if __name__ == "__main__":
    with compute_slot("export private world-model trajectories from audited branches"):
        export()
