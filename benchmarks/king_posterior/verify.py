"""Replay the playing module on archived private wire inputs and independently score its mass."""
from collections import Counter
from hashlib import sha256
import json
from math import isclose
from statistics import mean
from pathlib import Path
import sys

from referee import FowBoard, observation
from benchmarks.king_posterior import runtime
from benchmarks.king_posterior.build import FORECAST, RATES
from benchmarks.submission_composition.study import ROOT, read, sha


class PassRecorder:
    def equilibrium_pass_reach_weighted(self, ids, white, values):
        self.values = list(values)


def verify():
    out = ROOT / FORECAST
    plan = read(ROOT / "benchmarks/plans" / (out.name+".json"))
    sealed = read(out / "sealed.json")
    model = read(out / "model.json")
    assert read(out/"review.json")["passed"] and sha(out/"model.json") == sealed["model"]
    rates = read(ROOT / RATES)["rates"]
    fits = {g["group"] for g in plan["games"] if g["split"]=="fit"}
    averages, count, multi, missing = [], 0, 0, 0
    overrides = Counter()
    for i, game in enumerate(plan["games"]):
        if game["split"] != "test":
            continue
        assert game["group"] not in fits
        directory = out / f"game-{i:03d}"
        assert sha(directory/"predictions.json") == sealed["predictions"][str(i)]
        expected = {r["ply"]:r for r in read(directory/"predictions.json")}
        folder = ROOT / game["source"]
        replay = read(folder/"replay.json")
        rows = {r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
        side = game["color"]
        white = side=="white"
        state = runtime.Instrument(white,model,rates)
        truth = FowBoard()
        recorder = PassRecorder()
        scores = []
        for event in replay["protocol"]["events"]:
            if event["direction"]!="input" or event["side"]!=side or len(event["text"])!=64:
                continue
            ply, view = event["ply"], event["text"]
            state.begin()
            state.observe(view)
            if ply:
                truth.push_uci(replay["frames"][ply]["move"])
            assert observation(truth,white) == view
            if ply not in expected:
                continue
            roots = [FowBoard(f) for f in rows[ply]["roots"]]
            weights = state.roots(roots,white)
            ones = [1.] * len(roots)
            if weights is not None:
                weights.apply(recorder, range(len(roots)), white)
                mass = list(recorder.values)
                # Both passes must see the same unmodified gadget and world order.
                gadget = [0.25+(j%4)/4 for j in range(len(roots))]
                wanted = [a*b for a,b in zip(mass,gadget,strict=True)]
                for repeat in range(2):
                    weights.apply(recorder, range(len(roots)), white, gadget)
                    assert recorder.values == wanted
                assert state.stats["weightedPasses"] == 3
                multi += 1
            else:
                mass = ones
            assert isclose(sum(mass),len(roots)) and not state.exhausted
            predicted, raw = Counter(), Counter()
            for board,w in zip(roots,mass,strict=True):
                square = board.king(not white)
                predicted[square] += w/len(roots)
                raw[square] += 1./len(roots)
            reference = expected[ply]["distributions"]["learned"]
            assert predicted.keys() == {int(k) for k in reference}
            assert all(isclose(p,reference[str(s)],rel_tol=1e-10,abs_tol=1e-12) for s,p in predicted.items())
            actual = truth.king(not white)
            missing += actual not in raw
            def loss(q):
                return sum((q.get(s,0.)-float(s==actual))**2 for s in range(64))
            scores.append([loss(raw),loss(predicted)])
            count += 1
        assert len(scores)==len(expected) and scores
        averages.append([mean(z) for z in zip(*scores)])
    raw, learned = map(mean,zip(*averages))
    result = read(out/"review.json")["all"]["means"]
    assert isclose(raw,result["raw"]) and isclose(learned,result["learned"])
    return dict(games=len(averages),decisions=count,nonuniform=multi,missingTruth=missing,
                rawBrier=raw,playingModuleBrier=learned,model=sealed["model"])
