"""Measure which immediately losing replies real players take on the parent packages' own turns."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation


def evaluate():
    base = ROOT/"results"
    studies = {
        "opponent-slip": (base/"sketch5-opponent-slip-games-2026-11-14-rc1","population-*/game"),
        "learned-value": (base/"sketch5-learned-search-value-2026-11-16-v1","learned/*-population-*/game"),
        "release": (base/"sketch5-learned-search-value-2026-11-16-v1","release/*-population-*/game")
    }
    groups = defaultdict(Counter)
    manifest = {}
    for name,(study,glob) in studies.items():
        folders = sorted(study.glob(glob))
        assert len(folders)==48
        for folder in folders:
            replay = read(folder/"replay.json")
            summary = read(folder/"summary.json")
            side = summary["color"] == "white"
            assert not summary["failure"] and read(folder/"audit.json")["passed"]
            logs = {r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
            manifest[str(folder.relative_to(ROOT))] = [sha(folder/"candidate.jsonl"),sha(folder/"replay.json")]
            counts = groups[name]
            counts["games"] += 1
            board = FowBoard()
            for frame, next_frame in zip(replay["frames"], replay["frames"][1:]):
                if board.turn==side and frame["ply"]>=16:
                    move = next_frame["move"]
                    r = logs[frame["ply"]]
                    assert r["move"]==move and observation(board,side)==frame[summary["color"]]
                    legal = {m.uci():m for m in fow_moves(board)}
                    guard = r.get("kingGuard") or {}
                    table = guard.get("counts") or {}
                    worlds = guard.get("worlds",0)
                    counts["allDecisions"] += 1
                    if guard.get("completed") and worlds and set(table)==set(legal) and all(
                        support==worlds and 0<=risk<=support for support,risk in table.values()):
                        certain = {k for k,(support,risk) in table.items() if risk==support}
                        exposed = {k for k,m in legal.items() if danger(board,m,side)}
                        retained = set(legal)-certain
                        counts["qualified"] += 1
                        counts["forcedOnActualBoard"] += int(len(exposed)==len(legal))
                        counts["allSampledMovesLose"] += int(not retained)
                        if exposed != set(legal) and retained:
                            counts["couldAvoid"] += 1
                            counts["playedImmediateLoss"] += int(move in exposed)
                            counts["uniformImmediateLoss"] += len(exposed)/len(legal)
                            counts["filteredUniformImmediateLoss"] += len(exposed & retained)/len(retained)
                            counts["playedExcluded"] += int(move in certain)
                            counts["excludedMoveActuallySafeAndPlayed"] += int(move in certain-exposed)
                            counts["allRetainedActuallyLose"] += int(retained <= exposed)
                            counts["filterActivated"] += int(bool(certain))
                    else:
                        counts["incompleteOrMissingMenu"] += 1
                board.push_uci(next_frame["move"])
    record = dict(studies=groups, sources=manifest, review=sha(Path(__file__)),
        limitations="Acting player's actual private samples for diagnostic use. Those samples are unavailable to the online opponent model. The uniform menu differs from strategic probabilities inside the game tree. All three samples are retrospective and have separate schedules.")
    out=base/"local-search-value-checkpoint-2026-11-16-rc1/defender-review.json"
    if out.exists():
        assert read(out)==record
    else:
        save(out,record)
    print(json.dumps(groups))


if __name__=="__main__":
    with compute_slot("real versus hypothetical defender errors on frozen parent games"):
        evaluate()
