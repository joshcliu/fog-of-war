"""Follow every eligible opening into the next fogged view and the actual game ending."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save

STUDY = "sketch5-before-fog-opening-2026-11-14-rc1"


def main():
    folder = ROOT / "results" / STUDY
    verified = read(ROOT / "results/before-fog-opening-rc1-game-audit.json")
    cases = []
    for ev in verified["events"]:
        if ev["stage"] != "population":
            continue
        game = folder / ev["game"] / "game"
        frames = read(game / "replay.json")["frames"]
        root = ev["ply"]
        rows = {row["ply"]:row for row in map(json.loads,(game / "candidate.jsonl").read_text().splitlines())}
        score = read(game / "summary.json")
        assert score["color"] == "white" and root == 4
        b = FowBoard()
        history = Counter({position_key(b):1})
        trace = []
        for index, frame in enumerate(frames[1:]):
            move = frame["move"]
            assert outcome(b, history) is None
            if root <= index <= root + 3:
                assert frames[index]["white"] == observation(b, True)
                own = b.turn
                visible = observation(b, True)
                current = rows.get(index)
                losing = []
                if own:
                    for m in fow_moves(b):
                        b.push(m)
                        end = outcome(b, history)
                        b.pop()
                        if end == ("0-1", "King capturable"):
                            losing.append(m.uci())
                trace.append(dict(ply=index, side="white" if own else "black", move=move,
                                  queenVisibleBeforeMove=("q" in visible), privateView=visible,
                                  legalCount=len(fow_moves(b)), losesImmediately=move in losing if own else None,
                                  terminalInOneLegalMoves=len(losing) if own else None,
                                  currentWorlds=current["currentWorlds"] if current else None))
            b.push_uci(move)
            history[position_key(b)] += 1
        assert outcome(b,history) == (score["result"], score["reason"])
        cases.append(dict(game=ev["game"], opponent=ev["opponent"], original=ev["original"],
                          applied=ev["applied"], score=score["score"], reason=score["reason"], plies=score["plies"], trace=trace))
    save(ROOT / "results/before-fog-opening-rc1-replay-cases.json", dict(cases=cases))
    print(json.dumps([dict(game=e["game"],score=e["score"],plies=e["plies"],line=[r["move"] for r in e["trace"]])
                      for e in cases if e["applied"]]))


if __name__ == "__main__":
    with compute_slot("trace the new opening at every eligible tournament position"):
        main()
