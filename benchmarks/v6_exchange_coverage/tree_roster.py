"""Freeze private inputs for the timed-tree diagnosis and its matched winning controls."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_exchange_coverage.study import PANEL, REVIEW, OUT


def read(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as stream:
            return json.load(stream)
    return json.loads(path.read_bytes())


def read_game(case):
    directory = PANEL / case["id"]
    side = case["side"]
    with gzip.open(directory / (side + ".jsonl.gz"), "rt") as stream:
        trace = {r["decision"]: r for r in map(json.loads, stream)}
    return read(directory / "replay.json.gz")["frames"], trace, read(directory / "spec.json")


def moving_piece(before, side, move):
    symbol = before[side][chess.parse_square(move[:2])]
    assert symbol.lower() in "prnbqk" and symbol.isupper() == (side == "white")
    return symbol.lower()


def packet(case, own_ply, game):
    frames, trace, spec = game
    side = case["side"]
    offset = int(side == "black")
    rows = []
    assert (own_ply - 1) % 2 == offset
    for i in range(offset, own_ply, 2):
        seq = 1 + i // 2
        previous = "-" if seq == 1 else frames[i - 1]["move"]
        views = [frames[j][side] for j in range(max(0, i - 1), i + 1)]
        rows.append(dict(seq=seq, previous=previous, views=views, bank=frames[i]["clocks"][offset]))
    assert trace[rows[-1]["seq"]]["decisionSource"] == "search"
    assert trace[rows[-1]["seq"]]["move"] == frames[own_ply]["move"]
    return dict(id=case["id"], side=side, seed=spec[side + "Seed"], ownPly=own_ply, turns=rows,
                postSearchAuditAction=frames[own_ply]["move"], originalBoards=trace[rows[-1]["seq"]]["positions"])


def main():
    selected = set(read(OUT / "inputs.json")["games"])
    all_cases = read(REVIEW)["cases"]
    losses = sorted((c for c in all_cases if c["arm"] == "control" and c["id"] in selected), key=lambda c: c["id"])
    wins = [c for c in all_cases if c["arm"] == "control" and c["points"] == 1]
    games = {c["id"]: read_game(c) for c in losses + wins}
    paired = []
    used = set()
    for loss in losses:
        side = loss["side"]
        game = games[loss["id"]]
        ply = loss["firstSustained"]["ply"] - 1
        losing = packet(loss, ply, game)
        piece = moving_piece(game[0][ply - 1], side, losing["postSearchAuditAction"])
        ranks = []
        for win in wins:
            if win["side"] != side or win["id"] in used:
                continue
            frames, trace, _ = games[win["id"]]
            for j in range(8, len(frames) - 1):
                if (j - 1) % 2 != int(side == "black"):
                    continue
                row = trace.get((j - 1) // 2 + 1, {})
                if row.get("decisionSource") != "search" or not row.get("positions"):
                    continue
                current_piece = moving_piece(frames[j - 1], side, frames[j]["move"])
                ranks.append((piece != current_piece, abs(j - ply),
                              abs(math.log1p(row["positions"]) - math.log1p(losing["originalBoards"])),
                              win["id"], j))
        difference, distance, _, chosen, test_ply = min(ranks)
        used.add(chosen)
        win = next(c for c in wins if c["id"] == chosen)
        paired.append(dict(loss=losing, win=packet(win, test_ply, games[chosen]),
                           samePiece=not difference, plyDistance=distance))
    assert len(paired) == len(used) == 8 and all(p["loss"]["side"] == p["win"]["side"] for p in paired)
    paths = [Path(__file__), Path(__file__).with_name("tree_design.md"), REVIEW, OUT / "inputs.json"]
    for pair in paired:
        for row in (pair["loss"], pair["win"]):
            paths.extend(PANEL / row["id"] / f for f in ("spec.json", "replay.json.gz", row["side"] + ".jsonl.gz"))
    pins = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    with (OUT / "timed-roster.json").open("x") as stream:
        json.dump(dict(pairs=paired, pins=pins), stream, indent=2)
        stream.write("\n")
    print([(p["samePiece"], p["plyDistance"]) for p in paired])


if __name__ == "__main__":
    with compute_slot("Freeze paired private inputs for the timed search diagnosis"):
        main()
