"""Learn opponent move transitions from complete training games, then freeze and audit."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import private_view
from research.private_move_filter import GEOMETRY, KNOWN, MoveFilter, condition, phase

PLAN = ROOT / "benchmarks/plans/private-move-filter-2026-11-16-v1.json"
PUBLIC = ROOT / "results/local-public-dynamics-corpus-2026-11-16-v1"
ARCHIVE = ROOT / "data/public-top20-2026-11-13-v3/manifest.json"


def select(p):
    manifest = read(PUBLIC / "manifest.json")
    assert sha(PUBLIC / "manifest.json") == "4b3f1b2d956f923cb01bf8efb41e1f5706a8097132af2f1f4e4f27fc6eaf1329"
    assert sha(ARCHIVE) == manifest["sourceManifestSha256"]
    source = PUBLIC / "private-trajectories.jsonl.gz"
    assert sha(source) == manifest["trajectoriesSha256"]
    games = {r["id"]:r for r in read(ARCHIVE)["games"]}
    choices = defaultdict(dict)
    with gzip.open(source, "rt") as f:
        for line in f:
            r = json.loads(line)
            if r["prefix"] != "white" or r["split"] not in ("train","validation"):
                continue
            key = hashlib.sha256(f'{p["seed"]} {r["group"]} {r["game"]}'.encode()).hexdigest()
            group = choices[r["split"]]
            pair = (key, r["game"])
            group[r["group"]] = min(group.get(r["group"], pair), pair)
    assert not choices["train"].keys() & choices["validation"].keys()
    out = {}
    for split, count in (("train",p["trainingFamilies"]),("validation",p["validationFamilies"])):
        chosen = sorted((v,g) for g,v in choices[split].items())[:count]
        assert len(chosen) == count
        out[split] = [dict(group=g, id=v[1], path=games[v[1]]["path"], sha256=games[v[1]]["sha256"]) for v,g in chosen]
    return out


def frames(row):
    path = ROOT / row["path"]
    assert sha(path) == row["sha256"]
    return read(path)["frames"]


def fit(rows, path):
    occupancy = np.ones((4, 64, 7))
    exposure = np.full((4, 64, 7), 2.)
    moves = np.zeros((4,64,64,7))
    types = np.ones(7)
    plies = 0
    cells = np.arange(64)
    for row in rows:
        fs = frames(row)
        for ply, (f, after) in enumerate(zip(fs, fs[1:])):
            t = phase(ply)
            for white in (True, False):
                board = KNOWN[private_view(f["board"], white)]
                occupancy[t, cells, board] += 1
            white = ply % 2 != 0  # We model the mover as the enemy in this orientation.
            board = KNOWN[private_view(f["board"], white)]
            exposure[t, cells, board] += 1
            move = chess.Move.from_uci(after["move"])
            a,b = (q ^ (0 if white else 56) for q in (move.from_square, move.to_square))
            role = board[a]
            assert role > 0
            moves[t,a,b,role] += 1
            if move.promotion:
                types[move.promotion] += 1
            plies += 1
    g = GEOMETRY
    # A global move prior shrinks a sparse phase/source estimate. A small
    # symmetric pseudo-count keeps unseen geometrically possible moves available.
    group_rate = (moves.sum(0)[g.start,g.end,g.role] + .3) / (exposure.sum(0)[g.start,g.role] + 8.)
    rate = (moves[:,g.start,g.end,g.role] + 20. * group_rate) / (20. + exposure[:,g.start,g.role])
    rate[:,g.promotion] *= types[g.arrive[g.promotion]] / types[2:6].sum()
    np.savez_compressed(path, occupancy=occupancy / occupancy.sum(-1,keepdims=True), rate=rate)
    return plies


@lru_cache(maxsize=4)
def weights(path):
    with np.load(path,allow_pickle=False) as data:
        return {k:data[k] for k in ("occupancy","rate")}


def qualify(model):
    # Exercise both normal and special actions using complete legal games or
    # dedicated referee positions; the wire actor only uses views and own moves.
    probes = [
        ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", "e8c8"),
        ("7k/8/8/8/3pP3/8/8/K7 b - e3 0 1", "d4e3"),
        ("7k/8/8/8/8/8/p7/7K b - - 0 1", "a2a1n"),
        ("7k/8/8/8/8/8/1q6/KR6 b - - 0 1", "b2b1")]
    for fen, uci in probes:
        for flip in (False, True):
            original = FowBoard(fen)
            board = FowBoard(original.mirror().fen(en_passant="fen")) if flip else original
            move = chess.Move.from_uci(uci)
            if flip:
                move = chess.Move(move.from_square^56,move.to_square^56,move.promotion)
            assert move in fow_moves(board)
            white = not board.turn
            actor = MoveFilter(white, model)
            actor.previous = private_view(observation(board,white),white)
            truth = "".join(board.piece_at(i).symbol() if board.piece_at(i) else "-" for i in range(64))
            actor.mass = np.eye(7)[KNOWN[private_view(truth,white)]]
            actor.floor = 0.
            actor.ep_victim = chess.E4 if uci == "d4e3" else -1
            actor.ply = 24
            board.push(move)
            actor.mass = actor.advance(private_view(observation(board,white),white),model["occupancy"][1])
            assert actor.fallbacks == 0 and np.allclose(actor.mass.sum(1),1.)
            assert np.all(actor.mass >= 0)
    # Both controls see the same current view. In the exact-board limit the
    # risk for every action must equal the referee result, including castling/EP.
    for fen, _ in probes:
        board = FowBoard(fen)
        moves = fow_moves(board)
        white = board.turn
        actor = MoveFilter(white, model)
        text = "".join(board.piece_at(i).symbol() if board.piece_at(i) else "-" for i in range(64))
        actor.previous = private_view(text,white)
        actor.mass = np.eye(7)[KNOWN[actor.previous]]
        assert np.array_equal(actor.risk(moves), targets(board, moves))


def targets(board, moves):
    white = board.turn
    labels = []
    for m in moves:
        board.push(m)
        labels.append(board.is_attacked_by(not white,board.king(white)))
        board.pop()
    return np.array(labels,dtype=float)


def evaluate(args):
    row, path, floor = args
    model = weights(path)
    fs = frames(row)
    board = FowBoard()
    actors = [[MoveFilter(w,model,h,floor) for h in (False,True)] for w in (True,False)]
    trackers = [ObservationTracker(w) for w in (True,False)]
    sums = np.zeros((2,3))
    counts = Counter()
    for ply, f in enumerate(fs[:-1][:128]):
        i = ply % 2
        for j, side in enumerate(("white","black")):
            text = f[side]
            trackers[j].observe(text)
            for actor in actors[j]:
                actor.observe(text)
        legal = sorted(trackers[i].legal_moves(),key=lambda m:m.uci())
        assert set(legal) == set(fow_moves(board))
        if ply >= 12:
            predictions = [(a.mass.copy(),a.risk(legal)) for a in actors[i]]
            # Predictions and the legal menu are complete before referee labels.
            y = KNOWN[private_view(f["board"],board.turn)]
            hidden = actors[i][0].previous == 0
            danger = targets(board,legal)
            if hidden.any():
                for j, (mass,risk) in enumerate(predictions):
                    nll = -np.log(np.clip(mass[np.arange(64), y][hidden],1e-8,1.))
                    sums[j] += (nll.mean(),np.square(risk-danger).mean(),risk.mean())
                    assert np.isfinite(mass).all() and np.allclose(mass.sum(1),1.) and (mass>=0).all()
                counts["decisions"] += 1
                counts["legalActions"] += len(legal)
                counts["truthUnsafe"] += int(danger.sum())
        m = chess.Move.from_uci(fs[ply+1]["move"])
        assert m in legal
        trackers[i].record_move(m)
        for a in actors[i]:
            a.record_move(m)
        board.push(m)
    counts["opponentSteps"] = sum(a[1].opponent_steps for a in actors)
    counts["zeroSupport"] = sum(a[1].fallbacks for a in actors)
    return dict(id=row["id"],group=row["group"],sums=sums.tolist(),counts=dict(counts))


def main():
    p = read(PLAN)
    folder = ROOT/p["output"]
    folder.mkdir(exist_ok=False)
    save(folder/"protocol.json",p)
    selected = select(p)
    save(folder/"families.json",selected)
    pins = {str(path.relative_to(ROOT)):sha(path) for path in (Path(__file__),ROOT/"research/private_move_filter.py",PLAN,
            ROOT/"research/private_action_returns.py",ROOT/"research/full_menu_player.py",ROOT/"vendor/mit-starter/referee.py",
            ROOT/"vendor/mit-starter/uniform_random.py",ROOT/"benchmarks/plan_returns/filter_games.py")}
    path = folder/"model.npz"
    plies = fit(selected["train"],path)
    save(folder/"seal.json",dict(plies=plies,modelSha256=sha(path),sources=pins))
    qualify(weights(path))
    with ProcessPoolExecutor(4) as pool:
        reviews = list(pool.map(evaluate,[(r,path,p["floorMixture"]) for r in selected["validation"]]))
    save(folder/"validation.json",reviews)
    means = np.array([np.array(r["sums"])/r["counts"]["decisions"] for r in reviews if r["counts"]["decisions"]])
    assert len(means)>0
    deltas = means[:,0] - means[:,1]
    rng = np.random.default_rng(p["bootstrapSeed"])
    boot = deltas[rng.integers(len(deltas),size=(10000,len(deltas)))].mean(1)
    counts = sum((Counter(r["counts"]) for r in reviews),Counter())
    gains = deltas.mean(0)
    gate = bool(gains[0]>=.02 and gains[1]>0)
    save(folder/"review.json",dict(fitPlies=plies,validationGames=len(reviews),evaluableGames=len(means),
         metrics=["hiddenNLL","legalActionKingLossBrier","meanPredictedRisk"],control=means[:,0].mean(0).tolist(),
         recurrent=means[:,1].mean(0).tolist(),gain=gains.tolist(),paired95=np.quantile(boot,[.025,.975],axis=0).tolist(),
         counts=dict(counts),gate=gate))
    assert sha(path) == read(folder/"seal.json")["modelSha256"]
    print("Filter validation",read(folder/"review.json"),flush=True)


if __name__ == "__main__":
    with compute_slot("fit and assess private move posterior"):
        main()
