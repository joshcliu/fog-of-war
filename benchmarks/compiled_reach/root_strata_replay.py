"""Rebuild the previous normal-clock king losses using their actual ledger work slices."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/sketch5-wide-refine-608-2026-11-17-v1"
PACKAGE = BASE / "wide/package"
sys.path[:0] = [str(ROOT / ".build/wide-refine-608-mac-v1/fast/native"),
                str(PACKAGE / "correctness/source/src"), str(PACKAGE), str(PACKAGE / "vendor/mit-starter")]

import chess
from benchmarks.misty_bridge.adapter import PrivateHistory
from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator


def replay(ending, inspect=None):
    folder = BASE / "wide" / ending["id"] / "game"
    frames = json.loads((folder / "replay.json").read_text())["frames"]
    rows = [json.loads(s) for s in (folder / "candidate.jsonl").read_text().splitlines()]
    color = ending["color"]
    side = color == "white"
    history = PrivateHistory(side)
    enum = LedgerEnumerator(side, ending["seed"])
    mismatches = []
    for row in rows:
        while history.ply < row["ply"]:
            ply = history.ply + 1
            obs = history.accept(frames[ply][color])
            if ply:
                own = (ply % 2 == 1) == side
                move = chess.Move.from_uci(frames[ply]["move"]) if own else None
                enum.append(move, obs)
        assert enum.digest == row["digest"]
        for tick in row["slices"]:
            if tick["steps"]:
                enum.native.advance(1.0, tick["steps"])
        stats = enum.native.stats()
        expected = (row["inputWorlds"],row["currentWorlds"],row["cursorDepth"],row["enumerationComplete"],
                    row["truncated"],row["snapshot"]["generation"],row["transitions"],row["completedEndpoints"])
        if stats != expected:
            mismatches.append(row["ply"])
    last = rows[-1]
    board = chess.BaseBoard(None)
    for square, piece in enumerate(frames[last["ply"]]["board"]):
        if piece != "-":
            board.set_piece_at(square,chess.Piece.from_symbol(piece))
    truth = board.board_fen()
    roots = {fen.split()[0].replace("~","") for fen in last["roots"]}
    placements = set()
    for start in range(0,enum.size,16384):
        fens = enum.native.get_by_index(list(range(start,min(start+16384,enum.size))))
        placements.update(f.split()[0].replace("~","") for f in fens)
    if inspect is not None:
        inspect(enum, side)
    return dict(id=ending["id"], ply=last["ply"], sourceCoverage=last["snapshot"]["coverage"],
                originalSize=last["currentWorlds"], rebuiltSize=enum.size,
                mismatchedSnapshotPlies=mismatches, allLoggedRootsPresent=roots<=placements,
                refereePlacementInReconstruction=truth in placements, refereePlacementInRoots=truth in roots)


if __name__ == "__main__":
    ends = json.loads((BASE/"independent-review.json").read_text())["endings"]
    results = [replay(e) for e in ends if e["losingBot"]=="wide"]
    with Path(sys.argv[1]).open("x") as handle:
        json.dump(results,handle,indent=2)
    print(json.dumps(results))
