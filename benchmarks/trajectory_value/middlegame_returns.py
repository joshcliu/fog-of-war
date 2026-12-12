"""Run the preregistered middlegame forks and score an eight-ply teacher on other repeats."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.plan_returns import native_ensemble_returns
from benchmarks.submission_composition.study import read, save, sha


def balance(board, white):
    return sum(weight * (len(board.pieces(kind, white)) - len(board.pieces(kind, not white)))
               for kind, weight in enumerate((1, 3, 3, 5, 9), start=1))


def teacher_label(plan, case, folder, result):
    own = case["side"] == "white"
    points = {"1-0": float(own), "0-1": float(not own), "1/2-1/2": 0.5}[result["result"]]
    if result["plies"] <= 8:
        return dict(points=points, target=100*(2*points-1), live=False)
    board, _, _, _ = position(plan, case)
    before = balance(board, own)
    with (folder / "moves.jsonl").open() as handle:
        for _ in range(8):
            board.push_uci(json.loads(next(handle))["move"])
    return dict(points=points, target=balance(board, own)-before, live=True)


def evaluate_pair(train, test):
    out = {"native": test[0]["points"], "other": test[1]["points"]}
    out["uniform"] = (out["native"] + out["other"])/2
    for field in ("points", "target"):
        high = max(action[field] for action in train)
        choices = [outcome["points"] for action, outcome in zip(train, test, strict=True) if action[field] == high]
        out[field] = sum(choices)/len(choices)
    out["changed"] = (float(train[1]["target"] > train[0]["target"]) +
                      0.5 * (train[1]["target"] == train[0]["target"]))
    out["live"] = all(action["live"] for menu in (train, test) for action in menu)
    return out


def comparisons(rows, key, reference, rng_seed):
    groups = defaultdict(list)
    for row in rows:
        groups[row["origin"]].append(row[key]-row[reference])
    if not groups:
        return dict(origins=0, decisions=0, gain=None, paired95=None)
    values = np.array([np.mean(v) for _, v in sorted(groups.items())])
    rng = np.random.default_rng(rng_seed)
    draws = values[rng.integers(len(values), size=(20000, len(values)))]
    return dict(origins=len(values), decisions=len(rows), gain=float(values.mean()),
                paired95=np.quantile(draws.mean(axis=1), [0.025, 0.975]).tolist())


def audit(plan, root):
    design = read(ROOT / plan["design"])
    receipts = {}
    labels = {}
    sources = Counter()
    cases = plan["cases"]
    assert len({c["originSeed"] for c in cases.values()}) == len({c["opening"] for c in cases.values()}) == len(cases)
    for job in plan["jobs"]:
        folder = root / f"branch-{job['index']:04d}"
        sources.update(wire_check(plan, root, job))
        result = read(folder / "result.json")
        case = cases[str(job["parent"])]
        pair = job["parent"], job["opponent"], job["repeat"]
        assert receipts.setdefault(pair, (job["seed"], result["receipt"])) == (job["seed"], result["receipt"])
        key = (*pair, job["action"])
        assert key not in labels
        labels[key] = teacher_label(plan, case, folder, result)
    assert len(labels) == 2*len(receipts) == 16*len(cases)
    rows = []
    for case in cases.values():
        for op in plan["opponents"]:
            for rep in range(4):
                def menu(idx):
                    return [labels[case["index"], op, idx, action] for action in (0, 1)]
                item = evaluate_pair(menu(rep), menu(rep ^ 1))
                rows.append(dict(origin=case["id"], side=case["side"], defender=op, repeat=rep, **item))
    seed = design["bootstrapSeed"]
    def score(group, field="target", reference="uniform"):
        return comparisons(group, field, reference, seed)
    primary = score(rows)
    defenders = {op: score([r for r in rows if r["defender"] == op]) for op in plan["opponents"]}
    live = score([r for r in rows if r["live"]])
    versus_native = score(rows, reference="native")
    confirmed = bool(primary["origins"] >= design["minimumCases"] and primary["paired95"][0] > 0
                     and all(x["gain"] > 0 for x in defenders.values()) and (live["gain"] or 0) > 0)
    return dict(games=len(labels), completedOrigins=len(cases), verifiedPlies=sum(sources.values()),
                auditedPlayerExits=2*len(labels), sources=dict(sources), pairedRows=rows, primary=primary,
                againstEach=defenders, liveAtEight=live, versusNative=versus_native,
                singleTerminalControl=score(rows, "points"), challengerShare=float(np.mean([r["changed"] for r in rows])),
                byColor={s: score([r for r in rows if r["side"] == s]) for s in ("white", "black")},
                targetTransferConfirmed=confirmed, eligibleForPrivateStudent=bool(confirmed and versus_native["gain"] > 0))


def verify(path):
    plan = read(path)
    out = ROOT / plan["output"]
    assert read(out / "protocol.json") == plan
    pins = read(out / "pins.json")
    assert all(pins[k] == v for k, v in {**plan["hashes"], **plan["remoteHashes"]}.items())
    available = {k: v for k, v in pins.items() if (ROOT / k).is_file()}
    assert all(sha(ROOT / k) == v for k, v in available.items())
    computed = audit(plan, out)
    assert computed == read(out / "review.json")
    receipt = dict(verifiedGames=computed["games"], verifiedPlies=computed["verifiedPlies"],
                   players=computed["auditedPlayerExits"], resultHash=sha(out / "review.json"),
                   checkedLocalHashes=len(available), protocol=sha(path))
    saved = out / "independent-replay.json"
    if saved.exists():
        assert read(saved) == receipt
    else:
        save(saved, receipt)
    return receipt


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    if args.verify:
        with compute_slot("independent replay of middlegame exchange experiment"):
            print(json.dumps(verify(args.plan)))
    else:
        with patch.object(native_ensemble_returns, "audit", audit):
            native_ensemble_returns.run(read(args.plan), args.plan.resolve())
