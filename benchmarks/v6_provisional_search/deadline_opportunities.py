"""Postgame scoring of the submitted seat's actual deadline moves on the forecast panel."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_provisional_search.admission import trace
from benchmarks.v6_provisional_search.study import exposed, referee
from benchmarks.v6_provisional_search.update_cost_trigger import NAME, OUT, read, sha


def examine(folder, case):
    side = case["side"]
    seat = int(side == "black")
    with gzip.open(folder / "replay.json.gz", "rt") as source:
        game = json.load(source)
    decisions = trace(folder, side)
    frames = game["frames"]
    board = referee.FowBoard()
    points = {"1-0": 1 - seat, "0-1": seat, "1/2-1/2": 0.5}[game["result"]]
    events = []
    for ply, frame in enumerate(frames[1:]):
        turn = ply // 2 + 1
        move = frame["move"]
        if ply % 2 == seat and decisions.get(turn, {}).get("decisionSource") == "deadline":
            assert board.turn == (seat == 0) and decisions[turn]["move"] == move
            assert referee.observation(board, board.turn) == frames[ply][side]
            menu = sorted(m.uci() for m in referee.fow_moves(board))
            assert move in menu
            safe = [m for m in menu if not exposed(board, m)]
            events.append(dict(turn=turn, ply=ply + 1, bank=frames[ply]["clocks"][seat],
                               move=move, menuSize=len(menu), safeMoves=safe, exposed=move not in safe))
        board.push_uci(move)
    assert (events[0]["turn"] if events else None) == case["deadline"]
    return dict(id=case["id"], family=case["family"], side=side, points=points,
                entry=case["entry"], deadlines=events)


def summarize(rows, arm):
    reached = [r for r in rows if r["deadlines"] and r["entry"][arm] is not None
               and r["entry"][arm] <= r["deadlines"][0]["turn"]]
    events = [e for r in reached for e in r["deadlines"]]
    return dict(caughtGames=len(reached), caughtFamilies=len({r["family"] for r in reached}),
                outcomes=dict(Counter(r["points"] for r in reached)),
                extraPointsIfAllCaughtGamesWon=sum(1-r["points"] for r in reached),
                moves=len(events), exposedKing=sum(e["exposed"] for e in events),
                exposedWithEscape=sum(bool(e["safeMoves"]) and e["exposed"] for e in events))


def main():
    results = read(OUT)
    base = ROOT / "results" / NAME
    assert results["summary"]["missingFinal"] == sum(c["missingFinal"] for c in results["cases"])
    rows = [examine(base / "match" / c["id"], c) for c in results["cases"] if c["deadline"] is not None]
    destination = OUT.with_name("local-v6-private-deadline-opportunities-2026-11-21-v1.json")
    summary = {arm: summarize(rows, arm) for arm in ("old", "union")}
    with destination.open("x") as out:
        json.dump(dict(forecastSHA256=sha(OUT), scriptSHA256=sha(Path(__file__)),
                       games=len(results["cases"]), observedDeadlineGames=len(rows),
                       missingFinal=results["summary"]["missingFinal"], summary=summary,
                       cases=rows), out, indent=2, allow_nan=False)
        out.write("\n")
    print(summary)


if __name__ == "__main__":
    with compute_slot("Grade actual deadline decisions after sealing the private forecast"):
        main()
