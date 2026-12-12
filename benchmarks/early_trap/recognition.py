"""Test which forcing opportunities players take, conditional on one actually being available."""
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def describe(folder, index, winners, actual):
    frames = read(ROOT / folder / "replay.json")["frames"]
    b = FowBoard()
    for f in frames[1:index+1]:
        b.push_uci(f["move"])
    assert frames[index+1]["move"] == actual
    menu = {m.uci(): m for m in fow_moves(b)}
    forcing = [menu[a] for a in winners]
    tactical = any(b.is_capture(m) or m.promotion for m in forcing)
    bank = frames[index]["clocks"][int(not b.turn)]
    return dict(game=folder, ply=index, hit=actual in winners,
                signature="capture_or_promotion" if tactical else "all_quiet",
                clock="under30" if bank < 30 else ("30to90" if bank < 90 else "90plus"))


def group(rows, feature):
    classes = sorted({r[feature] for r in rows})
    return {k: [sum(r["hit"] for r in rows if r[feature] == k),
                sum(r[feature] == k for r in rows)] for k in classes}


def audit(out):
    out.mkdir(exist_ok=False)
    prior = ROOT / "results/local-opponent-trap-conversion-2026-11-15-v1/audit.json"
    first = ROOT / "results/sketch5-early-king-trap-2026-11-15-v1/seal.json"
    second = ROOT / "results/local-private-forcing-attacks-2026-11-15-v1/actual-opportunities.json"
    save(out / "design.json", dict(pins={str(f.relative_to(ROOT)): sha(f) for f in (prior, first, second)},
        method="Descriptive retrospective prediction of whether the acting bot will play a truly forcing move when one exists. Learn Laplace-smoothed rates from all 63 original opponent opportunities. Predict all 54 positions of a separate 168-game archive where the actor is frozen Fogitos. Compare an overall constant with two prespecified one-feature models, capture/promotion present among forcing moves versus all quiet, and clock bank below 30, from 30 to under 90, or at least 90 seconds. Back off to the constant for an empty training cell. Flag a feature for one private-root experiment if validation Brier score improves at least .01 and each represented validation cell has >=5 distinct games. Report cell counts, game-clustered bootstrap intervals on the differences, and role/roster shift; never infer causality or use the factual board at play."))
    path_by_id = {g["id"]: g["folder"] for g in read(first)["games"]}
    train = [describe(path_by_id[r["id"]], r["ply"]+1, r["forcingMoves"], r["opponentMove"])
             for r in read(prior)["positions"]]
    validation = [describe(r["game"], r["ply"], r["attacks"], r["native"]) for r in read(second)]
    assert not ({r["game"] for r in train} & {r["game"] for r in validation})
    prior_rate = (1 + sum(r["hit"] for r in train)) / (2 + len(train))
    loss = lambda forecast, row: (forecast - float(row["hit"]))**2
    reference = sum(loss(prior_rate, r) for r in validation)/len(validation)
    result = {}
    import random
    for feature in ("signature", "clock"):
        fitted = group(train, feature)
        rates = {k: (a+1)/(n+2) for k, (a, n) in fitted.items()}
        delta = {}
        for r in validation:
            diff = loss(prior_rate, r) - loss(rates.get(r[feature], prior_rate), r)
            delta.setdefault(r["game"], []).append(diff)
        cells = group(validation, feature)
        families = {k: len({r["game"] for r in validation if r[feature] == k}) for k in cells}
        gains = list(delta.values())
        def mean(rows):
            return sum(map(sum, rows))/sum(map(len, rows))
        rng = random.Random(121335979)
        draws = sorted(mean(rng.choices(gains, k=len(gains))) for _ in range(5000))
        improvement = mean(gains)
        result[feature] = dict(train=fitted, validation=cells, validationGames=families,
            validationBrier=reference-improvement, improvement=improvement,
            paired95=[draws[124], draws[4874]], passed=improvement >= .01 and min(families.values()) >= 5)
    save(out / "report.json", dict(constant=reference, features=result, train=train, validation=validation))
    print(reference, result)


if __name__ == "__main__":
    with compute_slot("compare clocks and capture salience on two independent game archives"):
        audit(Path(sys.argv[1]))
