"""Separate sampled-world coverage from the policy's error on the defender's actual view."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player, private_view, move_features

DESIGN = Path(__file__).with_name("reply_support_design.json")
END = "terminal"


def start(model):
    global player
    player = Player(ROOT / model)


def distribution(tracker, ply):
    moves = sorted(tracker.legal_moves(), key=lambda m: m.uci())
    assert moves
    tokens = private_view(tracker.current, tracker.side)
    state = player.states(tokens, np.zeros_like(tokens), True, ply)[0]
    flip = 0 if tracker.side else 56
    features = move_features(tokens, np.array([m.from_square ^ flip for m in moves]),
                             np.array([m.to_square ^ flip for m in moves]),
                             np.array([(m.promotion or 1) - 1 for m in moves]))
    logits = player.policy(state, features).astype(float)
    weights = np.exp(logits - logits.max())
    return {m.uci(): float(q) for m, q in zip(moves, weights / weights.sum(), strict=True)}


def forecast(row, order_seed):
    roots = list(row["roots"])
    random.Random(order_seed).shuffle(roots)
    focal = row["ply"] % 2 == 0
    action = chess.Move.from_uci(row["move"])
    cutoffs = {min(k, len(roots)) for k in (8, 32, 128)}
    cache, forecasts = {}, {}
    sums = {k: Counter() for k in ("learned", "uniform", "support")}
    focal_view = None
    for index, fen in enumerate(roots, 1):
        board = FowBoard(fen)
        assert board.turn == focal and action in fow_moves(board)
        view = observation(board, focal)
        if focal_view is None:
            focal_view = view
        assert focal_view == view
        defender = not focal
        prior = observation(board, defender)
        rights = int(board.castling_rights & board.occupied_co[defender])
        board.push(action)
        king = board.king(focal)
        menu = fow_moves(board)
        if king is None or board.is_attacked_by(defender, king) or board.halfmove_clock >= 100 or not menu:
            probs = {END: 1.0}
        else:
            current = observation(board, defender)
            key = prior, current, rights
            if key not in cache:
                tracker = ObservationTracker(defender, rights=rights)
                tracker.observe(prior)
                tracker.observe(current)
                cache[key] = distribution(tracker, row["ply"] + 1)
            probs = cache[key]
            assert set(probs) == {m.uci() for m in menu}
        sums["learned"].update(probs)
        sums["uniform"].update(dict.fromkeys(probs, 1 / len(probs)))
        sums["support"].update(probs.keys())
        if index in cutoffs:
            forecasts[str(index)] = {k: {m: n / index for m, n in v.items()} for k, v in sums.items()}
            for k in ("learned", "uniform"):
                assert abs(sum(forecasts[str(index)][k].values()) - 1) < 1e-8
    return focal_view, forecasts


def seal(task):
    game, phases, study = task
    game = Path(game)
    spec = read(game / "spec.json")
    assert spec["stage"] == "population" and spec["opponent"] == "frozen"
    rows = [json.loads(line) for line in (game / "candidate.jsonl").read_text().splitlines()]
    result = []
    for lo, hi in phases:
        which = [r for r in rows if lo <= r["ply"] <= hi]
        base = dict(game=str(game.relative_to(ROOT)), seed=spec["seed"], color=spec["color"],
                    phase=lo, cohort=game.parents[2].name)
        if not which:
            result.append(dict(**base, status="no turn"))
            continue
        def order(r):
            return sha256(f"{study}/{game.parent.name}/{r['ply']}".encode()).hexdigest()
        row = min(which, key=order)
        base.update(ply=row["ply"], move=row["move"], roots=len(row.get("roots") or []))
        if row["source"] != "search" or row["error"] or not base["roots"]:
            result.append(dict(**base, status="unavailable"))
            continue
        assert base["roots"] <= 128 and (row["ply"] % 2 == 0) == (spec["color"] == "white")
        view, forecasts = forecast(row, order(row))
        result.append(dict(**base, status="sealed", view=view, forecasts=forecasts))
    return result


def measures(probs, label):
    probability = probs.get(label, 0.)
    # Fractional credit removes lexical tie-breaking effects for a uniform policy.
    ahead = sum(p > probability for p in probs.values())
    tied = sum(p == probability for p in probs.values())
    top4 = min(1., max(0., (4 - ahead) / tied)) if probability and tied else 0.
    return dict(brier=1 + sum(p*p for p in probs.values()) - 2*probability, top4=top4)


def score(r, frames):
    ply = r["ply"]
    seat = r["color"]
    other = "black" if seat == "white" else "white"
    assert frames[ply][seat] == r["view"] and frames[ply + 1]["move"] == r["move"]
    label = frames[ply + 2]["move"] if ply + 2 < len(frames) else END
    tracker = ObservationTracker(other == "white")
    for i, frame in enumerate(frames[:ply + 2]):
        if i and ((i - 1) % 2 == 0) == tracker.side:
            tracker.record_move(chess.Move.from_uci(frame["move"]))
        tracker.observe(frame[other])
    if label == END:
        probs = {END: 1.}
    else:
        probs = distribution(tracker, ply + 1)
        assert label in probs
    arm = {"actualLearned": measures(probs, label),
           "actualUniform": measures(dict.fromkeys(probs, 1 / len(probs)), label)}
    for k in (8, 32, 128):
        f = r["forecasts"][str(min(k, r["roots"]))]
        arm[str(k)] = dict(**measures(f["learned"], label), support=f["support"].get(label, 0.),
                           uniform=measures(f["uniform"], label))
    return {**{k: r[k] for k in ("game", "ply", "cohort", "seed", "roots", "phase")}, "reply": label, "arms": arm}


def summarize(rows, seed):
    aggregates = {}
    for name in ("8", "32", "128", "actualLearned", "actualUniform"):
        vals = [r["arms"][name] for r in rows]
        aggregates[name] = {m: np.mean([v[m] for v in vals]).item() for m in ("top4", "brier")}
        if name.isdigit():
            aggregates[name].update(supported=sum(v["support"] > 0 for v in vals),
                                    meanSupport=np.mean([v["support"] for v in vals]).item(),
                                    uniformBrier=np.mean([v["uniform"]["brier"] for v in vals]).item())
    families = defaultdict(list)
    for r in rows:
        scores = r["arms"]
        families[r["seed"]].append([scores[a]["brier"] - scores[b]["brier"] for a,b in
                                    [("32","128"), ("128","actualLearned"), ("actualUniform","actualLearned")]])
    groups = list(families.values())
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(groups), (20000, len(groups)))
    sums = np.array([np.sum(g, axis=0) for g in groups])
    sizes = np.array([len(g) for g in groups])
    boot = sums[draws].sum(axis=1) / sizes[draws].sum(axis=1)[:, None]
    return dict(n=len(rows), families=len(groups), estimators=aggregates,
                brierGains={name: dict(mean=sums[:,i].sum()/sizes.sum(),
                                      paired95=np.quantile(boot[:,i], [.025,.975]).tolist())
                            for i,name in enumerate(("moreRoots","actualView","policyOnActualView"))})


def main():
    p = read(DESIGN)
    output = ROOT / "results" / p["id"]
    games = [g for s in p["sources"] for g in sorted((ROOT/"results"/s/"memory").glob("population-frozen-*/game"))]
    assert len(games) == 48
    files = [DESIGN, Path(__file__), ROOT/p["model"], ROOT/"research/full_menu_player.py",
             ROOT/"vendor/mit-starter/referee.py", ROOT/"vendor/mit-starter/uniform_random.py",
             *(g/f for g in games for f in ("spec.json", "candidate.jsonl", "replay.json"))]
    pins = {str(f.relative_to(ROOT)): sha(f) for f in files}
    save(output/"pins.json", pins)
    with ProcessPoolExecutor(6, initializer=start, initargs=(p["model"],)) as pool:
        panels = list(pool.map(seal, [(g, p["phases"], p["id"]) for g in games]))
    save(output/"forecasts.json", [r for panel in panels for r in panel])
    sealed = read(output/"forecasts.json")
    start(p["model"])
    rows = []
    for game in games:
        replay = read(game/"replay.json")
        assert replay["timeControl"] == {"baseSeconds": 180, "incrementSeconds": 2}
        assert replay["reason"] in {"King capturable", "Threefold repetition", "50-move rule", "No legal moves"}
        for row in sealed:
            if row["status"] == "sealed" and ROOT/row["game"] == game:
                rows.append(score(row, replay["frames"]))
    live = [r for r in rows if r["roots"] > 32 and r["reply"] != END]
    groups = {s: summarize([r for r in live if r["cohort"] == s], p["seed"]) for s in p["sources"]}
    overall = summarize(live, p["seed"])
    assert all(sha(ROOT/path) == value for path,value in pins.items())
    report = dict(counts=dict(Counter(r["status"] for r in sealed)), terminal=sum(r["reply"] == END for r in rows),
                  allScored=summarize(rows, p["seed"]), liveWide=overall, byCohortLiveWide=groups, cases=rows,
                  testedMoreRoots=overall["brierGains"]["moreRoots"]["paired95"][0] > 0,
                  prioritizeView=overall["brierGains"]["actualView"]["paired95"][0] > 0
                  and all(g["brierGains"]["policyOnActualView"]["mean"] > 0 for g in groups.values()),
                  forecastSha256=sha(output/"forecasts.json"), pinsSha256=sha(output/"pins.json"))
    save(output/"review.json", report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("cases", "byCohortLiveWide")}))


if __name__ == "__main__":
    with compute_slot("diagnose exact reply support at paired search widths"):
        main()
