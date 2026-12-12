"""Check whether a private-history neural model predicts what native players actually do."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.kernel import Model
from benchmarks.persistent_opponent.private_context import encode
from benchmarks.submission_composition.study import read, save, sha
from research.apprentice_world_search import WorldSearch
from research.joint_history_player import PrivateHistory

CONFIG = Path(__file__).with_name("behavior_protocol.json")
METHODS = ("context", "history")


def normalize(logits):
    z = np.exp(np.asarray(logits) - np.max(logits))
    return z / z.sum()


def audit_batch(samples, model):
    with torch.inference_mode():
        _, _, _ = samples[0]["encoded"]
        rows = [s.pop("encoded") for s in samples]
        width = max(len(row[2]) for row in rows)
        actions = np.zeros((len(rows), width, 4), dtype=np.int64)
        mask = np.zeros((len(rows), width), dtype=bool)
        for i, row in enumerate(rows):
            actions[i, :len(row[2])] = row[2]
            mask[i, :len(row[2])] = True
        ts = [torch.from_numpy(np.stack([r[j] for r in rows])) for j in (0, 1)]
        logits, danger, _ = model.model(*ts, torch.from_numpy(actions))
        out = model.model.played(logits, danger, torch.from_numpy(mask)).numpy()
    for i, sample in enumerate(samples):
        candidates = len(rows[i][2])
        probs = {"context": sample.pop("context"), "history": normalize(out[i, :candidates].astype(np.float64))}
        exposed = sample.pop("exposed")
        idx = sample.pop("idx")
        sample["actual"] = int(exposed[idx])
        for name, distribution in probs.items():
            assert np.isfinite(distribution).all() and abs(distribution.sum()-1) < 1e-6
            prediction = float(distribution @ exposed)
            sample[name] = dict(nll=float(-np.log(max(1.e-30, distribution[idx]))), predicted=prediction,
                                top1=int(distribution.argmax() == idx), brier=(prediction-sample["actual"])**2)


def collect(folder, context, history_model):
    replay = read(folder/"replay.json")
    spec = read(folder/"spec.json")
    frames = replay["frames"]
    board = FowBoard()
    histories = {v: PrivateHistory(v) for v in (True, False)}
    rows, pending = [], []
    for ply, frame in enumerate(frames[:-1]):
        for side, h in histories.items():
            text = frame["white" if side else "black"]
            assert text == observation(board, side)
            h.observe(text)
        seat = board.turn
        h = histories[seat]
        move = board.parse_uci(frames[ply+1]["move"])
        if ply >= 16:
            options = sorted(h.tracker.legal_moves(), key=lambda m:m.uci())
            assert set(options) == set(fow_moves(board))
            embedded = h.encode(options)
            keys, features = encode(frame["white" if seat else "black"], seat, options)
            z = np.asarray(context.logits)[keys] + np.asarray(context.weights)[features].sum(axis=1)
            p = .95*normalize(z)+.05/len(options)
            # Exact labels remain outside both models' observation/move encoders.
            exposed = []
            for option in options:
                board.push(option)
                king = board.king(seat)
                exposed.append(bool(king is None or board.is_attacked_by(not seat, king)))
                board.pop()
            pending.append(dict(ply=ply, style="release" if seat == (spec["color"]=="white") else spec["opponent"],
                                idx=options.index(move), encoded=embedded, exposed=np.array(exposed), context=p))
            if len(pending) == 48:
                audit_batch(pending, history_model)
                rows.extend(pending)
                pending = []
        h.record_move(move)
        board.push(move)
    if pending:
        audit_batch(pending, history_model)
        rows.extend(pending)
    return dict(game=spec["id"], seed=spec["seed"], opening=" ".join(f["move"] for f in frames[1:9]), rows=rows,
                replay=sha(folder/"replay.json"))


def totals(rows):
    out = dict(decisions=len(rows), observed=sum(r["actual"] for r in rows))
    for name in METHODS:
        out[name] = {key: float(np.mean([r[name][key] for r in rows])) for key in ("predicted", "nll", "top1", "brier")}
    return out


def main():
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    protocol = read(CONFIG)
    params = read(ROOT/protocol["oldModel"])
    model = Model.load(ROOT/"results/local-private-exchange-forecast-2026-11-16-v1/private_exchange.so",
                       ROOT/params["lookup"], ROOT/params["head"])
    neural = WorldSearch(ROOT/protocol["newModel"])
    games = []
    for study in protocol["sources"]:
        base = ROOT/"results"/study
        specs = [s for s in read(base/"protocol.json")["games"] if s["stage"] == "population" and s["arm"] == "release"]
        for spec in specs:
            games.append(collect(base/"release"/spec["id"]/"game", model, neural))
    assert len(games) == 96
    parents = {}
    def group(a):
        parents.setdefault(a, a)
        if parents[a] != a:
            parents[a] = group(parents[a])
        return parents[a]
    for g in games:
        a, b = group("seed/"+str(g["seed"])), group("opening/"+g["opening"])
        parents[max(a,b)] = min(a,b)
    groups = defaultdict(list)
    for g in games:
        groups[group("seed/"+str(g["seed"]))].extend(g["rows"])
    rows = [r for g in games for r in g["rows"]]
    by_style = {name: totals([r for r in rows if r["style"]==name]) for name in sorted({r["style"] for r in rows})}
    summary = totals(rows)
    delta = np.array([np.mean([r["history"]["nll"]-r["context"]["nll"] for r in v]) for v in groups.values() if v])
    rng = np.random.default_rng(protocol["seed"])
    ci = np.quantile(delta[rng.integers(len(delta), size=(20000, len(delta)))].mean(axis=1), [.025,.975])
    def calibration(style, method):
        return abs(style[method]["predicted"] - style["observed"]/style["decisions"])
    eligible = ci[1]<0 and summary["history"]["brier"]<summary["context"]["brier"] and all(
        calibration(s,"history")<calibration(s,"context") for s in by_style.values())
    result = dict(games=len(games), groupsWithDecisions=len(delta), summary=summary, byStyle=by_style,
                  byPhase={name:totals([r for r in rows if lo<=r["ply"]<hi]) for name,lo,hi in
                           (("16-39",16,40),("40-79",40,80),("80+",80,9999))},
                  groupNllDifference=float(delta.mean()), paired95=ci.tolist(), eligible=bool(eligible),
                  implementation=sha(__file__), settings=sha(CONFIG), historyWeights=sha(ROOT/protocol["newModel"]),
                  contextWeights=sha(ROOT/params["head"]), odds=sha(ROOT/params["lookup"]))
    out = ROOT/protocol["output"]
    save(out/"games.json", games)
    save(out/"review.json", result)
    print(json.dumps({k:result[k] for k in ("games","groupsWithDecisions","summary","groupNllDifference","paired95","eligible")}))


if __name__ == "__main__":
    with compute_slot("private behavior models against native middlegame and endgame actions"):
        main()
