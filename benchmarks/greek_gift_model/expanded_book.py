"""Opening advice keyed by a player's private observations and accepted moves."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import random
import sqlite3

from benchmarks.greek_gift_model.both_color_book import is_capture_or_promotion
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.public_policy.private_stream import Stream


def view_key(side, turn, features):
    return f"{side}/{turn}/{features['view']}/{features['rights']}/{features['ep']}"


def formation_key(side, turn, view):
    ours = "PNBRQK" if side == "white" else "pnbrqk"
    return f"{side}/{turn}/" + "".join(piece if piece in ours else "-" for piece in view)


def event_key(side, events):
    history = sha256(side.encode("ascii"))
    for event in events:
        if len(event) == 64:
            history.update(b"v" + event.encode("ascii"))
        else:
            history.update(b"m" + event.encode("ascii") + b"|")
    return history.hexdigest()


def advice(model, side, turn, key, features, forbidden=()):
    legal = set(features["legal"])
    allowed = legal.difference(forbidden) or legal
    formation = formation_key(side, turn, features["view"])
    state = view_key(side, turn, features)
    levels = [("original", key)]
    for level, k in (("history", key), ("view", state), ("formation", formation), ("turn", f"{side}/{turn}")):
        levels.extend((actor + "-" + level, k) for actor in ("greek", "field"))
    for level, k in levels:
        entry = model[level].get(k, {})
        choices = {m:n for m,n in entry.items() if m in allowed}
        if choices:
            return level, choices
    return "legal", dict.fromkeys(sorted(allowed), 1)


def choose(rng, weights):
    moves = sorted(weights)
    return rng.choices(moves, [weights[m] for m in moves])[0]


class ExpandedBook:
    def __init__(self, directory, side, seed):
        folder = Path(directory)
        self.model = json.loads((folder / "priors.json").read_bytes())
        self.db = sqlite3.connect((folder / "shallow.sqlite").resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        self.side = side
        self.history = OpeningBook({}, side, seed)
        self.stream = Stream(side)

    def close(self):
        self.db.close()

    def propose(self, views, native, source):
        key = self.history.observe(views)
        turn = self.history.turn
        for view in views:
            features = self.stream.observe(view, 180.)
        if native not in features["legal"]:
            raise ValueError("Native move is absent from the private legal menu")
        if turn <= 3:
            row = self.db.execute("SELECT tier, moves FROM openings WHERE key=?", (bytes.fromhex(key),)).fetchone()
            if row is None:
                raise ValueError(f"Missing exhaustive entry at {self.side} turn {turn}")
            tier, weights = row[0], json.loads(row[1])
        else:
            tier, weights = advice(self.model, self.side, turn, key, features)
        if not set(weights).issubset(features["legal"]):
            raise ValueError("Illegal move in table")
        action = native
        if source != "search" or is_capture_or_promotion(views[-1], native):
            reason = "native-tactic-or-incomplete"
        elif turn > 12 or (turn > 3 and (tier.endswith("-turn") or tier == "legal")):
            reason = "native-low-support"
        else:
            reason = "book"
            action = choose(self.history.random, weights)
        self.history.commit(action)
        self.stream.record(action)
        return action, dict(bookReason=reason, bookTier=tier, bookKey=key, bookNative=native)
