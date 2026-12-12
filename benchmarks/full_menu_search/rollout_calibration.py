"""Offline oracle and opponent-memory controls for the sealed private rollout study."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import math
import random
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import observation, fow_moves, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.full_menu_search.rollout_player import load_actor, play, seed
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.private_action_returns import History, Returns


def reply_predictions(board, repetitions, histories, action, prior, model):
    defending = not board.turn
    warm = load_actor(defending, histories["white" if defending else "black"])
    cold = History(defending)
    cold.tracker.rights = int(board.clean_castling_rights()) & int(board.occupied_co[defending])
    cold.ply = warm.ply - 1
    cold.observe(observation(board, defending))
    child = board.copy(stack=False)
    child.push_uci(action)
    counts = repetitions.copy()
    counts[position_key(child)] += 1
    if outcome(child, counts) is not None:
        return {}
    predictions = {}
    for name, history in (("cold", cold), ("warm", warm)):
        history.observe(observation(child, defending))
        menu = history.tracker.legal_moves()
        assert set(menu) == set(fow_moves(child))
        context = history.menu(menu, prior)
        predictions[name] = {
            "logp": {m.uci(): float(context.prior[i]) for i, m in enumerate(menu)},
            "chosen": {k: menu[i].uci() for k, i in model.choices(context).items()},
        }
    return predictions


def simulate(args):
    parent, original, case, saved = args
    network = read(ROOT / parent["privateModel"])
    prior = Player(ROOT / network["base"])
    model = Returns(ROOT / network["output"] / "returns.json")
    board, repetitions, _, histories = position(original, case)
    actor = load_actor(board.turn, histories[case["side"]])
    assert actor.ply == saved["ply"] and case["id"] == saved["id"]
    actions = sorted(saved["scores"])
    fen = board.fen(promoted=True, en_passant="fen")
    values = defaultdict(list)
    paths = []
    for branch in saved["paths"]:
        move, defender, draw = branch["action"], branch["opponent"], branch["draw"]
        rng = random.Random(seed(parent["seed"], case["id"], draw, defender))
        horizon, length, terminal = play(fen, actor, move, defender, rng, prior, model)
        values[move].append(horizon[96])
        paths.append({"action": move, "defender": defender, "draw": draw, "length": length,
                      "terminal": terminal, "score": horizon[96]})
    means = {move: float(np.mean(values[move])) for move in actions}
    pick = min(actions, key=lambda m: (-means[m], m != saved["native"], m))
    predictions = {m: reply_predictions(board, repetitions, histories, m, prior, model) for m in actions}
    return {"id": case["id"], "fen": fen, "paths": paths, "means": means, "pick": pick,
            "firstReply": predictions, "group": case["originSeed"]}


def interval(records, a, b, rngseed):
    groups = sorted({r["group"] for r in records})
    grouped = np.array([[sum(r[a] - r[b] for r in records if r["group"] == g),
                         sum(r["group"] == g for r in records)] for g in groups])
    rng = np.random.default_rng(rngseed)
    sums = grouped[rng.integers(len(groups), size=(8000, len(groups)))].sum(axis=1)
    return np.quantile(sums[:, 0] / sums[:, 1], [.025, .975]).tolist()


def review(out, parent, original):
    branches = ROOT / original["output"]
    assert read(branches / "wire-review.json")["privateBranches"] == len(original["jobs"])
    seal = read(out / "seal.json")
    parent_seal = read(ROOT / parent["output"] / "seal.json")
    records = defaultdict(dict)
    for key, digest in seal.items():
        path = out / "cases" / (key + ".json")
        original_file = ROOT / parent["output"] / "cases" / path.name
        assert sha(path) == digest and sha(original_file) == parent_seal[key]
        records[key] = (read(path), read(original_file))
    stats = defaultdict(lambda: defaultdict(list))
    reply_stats = defaultdict(lambda: defaultdict(list))
    scored_replies = Counter()
    for job in original["jobs"]:
        c = original["cases"][str(job["parent"])]
        key, opponent = c["id"], job["opponent"]
        oracle, sampled = records[key]
        move = c["actions"][job["action"]]
        if move not in oracle["means"]:
            continue
        folder = branches / f"branch-{job['index']:04d}"
        result = read(folder / "result.json")
        assert result["job"] == job and result["status"] == "complete"
        truth = .5 if result["result"] == "1/2-1/2" else float((result["result"] == "1-0") == (c["side"] == "white"))
        item = dict(group=c["originSeed"], sampledError=(sampled["scores"][move]["96"] - truth)**2,
                    oracleError=(oracle["means"][move] - truth)**2)
        for name, pick in (("nativePoints", sampled["native"]), ("sampledPoints", sampled["picks"]["96"]),
                           ("oraclePoints", oracle["pick"])):
            if pick == move:
                item[name] = truth
        stats[opponent][key].append(item)
        with (folder / "moves.jsonl").open() as f:
            assert json.loads(next(f))["move"] == move
            line = next(f, None)
        prediction = oracle["firstReply"][move]
        if not line:
            assert not prediction
            continue
        actual = json.loads(line)["move"]
        row = {}
        for state, pred in prediction.items():
            row[state + "NLL"] = -pred["logp"][actual]
            row["uniformNLL"] = math.log(len(pred["logp"]))
            for policy, predicted in pred["chosen"].items():
                row[state + policy.title() + "Top1"] = float(actual == predicted)
        assert len(row) == 9
        reply_stats[opponent][key].append(row)
        scored_replies[opponent] += 1

    comparisons = {}
    for opponent, origins in stats.items():
        points = ("nativePoints", "sampledPoints", "oraclePoints")
        rows = []
        for key, actions in origins.items():
            row = {"group": actions[0]["group"]}
            for k in ("sampledError", "oracleError", *points):
                entries = [s[k] for s in actions if k in s]
                if k in points:
                    assert len(entries) == original["repeats"]
                row[k] = float(np.mean(entries))
            rows.append(row)
        reply_groups = reply_stats[opponent]
        reply_means = [{k: float(np.mean([s[k] for s in entries])) for k in entries[0]}
                       for entries in reply_groups.values()]
        comparisons[opponent] = {
            "points": {k: sum(r[k] for r in rows)*original["repeats"] for k in points},
            "playedPerPolicy": len(rows)*original["repeats"],
            "outcomeSquaredError": {k: float(np.mean([r[k] for r in rows])) for k in ("sampledError", "oracleError")},
            "oracleMinusSampledError95": interval(rows, "oracleError", "sampledError", parent["seed"]),
            "oracleMinusNativePointRate95": interval(rows, "oraclePoints", "nativePoints", parent["seed"]),
            "replyOrigins": len(reply_means), "observedReplies": scored_replies[opponent],
            "replyPrediction": {k: float(np.mean([r[k] for r in reply_means])) for k in reply_means[0]},
        }
    result = dict(origins=len(records), matchedSimulations=sum(len(r["paths"]) for r, _ in records.values()),
                  changedVsSampled=sum(r["pick"] != s["picks"]["96"] for r, s in records.values()),
                  compared=comparisons, seal=sha(out/"seal.json"))
    save(out / "review.json", result)
    print(json.dumps(result), flush=True)


def main(path):
    protocol = read(path)
    parent = read(ROOT / protocol["parent"])
    original = read(ROOT / parent["historyStudy"])
    out = ROOT / protocol["output"]
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", protocol)
    parent_seal = read(ROOT / parent["output"] / "seal.json")
    cases = []
    for case in original["cases"].values():
        sealed = ROOT / parent["output"] / "cases" / (case["id"] + ".json")
        assert sha(sealed) == parent_seal[case["id"]]
        cases.append((parent, original, case, read(sealed)))
    assert len(cases) == 60
    with ProcessPoolExecutor(max_workers=4) as executor:
        for row in executor.map(simulate, cases, chunksize=1):
            save(out / "cases" / (row["id"] + ".json"), row)
    hashes = {k: sha(out / "cases" / (k + ".json")) for k in sorted(parent_seal)}
    save(out / "seal.json", hashes)
    network = read(ROOT / parent["privateModel"])
    pins = [path, Path(__file__), ROOT / parent["output"] / "seal.json", ROOT / network["base"],
            ROOT / network["output"] / "returns.json", ROOT / "benchmarks/full_menu_search/rollout_player.py",
            ROOT / "research/private_action_returns.py", ROOT / "benchmarks/correction_returns/branch.py"]
    save(out / "pins.json", {str(f.relative_to(ROOT)): sha(f) for f in pins})
    review(out, parent, original)


if __name__ == "__main__":
    with compute_slot("estimate hidden-board and defender modeling error on sealed branches"):
        main(Path(sys.argv[1]).resolve())
