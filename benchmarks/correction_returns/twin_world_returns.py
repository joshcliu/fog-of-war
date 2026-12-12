"""Measure terminal action preferences on pairs of indistinguishable archived positions."""
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import time
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT / "benchmarks/plans/local-twin-world-returns-2026-11-14-v1.json"


def sorting_key(value):
    return hashlib.sha256(("fogitos-twins-1|" + value).encode()).digest()


def worlds(source, case, alternate):
    """Adjudication-only constructor; return independent referee states with exact repetitions."""
    d = ROOT / source["discovery"] / case["id"]
    for path in d.glob("*.json"):
        assert sha(path) == source["hashes"][str(path.relative_to(ROOT))]
    prefix = read(d / "prefix.json")
    white = case["side"] == "white"
    private = read(d / (case["side"] + "-private.json"))
    enemy = read(d / (("black" if white else "white") + "-private.json"))
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    assert len(prefix) == case["ply"] and len(private["observations"]) == len(prefix) + 1
    for ply, entry in enumerate(prefix):
        assert observation(board, white) == private["observations"][ply]
        assert observation(board, not white) == enemy["observations"][ply]
        assert outcome(board, reps) is None
        menu = {m.uci() for m in fow_moves(board)}
        if board.turn == white:
            assert private["ownMoves"][str(ply)] == entry["move"]
        if ply == len(prefix)-1:
            assert board.turn != white and alternate != entry["move"] and alternate in menu
            break
        assert entry["move"] in menu
        board.push_uci(entry["move"])
        reps[position_key(board)] += 1
    states = []
    menus = []
    for move in (prefix[-1]["move"], alternate):
        b, r = board.copy(stack=False), reps.copy()
        b.push_uci(move)
        r[position_key(b)] += 1
        menus.append(sorted(m.uci() for m in fow_moves(b)))
        assert set(case["actions"]) <= set(menus[-1]) and b.turn == white and outcome(b, r) is None
        assert observation(b, white) == private["observations"][-1]
        assert abs(private["clock"] - (180. + sum(2.-e["elapsed"] for i,e in enumerate(prefix) if (i%2==0) == white))) < 1e-5
        states.append((b, r))
    assert menus[0] == menus[1] and position_key(states[0][0]) != position_key(states[1][0])
    return states


def roster(source, siblings):
    cases = {c["originGame"]: c for c in source["cases"].values()}
    assert len(cases) == 53
    eligible = [r for r in siblings["cases"] if r["group"] == "discovery" and len(r["worlds"]) > 1]
    parents, families = [], set()
    for row in sorted(eligible, key=lambda r: sorting_key(r["game"])):
        case = cases[row["game"]]
        family = (case["originOpponent"], case["originSeed"])
        if family in families:
            continue
        assert case["actions"] == row["choices"] and case["ply"] == row["ply"] and case["side"] == row["side"]
        alternate = min((s["lastMove"] for s in row["worlds"][1:]), key=lambda m: sorting_key(row["game"]+":"+m))
        states = worlds(source, case, alternate)
        parents.append(dict(index=len(parents), origin=case["index"], game=row["game"], family=list(family),
                            side=case["side"], ply=case["ply"], actions=case["actions"], alternate=alternate,
                            fen=[b.fen(en_passant="fen") for b, _ in states]))
        families.add(family)
        if len(parents) == 12:
            break
    assert len(parents) == 12
    return parents


def sampled_move(policy, view, legal, seat, ply, seed, suffix):
    probabilities = policy.probabilities(view, legal, seat, ply)
    assert set(probabilities) == set(legal) and all(math.isfinite(p) and p >= 0 for p in probabilities.values())
    assert abs(sum(probabilities.values()) - 1) < 1e-5
    best, best_time = None, math.inf
    for action, p in sorted(probabilities.items()):
        if p == 0:
            continue
        h = hashlib.blake2b(f"{seed}:{suffix}:{action}".encode(), digest_size=8).digest()
        uniform = ((int.from_bytes(h, "big") >> 12) + .5) / (1 << 52)
        t = -math.log(uniform) / p
        if t < best_time:
            best, best_time = action, t
    assert best is not None
    return best


