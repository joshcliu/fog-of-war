"""Measure which native sampled threats were available when each frozen learner chose a move."""
import json
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.apprentice_fit import Dataset
from benchmarks.submission_composition.study import read, save, sha
from research.search_apprentice import Apprentice

PLAN = ROOT / "benchmarks/plans/private-search-apprentice-2026-11-16-v1.json"


@torch.inference_mode()
def review_model(model, data):
    counts = Counter()
    for start in range(0, len(data.game), 64):
        ids = np.arange(start, min(start + 64, len(data.game)))
        inputs, mask, sampled, actual, label, eligible, _, ply = data.batch(ids)
        pi, risk, _ = model(*inputs)
        scores = model.played(pi, risk, mask)
        for i in torch.where(eligible & (ply >= 8))[0].tolist():
            n = int(mask[i].sum())
            chosen = int(scores[i].argmax())
            truth = actual[i, :n].bool()
            known = sampled[i, :n]
            counts["turns"] += 1
            counts["deployedExposed"] += int(truth[chosen])
            counts["policyOnlyExposed"] += int(truth[int(pi[i, :n].argmax())])
            counts["nativeExposed"] += int(truth[label[i]])
            counts["noTrulySafeMove"] += int(truth.all())
            if (known < 0).any():
                counts["incompleteGuardMenu"] += 1
                continue
            counts["completeGuardMenus"] += 1
            # Descriptive counterfactual. Use only native sample labels for selection.
            min_risk = known == known.min()
            best = int(scores[i, :n].masked_fill(~min_risk, -torch.inf).argmax())
            counts["sampleFilteredExposed"] += int(truth[best])
            counts["completeMenuDeployedExposed"] += int(truth[chosen])
            if truth[chosen]:
                counts["sampleDetectedActualThreat"] += int(known[chosen] > 0)
                counts["sampleOfferedLowerRiskMove"] += int(known[chosen] > known.min())
                counts["trulySafeAlternativeInTop3"] += int((~truth[scores[i, :n].argsort(descending=True, stable=True)[:3]]).any())
    return dict(counts)


def main():
    cfg = read(PLAN)
    data_dir = ROOT / cfg["dataOutput"]
    fit = ROOT / cfg["fitOutput"]
    frozen = read(fit / "review.json")
    test = data_dir / "test.npz"
    assert sha(test) == read(data_dir / "review.json")["splits"]["test"]["sha256"]
    data = Dataset(test, "cpu")
    torch.set_num_threads(1)
    results = {}
    for arm, expected in frozen["checkpointHashes"].items():
        model = Apprentice().eval()
        path = fit / (arm + ".pt")
        assert sha(path) == expected
        model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
        item = review_model(model, data)
        recorded = frozen["metrics"]["test"][arm]["postopening"]
        assert item["turns"] == recorded["n"]
        assert item["nativeExposed"] == round(recorded["teacherExposure"] * item["turns"])
        assert abs(item["deployedExposed"] - recorded["chosenExposure"] * item["turns"]) <= 1
        results[arm] = item
    out = ROOT / "results/local-apprentice-exposure-review-2026-11-16-v1"
    out.mkdir(exist_ok=False)
    save(out / "review.json", {"analystOnly": True, "testSha256": sha(test), "modelHashes": frozen["checkpointHashes"], "arms": results})
    print(json.dumps(results))


if __name__ == "__main__":
    with compute_slot("review native threat evidence on frozen apprentice choices"):
        main()
