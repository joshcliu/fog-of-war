"""Private move inference with seven marginal classes per square, in the player's orientation.

A step represents one opposing move exactly in its edited squares. Between steps
the joint distribution is projected onto its square marginals. Returned risks
therefore approximate correlations between lines of attack.
"""
import numpy as np

from research.full_menu_player import private_view
from research.private_action_returns import SQUARES, THREATS

# Canonical view tokens are ?,-,PNBRQK,pnbrqk. Marginal classes are no enemy,pnbrqk.
KNOWN = np.array([-1, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6], dtype=int)


def square(name):
    return ord(name[0]) - ord("a") + 8 * (int(name[1]) - 1)


def phase(ply):
    return int(ply >= 16) + int(ply >= 40) + int(ply >= 80)


def motions():
    import chess
    rows = []
    for start in range(64):
        for end in range(64):
            x, y = end % 8 - start % 8, end // 8 - start // 8
            if not (x or y):
                continue
            diagonal = abs(x) == abs(y)
            straight = x == 0 or y == 0
            roles = []
            if max(abs(x), abs(y)) == 1:
                roles.append(6)
            if sorted((abs(x), abs(y))) == [1, 2]:
                roles.append(2)
            if diagonal:
                roles.extend((3, 5))
            if straight:
                roles.extend((4, 5))
            pawn = start // 8 in range(1, 7) and (
                y == -1 and abs(x) <= 1 or y == -2 and x == 0 and start // 8 == 6)
            if pawn:
                roles.append(1)
            castle = start == 60 and end in (58, 62)
            if castle:
                roles.append(6)
            for role in roles:
                special_castle = castle and role == 6
                path = list(chess.SquareSet(chess.between(start, end)))
                extras = (64, 64)
                if special_castle:
                    extras = (56, 59) if end == 58 else (63, 61)
                    if end == 58:
                        path.append(57)
                arrivals = (2, 3, 4, 5) if role == 1 and end // 8 == 0 else (role,)
                for arrive in arrivals:
                    modes = ["quiet" if x == 0 else "capture"] if role == 1 else ["castle" if special_castle else "any"]
                    if role == 1 and abs(x) == 1 and start // 8 == 3:
                        modes.append("ep")
                    for mode in modes:
                        rows.append((start, end, role, arrive, mode, path, extras))
    return rows


class Geometry:
    def __init__(self):
        rows = motions()
        self.start, self.end, self.role, self.arrive = (np.array([r[k] for r in rows]) for k in range(4))
        self.mode = np.array([r[4] for r in rows])
        self.quiet = self.mode == "quiet"
        self.pawn_capture = self.mode == "capture"
        self.ep = self.mode == "ep"
        self.castle = self.mode == "castle"
        self.promotion = self.role != self.arrive
        self.path = np.array([r[5] + [64] * (7 - len(r[5])) for r in rows])
        extras = np.array([r[6] for r in rows])
        self.edits = np.column_stack((self.start, self.end, extras))
        self.values = np.column_stack((np.zeros(len(rows), dtype=int), self.arrive,
                                     np.zeros(len(rows), dtype=int), np.full(len(rows), 4)))
        self.active = self.edits != 64


GEOMETRY = Geometry()


def condition(mass, view):
    known = KNOWN[view]
    visible = known >= 0
    mass[visible] = np.eye(7)[known[visible]]
    return mass


