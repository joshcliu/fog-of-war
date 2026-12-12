"""Grade the clock-by-solver-share factorial using complete seed-pair blocks."""
from random import Random
from statistics import mean

ARMS = ("stock", "stock_short", "plus", "plus_short")
CLOCKS = ("stock", "plus")


def summarize(rows, plan, draws=20_000):
    indexed = {(r["panel"], r["arm"], r["pair"], r["color"]): r for r in rows}
    expected = {(op, arm, i, c) for op, p in plan["panels"].items()
                for arm in ARMS for i in range(p["pairs"]) for c in ("white", "black")}
    if set(indexed) != expected or len(indexed) != len(rows):
        raise ValueError("Incomplete or repeated seed block")
    rng = Random(3781181)
    result = {}
    for op, spec in plan["panels"].items():
        n = spec["pairs"]
        arms = {}
        pairs = {}
        for arm in ARMS:
            records = [indexed[op, arm, i, c] for i in range(n) for c in ("white", "black")]
            scores = [r["points"] for r in records]
            pairs[arm] = [(scores[2*i] + scores[2*i+1])/2 for i in range(n)]
            arms[arm] = dict(games=2*n, points=sum(scores), wins=scores.count(1),
                             draws=scores.count(.5), losses=scores.count(0),
                             white=sum(scores[::2]), black=sum(scores[1::2]),
                             minFinalBank=min(r["candidateClock"] for r in records))
            for measure in ("iterationsPerSecond", "expansionsPerSecond", "waitFraction"):
                arms[arm][measure] = mean(r[measure] for r in records)
        effects = {c: [a-b for a,b in zip(pairs[c+"_short"], pairs[c])] for c in CLOCKS}
        effects["average"] = [(a+b)/2 for a,b in zip(effects["plus"], effects["stock"])]
        effects["interaction"] = [a-b for a,b in zip(effects["plus"], effects["stock"])]
        estimates = {}
        for name, values in effects.items():
            samples = sorted(sum(rng.choices(values, k=n))/n for _ in range(draws))
            estimates[name] = dict(mean=mean(values), paired95=[
                samples[int(.025*draws)], samples[int(.975*draws)-1]])
        gains = {c: arms[c+"_short"]["iterationsPerSecond"]/arms[c]["iterationsPerSecond"]-1
                 for c in CLOCKS}
        result[op] = dict(arms=arms, effects=estimates, iterationRateGain=gains)
    primary = result["v10-rc19"]["effects"]["average"]
    gates = dict(effect=primary["mean"] >= .03 and primary["paired95"][0] > 0,
                 v9Transfer=result["v9-rc3"]["effects"]["average"]["mean"] >= 0,
                 mechanism=min(result["v10-rc19"]["iterationRateGain"].values()) >= .05,
                 clocks=min(r["candidateClock"] for r in rows) >= 10,
                 integrity=all(r["failedSide"] is None and not r["infra"] for r in rows))
    verdict = "advance to independent confirmation" if all(gates.values()) else (
        "evidence of harm" if primary["paired95"][1] < 0 else "did not qualify")
    return dict(decision=verdict, gates=gates, panels=result)


def self_test():
    plan = {"panels": {op: {"pairs": 2} for op in ("v10-rc19", "v9-rc3")}}
    for change, wanted in ((.5, "advance to independent confirmation"), (0, "did not qualify"),
                           (-.5, "evidence of harm")):
        rows = [dict(panel=op, arm=arm, color=c, pair=i, points=.5 + (change if arm.endswith("_short") else 0),
                     candidateClock=50, iterationsPerSecond=100+10*arm.endswith("_short"),
                     expansionsPerSecond=25, waitFraction=.3, failedSide=None, infra=False)
                for op in plan["panels"] for arm in ARMS for i in range(2) for c in ("white","black")]
        result = summarize(rows, plan, draws=200)
        if result["decision"] != wanted or result["panels"]["v10-rc19"]["effects"]["interaction"]["mean"] != 0:
            raise ValueError("Unexpected grading fixture")
    try:
        summarize(rows + [rows[0]], plan, draws=200)
    except ValueError:
        return
    raise AssertionError("Duplicate result was accepted")
