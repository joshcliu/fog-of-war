"""Apply the frozen action-danger predictor to the release's private action shortlist."""
import json
import math
from pathlib import Path
import time

from benchmarks.private_danger.predict import Sightings, describe, probability, proposals, select


def decide(model, memory, row):
    moves = proposals(row)
    if len(moves) < 2:
        return None
    guard = row["kingGuard"]
    values = [guard["values"][m] for m in moves]
    raw, predicted = [], []
    for move in moves:
        n, h = guard["counts"][move]
        raw.append(h/n)
        delta = math.log((h+.5)/(n-h+.5))
        predicted.append(probability(model,describe(memory,move,row),delta))
    selected = select(moves,predicted,raw,values)
    return dict(moves=moves, raw=raw, predicted=predicted, selection=moves[selected])


def install(root: Path):
    from benchmarks.misty_catastrophe_shortcircuit import policy
    model = json.loads((root/"private-danger-model.json").read_text())["history"]
    parent = policy.Controller

    class DangerController(parent):
        def __init__(self, side, seed, stage=None, catastrophe_shortcircuit=False):
            super().__init__(side, seed, stage, catastrophe_shortcircuit)
            self.sightings = Sightings(side)

        def accept(self, observations):
            for text in observations:
                self.sightings.accept(text)
            super().accept(observations)
            assert self.sightings.ply == self.history.ply and self.sightings.view == self.history.current

        def play(self, observations, clock, increment, fixed_iterations=None):
            start = time.monotonic()
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if move is None or fixed_iterations is not None or clock <= 0.:
                return move, row
            end = start + min(row["budgetSeconds"],clock) - .010
            snapshot = self.enum.snapshot
            if (time.monotonic() >= end or self.own != move or snapshot is None
                    or self.decision != (snapshot,move.uci()) or self.sightings.ply != row["ply"]
                    or (snapshot.endpoint,snapshot.digest) != (row["endpoint"],row["digest"])):
                return move, row
            note = decide(model,self.sightings,row)
            if note:
                base = move.uci()
                selected = note["selection"]
                note.update(original=base,applied=False)
                if base != selected and time.monotonic() < end:
                    legal = {m.uci():m for m in self.history.legal_moves()}
                    if selected in legal and time.monotonic() < end:
                        move = self.own = legal[selected]
                        self.decision = (snapshot,selected)
                        row["move"] = selected
                        guard = row["kingGuard"]
                        assert guard["output"] == base
                        guard.update(parentOutput=base,output=selected,changed=selected != guard["input"],
                                     reason="private-history action risk")
                        note["applied"] = True
                row["privateDanger"] = note
                row["decisionSeconds"] = time.monotonic()-start
            return move,row

    policy.Controller = DangerController
