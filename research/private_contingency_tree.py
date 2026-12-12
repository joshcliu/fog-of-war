"""Plan over possible boards, sharing future decisions by the player's private history."""
from collections import Counter, defaultdict
from copy import deepcopy
from math import log, sqrt
from random import Random

import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from research.private_action_returns import History


class ActionReturns:
    def __init__(self):
        self.count = Counter()
        self.points = Counter()

    def select(self, shortlist, explore, coefficient):
        tried = [m for m in shortlist if self.count[m]]
        if explore and len(tried) < len(shortlist):
            return next(m for m in shortlist if not self.count[m])
        if not tried:
            return shortlist[0]
        visits = sum(self.count.values())
        def value(move):
            n = self.count[move]
            bonus = coefficient * sqrt(log(1 + visits) / n) if explore else 0
            return self.points[move] / n + bonus
        return max(tried, key=value)


class PrivateTree:
    def __init__(self, encoder, settings):
        self.encoder = encoder
        self.settings = settings
        self.rank_cache = {}

    def ranked_moves(self, actor):
        moves = sorted(actor.tracker.legal_moves(), key=lambda m: m.uci())
        menu = tuple(m.uci() for m in moves)
        key = (actor.tracker.current, actor.ply, actor.white, actor.memory.tobytes(), menu)
        if key not in self.rank_cache:
            options = actor.menu(moves, self.encoder)
            allowed = np.flatnonzero(~options.certain)
            if not len(allowed):
                allowed = np.arange(len(moves))
            order = allowed[np.argsort(-options.prior[allowed], kind="stable")]
            self.rank_cache[key] = tuple(menu[i] for i in order[:self.settings["replyCandidates"]])
        return menu, self.rank_cache[key]

    def trajectory(self, fen, root_history, first, method, nodes, learn, random_seed):
        board = FowBoard(fen)
        side = board.turn
        actor = deepcopy(root_history)
        opponent = History(not side)
        opponent.tracker.rights = int(board.clean_castling_rights() & board.occupied_co[not side])
        opponent.ply = actor.ply - 1
        opponent.observe(observation(board, not side))
        actors = {side:actor, not side:opponent}
        assert observation(board, side) == actor.tracker.current
        repetitions = Counter({position_key(board):1})
        path = ()
        visited = []
        stats = Counter()
        random = Random(random_seed)
        for depth in range(self.settings["horizon"]):
            current = actors[board.turn]
            menu, shortlist = self.ranked_moves(current)
            assert set(menu) == {m.uci() for m in fow_moves(board)}
            if depth == 0:
                choice = first
            elif board.turn != side:
                weights = (.80, .14, .06)[:len(shortlist)]
                choice = random.choices(shortlist, weights, k=1)[0]
            else:
                stats["followups"] += 1
                key = (path, menu)
                node = nodes.get(key)
                if learn and method != "flat" and node is None:
                    node = nodes[key] = ActionReturns()
                if node is None:
                    choice = shortlist[0]
                else:
                    stats["withVisitedAction"] += int(any(node.count[m] for m in shortlist))
                    choice = node.select(shortlist, learn, self.settings["exploration"])
                    visited.append((node, choice))
                stats["differentFromPrior"] += int(choice != shortlist[0])
                if method == "menu":
                    path += (menu,)
            assert choice in menu
            if board.turn == side:
                path += (choice,)
            move = chess.Move.from_uci(choice)
            current.tracker.record_move(move)
            board.push(move)
            repetitions[position_key(board)] += 1
            terminal = outcome(board, repetitions)
            if terminal:
                score = .5 if terminal[0] == "1/2-1/2" else float((terminal[0] == "1-0") == side)
                stats["terminals"] += 1
                break
            for color, history in actors.items():
                history.observe(observation(board, color))
            if method == "observation":
                path += (actor.tracker.current,)
        else:
            features = self.encoder.states(actor.view, actor.memory[:64], board.turn == side, actor.ply)
            score = .5 + .5 * float(self.encoder.values(features)[0])
        stats["plies"] += depth + 1
        if learn:
            for node, move in visited:
                node.count[move] += 1
                node.points[move] += score
        return score, stats

    def evaluate(self, history, actions, train, heldout, schedules):
        results = {}
        for method in self.settings["methods"]:
            scores = {}
            stats = Counter()
            nodes = {}
            for learn, worlds, slots in zip((True, False), (train, heldout), schedules, strict=True):
                for action in actions:
                    returns = []
                    for index, seed in slots:
                        value, tally = self.trajectory(worlds[index], history, action, method, nodes, learn, seed)
                        returns.append(value)
                        stats.update({("train_" if learn else "heldout_") + k:v for k,v in tally.items()})
                    if not learn:
                        scores[action] = float(np.mean(returns))
            results[method] = dict(scores=scores, nodes=len(nodes), stats=dict(stats))
        return results
