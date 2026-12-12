"""Measure RC1's proposed moves on disjoint roots and fresh simulation draws."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import random
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter"),
                 str(ROOT/"results/sketch5-submission-composition-2026-11-13-v1/package/correctness/source/src")]
from referee import FowBoard, observation, fow_moves, position_key
from benchmarks.checkpoint_rollouts.controller import branch, challenger, compare
from benchmarks.checkpoint_rollouts.build import CONFIG, MODEL
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.misty_bridge.adapter import PrivateHistory

BASE = ROOT/"results/sketch5-public-shortlist-origins-2026-11-14-v1"
OUTPUT = ROOT/"results/local-paired-rollouts-rc1-disjoint-roots.json"
MODEL_INSTANCE = None


def score(game):
    global MODEL_INSTANCE
    if MODEL_INSTANCE is None:
        MODEL_INSTANCE = RolloutOpponent(MODEL)
    actor, cfg = MODEL_INSTANCE, read(CONFIG)
    spec, replay = read(game/"spec.json"), read(game/"replay.json")
    side = spec["color"]
    hist = PrivateHistory(side == "white")
    for line in (game/"candidate.jsonl").read_text().splitlines():
        row = json.loads(line)
        while hist.ply < row["ply"]:
            hist.accept(replay["frames"][hist.ply+1][side])
        if row["ply"] < cfg["firstPly"] or not challenger(row, cfg):
            continue
        legal = {m.uci() for m in hist.legal_moves()}
        roots = sorted(set(row["roots"]))
        rng = random.Random(f"{spec['seed']}|{row['digest']}|{row['ply']}")
        sample = rng.sample(roots, min(cfg["worlds"], len(roots)))
        def key(fen):
            return position_key(FowBoard(fen))
        used = {key(fen) for fen in sample}
        fresh = {}
        for fen in roots:
            b = FowBoard(fen)
            k = key(fen)
            if (k not in used and k not in fresh and b.turn==hist.side and observation(b, hist.side)==hist.current
                    and {m.uci() for m in fow_moves(b)}==legal):
                fresh[k] = b
        if len(fresh)<4 or len(used)<4:
            continue
        rr = random.Random("fresh-roots|"+spec["id"])
        held = rr.sample(list(fresh.values()), 4)
        selected, note = compare(row, hist.current, legal, hist.side, spec["seed"], actor, cfg, time.monotonic()+.12)
        alternatives = [row["move"], note["alternative"]]
        results = []
        for b in held:
            for _ in range(4):
                pair_seed = rr.getrandbits(64)
                pair = [branch(b, action, actor, pair_seed, row["ply"], 128, float("inf")) for action in alternatives]
                results.append(pair)
        return dict(game=spec["id"], seed=spec["seed"], opponent=spec["opponent"], side=side, ply=row["ply"],
                    original=row["move"], selected=selected, note=note, pairs=results)
    return dict(game=spec["id"], reason="no qualifying position")


def main():
    paths = sorted(BASE.glob("population-*/game"))
    assert len(paths)==72
    with ProcessPoolExecutor(max_workers=4) as pool:
        cases = list(pool.map(score, paths))
    groups = defaultdict(lambda: [0.,0.,0])
    toggles = 0
    eligible = [r for r in cases if "pairs" in r]
    for r in eligible:
        switched = r["selected"] != r["original"]
        toggles += switched
        group = groups[r["opponent"],r["seed"]]
        for base, alt in r["pairs"]:
            low, high = (alt[0]-base[1], alt[1]-base[0]) if switched else (0,0)
            group[0] += low
            group[1] += high
            group[2] += 1
    pool = list(groups.values())
    total = sum(s[2] for s in pool)
    rr = random.Random(114150991)
    bounds = [[],[]]
    for _ in range(5000):
        draw = rr.choices(pool, k=len(pool))
        n = sum(s[2] for s in draw)
        for k in range(2):
            bounds[k].append(sum(s[k] for s in draw)/n)
    summary = dict(games=len(cases), eligible=len(eligible), switches=toggles, independentPairs=total,
                   gainBounds=[sum(s[k] for s in pool)/total for k in range(2)],
                   paired95=[sorted(bounds[0])[124],sorted(bounds[1])[4874]],
                   censoredBranches=sum(lo!=hi for r in eligible for pair in r["pairs"] for lo,hi in pair))
    save(OUTPUT, dict(summary=summary, cases=cases, controllerSha256=sha(Path(__file__).with_name("controller.py"))))
    print(json.dumps(summary), flush=True)

if __name__=="__main__":
    with compute_slot("RC1 disjoint hidden-root diagnostic"):
        main()

