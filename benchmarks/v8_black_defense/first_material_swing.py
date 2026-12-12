"""Which seat falls behind first and how often does it actually recover?"""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmarks.v8_black_defense.tempo_audit import board_value, read_games


def analyze(directory):
    counts = Counter()
    points = Counter()
    cases = []
    for index, game in read_games(directory):
        frames = game["frames"]
        balance = [board_value(f["board"], True) for f in frames]
        white_score = {"1-0": 1., "0-1": 0., "1/2-1/2": .5}[game["outcome"]["result"]]
        first = None
        for ply in range(2, len(frames)-1):
            side = "black" if ply % 2 else "white"
            sign = -1 if side == "black" else 1
            if max(balance[ply-2]*sign, balance[ply]*sign) <= -3:
                first = (side, sign, ply)
                break
        if first is None:
            counts["neither"] += 1
            points["neither_black_score"] += 1-white_score
            continue
        side, sign, ply = first
        counts[side] += 1
        points[side] += white_score if side == "white" else 1-white_score
        recovery = next((p for p in range(ply+2, len(frames)-1, 2) if sign*balance[p] >= 0), None)
        if recovery is not None:
            counts[side+"_regained_material_parity"] += 1
        cases.append(dict(origin=index, side=side, firstConfirmedPly=ply,
                          materialParityRegainedPly=recovery, outcome=game["outcome"]["result"]))
    return dict(games=sum(counts[s] for s in ("white","black","neither")), counts=counts,
                pointsForSideFirstBehind=points, cases=cases)


if __name__ == "__main__":
    print(json.dumps(analyze(Path(sys.argv[1])), indent=2))
