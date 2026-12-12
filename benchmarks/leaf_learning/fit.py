"""Fit and audit a native-search leaf model using completed Fog of War games."""
import collections
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SOURCE = ROOT / "results/sketch5-fogitos-v5-release-2026-11-07-v1/relocated/correctness/source/src"
sys.path[:0] = [str(ROOT), str(SOURCE), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard
from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.learned_world import WorldValue, FEATURES


def read(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    with path.open("x") as stream:
        json.dump(obj, stream, indent=2, allow_nan=False)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_model(target):
    subprocess.run(["c++", "-std=c++17", "-shared", "-fPIC", "-O3", str(HERE / "world_value.cpp"),
                    "-o", str(target)], check=True)


def geometry_check(model):
    cases = [chess.STARTING_FEN, "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
             "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2", "4k3/P7/8/8/8/8/8/4K3 w - - 0 1"]
    seen = collections.Counter()
    for fen in cases:
        for board in (chess.Board(fen), chess.Board(fen).mirror()):
            moves = list(board.legal_moves)
            for move, observed in zip(moves, model.successors(board, moves), strict=True):
                seen["all"] += 1
                seen["castles"] += int(board.is_castling(move))
                seen["ep"] += int(board.is_en_passant(move))
                seen["promotions"] += int(bool(move.promotion))
                board.push(move)
                assert np.allclose(observed, model.features(board), atol=1e-12)
                assert np.allclose(observed, -np.array(model.features(board.mirror())), atol=1e-12)
                board.pop()
    assert min(seen.values()) > 0
    return seen


def dataset(games, engine, model):
    entries = []
    skipped = collections.Counter()
    for g in games:
        replay = (ROOT / g["path"]).with_name("replay.json")
        assert not g["failure"] and digest(replay) == g["replayHash"], replay
        data = read(replay)
        assert data["result"] in {"1-0","0-1","1/2-1/2"} and not data.get("failedSide")
        label = {"1-0":1., "0-1":-1., "1/2-1/2":0.}[data["result"]]
        board = FowBoard()
        collected = []
        # Balance parity across games, independently of winner and moves.
        offset = int(g["replayHash"][:8], 16) % 2
        for frame in data["frames"][1:]:
            move = board.parse_uci(frame["move"])
            parent_ply = frame["ply"] - 1
            if parent_ply >= 12 and (parent_ply-12-offset) % 8 == 0:
                pos = chess.Board(board.fen(en_passant="fen"))
                if pos.is_valid() and move in pos.legal_moves:
                    scores = engine.evaluate_children(pos, True)
                    if move in scores:
                        pos.push(move)
                        assert all(pos.king(side) is not None for side in (True,False))
                        raw = scores[move]
                        collected.append([*model.features(pos), raw])
                    else:
                        skipped["no_pv"] += 1
                else:
                    skipped["outside_ordinary_leaf_path"] += 1
            board.push(move)
        if collected:
            entries.append((g, np.array(collected), label))
        else:
            skipped["no_eligible_leaf_in_game"] += 1
    return entries, dict(skipped)


def fit(entries, scalar=False):
    chosen = -1 if scalar else 0
    matrices, targets = [], []
    for _, x, y in entries:
        w = (len(entries)*len(x))**-.5
        matrices.append(x[:, chosen:]*w)
        targets.append((y-x[:,-1])*w)
    x = np.concatenate(matrices)
    y = np.concatenate(targets)
    return np.linalg.solve(x.T@x + .02*np.eye(x.shape[1]), x.T@y)


def audit(entries, weights, scale):
    losses, families = [], collections.defaultdict(list)
    for g, x, y in entries:
        raw = x[:,-1]
        guesses = [raw, np.clip(raw+.5*scale*raw,-1,1), np.clip(raw+.5*(x@weights),-1,1)]
        row = np.array([np.mean(((v-y)/2)**2) for v in guesses])
        losses.append(row)
        families[tuple(g["opening"])].append(row)
    # Resample whole opening families; retain equal-game weighting within each draw.
    sums = np.array([np.sum(v, axis=0) for v in families.values()])
    sizes = np.array([len(v) for v in families.values()])
    idx = np.random.default_rng(20261116).integers(len(sizes),size=(5000,len(sizes)))
    boots = sums[idx].sum(axis=1)/sizes[idx].sum(axis=1,keepdims=True)
    delta = boots[:,2,None]-boots[:,:2]
    mean = np.mean(losses,axis=0)
    return dict(games=len(entries), openings=len(sizes), positions=sum(len(x) for _,x,_ in entries),
                brier=dict(zip(("stockfish","calibrated","learned"),mean)),
                learnedMinusControl95=np.quantile(delta,[.025,.975],axis=0).tolist(),
                passed=bool(mean[2]<min(mean[:2])))


def main():
    p = read(HERE/"protocol.json")
    out = ROOT/p["output"]
    with compute_slot(p["name"]):
        out.mkdir(exist_ok=False)
        write(out/"protocol.json",p)
        manifest = ROOT/p["manifest"]
        source = read(manifest)["games"]
        for key in ("opening","seed","replayHash"):
            values = [{tuple(g[key]) if key=="opening" else g[key] for g in source[s]} for s in ("train","test")]
            assert values[0].isdisjoint(values[1]),key
        library = out/"world_value.so"
        compile_model(library)
        model = WorldValue(library)
        geometry = geometry_check(model)
        with StockfishLeafEval(path=ROOT/p["engine"]) as engine:
            train, train_skips = dataset(source["train"],engine,model)
            weights = fit(train)
            scale = float(fit(train,True)[0])
            write(out/"world_value.json",dict(weights=weights.tolist(),scalar=scale,trainingGames=len(train)))
        # Distinct UCI process keeps test positions independent of the training cache.
        with StockfishLeafEval(path=ROOT/p["engine"]) as engine:
            test, test_skips = dataset(source["test"],engine,model)
        frozen = WorldValue(library,weights)
        first = chess.Board()
        ref = {m:(i-10)/20. for i,m in enumerate(first.legal_moves)}
        raw = np.array(list(ref.values()))
        features = np.column_stack([frozen.successors(first,list(ref)),raw])
        expected = np.clip(raw+.5*(features@weights),-1,1)
        assert np.allclose(list(frozen.adjust(first,True,ref).values()),expected)
        assert np.allclose(list(frozen.adjust(first,False,{m:-v for m,v in ref.items()}).values()),-expected)
        report = dict(train=audit(train,weights,scale),heldOut=audit(test,weights,scale),
                      skipped=dict(train=train_skips,test=test_skips), geometry=geometry,
                      hashes={str(v.relative_to(ROOT)):digest(v) for v in
                              (manifest,ROOT/p["engine"],HERE/"fit.py",HERE/"protocol.json",HERE/"world_value.cpp",
                               HERE/"learned_world.py",out/"world_value.json",library)})
        write(out/"review.json",report)
        print(json.dumps(report["heldOut"]),flush=True)


if __name__=="__main__": main()
