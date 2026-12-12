"""Register new paired returns for the frozen multi-defender predictions and proposals."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.branch_iteration.private_set_study import key
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha
from referee import fow_moves


def register(design_path):
    design = read(design_path)
    training = ROOT / design["output"]
    fit = read(training / "fit.json")
    assert fit["choiceHash"] == sha(training / "choices.json")
    assert fit["modelHash"] == sha(training / "models.json")
    choices = read(training / "choices.json")
    sources_path = ROOT / design["targetProposals"]
    old = read(ROOT / "benchmarks/plans/sketch5-observation-planner-returns-2026-11-15-v1.json")
    name = "sketch5-population-planner-returns-2026-11-16-v1"
    out = ROOT / "benchmarks/plans" / (name + ".json")
    discovery = "results/local-population-planner-origins-2026-11-16-v1"
    assert not out.exists() and not (ROOT / discovery).exists()
    plan = {k: old[k] for k in ("python", "payload", "nativePython", "resources", "rosterPlan",
                                "resourceProfile", "branchWallSeconds", "wallSeconds", "gpus",
                                "runner", "opponents", "maxSuffixPlies")}
    plan.update(id=name, status="registered", registeredAt=datetime.now(timezone.utc).isoformat(),
                output="results/" + name, discovery=discovery, repeats=4, seedBase=147860100,
                design=design["prospective"], localDesign=str(design_path.relative_to(ROOT)),
                qualification=design["advance"], predictionFile=str((training / "choices.json").relative_to(ROOT)),
                separateDiagnostic="Split the four simulation repeats into 0/1 and 2/3 before playing. For each usable position select the better of native and four-board by mean game points on one half (native wins ties); score on the other half and reverse. Report same-defender transfer, opposite-defender transfer, and the sign of the paired action gaps including ties. This teacher has the exact historical position during simulations and is an offline diagnostic. Never use these observed scores for live move choice.")
    files = {f for f in old["hashes"] if f.startswith(("scripts/", "benchmarks/"))}
    files.update(str(f.relative_to(ROOT)) for f in [design_path, training / "models.json", training / "fit.json",
                                                   training / "choices.json", sources_path, Path(__file__).resolve()])
    remote = {f: h for f, h in old["remoteHashes"].items()
              if f.startswith(plan["payload"] + "/") or "installation-manifest" in f}
    cases, jobs = {}, []
    for record in read(sources_path):
        if record["status"] != "complete":
            continue
        spec = record["spec"]
        case_id = spec["id"]
        index = len(cases)
        planned = sources_path.parent / case_id / "private-plan.json"
        policy = read(planned)["actions"]
        files.add(str(planned.relative_to(ROOT)))
        assert policy == record["actions"] and set(policy) == {"native", "one", "diverse"}
        assert policy["native"] == choices[case_id]["native"] and policy["diverse"] == choices[case_id]["four"]
        replay = ROOT / spec["directory"] / "replay.json"
        frames = read(replay)["frames"]
        remote[str(replay.relative_to(ROOT))] = sha(replay)
        ply = spec["ply"]
        assert frames[ply + 1]["move"] == policy["native"] and ply >= 12
        assert key([f["move"] for f in frames[1:13]]) in design["reservedOpenings"]
        def elapsed(t):
            return frames[t]["clocks"][t % 2] + 2. - frames[t + 1]["clocks"][t % 2]
        prefix = [dict(move=frames[t + 1]["move"], elapsed=elapsed(t)) for t in range(ply)]
        folder = ROOT / discovery / case_id
        save(folder / "prefix.json", prefix)
        for seat, side in enumerate(("white", "black")):
            save(folder / (side + "-private.json"), dict(side=side, observations=[f[side] for f in frames[:ply + 1]],
                 ownMoves={str(t): prefix[t]["move"] for t in range(seat, ply, 2)}, clock=frames[ply]["clocks"][seat]))
        for path in folder.glob("*.json"):
            files.add(str(path.relative_to(ROOT)))
        case = dict(index=index, id=case_id, ply=ply, side="white" if spec["white"] else "black",
                    originSeed=spec["seed"], cohort=spec["panel"], policy=policy,
                    actions=sorted(set(policy.values())), rootSeconds=elapsed(ply))
        board, _, clocks, _ = position(plan, case)
        assert set(case["actions"]) <= {move.uci() for move in fow_moves(board)}
        assert 0 <= case["rootSeconds"] < clocks[int(not board.turn)]
        cases[str(index)] = case
        for rep in range(plan["repeats"]):
            for o, defender in enumerate(plan["opponents"]):
                for act in range(len(case["actions"])):
                    jobs.append(dict(parent=index, repeat=rep, opponent=defender, action=act,
                                     seed=plan["seedBase"] + 32 * index + 4 * rep + 2 * o))
    assert set(choices) == {c["id"] for c in cases.values()}
    random.Random(147860077).shuffle(jobs)
    for i, job in enumerate(jobs):
        job["index"] = i
    plan.update(cases=cases, jobs=jobs, hashes={f: sha(ROOT / f) for f in sorted(files)}, remoteHashes=remote)
    save(out, plan)
    print(name, len(cases), len(jobs), fit["switches"])


if __name__ == "__main__":
    with compute_slot("freeze paired population terminal study"):
        register(Path(sys.argv[1]).resolve())
