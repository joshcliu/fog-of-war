"""Play one frozen candidate against the submission and four distinct checkpoint opponents."""
import argparse
from collections import Counter, defaultdict
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")

from benchmarks.live_belief import matches
from benchmarks.live_belief.study import activation as live_activation, audited_result
from benchmarks.misty_goal_roster import match as roster_match
from benchmarks.misty_validation import contracts
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read
from benchmarks.tactical_frontier.study import activation as capture_activation
from benchmarks.threat_reply.build import ARCHIVE, build


def activation(rows, arm):
    assert all(("threatReply" in row) == (arm == "threat") for row in rows)
    if arm == "live":
        return live_activation(rows, "live")
    totals = Counter(capture_activation(rows, "frontier" if arm in ("threat", "tactical") else "release"))
    if arm == "threat":
        for row in rows:
            data = row["threatReply"]
            assert set(data) == {"selections", "probes", "queued", "slots", "redirected", "alreadySelected", "stale"}
            assert all(type(value) is int and value >= 0 for value in data.values())
            assert data["redirected"] + data["alreadySelected"] + data["stale"] == data["slots"]
            assert data["slots"] <= data["queued"] <= data["probes"]
            assert data["redirected"] + data["alreadySelected"] + row["tacticalFrontier"]["slots"] <= data["selections"] // 4
            totals.update({"threat" + k.title(): v for k,v in data.items()})
    return dict(totals)


def play(plan, index):
    spec = plan["games"][index]
    output = ROOT / plan["output"]
    ordinary_command = contracts.command_for

    def command(checkout, opponent, manifest, seed, log):
        if "studyPackage" in opponent:
            launcher = output / opponent["studyPackage"] / "package/launch.py"
            return [str(ROOT / plan["python"]), "-I", "-S", "-B", str(launcher), "--seed", str(seed), "--metrics", str(log)]
        return ordinary_command(checkout, opponent, manifest, seed, log)

    with patch.object(contracts, "command_for", command), patch.object(roster_match, "closed_audit", audited_result), patch.object(prior, "activation", activation):
        prior.game(plan, index)
    opponent_arm = {"frontier": "tactical", "live": "live"}.get(spec["opponent"])
    if opponent_arm:
        game = output / spec["arm"] / spec["id"] / "game"
        side = "black" if spec["color"] == "white" else "white"
        expected = plan["labels"][opponent_arm]
        assert read(game / "replay.json")[side] == read(game / "opponent.launch.json")["candidate"] == expected
        activation(prior.metrics(game / "opponent.jsonl"), opponent_arm)


def summarize(plan, rows):
    points = defaultdict(dict)
    active = 0
    for game in rows:
        if game["stage"] != "population":
            continue
        arm, opponent = game["arm"], game["opponent"]
        cell = points[arm + "/" + opponent]
        key = (game["seed"], game["color"])
        assert key not in cell and game["score"] in (0, .5, 1)
        cell[key] = game["score"]
        if arm == "threat":
            folder = ROOT / plan["output"] / arm / game["id"] / "game"
            active += read(folder / "activation.json")["threatRedirected"] > 0
    assert len(points) == 7
    for cell in points.values():
        assert len(cell) == 24 and all((s,c) in cell for s,_ in cell for c in ("white","black"))
    historical = ("auxiliary", "misty-opening")
    assert all(points["release/" + op].keys() == points["threat/" + op].keys() for op in historical)
    scores = {k: sum(v.values()) for k,v in points.items()}
    passed = (scores["threat/frozen"] >= 15 and active >= 4 and
              all(scores["threat/"+op] >= 12 for op in (*historical, "frontier", "live")) and
              sum(scores["threat/"+op] - scores["release/"+op] for op in historical) >= 0)
    return dict(pointsOutOf24=scores, normalGamesUsingThreats=active, eligibleForConfirmation=passed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--game", type=int)
    args = parser.parse_args()
    plan = read(args.plan)
    if args.game is None:
        matches.run(plan, args.plan.resolve(), "threat", ARCHIVE, build, lambda rows: summarize(plan, rows))
    else:
        play(plan, args.game)
