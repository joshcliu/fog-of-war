"""A four-move option keyed by Black's observations and its own played moves."""
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.private_openings.policy import history_key
from uniform_random import ObservationTracker
import chess


class Repertoire:
    def __init__(self, path, seed):
        self.book=json.loads(Path(path).read_text())
        self.rng=random.Random(f"rc1-leader-black/{seed}")
        self.tracker=ObservationTracker(False)
        self.views=[]
        self.moves=[]

    def commit(self, views, native, source):
        if len(self.moves)>=4:
            return native, {}
        for view in views:
            self.views.append(view)
            self.tracker.observe(view)
        key=history_key("black",self.views,self.moves)
        if key is None:
            raise RuntimeError("Invalid opening observation sequence")
        weights=self.book.get(key)
        chosen=native
        legal={move.uci() for move in self.tracker.legal_moves()}
        invalid=bool(weights and not weights.keys() <= legal)
        if weights and source=="search" and not invalid:
            chosen=self.rng.choices(list(weights),list(weights.values()),k=1)[0]
        if chosen not in legal:
            raise RuntimeError("Private tracker disagrees with the committed move")
        self.tracker.record_move(chess.Move.from_uci(chosen))
        self.moves.append(chosen)
        return chosen,dict(bookKey=key,bookHit=bool(weights),bookInvalid=invalid,bookNative=native,
                           bookChanged=chosen!=native)
