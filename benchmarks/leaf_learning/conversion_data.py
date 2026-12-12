"""Pair authentic fog trajectories and exact terminal labels with hypothetical leaf inputs."""
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing.util import Finalize
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/correctness/source/src"
sys.path[:0] = [str(ROOT), str(SOURCE), str(ROOT / "vendor/mit-starter")]

import chess
import numpy as np
from benchmarks.leaf_learning.learned_world import WorldValue
from benchmarks.submission_composition.study import read, save, sha
from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
from referee import FowBoard, observation, outcome, position_key

DESIGN = Path(__file__).with_name("conversion_design.json")
POINTS = {"1-0": 1., "0-1": 0., "1/2-1/2": .5}
PIECES = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9}
THRESHOLDS = (5, 9, 10)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def opening(replay):
    return " ".join(frame["move"] for frame in replay["frames"][1:9])


def inventory(plan):
    specs = []
    reserved = set()
    for study in plan["comparisonGames"]:
        files = sorted((ROOT / study / "memory").glob("population-*/game/replay.json"))
        assert len(files) == 48
        for path in files:
            summary = read(path.with_name("summary.json"))
            assert summary["failure"] is None
            family = opening(read(path))
            reserved.add(family)
            specs.append(dict(path=str(path.relative_to(ROOT)), sha256=sha(path), split="linux",
                              seed=summary["seed"], opening=family, id=summary["id"], study=study))
    manifest = read(ROOT / plan["publicManifest"])
    assert manifest["bothTop20"] and len({x["id"] for x in manifest["games"]}) == len(manifest["games"])
    for row in sorted(manifest["games"], key=lambda g: digest(plan["id"] + g["id"]))[:plan["publicLimit"]]:
        path = ROOT / row["path"]
        assert sha(path) == row["sha256"]
        family = opening(read(path))
        bucket = int(digest(plan["id"] + "opening/" + family)[:12], 16) % 100
        split = "train" if bucket < 70 else "validation" if bucket < 85 else "test"
        if family in reserved:
            split = "overlap"
        specs.append(dict(path=row["path"], sha256=row["sha256"], id=row["id"], split=split, opening=family))
    assert len({g["path"] for g in specs}) == len({g["sha256"] for g in specs}) == len(specs)
    subsets = [{r["opening"] for r in specs if r["split"] == name}
               for name in ("train", "validation", "test", "linux")]
    assert not any(a & b for i, a in enumerate(subsets) for b in subsets[i+1:])
    return specs


def init_worker(plan):
    global engine, geometry
    engine = StockfishLeafEval(path=ROOT / plan["stockfish"], threads=1, tanh_scale_cp=500.)
    Finalize(engine, engine.close, exitpriority=1)
    geometry = WorldValue(ROOT / plan["geometry"])


def features(board, raw, material):
    # Features use the hypothetical leaf only. Orient both position and Stockfish
    # score to the side that moves next to guarantee colour-swap invariance.
    sign = 1 if board.turn else -1
    force = (board.occupied & ~board.kings).bit_count() / 30
    major = (board.queens | board.rooks).bit_count() / 6
    return [*(sign*x for x in geometry.features(board)), sign*material/10,
            force, major, abs(raw), sign*raw]


