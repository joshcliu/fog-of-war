"""Measure what a learned policy does with a new private observation on audited branches."""
from collections import defaultdict
import json
from itertools import combinations
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.branch_iteration.private_event_choices import action, EMPTY, preferences, state, tokens
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.private_event_search import EventPlayer


@torch.inference_mode()
def evaluate(path):
    p = read(path)
    out = ROOT / p["output"]
    parent = read(ROOT / p["expertProtocol"])
    cases = {c["id"]: c for c in parent["cases"].values()}
    rows = read(out / "followup-decisions.json")
    fit = read(out / "fit.json")
    torch.set_num_threads(2)
    report = {}
    for seed in ("primary", "replica"):
        model = EventPlayer(p["hidden"], False)
        ckpt = out / (seed + ".pt")
        assert sha(ckpt) == fit["arms"][seed]["hash"]
        model.load_state_dict(torch.load(ckpt, weights_only=True))
        model.eval()
        histories = {}
        for gid, case in cases.items():
            white = case["side"] == "white"
            hist = read(ROOT / parent["discovery"] / gid / (case["side"] + "-private.json"))
            views = [tokens(v, white) for v in hist["observations"]]
            moves = [EMPTY] + [action(hist["ownMoves"].get(str(i)), white) for i in range(len(views) - 1)]
            histories[gid] = (white, views, moves)
        scores = defaultdict(list)
        likelihoods = {}
        for row in rows:
            gid = row["id"]
            white, prefix, moves = histories[gid]
            after, reply = [tokens(v, white) for v in row["views"]]
            actions = torch.tensor([action(m, white) for m in row["legal"]])
            target = row["legal"].index(row["target"])
            for name, observation in (("updated", reply), ("repeatPriorView", after)):
                h = state(model, prefix + [after, observation], moves + [action(row["move"], white), EMPTY], p["window"])
                logs = preferences(model, h, actions).log_softmax(0).numpy()
                rank = 1 + sorted(range(len(logs)), key=lambda i: (-logs[i], row["legal"][i])).index(target)
                scores[name].append((gid, float(-logs[target]), int(rank == 1), int(rank <= 3)))
                if name == "updated":
                    likelihoods[row["branch"]] = dict(zip(row["legal"], logs.tolist(), strict=True))
        pairs = defaultdict(list)
        groups = defaultdict(list)
        for row in rows:
            groups[row["id"], row["move"], row["defender"]].append(row)
        for matched in groups.values():
            for a, b in combinations(matched, 2):
                x, y = a["target"], b["target"]
                if x == y or a["views"] == b["views"] or x not in b["legal"] or y not in a["legal"]:
                    continue
                pa, pb = likelihoods[a["branch"]], likelihoods[b["branch"]]
                margin = (pa[x] - pa[y]) - (pb[x] - pb[y])
                pairs["all"].append(margin)
                pairs["sameEvent" if a["event"] == b["event"] else "differentEvent"].append(margin)
        metrics = {}
        for name, values in scores.items():
            # Each source game has equal weight despite different numbers of distinct interventions.
            families = defaultdict(list)
            for gid, *metrics_row in values:
                families[gid].append(metrics_row)
            averages = np.mean([np.mean(f, axis=0) for f in families.values()], axis=0)
            metrics[name] = dict(zip(("logLoss", "topOne", "topThree"), averages.tolist(), strict=True))
        matched = {name: dict(pairs=len(values), correct=sum(d > 0 for d in values), ties=sum(d == 0 for d in values))
                   for name, values in pairs.items()}
        report[seed] = dict(observations=len(rows), sourceGames=len({r["id"] for r in rows}),
                            prediction=metrics, pairedAssignment=matched)
    result = dict(diagnosticOnly=True, receipt=sha(out / "followup-decisions.json"), code=sha(Path(__file__)),
                  frozenProtocol=sha(path), fits=report)
    dest = out / "followup-prediction.json"
    if dest.exists():
        assert read(dest) == result
    else:
        save(dest, result)
    print(json.dumps(report))


if __name__ == "__main__":
    with compute_slot("measure follow-up policy sensitivity to real private observations"):
        evaluate(Path(sys.argv[1]).resolve())
