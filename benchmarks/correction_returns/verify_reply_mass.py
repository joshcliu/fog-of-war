"""Cross-check the frozen opponent's action mass with a float64 reference."""
import math
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.concealed_review import capture_origins
from benchmarks.correction_returns.defender_reply_mass import PLAN
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent


class ReferenceDistribution:
    def __init__(self, weights):
        self.weights = {k:v.astype(np.float64) for k,v in weights.items()}

    def __call__(self, features):
        return dict(zip(features["legal"],reference(features,self.weights)))


def main():
    with compute_slot("independent float64 defender reply verification"):
        plan = read(PLAN)
        out = ROOT/plan["output"]
        selected = {r["id"]:r for r in read(out/"selection.json")}
        actor = RolloutOpponent(ROOT/plan["model"])
        actor.prior = ReferenceDistribution(actor.prior.weights)
        losses = [[],[]]
        max_error = 0.
        for trial in read(out/"trials.json"):
            entry = selected[trial["id"]]
            path = ROOT/entry["path"]
            assert sha(path) == entry["sha256"]
            replay = read(path)
            turns = {r["ply"]:r for r in trial["rows"]}
            board = FowBoard()
            for i, frame in enumerate(replay["frames"][:-1]):
                if i in turns:
                    row = turns[i]
                    legal = fow_moves(board)
                    seat = board.turn
                    fatal = set()
                    for m in legal:
                        board.push(m)
                        if capture_origins(board,board.turn):
                            fatal.add(m.uci())
                        board.pop()
                    assert len(fatal)==row["fatal"]
                    probs = actor.probabilities(frame["white" if seat else "black"],
                                                [m.uci() for m in legal],seat,i)
                    mass = math.fsum(probs[m] for m in fatal)
                    max_error = max(max_error,abs(mass-row["mass"]))
                    fraction = len(fatal)/len(legal)
                    logit = lambda p: math.log(p) - math.log1p(-p)
                    adjusted = 1/(1+math.exp(-logit(row["base"])-0.5*(logit(mass)-logit(fraction))))
                    assert abs(adjusted-row["corrected"]) < 2e-5
                    label = replay["frames"][i+1]["move"] in fatal
                    assert label == row["actual"]
                    for j,pred in enumerate((row["base"],adjusted)):
                        losses[j].append((pred-label)**2)
                board.push_uci(replay["frames"][i+1]["move"])
        result = read(out/"score.json")
        brier = [math.fsum(v)/len(v) for v in losses]
        assert len(losses[0]) == result["escapable"] and max_error < 2e-5
        assert max(abs(a-b) for a,b in zip(brier,result["brier"])) < 2e-6
        save(out/"audit.json",dict(verified=len(losses[0]),brier=brier,maximumMassError=max_error,
                                   implementationSha256=sha(Path(__file__)),scoresSha256=sha(out/"score.json")))
        print("Verified", len(losses[0]), "predictions. Maximum mass error",max_error)


if __name__ == "__main__":
    main()
