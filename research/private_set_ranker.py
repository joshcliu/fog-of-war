"""Estimate a move's continuation value from an acting player's private history and search worlds."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from math import exp, log2

import chess
import numpy as np
from referee import observation
from uniform_random import ObservationTracker
from research.observation_planner import compatible_boards

PIECE_VALUE = (0, 1, 3, 3, 5, 9, 0)
CONTROL = ("native", "stockfishMean")
BELIEF = ("stockfishStd", "stockfishMin", "kingExposed", "hiddenKingAttack",
          "pieceLostNext", "materialTaken", "enemyKingAttacked", "newSquares", "replyViewEntropy",
          "explainedStockfishVariance", "unexplainedStockfishVariance", "uncertainKingRisk")
HISTORY = ("queriedSightings", "confirmedSightings", "refutedSightings", "lastSeenAttack",
           "lookedThroughOldFog", "forgottenExposure", "rememberedKingDistance",
           "valueWhenRefuting", "riskWhenRefuting")


@dataclass
class PrivateState:
    side: bool
    view: str
    menu: tuple
    ages: tuple
    last: tuple

    @classmethod
    def restore(cls, data):
        views = data["observations"]
        side = data["side"] == "white"
        assert data["side"] in ("white", "black") and views
        assert (len(views) - 1) % 2 == int(not side)
        assert set(data["ownMoves"]) == {str(i) for i in range(int(not side), len(views)-1, 2)}
        tracker = ObservationTracker(side)
        last = ["?"] * 64
        ages = [len(views)] * 64
        for t, view in enumerate(views):
            assert len(view) == 64
            tracker.observe(view)
            for sq, piece in enumerate(view):
                if piece != "?":
                    last[sq] = piece
                    ages[sq] = len(views)-1-t
            if str(t) in data["ownMoves"]:
                move = chess.Move.from_uci(data["ownMoves"][str(t)])
                assert move in tracker.legal_moves()
                tracker.record_move(move)
        menu = tuple(sorted(m.uci() for m in tracker.legal_moves()))
        return cls(side, views[-1], menu, tuple(ages), tuple(last))


def action_features(state, root_fens, actions, native, engine):
    if not actions or len(set(actions)) != len(actions) or not set(actions) <= set(state.menu):
        raise ValueError("Action unavailable in private menu")
    boards, excluded = compatible_boards(root_fens, state.view, state.side, state.menu)
    if not boards:
        return None, dict(roots=0, excluded=excluded)
    actions = sorted(actions)
    moves = [chess.Move.from_uci(a) for a in actions]
    side = state.side
    hidden = [s for s, v in enumerate(state.view) if v == "?"]
    recalled = {s: (state.last[s], exp(-state.ages[s]/12.)) for s in hidden
                if state.last[s].isalpha() and state.last[s].isupper() != side}
    sign = 1 if side else -1
    samples = defaultdict(list)
    for board in boards:
        children = []
        for move in moves:
            child = board.copy(stack=False)
            child.push(move)
            children.append(child)
        evaluations = engine.children(board, moves, children)
        for move, child, white_value in zip(moves, children, evaluations, strict=True):
            king = child.king(side)
            enemy_king = child.king(not side)
            capture_win = enemy_king is None
            attackers = [] if capture_win else child.attackers(not side, king)
            exposed = bool(attackers)
            value = sign * white_value
            after = observation(child, side)
            newly = [s for s in hidden if after[s] != "?"]
            taken = board.piece_type_at(move.to_square)
            if board.is_en_passant(move):
                taken = chess.PAWN
            piece = child.piece_type_at(move.to_square)
            confirmed = 0.
            refuted = 0.
            for s in newly:
                if s in recalled:
                    remembered, weight = recalled[s]
                    # A capture changes what occupies the destination. Compare the
                    # sampled pre-move piece to the remembered piece on that square.
                    previous = board.piece_at(s)
                    if previous and previous.symbol() == remembered:
                        confirmed += weight
                    else:
                        refuted += weight
            remembered_attack = sum(recalled[s][1] for s in attackers if s in recalled
                                    and child.piece_at(s).symbol() == recalled[s][0])
            king_distance = sum(weight * chess.square_distance(move.to_square, s)/7
                                for s,(sym,weight) in recalled.items() if sym.lower()=="k")
            samples[move.uci()].append((value, after, [
                float(exposed), float(any(state.view[s]=="?" for s in attackers)),
                float(not capture_win and child.is_attacked_by(not side,move.to_square))*PIECE_VALUE[piece],
                PIECE_VALUE[taken or 0], float(capture_win or child.is_attacked_by(side,enemy_king)), len(newly)],
                [confirmed+refuted, confirmed, refuted, remembered_attack,
                 sum(min(1.,state.ages[s]/24.) for s in newly),
                 float(exposed)*sum(min(1.,state.ages[s]/24.) for s in attackers if s in hidden),
                 king_distance, value*refuted, float(exposed)*refuted]))
    result = {}
    for a, rows in samples.items():
        vals = np.array([v for v,_,_,_ in rows])
        tactical = np.array([t for _,_,t,_ in rows])
        history = np.array([h for _,_,_,h in rows])
        groups = defaultdict(list)
        for value, after, _, _ in rows:
            groups[after].append(value)
        mass = np.array([len(g)/len(rows) for g in groups.values()])
        conditional = np.array([np.mean(g) for g in groups.values()])
        explained = float(mass @ ((conditional - vals.mean())**2))
        variance = float(np.var(vals))
        risk = float(tactical[:,0].mean())
        features = [float(a==native), float(vals.mean()), float(vals.std()), float(vals.min()),
                    *tactical.mean(axis=0), -sum(p*log2(p) for p in mass), explained,
                    max(0., variance-explained), risk*(1.-risk), *history.mean(axis=0)]
        assert len(features)==len(CONTROL+BELIEF+HISTORY) and np.isfinite(features).all()
        result[a] = dict(zip(CONTROL+BELIEF+HISTORY, map(float,features), strict=True))
    return result, dict(roots=len(boards), excluded=excluded)


def estimate(examples, names):
    """Fit differences within a position, weighting every opening family equally."""
    differences = []
    targets = []
    weights = []
    families = Counter(case["family"] for case in examples)
    for case in examples:
        actions = sorted(case["features"])
        pairs = len(actions)*(len(actions)-1)//2
        for i,a in enumerate(actions):
            for b in actions[i+1:]:
                differences.append([case["features"][a][n]-case["features"][b][n] for n in names])
                targets.append(case["points"][a]-case["points"][b])
                weights.append(1./(len(families)*families[case["family"]]*pairs))
    X = np.asarray(differences)
    w = np.asarray(weights)
    assert np.isclose(w.sum(),1)
    # Each pair could equivalently be entered in both orientations, giving zero mean.
    scale = np.sqrt(w@(X**2))
    scale[scale<1e-8] = 1.
    Z = X/scale
    weighted = np.sqrt(w)
    design = np.vstack([Z*weighted[:,None], np.sqrt(.10)*np.eye(Z.shape[1])])
    target = np.concatenate([weighted*np.asarray(targets), np.zeros(Z.shape[1])])
    coefficients = np.linalg.lstsq(design,target,rcond=None)[0]
    return dict(names=list(names), scale=scale.tolist(), coefficients=coefficients.tolist())


def scores(model, features):
    weights = np.asarray(model["coefficients"])/model["scale"]
    return {move: float(np.array([values[n] for n in model["names"]]) @ weights)
            for move,values in features.items()}
