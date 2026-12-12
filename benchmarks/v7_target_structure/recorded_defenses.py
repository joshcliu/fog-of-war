"""Postgame upper bound for one-ply hidden attacks against recorded v7 defenses."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import referee


def game(folder):
    path = folder / "replay.json.gz"
    spec = json.loads((folder / "spec.json").read_text())
    with gzip.open(path, "rt") as stream:
        replay = json.load(stream)
    assert spec["arm"] == "ordinary" and spec["opponent"] == "v7"
    frames = replay["frames"]
    board = referee.FowBoard()
    counts = Counter({referee.position_key(board): 1})
    attacker = spec["color"] == "white"
    defender = not attacker
    defender_color = "white" if defender else "black"
    checked = ambiguous = 0
    hits = []
    for ply, frame in enumerate(frames[1:], 1):
        original = board.parse_uci(frame["move"])
        if board.turn == attacker and ply > len(spec["opening"]) and ply + 1 < len(frames):
            response = frames[ply + 1]["move"]
            board.push(original)
            menu = {m.uci() for m in referee.fow_moves(board)}
            view = referee.observation(board, defender)
            assert view == frame[defender_color] and response in menu
            board.push(board.parse_uci(response))
            lost_king = board.is_attacked_by(attacker, board.king(defender))
            board.pop()
            board.pop()
            if not lost_king:
                checked += 1
                same_view = False
                winning = []
                for alt in referee.fow_moves(board):
                    if alt == original:
                        continue
                    board.push(alt)
                    key = referee.position_key(board)
                    counts[key] += 1
                    if (referee.observation(board, defender) == view
                            and not referee.outcome(board, counts)
                            and {m.uci() for m in referee.fow_moves(board)} == menu):
                        same_view = True
                        board.push(board.parse_uci(response))
                        if board.is_attacked_by(attacker, board.king(defender)):
                            winning.append(alt.uci())
                        board.pop()
                    counts[key] -= 1
                    board.pop()
                ambiguous += int(same_view)
                if winning:
                    hits.append({"ply": ply, "played": original.uci(), "defense": response,
                                 "winningAlternatives": sorted(winning)})
        board.push(original)
        counts[referee.position_key(board)] += 1
    score = {"1-0": int(attacker), "0-1": int(defender), "1/2-1/2": 0.5}[replay["result"]]
    return {"id": spec["id"], "seat": spec["color"], "originalPoints": score,
            "evaluatedDecisions": checked, "ambiguousDecisions": ambiguous, "hits": hits,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    source = ROOT / "results/sketch5-v7-obscuro-response-field-2026-11-23-v1/match"
    results = [game(p) for p in sorted(source.glob("v7-*-ordinary-*"))]
    assert len(results) == 24 and len({r["id"] for r in results}) == 24
    summary = {
        "games": len(results),
        "evaluatedDecisions": sum(r["evaluatedDecisions"] for r in results),
        "ambiguousDecisions": sum(r["ambiguousDecisions"] for r in results),
        "hindsightOpportunities": sum(len(r["hits"]) for r in results),
        "gamesWithOpportunity": sum(bool(r["hits"]) for r in results),
        "originalResults": dict(Counter(str(r["originalPoints"]) for r in results)),
        "resultsWithOpportunity": dict(Counter(str(r["originalPoints"]) for r in results if r["hits"])),
    }
    print(json.dumps({"source": source.parent.name, "summary": summary, "games": results}, indent=2))


if __name__ == "__main__":
    main()
