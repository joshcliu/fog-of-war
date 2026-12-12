"""Posthoc look one opposing reply ahead in two previously identified private positions."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def threat_rates(boards, action):
    # Regions are positions, scored independently of how often this opponent
    # actually plays each move. These are stress measures rather than calibrated risks.
    choice = chess.Move.from_uci(action)
    immediate = available = 0
    average = 0.
    for b in boards:
        actor = b.turn
        assert choice in fow_moves(b)
        b.push(choice)
        try:
            if b.is_attacked_by(not actor, b.king(actor)):
                immediate += 1
                available += 1
                average += 1
                continue
            attacks = viable = 0
            for reply in fow_moves(b):
                b.push(reply)
                if not b.is_attacked_by(actor, b.king(not actor)):
                    viable += 1
                    attacks += int(b.is_attacked_by(not actor, b.king(actor)))
                b.pop()
            available += int(attacks > 0)
            if viable:
                average += attacks / viable
        finally:
            b.pop()
    return dict(worlds=len(boards), immediateKingExposure=immediate,
                worldsWithAvailableThreatOrImmediateLoss=available,
                uniformNonSuicidalReplyThreatOrImmediateLoss=average / len(boards))


def run():
    base = ROOT / "results/sketch5-submission-composition-2026-11-13-v1"
    previous = read(ROOT / "results/local-private-opening-policy-2026-11-14-v2/preceding-losses.json")
    hashes = read(ROOT / "benchmarks/plans/local-submission-material-history-2026-11-13-v1.json")["hashes"]
    outputs = []
    for game, ply in [("population-misty-idle-101220203-black", 75),
                      ("population-misty-resolve-101220108-black", 135)]:
        path = base / game / "game/candidate.jsonl"
        assert sha(path) == hashes[str(path.relative_to(ROOT))]
        reported, = (r for r in map(json.loads, path.read_text().splitlines()) if r["ply"] == ply)
        case, = (r for r in previous[game] if r["ply"] == ply)
        alternative, = case["otherSafeOnSameReply"]
        worlds = [FowBoard(fen) for fen in reported["roots"]]
        assert reported["source"] == "search" and len(worlds) > 0
        actions = [reported["move"], alternative]
        outputs.append(dict(game=game, ply=ply, actual=actions[0], alternative=alternative,
                            metrics={m:threat_rates(worlds,m) for m in actions},
                            rootsWithRuleDrawNearBoundary=sum(b.halfmove_clock>=98 for b in worlds)))
    return outputs


if __name__ == "__main__":
    with compute_slot("pre-loss private replies case review"):
        report = run()
        save(ROOT / "results/local-private-opening-policy-2026-11-14-v2/pre-loss-private-replies.json", report)
        print(report)