def rollout(policy, state, case, action, seed):
    b, reps = state[0].copy(stack=False), state[1].copy()
    white = b.turn
    trace = []
    for suffix in range(385):
        terminal = outcome(b, reps)
        if terminal:
            result, why = terminal
            points = .5 if result == "1/2-1/2" else float((result == "1-0") == white)
            return dict(points=points, result=result, reason=why, moves=trace)
        if suffix == 384:
            return dict(points=None, result="*", reason="suffix limit", moves=trace)
        legal = sorted(m.uci() for m in fow_moves(b))
        move = action if suffix == 0 else sampled_move(policy, observation(b, b.turn), legal, b.turn, case["ply"]+suffix, seed, suffix)
        assert move in legal
        b.push_uci(move)
        reps[position_key(b)] += 1
        trace.append(move)


def score(parents, ledger):
    scores = defaultdict(dict)
    endings = Counter()
    for row in ledger:
        key = (row["world"], row["action"], row["repeat"])
        values = scores[row["parent"]]
        assert key not in values
        values[key] = row["points"]
        endings[row["reason"]] += 1
    if len(ledger) != 384 or any(r["points"] is None for r in ledger):
        return dict(passed=False, reason="incomplete", endings=endings, completed=len(ledger))
    totals = Counter()
    gains, examples = [], []
    for parent in parents:
        pts = scores[parent["index"]]
        gaps = [sum(pts[w,1,i] - pts[w,0,i] for i in range(4)) / 4 for w in range(2)]
        selected = [int(g > 0) for g in gaps]
        pooled = int(sum(gaps) > 0)
        totals["disagreements"] += selected[0] != selected[1]
        matrix = [[sum(pts[w,a,i] for i in range(4,8)) for a in range(2)] for w in range(2)]
        policies = dict(same=selected, transferred=selected[::-1], shared=[pooled, pooled], incumbent=[0,0])
        sub = {p:sum(matrix[w][a] for w,a in enumerate(actions)) for p, actions in policies.items()}
        totals.update(sub)
        gains.append((sub["same"]-sub["transferred"])/8)
        examples.append(dict(game=parent["game"], side=parent["side"], ply=parent["ply"], actions=parent["actions"],
                             trainingGains=gaps, heldoutPointsByWorldAndAction=matrix, policies=sub))
    rng = np.random.default_rng(2201770091)
    interval = np.quantile(rng.choice(gains,(5000,len(gains))).mean(axis=1),[.025,.975]).tolist()
    passed = totals["disagreements"] >= 3 and sum(gains) > 0 and interval[0] > 0
    return dict(parents=len(parents), branches=len(ledger), heldoutPerPolicy=8*len(parents), totals=totals,
                averageWithinWorldAdvantage=float(np.mean(gains)), paired95=interval, passed=bool(passed),
                examples=examples, endings=endings)


def main():
    plan = read(PLAN)
    source = read(ROOT / plan["source"])
    siblings = read(ROOT / plan["siblings"])
    assert sha(ROOT / plan["model"]) == plan["modelSha"]
    dest = ROOT / plan["output"]
    dest.mkdir(exist_ok=False)
    parents = roster(source, siblings)
    save(dest / "roster.json", parents)
    model = RolloutOpponent(ROOT / plan["model"])
    start = time.monotonic()
    ledger = []
    with (dest / "rollouts.jsonl").open("x") as file:
        for parent in parents:
            c = source["cases"][str(parent["origin"])]
            pair = worlds(source, c, parent["alternate"])
            for repeat in range(8):
                seed = 2201770100 + 16*parent["index"] + repeat
                for w, state in enumerate(pair):
                    for a, action in enumerate(parent["actions"]):
                        result = rollout(model, state, c, action, seed)
                        row = dict(parent=parent["index"], world=w, action=a, repeat=repeat, seed=seed, **result)
                        ledger.append(row)
                        file.write(json.dumps(row) + "\n")
            file.flush()
    result = score(parents, ledger)
    result.update(seconds=time.monotonic()-start, sourceSha=sha(Path(__file__)), modelSha=plan["modelSha"],
                  protocolSha=sha(PLAN), rosterSha=sha(dest/"roster.json"), branchesSha=sha(dest/"rollouts.jsonl"),
                  inputHashes={k:sha(ROOT/plan[k]) for k in ("source","siblings")})
    save(dest/"result.json",result)
    print(json.dumps({k:v for k,v in result.items() if k != "examples"}))


if __name__ == "__main__":
    with warnings.catch_warnings(), compute_slot("matched terminal simulation on indistinguishable histories"):
        warnings.simplefilter("ignore", category=RuntimeWarning)
        main()
