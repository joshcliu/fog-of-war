"""Evaluate own-move observation splitting on an already closed development panel."""
from collections import Counter
from math import comb
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot


def partition(case):
    boards = {}
    for fen in case["roots"]:
        b = FowBoard(fen)
        key = tuple(fen.split()[:4])
        boards[key] = b
    assert len(boards) >= 2
    side = case["side"] == "white"
    groups = [Counter(), Counter()]
    for board in boards.values():
        assert board.turn == side and observation(board, side) == case["view"]
        assert sorted(m.uci() for m in fow_moves(board)) == sorted(case["legal"])
        for group, move in zip(groups, case["actions"], strict=True):
            assert move in case["legal"]
            board.push_uci(move)
            group[observation(board, side)] += 1
            board.pop()
    total = comb(len(boards), 2)
    separated = [total - sum(comb(n, 2) for n in counts.values()) for counts in groups]
    return dict(case=case["index"], parent=case["parent"], side=case["side"], ply=case["ply"],
                actions=case["actions"], groups=[sorted(g.values(), reverse=True) for g in groups],
                roots=len(boards), pairs=total, separated=separated, choice=int(separated[1] > separated[0]))


def main():
    protocol = ROOT / "benchmarks/plans/local-move-reveal-2026-11-14.json"
    plan = read(protocol)
    with compute_slot("private-move-reveal-development"):
        out = ROOT / plan["output"]
        out.mkdir(exist_ok=False)
        panel = ROOT / plan["panel"]
        choices = [partition(case) for case in read(panel)["cases"]]
        assert len({c["parent"] for c in choices}) == len(choices) == 16
        save(out / "choices.json", choices)
        archive = ROOT / plan["scoring"]
        previous = read(archive)
        assert previous["statuses"] == {"complete": 192}
        outcomes = {r["case"]: r["gaps"] for r in previous["panel"]}
        assert set(outcomes) == {r["case"] for r in choices}
        switches = [r for r in choices if r["choice"]]
        styles = {}
        for opponent, points in previous["pointsByRepeat"].items():
            gains = [sum(outcomes[r["case"]][opponent][rep] for r in switches) for rep in range(2)]
            winners = [r["parent"] for r in switches if sum(outcomes[r["case"]][opponent]) > 0]
            losers = [r["parent"] for r in switches if sum(outcomes[r["case"]][opponent]) < 0]
            styles[opponent] = dict(original=points["original"], selected=[a+b for a,b in zip(points["original"], gains)],
                                    gains=gains, improvedParents=winners, worseParents=losers)
        release = styles["release"]
        passed = (len(switches) >= 4 and min(release["gains"]) >= 0 and sum(release["gains"]) > 0
                  and len(release["improvedParents"]) >= 2)
        data = dict(families=len(choices), switches=len(switches), ties=sum(r["separated"][0]==r["separated"][1]
                    for r in choices), styles=styles, passedExploratoryGate=passed,
                    pins={str(p.relative_to(ROOT)):sha(p) for p in (protocol, panel, archive, Path(__file__), out/"choices.json")})
        save(out / "review.json", data)
        print(data)


if __name__ == "__main__":
    main()
