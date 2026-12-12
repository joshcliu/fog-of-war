"""Compare move-specific king risk on the same private histories before and after liveness filtering."""
from collections import Counter
from fractions import Fraction
from chess import Move
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.live_belief.panel import probes, python_layers
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves


def risks(states, live_states, side):
    common = None
    old, live = Counter(), Counter()
    for identity in states:
        placement, turn, rights, ep = identity
        b = FowBoard.empty()
        b.set_board_fen(placement)
        b.turn, b.castling_rights, b.ep_square = turn, rights, None if ep == -1 else ep
        assert turn == side
        moves = set(fow_moves(b))
        common = moves if common is None else common & moves
        for m in moves:
            if danger(b,m,side):
                old[m] += 1
                if identity in live_states: live[m] += 1
    return {m.uci():(Fraction(old[m],len(states)),Fraction(live[m],len(live_states))) for m in common}


def main(path):
    p = read(path)
    for n,h in p["hashes"].items(): assert sha(ROOT/n) == h,n
    folder = ROOT / p["source"]
    games = sorted((folder / "visible").glob("*population-*/game"))
    totals = Counter()
    rows = []
    for game, row, _ in probes(games):
        s = read(game/"spec.json")
        color, ply = s["color"], row["ply"]
        side = color == "white"
        frames = read(game/"replay.json")["frames"]
        views = [f[color] for f in frames[ply:ply+3]]
        roots = sorted(set(row["roots"]))
        old = python_layers(roots,side,row["move"],views,False)[-1]
        live = python_layers(roots,side,row["move"],views,True)[-1]
        assert live <= old
        rec = dict(game=s["id"],ply=ply+2,old=len(old),live=len(live))
        rows.append(rec)
        if old == live or not live:
            continue
        by_move = risks(old,live,side)
        if not by_move: continue
        action = frames[ply+3]["move"]
        assert action in by_move
        best_old = min(x for x,y in by_move.values())
        best_live = min(y for x,y in by_move.values())
        old_safest = sorted(m for m,(x,y) in by_move.items() if x == best_old)
        live_safest = sorted(m for m,(x,y) in by_move.items() if y == best_live)
        p0,p1 = by_move[action]
        # Only now read the factual move outcome for this retrospective scoring pass.
        truth = FowBoard()
        for f in frames[1:ply+3]: truth.push_uci(f["move"])
        loss = int(danger(truth,Move.from_uci(action),side))
        rec.update(move=action,originalRisk=float(p0),liveRisk=float(p1),playedImmediatelyLoses=loss,
                   maxRiskChange=max(float(abs(x-y)) for x,y in by_move.values()),oldSafest=old_safest,liveSafest=live_safest)
        totals["changedSets"] += 1
        totals["anyChangedMoveRisk"] += any(x!=y for x,y in by_move.values())
        totals["changedSafestMenu"] += old_safest != live_safest
        totals["changedPlayedRisk"] += p0 != p1
    out = ROOT/p["output"]
    out.mkdir(exist_ok=False)
    result = dict(cases=len(rows), counts=totals, rows=rows, protocol=sha(path))
    save(out/"risks.json",result)
    print(len(rows),dict(totals))


if __name__ == "__main__":
    with compute_slot("quantify changes to private next-move hazards"):
        main(Path(sys.argv[1]))
