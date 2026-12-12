"""Seal a new qualification panel using only the uniform control's private decisions."""
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import HERE, root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, sha


def main():
    design = HERE / "fresh-reply-plans.json"
    spec = read(design)
    previous = ROOT / "benchmarks/plans/sketch5-history-plans-2026-11-17-rc1.json"
    plan = read(previous)
    reference = ROOT / plan["output"]
    assert read(reference / "linux-private-transfer.json")["passed"] is False
    study = ROOT / "results/sketch5-strategic-options-fast-2026-11-17-rc1-audit2"
    assert read(study / "independent-review.json")["failures"] == 0
    work = ROOT / "results/local-fresh-reply-plans-2026-11-17-v1"
    work.mkdir(exist_ok=False)
    write_new(work / "design.json", spec)
    earlier = {r["opening"] for r in read(ROOT / plan["fixtures"])}
    uniform = Options(ROOT / "results/local-strategic-options-fast-2026-11-17-v1/fast-options.so", *model_paths())
    parent = ROOT / "results/local-history-weighted-strategic-plans-2026-11-17-v1"
    exact = Options(parent / "after.so", *model_paths())
    sample = []
    games = sorted((s for s in read(study / "protocol.json")["games"] if s["arm"] == "release"), key=lambda s:s["id"])
    assert len(games) == 48
    fields = ("move", "source", "error", "ply", "endpoint", "digest", "roots", "kingGuard")
    for game in games:
        folder = study / "release" / game["id"] / "game"
        frames = read(folder / "replay.json")["frames"]
        opening = " ".join(f["move"] for f in frames[1:9])
        if opening in earlier or len(frames) < 9:
            continue
        side = game["color"]
        used = set()
        for row in map(json.loads, (folder / "candidate.jsonl").read_text().splitlines()):
            ply = row["ply"]
            window = (ply-16)//20
            if not 16 <= ply <= 95 or window in used:
                continue
            base, _ = uniform.decide(row, frames[ply][side], monotonic()+8.)
            if base["reason"] not in ("changed", "ordinary preferred"):
                continue
            used.add(window)
            sample.append(dict(game=game["id"], seed=game["seed"], side=side, opening=opening,
                               views=[f[side] for f in frames[:ply+1]], row={k:row[k] for k in fields},
                               baseMove=base["move"]))
            if len(sample) == 36:
                break
        if len(sample) == 36:
            break
    write_new(work / "private-sample.json", sample)
    assert len(sample) >= 16 and len({r["seed"] for r in sample}) >= 8
    for case in sample:
        prior = tracker(case["side"] == "white")
        for v in case["views"]:
            prior.observe(v)
        solver = weighted_solver(exact, root_weights(prior, case["row"]["roots"]))
        result, _ = solver.decide(case["row"], case["views"][-1], monotonic()+8.)
        case["referenceMove"] = result["move"]
    inputs = work / "private-fixtures.json"
    write_new(inputs, sample)
    engineering = ROOT / "results/local-history-reply-throughput-2026-11-17-v1/review.json"
    assert read(engineering)["passed"]
    development = read(ROOT / "benchmarks/plans/sketch5-strategic-options-fast-2026-11-17-rc1.json")["fixtures"]
    plan["developmentFixtures"] = development
    for file in [previous, inputs, work/"private-sample.json", design, engineering, HERE/"register_fresh_replies.py",
                 HERE/"fresh_reply_games.py", HERE/"reply_throughput.py", HERE/"private_responses.hpp",
                 *(ROOT/f for f in development)]:
        plan["hashes"][str(file.relative_to(ROOT))] = sha(file)
    for f in ("after.cpp", "after.so", "linux-private-transfer.json"):
        plan["remoteHashes"][str((reference/f).relative_to(ROOT))] = sha(reference/f)
    for g in plan["games"]:
        old = g["seed"]
        g["seed"] += 10000
        g["id"] = g["id"].replace(str(old), str(g["seed"]))
    seeds = {g["seed"] for g in plan["games"]}
    for file in previous.parent.glob("*.json"):
        if "844167" in file.read_text():
            other = read(file)
            if isinstance(other, dict):
                assert not any(isinstance(g, dict) and g.get("seed") in seeds for g in other.get("games", []))
    random.Random(844167501).shuffle(plan["games"])
    plan.update(id=spec["id"], output="results/"+spec["id"], runner="benchmarks/strategic_options/fresh_reply_games.py",
                registeredAt=datetime.now(timezone.utc).isoformat(), wireSeed=844167601, qualification=spec["compute"],
                fixtures=str(inputs.relative_to(ROOT)), referenceStudy=str(reference.relative_to(ROOT)))
    write_new(previous.parent/(spec["id"]+".json"), plan)
    print(len(sample), "positions", len({r["seed"] for r in sample}), "seeds", len({r["opening"] for r in sample}), "openings")


if __name__ == "__main__":
    with compute_slot("seal fresh private positions before measuring the optimized reply scorer"):
        main()