class MoveFilter:
    def __init__(self, white, learned, recurrent=True, floor=.002):
        self.white = white
        self.learned = learned
        self.recurrent = recurrent
        self.floor = floor
        self.previous = None
        self.ply = -1
        self.ep_victim = -1
        self.own_destination = -1
        self.own_ep_victim = -1
        self.fallbacks = 0
        self.opponent_steps = 0

    def record_move(self, move):
        flip = 0 if self.white else 56
        start, end = move.from_square ^ flip, move.to_square ^ flip
        pawn = self.previous[start] == 2
        self.ep_victim = end if pawn and end - start == 16 else -1
        self.own_ep_victim = end - 8 if pawn and start % 8 != end % 8 and self.previous[end] == 1 else -1
        self.own_destination = end

    def observe(self, text):
        self.ply += 1
        view = private_view(text, self.white)
        prior = self.learned["occupancy"][phase(self.ply)]
        opposing_move = self.ply > 0 and ((self.ply % 2 == 0) == self.white)
        if not self.recurrent:
            self.mass = condition(prior.copy(), view)
        elif self.ply == 0:
            # The protocol starts from ordinary chess. Enemy starts on ranks 7 and 8.
            self.mass = np.zeros((64, 7))
            self.mass[:, 0] = 1.
            self.mass[48:56] = np.eye(7)[1]
            self.mass[56:] = np.eye(7)[[4, 2, 3, 5, 6, 3, 2, 4]]
            self.mass = condition(self.mass, view)
        elif opposing_move:
            self.opponent_steps += 1
            self.mass = self.advance(view, prior)
        else:
            if self.own_destination < 0:
                raise ValueError("Private stream omitted an own action")
            self.mass[self.own_destination] = np.eye(7)[0]
            if self.own_ep_victim >= 0:
                self.mass[self.own_ep_victim] = np.eye(7)[0]
            self.mass = condition(self.mass, view)
            self.own_destination = -1
        self.previous = view

    def advance(self, view, prior):
        g = GEOMETRY
        last = self.previous
        own = (last >= 2) & (last <= 7)
        disappeared = np.flatnonzero(own & ~((view >= 2) & (view <= 7)))
        if len(disappeared) > 1:
            raise ValueError("Several own pieces disappeared during one opponent move")
        # Support smoothing applies only to previously hidden squares. It makes
        # the approximation explicit when a correlated sequence fell out of support.
        mass = condition(self.mass * (1. - self.floor) + self.floor * prior, last)
        empty = mass[:, 0] * ~own
        weights = self.learned["rate"][phase(self.ply - 1)] * mass[g.start, g.role] * mass[g.end, 0]
        weights *= np.append(empty, 1.)[g.path].prod(1)
        weights[g.quiet | g.castle] *= ~own[g.end[g.quiet | g.castle]]
        weights[g.pawn_capture] *= own[g.end[g.pawn_capture]]
        weights[g.ep] *= ((g.end[g.ep] + 8 == self.ep_victim) & ~own[g.end[g.ep]])
        weights[g.castle] *= mass[g.edits[g.castle, 2], 4]
        if len(disappeared):
            victim = disappeared[0]
            weights *= np.where(g.ep, g.end + 8 == victim, g.end == victim)
        else:
            weights *= ~own[g.end] & ~g.ep

        # The likelihood of unchanged observed squares cancels across hypotheses.
        # Enforce zero-likelihood sightings separately before dividing by baseline.
        known = KNOWN[view]
        active = known >= 0
        prior_likelihood = np.ones(65)
        sq = np.flatnonzero(active)
        prior_likelihood[sq] = mass[sq, known[sq]]
        impossible = prior_likelihood == 0
        targets = np.append(known, -1)[g.edits]
        weights *= ~((targets >= 0) & (targets != g.values) & g.active).any(1)
        weights *= (impossible[g.edits] & g.active).sum(1) == impossible.sum()
        divisor = np.where(prior_likelihood > 0, prior_likelihood, 1.)
        weights /= divisor[g.edits].prod(1)
        total = weights.sum()
        if total > 0 and np.isfinite(total):
            weights /= total
            kept = np.broadcast_to(weights[:, None], g.edits.shape)[g.active]
            edit_mass = np.bincount((g.edits * 7 + g.values)[g.active], weights=kept,
                                    minlength=64 * 7).reshape(64, 7)
            result = mass * np.maximum(0., 1. - edit_mass.sum(1, keepdims=True)) + edit_mass
        else:
            self.fallbacks += 1
            result = prior.copy()
        if len(disappeared):
            victim = disappeared[0]
            if view[victim] == 0 and victim != self.ep_victim:
                result[victim, 0] = 0.
                if result[victim].sum() == 0.:
                    result[victim, 1:] = prior[victim, 1:]
        result /= result.sum(1, keepdims=True)
        if not np.isfinite(result).all():
            raise ValueError("Nonfinite private posterior")
        return condition(result, view)

    def risk(self, moves):
        """Probability of an immediate king capture under projected square marginals."""
        flip = 0 if self.white else 56
        start = np.array([m.from_square ^ flip for m in moves])
        end = np.array([m.to_square ^ flip for m in moves])
        own = (self.previous >= 2) & (self.previous <= 7)
        king, = np.flatnonzero(self.previous == 7)
        targets = np.where(start == king, end, king)
        n = len(moves)
        # Per move each square is empty or blocks; enemy role probabilities are
        # independent across squares. The sixteen lines share no squares.
        empty = np.broadcast_to(np.append(self.mass[:, 0] * ~own, 1.), (n, 65)).copy()
        removed = np.zeros((n, 65), dtype=bool)
        idx = np.arange(n)
        empty[idx, start] = 1.
        empty[idx, end] = 0.
        removed[idx, end] = True
        castle = (start == king) & (np.abs(end - start) == 2)
        empty[idx[castle], np.where(end[castle] > start[castle], 7, 0)] = 1.
        empty[idx[castle], np.where(end[castle] > start[castle], 5, 3)] = 0.
        ep = (self.previous[start] == 2) & (start % 8 != end % 8) & (self.previous[end] == 1)
        empty[idx[ep], end[ep] - 8] = 1.
        removed[idx[ep], end[ep] - 8] = True
        cells = SQUARES[targets]
        clear = empty[idx[:, None, None], cells]
        reach = np.concatenate((np.ones_like(clear[:, :, :1]), np.cumprod(clear[:, :, :-1], axis=2)), axis=2)
        probs = np.zeros_like(clear)
        for role in range(1, 7):
            eligible = ((THREATS[targets] >> (role + 7)) & 1).astype(bool)
            probs += eligible * np.append(self.mass[:, role], 0.)[cells]
        probs *= ~removed[idx[:, None, None], cells]
        line_hits = np.clip((reach * probs).sum(2), 0., 1.)
        return 1. - np.prod(1. - line_hits, axis=1)
