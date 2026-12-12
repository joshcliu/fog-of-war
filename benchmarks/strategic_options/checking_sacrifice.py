"""Inspect two consecutive checks from private records, before joining the true replies."""
from pathlib import Path
import json
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options, safe_menu
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, sha


def main():
    out = ROOT / "results/sketch5-strategic-options-fast-2026-11-17-rc1-audit2"
    folder = out / "option/option-population-misty-opening-844147406-black/game"
    frames = read(folder / "replay.json")["frames"]
    seat = "black"
    stream = {r["ply"]:r for r in map(json.loads, (folder / "candidate.jsonl").read_text().splitlines())}
    ply = 61
    first = stream[ply]
    original = dict(first, move=first["strategicOption"]["native"])
    prior = tracker(False)
    for f in frames[:ply+1]:
        prior.observe(f[seat])
    weights = root_weights(prior, original["roots"])
    native = Options(ROOT / "results/local-strategic-options-fast-2026-11-17-v1/fast-options.so", *model_paths())
    material = Options(ROOT / "results/local-history-reply-throughput-2026-11-17-v1/reply-throughput.so", *model_paths())
    answers = {}
    for name, solver in (("uniform", native), ("historyAndReply", weighted_solver(material, weights))):
        choice, _ = solver.decide(original, frames[ply][seat], monotonic()+8.)
        # Force the historical first move solely to compare advice on the branch it reached.
        value, reason = solver.evaluate(original["roots"], frames[ply][seat], first["move"], monotonic()+8.)
        assert reason == "complete"
        action, mass = value["byView"]["|".join(frames[t][seat] for t in (ply+1, ply+2))]
        nextrow = stream[ply+2]
        answers[name] = dict(first=choice["move"], reason=choice["reason"], estimates=choice.get("values"),
                             answeringMoveIfOldFirst=action, privateBranchMass=mass,
                             nextGuardWouldAllow=action in safe_menu(dict(nextrow, move=nextrow["strategicOption"]["native"])))
    assert answers["uniform"]["first"] == first["move"] and answers["uniform"]["answeringMoveIfOldFirst"] == stream[ply+2]["move"]
    report = dict(privateAnswers=answers, roots=len(original["roots"]), worlds=original["currentWorlds"],
                  landedLine=[f["move"] for f in frames[ply+1:ply+5]],
                  pins={str(p.relative_to(ROOT)):sha(p) for p in (folder/"candidate.jsonl", folder/"replay.json", Path(__file__))})
    write_new(out / "checking-sacrifice.json", report)
    print(report["privateAnswers"])


if __name__ == "__main__":
    with compute_slot("reconstruct the two checks from Black's private observations"):
        main()
