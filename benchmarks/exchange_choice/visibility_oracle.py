"""Compare two components of the defender's actual view as postgame diagnostic signals."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import ceil
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice import reply_support as replies
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("visibility_oracle_design.json")


def quarter(counts, distances):
    remaining = ceil(sum(counts)/4)
    selected = np.zeros(len(counts))
    for distance in sorted(set(distances)):
        idx = distances == distance
        available = counts[idx].sum()
        take = min(remaining, available)
        selected[idx] = counts[idx] * (take/available)
        remaining -= take
        if remaining == 0:
            break
    assert abs(selected.sum() - ceil(sum(counts)/4)) < 1e-8
    return .5 * (counts/counts.sum() + selected/selected.sum())


def compare(case, roots, actual_view):
    move = chess.Move.from_uci(case["move"])
    side = case["ply"]%2 == 0
    defender = not side
    friendly = str.isupper if side else str.islower
    enemy = str.islower if side else str.isupper
    ds, counts, probabilities, cache = [], [], [], {}
    terminal = 0
    for fen,n in Counter(roots).items():
        b = FowBoard(fen)
        prior = observation(b, defender)
        rights = int(b.castling_rights & b.occupied_co[defender])
        b.push(move)
        if b.is_attacked_by(defender, b.king(side)) or b.halfmove_clock>=100 or not fow_moves(b):
            terminal += n
            continue
        v = observation(b,defender)
        ds.append([sum(friendly(a) != friendly(h) for a,h in zip(actual_view,v,strict=True)),
                   sum((a if enemy(a) else "") != (h if enemy(h) else "") for a,h in zip(actual_view,v,strict=True))])
        key = prior,v,rights
        if key not in cache:
            tracker = ObservationTracker(defender, rights=rights)
            tracker.observe(prior)
            tracker.observe(v)
            cache[key] = replies.distribution(tracker,case["ply"]+1)
        probabilities.append(cache[key])
        counts.append(n)
    counts = np.array(counts)
    distances = np.array(ds)
    assert counts.sum() == case["live"] and counts.sum()+terminal == len(roots)
    scores = {}
    for name,w in (("uniform",counts/counts.sum()),("visibility",quarter(counts,distances[:,0])),
                   ("enemyPieces",quarter(counts,distances[:,1]))):
        mixture = Counter({replies.END:terminal/len(roots)})
        for mass,dist in zip(w,probabilities,strict=True):
            mixture.update({m:mass*(1-terminal/len(roots))*v for m,v in dist.items()})
        assert abs(sum(mixture.values())-1)<1e-8
        scores[name] = replies.measures(mixture,case["label"])
    for k,v in case["uniform"].items():
        if k in scores["uniform"]:
            assert abs(scores["uniform"][k]-v)<1e-8
    return dict(game=case["game"], seed=case["seed"], ply=case["ply"], scores=scores,
                closestDistance=distances.min(0).tolist())


def game_cases(group):
    g = ROOT/group[0]["game"]
    rows = {r["ply"]:r for r in map(json.loads,(g/"candidate.jsonl").read_text().splitlines())}
    defender = "black" if read(g/"spec.json")["color"] == "white" else "white"
    frames = read(g/"replay.json")["frames"]
    return [compare(c,rows[c["ply"]]["roots"],frames[c["ply"]+1][defender]) for c in group]


def main():
    p = read(DESIGN)
    source = ROOT/p["source"]/"review.json"
    review = read(source)
    by_game = defaultdict(list)
    for c in review["cases"]:
        if c["roots"]>32 and c["live"] and c["label"]!=replies.END:
            by_game[c["game"]].append(c)
    with ProcessPoolExecutor(6,initializer=replies.start,initargs=(p["model"],)) as pool:
        rows = [r for group in pool.map(game_cases,by_game.values()) for r in group]
    assert len(rows)==review["scoredWide"]==219
    families = defaultdict(list)
    for r in rows:
        scores = r["scores"]
        families[r["seed"]].append([scores[a]["brier"]-scores[b]["brier"] for a,b in
                                    (("uniform","visibility"),("uniform","enemyPieces"),("visibility","enemyPieces"))])
    sums = np.array([np.sum(g,axis=0) for g in families.values()])
    sizes = np.array([len(g) for g in families.values()])
    indices = np.random.default_rng(p["seed"]).integers(len(sizes),size=(20000,len(sizes)))
    boot = sums[indices].sum(1)/sizes[indices].sum(1)[:,None]
    gains = {name:dict(mean=sums[:,i].sum()/sizes.sum(), paired95=np.quantile(boot[:,i],[.025,.975]).tolist())
             for i,name in enumerate(("visibilityVsUniform","piecesVsUniform","piecesVsVisibility"))}
    result = dict(examples=len(rows),families=len(families),gains=gains,
                  scores={arm:{k:np.mean([r["scores"][arm][k] for r in rows]) for k in ("brier","top4")}
                          for arm in ("uniform","visibility","enemyPieces")},
                  sourceHash=sha(source),designHash=sha(DESIGN),runnerHash=sha(Path(__file__)),rows=rows)
    save(ROOT/"results"/p["id"]/"review.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="rows"}))


if __name__ == "__main__":
    with compute_slot("postgame decomposition of the actual defender's private view"):
        main()
