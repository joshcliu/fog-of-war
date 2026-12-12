"""Compare two and four plies of private-policy rollout on common search worlds."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import hashlib
import json
import os
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.study_v3 import hardware
from benchmarks.exchange_choice.terminal_rules_audit import referee_points
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player, move_features, private_view


def is_other_capture(board, move, last_capture):
    if not board.is_capture(move):
        return False
    square = move.to_square
    if board.is_en_passant(move):
        square += -8 if board.turn else 8
    return square != last_capture


class Position:
    def __init__(self, board, focal, before=None, last_capture=None):
        self.board = board
        self.focal = focal
        self.before = before
        self.last_capture = last_capture
        self.points = referee_points(board, focal)
        self.children = {}
        self.views = {}
        self.policy = None
        self.value = None
        self.other_probability = None

    def view(self, side):
        if side not in self.views:
            self.views[side] = observation(self.board, side)
        return self.views[side]

    def after(self, move):
        if move not in self.children:
            side = self.board.turn
            prior = self.view(not side)
            last_capture = move.to_square if self.board.is_capture(move) else None
            board = self.board.copy(stack=False)
            board.push(move)
            self.children[move] = Position(board, self.focal, prior, last_capture)
        return self.children[move]

    def distribution(self, model, ply, policies):
        if self.policy is None:
            side = self.board.turn
            view = self.view(side)
            rights = self.board.castling_rights & self.board.occupied_co[side]
            key = (side, ply, self.before, view, rights)
            if key not in policies:
                tracker = ObservationTracker(side, rights=rights)
                tracker.observe(self.before)
                tracker.observe(view)
                menu = sorted(tracker.legal_moves(), key=chess.Move.uci)
                tokens = private_view(view, side)
                state = model.states(tokens, np.zeros_like(tokens), True, ply)[0]
                flip = 0 if side else 56
                features = move_features(tokens, np.array([m.from_square ^ flip for m in menu]),
                                         np.array([m.to_square ^ flip for m in menu]),
                                         np.array([(m.promotion or 1)-1 for m in menu]))
                logits = model.policy(state, features).astype(float)
                weights = np.exp(logits - logits.max())
                probabilities = weights / weights.sum()
                cdf = np.cumsum(probabilities)
                cdf[-1] = 1.
                policies[key] = menu, probabilities, cdf
            self.policy = policies[key]
            assert set(self.policy[0]) == set(fow_moves(self.board))
        return self.policy

    def leaf(self, model, ply):
        if self.points is not None:
            return self.points
        if self.value is None:
            sides = [self.focal, not self.focal]
            views = np.stack([private_view(self.view(s), s) for s in sides])
            states = model.states(views, np.zeros_like(views), [s == self.board.turn for s in sides], ply)
            own, opponent = model.values(states)
            self.value = (2. + float(own) - float(opponent)) / 4
        return self.value


def forecast(roots, actions, ply, draws, horizon, model):
    start = time.perf_counter()
    focal = ply % 2 == 0
    width = len(roots)
    moves = [chess.Move.from_uci(name) for name in actions]
    positions = []
    for fen, weight in Counter(roots).items():
        pos = Position(FowBoard(fen), focal)
        assert pos.board.turn == focal and set(moves) <= set(fow_moves(pos.board))
        positions.append((pos, weight))
    policies = {}
    values = np.zeros(len(actions))
    other = np.zeros(len(actions))
    receipts = []
    for count, quantiles in enumerate(draws, 1):
        for i, move in enumerate(moves):
            for root, weight in positions:
                pos = root if root.points is not None else root.after(move)
                for step in range(1, horizon):
                    if pos.points is not None:
                        break
                    menu, probabilities, cdf = pos.distribution(model, ply+step, policies)
                    if step == 2:
                        if pos.other_probability is None:
                            pos.other_probability = sum(prob for m, prob in zip(menu, probabilities, strict=True)
                                                        if is_other_capture(pos.board, m, pos.last_capture))
                        other[i] += weight * pos.other_probability
                    picked = menu[np.searchsorted(cdf, quantiles[step-1], side="right")]
                    pos = pos.after(picked)
                values[i] += weight * pos.leaf(model, ply+horizon)
        receipts.append(dict(seconds=time.perf_counter()-start, values=(values/(width*count)).tolist(),
                             followup=(other/(width*count)).tolist() if horizon == 4 else None))
    return receipts


def init(model):
    global PLAYER
    PLAYER = Player(ROOT/model)


def quantify(seed, count):
    rng = random.Random(seed)
    columns = []
    for _ in range(3):
        offset = rng.random()
        column = [(k+offset)/count for k in range(count)]
        rng.shuffle(column)
        columns.append(column)
    return list(zip(*columns, strict=True))


def one(task):
    spec, configuration = task
    trace = ROOT/spec["trace"]
    rows = list(map(json.loads, trace.read_text().splitlines()))
    if "actions" in spec:
        r = next(r for r in rows if r["ply"] == spec["ply"])
        assert r["move"] == spec["actions"][0]
    else:
        eligible = [r for r in rows if 16 <= r["ply"] <= 64 and r.get("source") == "search"
                    and not r.get("error") and r.get("roots")]
        if not eligible:
            return dict(id=spec["id"], status="no eligible turn")
        r = min(eligible, key=lambda x: hashlib.sha256(f"{spec['id']}/{x['ply']}".encode()).digest())
    actions = spec.get("actions", [r["move"]])
    seed = int.from_bytes(hashlib.sha256(spec["id"].encode()).digest()[:8], "big") ^ configuration["seed"]
    draws = quantify(seed, configuration["draws"])
    horizons = ([4] if len(actions) == 1 else ([2, 4] if seed % 2 else [4, 2]))
    scores = {h:forecast(r["roots"], actions, r["ply"], draws, h, PLAYER) for h in horizons}
    return dict(id=spec["id"], status="sealed", ply=r["ply"], roots=len(r["roots"]), actions=actions, scores=scores)


def run(path):
    plan = read(path)
    output = ROOT/plan["output"]
    output.mkdir(exist_ok=False)
    pins = {**plan["hashes"], **plan["remoteHashes"]}
    assert all(sha(ROOT/k) == v for k, v in pins.items())
    placement = hardware(plan)
    cpus = {cpu for lane in placement["lanes"] for cpu in (lane[0], lane[2])}
    os.sched_setaffinity(0, cpus)
    workers = min(len(cpus), plan["workers"])
    save(output/"resources.json", dict(placement=placement, workers=workers, affinity=sorted(cpus),
                                       blas=os.environ.get("OPENBLAS_NUM_THREADS")))
    save(output/"protocol.json", plan)
    with ProcessPoolExecutor(workers, initializer=init, initargs=(plan["model"],)) as pool:
        rows = list(pool.map(one, [(s, plan["method"]) for s in plan["cases"]]))
    save(output/"forecasts.json", rows)
    assert all(sha(ROOT/k) == v for k, v in pins.items())
    save(output/"receipt.json", dict(plan=sha(path), forecasts=sha(output/"forecasts.json"),
                                    statuses=dict(Counter(r["status"] for r in rows)), pins=len(pins)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    with compute_slot("paired private-policy follow-up rollout forecasts"):
        run(parser.parse_args().plan)
