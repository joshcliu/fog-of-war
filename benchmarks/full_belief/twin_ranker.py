"""Fit on historical paired outcomes, then seal choices on unseen private positions."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.exchange_choice import reply_value_oracle, tactical_menu_study, tactical_menus
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("twin_ranker_design.json")


def history_key(private):
    return digest({key: private[key] for key in ("observations", "ownMoves")})


def feature_difference(private, pair):
    moves = [chess.Move.from_uci(name) for name in pair]
    views = private["observations"]
    white = private["side"] == "white"
    tactical = tactical_menus.action_features(views[-1], views[-2], white, moves)
    features = []
    for move, row in zip(moves, tactical, strict=True):
        start, end = move.from_square, move.to_square
        symbol = views[-1][start]
        assert symbol.lower() in "pnbrqk" and symbol.isupper() == white
        roles = [float(symbol.lower() == char) for char in "pnbrqk"]
        advancement = (chess.square_rank(end) - chess.square_rank(start)) * (1 if white else -1)
        def centrality(square):
            return abs(chess.square_file(square) - 3.5) + abs(chess.square_rank(square) - 3.5)
        features.append([*row, *roles, chess.square_distance(start, end) / 7, advancement / 7,
                         (centrality(start) - centrality(end)) / 7])
    difference = np.subtract(features[1], features[0])
    return np.concatenate([difference, difference * (len(views) - 1 >= 50)])


def training(plan, selected, inventory):
    held_seeds = {row["seed"] for row in selected}
    held_openings = {row["opening"] for row in selected}
    held_keys = {history_key(read(ROOT / plan["discovery"] / c["id"] / (c["side"] + "-private.json")))
                 for c in plan["cases"].values()}
    assert len(held_seeds) == len(held_openings) == len(held_keys) == len(selected)
    examples, seen, counts, pins = [], set(), Counter(), {}
    for tag, record in inventory["protocols"].items():
        path = ROOT / "benchmarks/plans" / (tag + ".json")
        assert sha(path) == record["protocol"] and tag != plan["id"]
        source = read(path)
        if source.get("payload") != plan["payload"]:
            counts["otherPayloadStudies"] += 1
            continue
        jobs = defaultdict(list)
        for job in source["jobs"]:
            if job["action"] in (0, 1) and job["opponent"] in plan["opponents"]:
                jobs[str(job["parent"]), job["opponent"], job["repeat"], job["seed"]].append(job)
        features = {}
        for (index, opponent, repeat, seed), couple in jobs.items():
            case = source["cases"][index]
            if len(case["actions"]) < 2:
                counts["singleAction"] += 1
                continue
            if index not in features:
                folder = ROOT / source["discovery"] / case["id"]
                prefix = read(folder / "prefix.json")
                opening = sha256(" ".join(r["move"] for r in prefix[:8]).encode()).hexdigest()
                private = read(folder / (case["side"] + "-private.json"))
                key = history_key(private)
                allowed = (len(prefix) >= 8 and case["originSeed"] not in held_seeds
                           and opening not in held_openings and key not in held_keys)
                features[index] = (key, feature_difference(private, case["actions"][:2])) if allowed else None
            if features[index] is None:
                counts["heldOrShortOpeningPairs"] += 1
                continue
            couple.sort(key=lambda job: job["action"])
            if [j["action"] for j in couple] != [0, 1]:
                counts["unpaired"] += 1
                continue
            results, paths = [], []
            for job in couple:
                branch = ROOT / source["output"] / f"branch-{job['index']:04d}"
                file = branch / "result.json"
                if not file.is_file():
                    break
                result = read(file)
                if (result.get("status") != "complete" or result.get("job") != job
                        or not result.get("receipt") or min(result.get("clocks") or [0]) <= 0):
                    break
                with (branch / "moves.jsonl").open() as stream:
                    first = json.loads(next(stream))
                assert first["move"] == case["actions"][job["action"]]
                results.append(result)
                paths.append(file)
            if len(results) < 2:
                counts["missingOrIncompletePairs"] += 1
                continue
            key, x = features[index]
            receipt = results[0]["receipt"]
            if receipt != results[1]["receipt"] or receipt.get(case["side"], {}).get("history") != key:
                counts["unmatchedRestores"] += 1
                continue
            identity = (digest(receipt), opponent, seed, tuple(sorted(case["actions"][:2])))
            if identity in seen:
                counts["duplicatePairs"] += 1
                continue
            seen.add(identity)
            points = {"1-0": float(case["side"] == "white"), "0-1": float(case["side"] == "black"),
                      "1/2-1/2": .5}
            examples.append((key, x, points[results[1]["result"]] - points[results[0]["result"]]))
            for file in paths:
                pins[str(file.relative_to(ROOT))] = sha(file)
    assert examples
    return examples, counts, pins


def fit(examples):
    counts = Counter(key for key, _, _ in examples)
    weights = np.array([1. / counts[key] for key, _, _ in examples])
    x = np.stack([row[1] for row in examples])
    y = np.array([row[2] for row in examples])
    scale = np.sqrt(np.average(x*x, weights=weights, axis=0))
    scale[scale < 1e-10] = 1.
    z = x / scale
    coef = np.linalg.solve(z.T @ (weights[:, None] * z) + 16 * np.eye(x.shape[1]), z.T @ (weights*y))
    return dict(scale=scale.tolist(), coefficients=coef.tolist(), pairs=len(examples), histories=len(counts))


def main():
    design = read(DESIGN)
    path = ROOT / "benchmarks/plans" / (design["study"] + ".json")
    plan = read(path)
    selection = read(ROOT / plan["discovery"] / "selection.json")
    result_dir = ROOT / design["output"]
    assert not result_dir.exists()
    examples, counts, pins = training(plan, selection, read(ROOT / design["archive"]))
    model = fit(examples)
    fitted = ROOT / "results" / tactical_menu_study.ID / "model.json"
    tactical_menu_study.init_fit(tactical_menu_study.MODEL, read(fitted)["coefficients"])
    choices = []
    for family, selected in enumerate(selection):
        case = plan["cases"][str(2*family)]
        folder = ROOT / plan["discovery"] / case["id"]
        private = read(folder / (case["side"] + "-private.json"))
        actions = case["actions"]
        x = feature_difference(private, actions)
        assert np.allclose(-x, feature_difference(private, actions[::-1]))
        gain = float((x / model["scale"]) @ model["coefficients"])
        archive = read(ROOT / "benchmarks/plans" / (selected["study"] + ".json"))
        actor = ROOT / archive["output"] / f"branch-{selected['branches'][0]:04d}" / case["side"]
        packet = next(p for kind, p in packets(actor) if kind == "output" and "row" in p)
        assert (packet["ply"] == case["ply"] and packet["observation"] == private["observations"][-1]
                and packet["move"] == actions[0] and set(actions) <= set(packet["legal"]))
        row = packet["row"]
        values = (row.get("kingGuard") or {}).get("values") or row.get("values") or {}
        available = all(isinstance(values.get(a), (float, int)) for a in actions)
        reply = reply_value_oracle.baseline(reply_value_oracle.distribution(row["roots"][:32], actions, case["ply"]))
        choices.append(dict(family=family, seed=case["originSeed"], actions=actions, gain=gain,
                            fitted=int(gain > .03), native=0, search=int(available and values[actions[1]] > values[actions[0]]),
                            searchSupported=available, reply=int(reply[1]-reply[0] > .03), replyValues=reply))
        pins[str((actor / "private-rpc.jsonl").relative_to(ROOT))] = sha(actor / "private-rpc.jsonl")
    assert len(choices) == len(selection) and all(np.isfinite(row["gain"]) for row in choices)
    for file in (DESIGN, path, Path(__file__), fitted, ROOT / tactical_menu_study.MODEL,
                 ROOT / design["archive"], ROOT / plan["discovery"] / "selection.json"):
        pins[str(file.relative_to(ROOT))] = sha(file)
    result_dir.mkdir()
    save(result_dir / "training-pins.json", pins)
    save(result_dir / "model.json", model)
    save(result_dir / "sealed-choices.json", choices)
    review = dict(pairs=model["pairs"], histories=model["histories"], exclusions=dict(counts), heldOut=len(choices),
                  switches={k:sum(r[k] for r in choices) for k in ("fitted", "search", "reply")},
                  missingSearchValues=sum(not r["searchSupported"] for r in choices),
                  model=sha(result_dir/"model.json"), choices=sha(result_dir/"sealed-choices.json"))
    save(result_dir / "seal.json", review)
    print(json.dumps(review))


if __name__ == "__main__":
    with compute_slot("fit historical private action advantages and seal held-out predictions"):
        main()
