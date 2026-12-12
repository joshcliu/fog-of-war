"""Recompute match points and verify player commands, search use and material exchanges."""
import gzip
import json
from pathlib import Path
from statistics import median
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_entry_chance.review import audit
from benchmarks.v6_king_horizon.contracts import verify
from benchmarks.v6_king_horizon.study import summarize
from benchmarks.v6_opportunity_spread.review import read, survey
from benchmarks.v6_common_action.material_review import count_material
import referee

def ending(folder, focal):
    game = read(folder/"replay.json.gz")
    if game["reason"] != "King capturable":
        return None
    frames = game["frames"]
    board = referee.FowBoard()
    for frame in frames[1:]:
        board.push_uci(frame["move"])
    loser = not board.turn
    square = board.king(loser)
    replies = [m for m in referee.fow_moves(board) if m.to_square == square]
    assert replies
    side = "white" if loser else "black"
    before = frames[-2]
    return dict(defender=side, focalLost=side==focal, finalMove=frames[-1]["move"],
                knownFromBefore=[m.uci() for m in replies if before[side][m.from_square] != "?"],
                available=[m.uci() for m in replies], materialBefore=count_material(before["board"],loser),
                bankBefore=before["clocks"][int(not loser)], ply=len(frames)-1)

def review(folder):
    result = audit(folder, "horizon", verify, summarize, ("horizonLeaves", "horizonMeanAdjustment"))
    plan = read(folder / "protocol.json")
    receipt_count = 0
    for stage in ("safety", "match"):
        for receipt_path in (folder / stage).glob("*/receipt.json"):
            receipt = read(receipt_path)
            spec = read(receipt_path.with_name("spec.json"))
            assert receipt["clock"] == plan["safetyClock" if stage == "safety" else "clock"]
            for side, args in zip(("white", "black"), receipt["commands"], strict=True):
                focal = side == spec["color"]
                enabled = focal and spec["arm"] == "horizon"
                assert args[:2] == ["env", f"FOW_KING_HORIZON={int(enabled)}"]
                for option, value in (("--seed", str(spec[side+"Seed"])), ("--rounds", "0"), ("--role", "candidate")):
                    assert args[args.index(option)+1] == value
                brain = plan["output"] + "/brain" if focal else plan["reserveBrain"]
                assert args[args.index("--brain")+1].endswith("/"+brain)
                assert args[args.index("--engine")+1].endswith("/"+plan["stockfish"])
            receipt_count += 1
    assert receipt_count == 108
    result["receipts"] = receipt_count
    for arm in ("control", "horizon"):
        sources = Counter()
        reasons = Counter()
        examples = []
        observed = []
        for game in sorted((folder/"match").glob(arm+"-*")):
            row = survey(game)
            examples.append(row)
            score = read(game/"score.json")
            row["ending"] = ending(game,score["color"])
            reasons[score["reason"]] += 1
            with gzip.open(game/(score["color"]+".jsonl.gz"), "rt") as lines:
                for turn in map(json.loads, lines):
                    sources[turn["decisionSource"]] += 1
                    if "pmax" in turn:
                        observed.append(turn)
        fields = ("replySeconds", "iterations", "expansions", "rootWorlds", "horizonLeaves", "horizonMeanAdjustment")
        result[arm] = dict(sources=dict(sources), endings=dict(reasons), searched=len(observed),
                           medians={k:median(t[k] for t in observed) for k in fields}, material=examples)
    return result

if __name__ == "__main__":
    with compute_slot("Independent match and move audit for king-horizon search"):
        report = review(Path(sys.argv[1]))
        with Path(sys.argv[2]).open("x") as f:
            print(json.dumps(report, indent=2), file=f)
        print(json.dumps(report["scores"]["match"]))

