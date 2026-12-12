"""Count distinct training tensor packs and replay a reproducible sample of their games."""

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
from benchmarks.selfplay_foundation.audit_league import audit_game
from chess import Move
from referee import FowBoard, fow_moves, observation, outcome, position_key


def replay(game):
    board = FowBoard()
    positions = Counter({position_key(board): 1})
    for uci in game["moves"]:
        if outcome(board, positions) is not None:
            raise ValueError("Stored line continued past a terminal board")
        for side in (True, False):
            if len(observation(board, side)) != 64:
                raise ValueError("Incomplete private observation")
        move = Move.from_uci(uci)
        if move not in fow_moves(board):
            raise ValueError(f"Illegal recorded move {uci}")
        board.push(move)
        positions[position_key(board)] += 1
    if outcome(board, positions) != tuple(game["terminal"]) or board.fen(en_passant="fen") != game["fen"]:
        raise ValueError("Referee and stored final position or result differ")


def audit(folder):
    by_study = defaultdict(set)
    with gzip.open(folder / "local.jsonl.gz", "rt") as handle:
        for line in handle:
            row = json.loads(line)
            if row["type"] == "rl" and row.get("tensor"):
                by_study[row["path"].split("/", 1)[0]].add(row["path"])
    rng = random.Random(20261123)
    digests = set()
    game_entries = decision_rows = 0
    checks = Counter()
    examples = []
    for paths in (sorted(group) for _, group in sorted(by_study.items())):
        sample = set(rng.sample(paths, min(4, len(paths))))
        for relative in paths:
            path = folder.parent / relative
            digest = hashlib.sha256(path.with_name("private-histories.npz").read_bytes()).hexdigest()
            report = json.loads(path.read_bytes())
            if digest not in digests:
                digests.add(digest)
                game_entries += len(report["games"])
                decision_rows += int(report.get("learnerDecisions", report.get("decisions", 0)))
            if relative in sample:
                game = rng.choice(report["games"])
                replay(game)
                checks["games"] += 1
                checks["plies"] += len(game["moves"])
                if "learnerDecisions" in game:
                    checks["decisionsPrivateDigestVerified"] += audit_game(game)
                examples.append({"file": relative, "seed": game["seed"]})
    return {"distinctTensorPacks": len(digests), "packedEpisodeGameEntries": game_entries,
            "packedDecisionTargetRows": decision_rows, "pointChecks": checks, "checkedExamples": examples}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    args = parser.parse_args()
    result = audit(args.inventory)
    (args.inventory / "learning-audit.json").write_text(json.dumps(result, indent=2) + "\n")
