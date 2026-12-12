"""Predict the consequence of an enemy reply from the player's side of the fog."""
from collections import Counter, defaultdict, deque
from functools import lru_cache
import numpy as np
import chess

WORTH = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9, "k": 0}
LOSS = np.array([0, 0, 1, 3, 5, 9], dtype=float)
ROLE = {p: i for i, pieces in enumerate(("p", "nb", "r", "q", "k")) for p in pieces}


def event(after_own, after_reply, white):
    own = "PNBRQK" if white else "pnbrqk"
    if after_own == after_reply:
        return 0
    for index, piece in enumerate(own):
        if after_reply.count(piece) < after_own.count(piece):
            if piece.lower() == "k":
                raise ValueError("available nonterminal opponent reply captured the actor king")
            return (2, 3, 3, 4, 5)[index]
    return 1


@lru_cache(maxsize=2048)
def known_board(view):
    board = chess.BaseBoard.empty()
    for square, piece in enumerate(view):
        if piece.isalpha():
            board.set_piece_at(square, chess.Piece.from_symbol(piece))
    return board


def context(view, action, white, ply, recent_losses):
    """The attack features treat unseen intervening squares as empty."""
    move = chess.Move.from_uci(action)
    origin, dest = move.from_square, move.to_square
    role = view[origin].lower()
    assert role in ROLE and view[origin].isupper() == white and view[dest] != "?"
    board = known_board(view)
    prior = int(white)
    capture = view[dest].isalpha() and view[dest].isupper() != white
    ep = role == "p" and (origin % 8 != dest % 8) and view[dest] == "-"
    occupied = (board.occupied & ~chess.BB_SQUARES[origin]) | chess.BB_SQUARES[dest]
    if ep:
        occupied &= ~chess.BB_SQUARES[dest + (-8 if white else 8)]
    # A move may remove a known attacker. Test the moved piece and the other
    # men under the same projected blockers. Castling also relocates the rook.
    our_men = board.occupied_co[prior] & ~chess.BB_SQUARES[origin]
    if role == "k" and abs(origin - dest) == 2:
        a, b = (origin + 3, origin + 1) if dest > origin else (origin - 4, origin - 1)
        occupied = (occupied & ~chess.BB_SQUARES[a]) | chess.BB_SQUARES[b]
        our_men &= ~chess.BB_SQUARES[a]
    attackers = board.occupied_co[int(not white)] & occupied & ~chess.BB_SQUARES[dest]
    def exposed(square):
        return bool(board.attackers_mask(not white, square, occupied) & attackers)
    maximum = 0
    for s in chess.scan_forward(our_men):
        if exposed(s):
            maximum = max(maximum, WORTH[view[s].lower()])
    if role == "k" and abs(origin - dest) == 2 and exposed(b):
        maximum = max(maximum, 5)
    target_risk = exposed(dest)
    phase = min(ply // 32, 3)
    history = min(recent_losses, 2)
    return (phase, history, ROLE[role], int(capture or ep), int(target_risk),
            int(maximum >= 3) + int(maximum >= 5))


def keys(state):
    return ((), state[:2], state[:5], state)


def normalized(v):
    return v / v.sum(axis=-1, keepdims=True)


class ReplyMixture:
    def __init__(self, heads, pooled, specialized):
        self.heads = heads
        self.pooled = pooled
        self.specialized = specialized
        self.cache = {}

    @classmethod
    def fit(cls, games):
        heads = sorted({g["defender"] for g in games})
        total = defaultdict(Counter)
        counts = {t: defaultdict(Counter) for t in heads}
        for g in games:
            style = counts[g["defender"]]
            for state, y in g["events"]:
                for k in keys(state):
                    total[k][y] += 1
                    style[k][y] += 1
        def array(counter):
            return np.array([counter[i] for i in range(len(LOSS))], dtype=float)
        pooled = {k: array(c) for k, c in total.items()}
        specialized = {k: np.stack([array(counts[t][k]) for t in heads]) for k in pooled}
        return cls(heads, pooled, specialized)

    def forecasts(self, state):
        state = tuple(state)
        if state in self.cache:
            return self.cache[state]
        pooled = np.full(len(LOSS), 1 / len(LOSS))
        ratio = np.ones((len(self.heads), len(LOSS)))
        probs = normalized(ratio)
        for k in keys(state):
            if k not in self.pooled:
                continue
            pooled = normalized(self.pooled[k] + (32 * pooled if k else 1.))
            probs = normalized(self.specialized[k] + 64 * normalized(ratio * pooled))
            ratio = probs / pooled
        self.cache[state] = pooled, probs, probs.mean(axis=0)
        return self.cache[state]

    def start(self):
        return np.full(len(self.heads), 1 / len(self.heads))

    def predict(self, state, prior):
        _, heads, _ = self.forecasts(state)
        return prior @ heads

    def update(self, state, y, prior):
        return normalized(prior * np.sqrt(self.forecasts(state)[1][:, y]))

    def artifact(self):
        rows = []
        for k in sorted(self.pooled):
            rows.append([list(k), self.pooled[k].astype(int).tolist(),
                         self.specialized[k].astype(int).tolist()])
        return {"heads": self.heads, "rows": rows}

    @classmethod
    def load(cls, data):
        total, spec = {}, {}
        for key, counts, styles in data["rows"]:
            total[tuple(key)] = np.array(counts, dtype=float)
            spec[tuple(key)] = np.array(styles, dtype=float)
        return cls(data["heads"], total, spec)
