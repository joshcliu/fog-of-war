"""Forecast alternative moves by simulating both players' private observation histories."""
from collections import Counter
from copy import deepcopy
import hashlib
import json
import random
import time

import chess
import numpy as np

from referee import FowBoard, fow_moves, observation, outcome, position_key
from research.apprentice_world_search import advance
from research.joint_history_player import PrivateHistory


def material(board, white):
    return sum(weight*(len(board.pieces(kind, white))-len(board.pieces(kind, not white)))
               for kind, weight in enumerate((1, 3, 3, 5, 9), 1))


def inputs(history, roots):
    private = {k: history[k] for k in ("side", "observations", "ownMoves")}
    key = hashlib.sha256(json.dumps(private, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    rng = random.Random(key+"/history-exchange-v1")
    worlds = rng.sample(list(roots), min(8,len(roots)))
    uniforms = np.array([[rng.random() for _ in range(7)] for _ in range(4)])
    return worlds, uniforms


def private_actor(history):
    actor = PrivateHistory(history["side"] == "white")
    for i, view in enumerate(history["observations"]):
        actor.observe(view)
        if str(i) in history["ownMoves"]:
            actor.record_move(chess.Move.from_uci(history["ownMoves"][str(i)]))
    return actor


def probabilities(engine, queries, history_policy):
    if history_policy:
        scores = engine.evaluate(queries)
        output = []
        for logits, _ in scores:
            odds = np.exp(np.asarray(logits)-max(logits))
            output.append(odds/odds.sum())
        return output
    return [engine.probabilities(actor.tracker.current, actor.white, [m.from_square+64*m.to_square for m in menu])
            for actor, menu in queries]


def forecast(engine, history_policy, history, roots, actions):
    start = time.perf_counter()
    focal = history["side"] == "white"
    actor = private_actor(history)
    worlds, uniforms = inputs(history, roots)
    branches = []
    def abstain(why):
        return dict(move=actions[0], abstained=why, seconds=time.perf_counter()-start)
    if not worlds:
        return abstain("no roots")
    for fen in worlds:
        parent = FowBoard(fen)
        if parent.turn != focal or observation(parent, focal) != actor.tracker.current:
            return abstain("incompatible private view")
        counts = Counter({position_key(parent):1})
        if outcome(parent, counts):
            return abstain("terminal sampled root")
        initial_menu = set(actor.tracker.legal_moves())
        if initial_menu != set(fow_moves(parent)) or any(chess.Move.from_uci(a) not in initial_menu for a in actions):
            return abstain("incompatible private menu")
        other = PrivateHistory(not focal)
        other.tracker.rights = int(parent.clean_castling_rights()) & int(parent.occupied_co[not focal])
        other.observe(observation(parent, not focal))
        for action in actions:
            for path in range(len(uniforms)):
                branch = dict(board=parent.copy(stack=False), heroes={focal:deepcopy(actor), not focal:deepcopy(other)},
                              counts=counts.copy(), value=None, path=path, action=action, initial=material(parent, focal))
                advance(branch, chess.Move.from_uci(action), focal)
                branches.append(branch)
    for step in range(7):
        live = [b for b in branches if b["value"] is None]
        if not live:
            break
        queries = []
        for branch in live:
            board = branch["board"]
            own = branch["heroes"][board.turn]
            menu = sorted(own.tracker.legal_moves(), key=lambda m:(m.from_square, m.to_square, m.promotion or 0))
            if set(menu) != set(fow_moves(board)) or own.tracker.current != observation(board, board.turn):
                raise ValueError("simulated seat's private legal menu or observation disagrees with the referee")
            queries.append((own, menu))
        for br, (_, menu), dist in zip(live, queries, probabilities(engine, queries, history_policy), strict=True):
            u = uniforms[br["path"], step]
            chosen = min(len(dist)-1,int(np.searchsorted(np.cumsum(dist), u, side="right")))
            advance(br, menu[chosen], focal)
    stats = []
    for action in actions:
        group = [b for b in branches if b["action"] == action]
        scores = [(100*(2*b["value"]-1) if b["value"] is not None else material(b["board"],focal)-b["initial"])
                  for b in group]
        stats.append(dict(score=float(np.mean(scores)), ended=sum(b["value"] is not None for b in group), lines=len(group)))
    return dict(move=actions[int(stats[1]["score"]>stats[0]["score"])], abstained=None, estimates=stats,
                worlds=len(worlds), uniqueWorlds=len(set(worlds)), seconds=time.perf_counter()-start)
