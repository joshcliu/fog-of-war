"""Review every final candidate decision and opponent-stratified seed uncertainty."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.compute_slot import compute_slot
from benchmarks.small_pool.audit import ID
from benchmarks.submission_composition.study import read, save


def review():
    games = read(ROOT / "results/complete-small-pool-rc1-audit.json")["records"]
    groups = defaultdict(lambda: defaultdict(list))
    losses = []
    for game in games:
        if game["stage"] != "population":
            continue
        groups[game["op"]][game["seed"]].append(game["points"])
        if game["points"] > 0:
            continue
        folder = ROOT / "results" / ID / game["id"] / "game"
        frames = read(folder / "replay.json")["frames"]
        final = json.loads((folder / "candidate.jsonl").read_text().splitlines()[-1])
        ply = final["ply"]
        entry = dict(game=game["id"], ply=ply, move=final["move"], source=final["source"],
                     worlds=final["currentWorlds"], roots=len(final["roots"]), expanded=bool(final.get("smallPool")))
        board = FowBoard()
        for frame in frames[1:ply+1]:
            board.push_uci(frame["move"])
        entry["immediatelyExposed"] = exposed(board, final["move"])
        entry["finalPly"] = len(frames)-1
        guard = final.get("kingGuard") or {}
        counts = guard.get("counts") or {}
        entry["guardCount"] = counts.get(final["move"])
        safe = sorted(m.uci() for m in fow_moves(board) if not exposed(board,m.uci()))
        entry["safeExamples"] = [{"move": m, "guardCount": counts.get(m)} for m in safe[:5]]
        entry["safeAlternatives"] = len(safe)
        board.push_uci(final["move"])
        king = board.king(not board.turn)
        entry["attackers"] = [dict(square=chess.square_name(sq), piece=board.piece_at(sq).symbol(),
                                   previousPrivateSquare=frames[ply][game["color"]][sq])
                              for sq in board.attackers(board.turn,king)] if king is not None else []
        losses.append(entry)
    intervals = {}
    for op,seeds in groups.items():
        assert all(len(pair)==2 for pair in seeds.values())
        values = [sum(pair)/2 for pair in seeds.values()]
        samples = np.random.default_rng(3881114).choice(values,(10000,len(values))).mean(axis=1)
        intervals[op] = np.quantile(samples,[.025,.975]).tolist()
    stats = dict(losses=len(losses), immediate=sum(x["immediatelyExposed"] for x in losses),
                 widened=sum(x["expanded"] for x in losses), escapable=sum(x["safeAlternatives"]>0 for x in losses),
                 visibleRisk=sum(bool(x["guardCount"] and x["guardCount"][1]) for x in losses),
                 sources=dict(Counter(x["source"] for x in losses)))
    save(ROOT / "results/complete-small-pool-rc1-review.json",
         dict(descriptivePairedIntervals=intervals, terminalCounts=stats, lossPositions=losses))
    print(json.dumps(stats,indent=2))


if __name__ == "__main__":
    with compute_slot("small pool recorded terminal loss analysis"):
        review()
