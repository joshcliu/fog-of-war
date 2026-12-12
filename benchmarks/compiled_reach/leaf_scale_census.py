"""One-ply sensitivity of final decisions to the relative value of surviving."""
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

SCALES = (500, 1000)
COHORT = "results/sketch5-fast-material-games-2026-11-18-v1/memory"
SOURCE = ROOT/"results/sketch5-fast-material-qualify-2026-11-18-v1/memory/package/correctness/source/src/fow_chess/evaluator.py"


def options(row):
    boards = [FowBoard(fen) for fen in row["roots"]]
    if not boards:
        return {}
    side = boards[0].turn
    moves = set.intersection(*[set(fow_moves(b)) for b in boards])
    assert len(moves) and all(b.turn == side for b in boards) and chess.Move.from_uci(row["move"]) in moves
    table = {}
    for move in sorted(moves, key=chess.Move.uci):
        totals = {str(k):0. for k in SCALES}
        exposed = 0
        for b in boards:
            b.push(move)
            lost = b.is_attacked_by(not side, b.king(side))
            exposed += lost
            cp = sum(v*(len(b.pieces(pt,side))-len(b.pieces(pt,not side)))
                     for pt,v in enumerate((100,320,330,500,900),start=1))
            for k in SCALES:
                totals[str(k)] += (1. if b.king(not side) is None else -1. if lost else math.tanh(cp/k))
            b.pop()
        table[move.uci()] = dict(scores={k:v/len(boards) for k,v in totals.items()}, exposed=exposed)
    return table


def run():
    cases = []
    for folder in sorted((ROOT/COHORT).glob("population-frozen-*/game")):
        file = folder/"candidate.jsonl"
        row = json.loads(file.read_text().splitlines()[-1])
        spec = read(folder/"spec.json")
        values = options(row)
        choices = {}
        for scale in SCALES:
            if values:
                key = str(scale)
                top = max(v["scores"][key] for v in values.values())
                best = [m for m,v in values.items() if abs(v["scores"][key]-top) < 1e-12]
                choices[key] = row["move"] if row["move"] in best else min(best)
        cases.append(dict(game=spec["id"], ply=row["ply"], seed=spec["seed"], native=row["move"],
                          roots=len(row["roots"]), input=sha(file), values=values, choices=choices))
    assert len(cases)==24
    supported = [c for c in cases if c["values"]]
    changed = [c for c in supported if c["choices"]["500"]!=c["choices"]["1000"]]
    for c in supported:
        game = ROOT/COHORT/c["game"]/"game/replay.json"
        replay = read(game)
        b = FowBoard()
        for frame in replay["frames"][1:c["ply"]+1]:
            b.push_uci(frame["move"])
        assert replay["frames"][c["ply"]+1]["move"] == c["native"]
        c["counterfactualKingExposure"] = {}
        for m in set([c["native"], *c["choices"].values()]):
            move = chess.Move.from_uci(m)
            assert move in fow_moves(b)
            b.push(move)
            c["counterfactualKingExposure"][m] = bool(b.king(b.turn) is not None and b.is_attacked_by(b.turn,b.king(not b.turn)))
            b.pop()
        c["replay"] = sha(game)
    safety = {k:sum(c["counterfactualKingExposure"][c["choices"][k]] for c in supported) for k in ("500","1000")}
    summary=dict(games=24, withRoots=len(supported), changed=len(changed), actualImmediateExposures=safety,
                 materialSource=sha(SOURCE), code=sha(Path(__file__)),
                 scope="Exploratory one-ply proxy on the last candidate decision of each game. Common legal moves only. "
                       "Uniform over all logged roots. +/-1 for immediate king outcomes, otherwise tanh(material/scale). "
                       "Native move breaks proxy ties, then UCI order. Actual board opened only to grade exposure. "
                       "Omits Stockfish, CFR, repetition, subsequent play and release checks.", cases=cases)
    out=ROOT/"results/local-rc4-leaf-scale-census-2026-11-18-v1.json"
    if out.exists():
        assert read(out)==summary
    else:
        save(out,summary)
    print({k:v for k,v in summary.items() if k not in ("cases","scope")})
    example=next(c for c in cases if c["game"].endswith("131820409-black"))
    print({m:example["values"][m] for m in ("b6c7","b6a7")},example["choices"])


if __name__ == "__main__":
    with compute_slot("Compare one-ply material scales on archived RC4 final turns"):
        run()
