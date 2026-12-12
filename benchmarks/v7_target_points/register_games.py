"""Seal the points model and 100 fresh color-paired four-ply opening families."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import re

import chess

ROOT = Path(__file__).resolve().parents[2]
PLANS = ROOT / "benchmarks/plans"
JOB = "sketch5-v7-points-override-600-2026-11-27-v1"
CHECKPOINT = ROOT / "results/local-v7-target-response-points-2026-11-27-v1/result.json"
SOURCE = PLANS / "sketch5-v7-target-response-forks-2026-11-27-v1.json"
UCI = re.compile(r"[a-h][1-8][a-h][1-8][nbrq]?")


def opening_lines(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from opening_lines(v)
    elif isinstance(value, list):
        if len(value) >= 4 and all(isinstance(m,str) and UCI.fullmatch(m) for m in value[:4]):
            yield tuple(value[:4])
        else:
            for v in value:
                if isinstance(v, (dict,list)):
                    yield from opening_lines(v)


def position(board):
    return tuple(board.fen().split()[:4])


def fresh_panel():
    used = set()
    for path in [*PLANS.glob("*.json"), ROOT/"benchmarks/v7_belief_tail/match-200-protocol.json"]:
        used.update(opening_lines(json.loads(path.read_bytes())))
    positions = set()
    for line in sorted(used):
        board = chess.Board()
        try:
            for move in line:
                board.push_uci(move)
        except ValueError:
            continue  # Some move lists in older protocols are alternatives from a single position.
        positions.add(position(board))
    families = {tuple(o["opening"][:2]) for o in json.loads(SOURCE.read_bytes())["origins"]}
    rng = random.Random(3916457023)
    starts = []
    for _ in range(30000):
        board = chess.Board()
        line = []
        for i in range(4):
            moves = sorted(m.uci() for m in board.legal_moves if not board.is_capture(m) and not board.gives_check(m)
                           and board.piece_type_at(m.from_square) in (chess.PAWN,chess.KNIGHT,chess.BISHOP)
                           and (board.piece_type_at(m.from_square)!=chess.PAWN or 0<chess.square_file(m.from_square)<7))
            move = rng.choice(moves)
            line.append(move)
            board.push_uci(move)
        family = tuple(line[:2])
        if family in families or tuple(line) in used or position(board) in positions:
            continue
        families.add(family)
        positions.add(position(board))
        starts.append(line)
        if len(starts)==100:
            return starts
    raise RuntimeError("Insufficient unused opening families")


def main():
    path = PLANS / (JOB+".json")
    if path.exists():
        raise FileExistsError(path)
    parent = PLANS/"sketch5-v7-target-policy-gradient-2026-11-27-v1.json"
    p0 = json.loads(parent.read_bytes())
    fit = json.loads(CHECKPOINT.read_bytes())
    assert fit["qualifiesForFreshGames"] and len(fit["coefficients"]) == 16
    p = {k:p0[k] for k in ("clock","release","frozenExperiment","stockfish","modelPython","resources",
                             "hashes","remoteHashes","readinessAttempts")}
    starts = fresh_panel()
    turns = [t for t in (5,9,13,17) for _ in range(25)]
    random.Random(3916457025).shuffle(turns)
    assert list(Counter(turns).values()) == [25]*4
    added = [parent,SOURCE,CHECKPOINT,Path(__file__).resolve(),Path(__file__).with_name("whole_games.py"),
             ROOT/"benchmarks/v7_target_response/policy.py",ROOT/"benchmarks/v7_shadow_reply/menu_support.hpp"]
    for file in added:
        p["hashes"][str(file.relative_to(ROOT))] = hashlib.sha256(file.read_bytes()).hexdigest()
    p.update(id=JOB,at=datetime.now(timezone.utc).isoformat(),output="results/"+JOB,
             runner="benchmarks/v7_target_points/whole_games.py",weights=fit["coefficients"],
             checkpoint=str(CHECKPOINT.relative_to(ROOT)),firstSeed=3916463001,proposalSeed=3916487001,
             bootstrapSeed=3916487911,probeSeed=3916487909,openings=starts,turns=turns,
             resources=dict(p["resources"],maximumWorkers=40),
             objective="Compare ordinary submitted v7, always taking the proposal once, and the frozen points rule once against submitted v7 at 180+2. Charge all live feature extraction and selection to the game clock.",
             design="100 distinct fresh four-ply openings, with distinct first move pairs disjoint from all 64 original collector families and final positions disjoint from legal four-ply prefixes found in earlier registered plans. Play every opening in both colors for all three arms, sharing player seeds, proposal seeds and scheduled own turn within each color. Randomize game order. Each arm plays a separate actual game from the start. Timed executions can reach different private decisions. Schedule exactly 25 families at each own turn 5, 9, 13, 17. An early ending, emergency, missing menu or lack of a second move keeps the ordinary outcome and does not move the intervention to a later turn.",
             intervention="The focal arm draws one distinct alternative with the original distribution and frozen private feature extraction. The points rule switches only at a strictly positive predicted point difference. The always arm accepts the same proposal mechanism. Both return to ordinary v7 immediately. The native seat and all opponents use the pinned frozen Linux v7 brain. Verify native backup and actual action feedback. Keep signed moves, skipped opportunities, time, and operational failures.",
             scoring="All 200 whole-game outcomes per arm score 1, 0.5 or 0. Report W/D/L, color points, changes and paired differences resampling all six games per opening together. Primary comparisons are points versus native and versus always. Earn independent replication only with both lower 95% endpoints above zero and clean operations. Report absolute score separately. Do not use interim outcomes to change this test or tune the model. Preserve every started game and stop for operational errors. No rerolls or promotion.")
    with path.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")
    print(path)


if __name__ == "__main__":
    main()