def checked_game(spec):
    path = ROOT / spec["path"]
    assert sha(path) == spec["sha256"]
    game = read(path)
    frames = game["frames"]
    assert opening(game) == spec["opening"]
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    examples, material_series, hits, skips = [], [0], {}, Counter()
    offset = int(digest(spec["id"])[:8], 16) % 2
    before_errors = (engine.fallback_count, engine.restart_count)
    total = len(frames)-1
    for ply, frame in enumerate(frames[1:], 1):
        if frame["ply"] != ply or outcome(board, reps) is not None:
            raise ValueError(f"early referee endpoint or wrong ply {ply}")
        move = board.parse_uci(frame["move"])
        target = ply >= 12 and (ply-12-offset) % 8 == 0 and ply < total and spec["split"] != "overlap"
        parent = chess.Board(board.fen(en_passant="fen")) if target else None
        board.push(move)
        reps[position_key(board)] += 1
        symbols = ["-"]*64
        for sq, piece in board.piece_map().items():
            symbols[sq] = piece.symbol()
        if "".join(symbols) != frame["board"]:
            raise ValueError(f"board mismatch at {ply}")
        material = sum(PIECES.get(s.lower(), 0)*(1 if s.isupper() else -1) for s in symbols)
        material_series.append(material)
        first = []
        if ply < total and material:
            side = "white" if material < 0 else "black"
            first = [(side,t) for t in THRESHOLDS if abs(material)>=t and (side,t) not in hits]
        if target or first:
            if any(frame[side] != observation(board, white) for side,white in (("white",True),("black",False))):
                raise ValueError(f"private view mismatch at {ply}")
        for key in first:
            hits[key] = ply
        if target:
            if not parent.is_valid() or move not in parent.legal_moves:
                skips["outsideOrdinaryLeaf"] += 1
                continue
            score = engine.evaluate_children(parent, True).get(move)
            if score is None:
                skips["noScore"] += 1
                continue
            x = features(board, score, material)
            if not examples:
                mirrored = features(board.mirror(), -score, -material)
                assert np.allclose(x, mirrored, atol=1e-12)
            examples.append(dict(ply=ply, x=x))
    actual = outcome(board, reps)
    if actual != (game["result"],game["reason"]):
        raise ValueError(f"terminal mismatch {actual!r} vs {(game['result'],game['reason'])!r}")
    white_points = POINTS[game["result"]]
    for row in examples:
        actor_white = row["ply"] % 2 == 0
        row["y"] = white_points if actor_white else 1-white_points
        row["event"] = {1.:0, 0.:1, .5:2}[row["y"]] if total-row["ply"] <= 8 else 3
    samples = []
    for (side,threshold),ply in hits.items():
        sign = 1 if side == "white" else -1
        samples.append(dict(side=side, player=game[side], threshold=threshold, ply=ply,
                            deficit=-sign*material_series[ply],
                            toMove=(ply%2==0)==(side=="white"),
                            persisted=ply+4<total and all(sign*m<=-threshold for m in material_series[ply+1:ply+5]),
                            points=white_points if side=="white" else 1-white_points))
    skips["evaluatorFallbacks"] += engine.fallback_count-before_errors[0]
    skips["evaluatorRestarts"] += engine.restart_count-before_errors[1]
    return dict(**spec, validated=True, examples=examples, thresholds=samples, plies=total, skips=dict(skips))


def collect_game(spec):
    try:
        return checked_game(spec)
    except (chess.IllegalMoveError, ValueError) as exc:
        return dict(**spec, validated=False, reason=str(exc))


def collect(plan, out):
    specs = inventory(plan)
    save(out / "roster.json", specs)
    with ProcessPoolExecutor(max_workers=plan["resources"]["workers"], initializer=init_worker,
                             initargs=(plan,)) as pool, (out/"rows.jsonl").open("x") as stream:
        for i,row in enumerate(pool.map(collect_game, specs, chunksize=4), 1):
            stream.write(json.dumps(row, separators=(",",":"), allow_nan=False)+"\n")
            if i % 250 == 0:
                stream.flush()
                print(f"Replayed {i}/{len(specs)} games", flush=True)


if __name__ == "__main__":
    from benchmarks.compute_slot import compute_slot
    plan = read(DESIGN)
    out = ROOT / plan["output"]
    with compute_slot("audit material deficits and build fog conversion samples"):
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        files = [DESIGN, Path(__file__), ROOT/plan["publicManifest"], ROOT/plan["stockfish"],
                 ROOT/plan["geometry"], ROOT/"vendor/mit-starter/referee.py",
                 SOURCE/"fow_chess/cfr/leaf_eval_stockfish.py",
                 ROOT/"benchmarks/leaf_learning/learned_world.py"]
        save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in files})
        try:
            collect(plan,out)
            save(out/"collection.json",dict(rows=sha(out/"rows.jsonl"), roster=sha(out/"roster.json")))
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)))
            raise
