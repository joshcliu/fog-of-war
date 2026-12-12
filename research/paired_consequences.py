"""Private estimates of slider attacks revealed when a friendly piece moves away."""
from dataclasses import dataclass
from functools import lru_cache

import chess
import numpy as np

from research.future_search_value import features


@lru_cache(maxsize=4096)
def line_through(target, origin):
    """Squares up to the origin and the continuation beyond it, nearest first."""
    dx = chess.square_file(origin) - chess.square_file(target)
    dy = chess.square_rank(origin) - chess.square_rank(target)
    if not (dx or dy) or (dx and dy and abs(dx) != abs(dy)):
        return (), ()
    sx, sy = int(np.sign(dx)), int(np.sign(dy))
    x, y = chess.square_file(target) + sx, chess.square_rank(target) + sy
    squares = []
    while 0 <= x < 8 and 0 <= y < 8:
        squares.append(chess.square(x, y))
        x, y = x + sx, y + sy
    steps = max(abs(dx), abs(dy))
    return tuple(squares[:steps-1]), tuple(squares[steps:])


@dataclass
class Ray:
    target: int
    certain: bool
    x: list


class PrivateLines:
    def __init__(self, views, white):
        self.views, self.white = views, white
        self.last = views[-1]
        self.own_heavy = [i for i, ch in enumerate(self.last) if ch in ("KQR" if white else "kqr")]
        self.seen = []
        for square in range(64):
            self.seen.append(next(((i, v[square]) for i, v in enumerate(reversed(views))
                                   if v[square] != "?"), (len(views), "?")))

    def rays(self, action):
        move = chess.Move.from_uci(action)
        a, b = move.from_square, move.to_square
        original = self.last[a]
        assert original.isalpha() and original.isupper() == self.white
        if self.last[b].lower() == "k":
            return []
        after = list(self.last)
        after[a], after[b] = "-", original
        if original.lower() == "p" and a%8 != b%8 and self.last[b] == "-":
            after[b + (-8 if self.white else 8)] = "-"
        moved = {a}
        if original.lower() == "k" and abs(b-a) == 2:
            rook, to = (a+3, a+1) if b>a else (a-4, a-1)
            after[rook], after[to] = "-", after[rook]
            moved.add(rook)
        result = []
        for t in self.own_heavy:
            if t in moved:
                continue
            before, beyond = line_through(t, a)
            if not beyond or any(after[s] not in "-?" for s in before):
                continue
            diagonal = t%8 != a%8 and t//8 != a//8
            attackers = ("bq" if diagonal else "rq")
            attackers = attackers if self.white else attackers.upper()
            unknown_before = sum(after[s] == "?" for s in before)
            unknown = []
            visible_slider = False
            for square in beyond:
                symbol = after[square]
                if symbol == "?":
                    unknown.append(square)
                elif symbol != "-":
                    visible_slider = symbol in attackers
                    break
            if not unknown and not visible_slider:
                continue
            evidence = [self.seen[s] for s in unknown]
            strength = [1/(1+age/4) for age, ch in evidence if ch in attackers]
            blocked = [1/(1+age/4) for age, ch in evidence if ch.isalpha() and ch not in attackers]
            role = self.last[t].lower()
            x = [float(role == ch) for ch in "krq"] + [
                float(diagonal), float(visible_slider), unknown_before/6, len(before)/6,
                len(unknown)/6, len(beyond)/7, len(self.views)/150, self.last.count("?")/64,
                max(strength, default=0.), sum(strength), max(blocked, default=0.),
                sum(ch == "?" for _, ch in evidence)/6,
                sum(ch == "-" and age <= 4 for age, ch in evidence)/6,
                self.last.count(attackers[0])/2, self.last.count(attackers[1]),
                (chess.square_rank(t) if self.white else 7-chess.square_rank(t))/7,
            ]
            result.append(Ray(t, visible_slider and not unknown and not unknown_before, x))
        return result


class LineModel:
    def __init__(self, state):
        self.mean = np.array(state["mean"])
        self.scale = np.array(state["scale"])
        self.weight = np.array(state["weight"])
        self.intercept = state["intercept"]

    def probability(self, ray):
        if ray.certain:
            return 1.
        logit = ((np.asarray(ray.x)-self.mean)/self.scale) @ self.weight + self.intercept
        return float(1 / (1+np.exp(-np.clip(logit,-35,35))))

    def action(self, private, action):
        base = features(private.views, private.white, action)
        mass = np.zeros(3)
        for ray in private.rays(action):
            mass["krq".index(private.last[ray.target].lower())] += self.probability(ray)
        return np.concatenate((base, mass))


class ConsequencePolicy:
    """Score a menu with a shared pairwise estimate for both hidden-world variants."""
    def __init__(self, artifact):
        self.line = LineModel(artifact["line"])
        self.heads = {key:np.array(v) for key,v in artifact["heads"].items()}
        self.minimum = artifact["switchMargin"]

    def choose(self, views, white, native, alternatives):
        menu = [native, *(a for a in alternatives if a != native)]
        private = PrivateLines(views, white)
        x = np.stack([self.line.action(private, a) for a in menu])
        scores = {k:(x[:,:len(w)]-x[0,:len(w)]) @ w for k,w in self.heads.items()}
        scores["paired"] = (scores["terminalRays"]+scores["futureRays"])/2
        decisions = {}
        for k,v in scores.items():
            i = int(np.argmax(v))
            decisions[k] = menu[i] if v[i] >= self.minimum else native
        return decisions, {k:v.tolist() for k,v in scores.items()}
