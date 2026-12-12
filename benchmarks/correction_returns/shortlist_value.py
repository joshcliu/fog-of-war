"""Fit a two-feature private move selector using disjoint origin families."""
from collections import Counter, defaultdict
import hashlib
import math
from statistics import mean

import numpy as np

OPPONENTS = ("release", "misty-resolve")


def assign_splits(games):
    families = defaultdict(set)
    for g in games:
        if g["stage"] == "population":
            families[g["opponent"]].add(g["seed"])
    result = {}
    for opponent, seeds in families.items():
        assert len(seeds) == 12
        def order(seed):
            return hashlib.sha256(f"fogitos-220110:{opponent}:{seed}".encode()).digest()
        for index, seed in enumerate(sorted(seeds, key=order)):
            result[opponent, seed] = ("train" if index < 6 else "validation" if index < 9 else "test")
    return result


def features(pair):
    original, other = pair["publicProbabilities"]
    ratio = math.log(max(other, 1e-9) / max(original, 1e-9))
    a, b = pair["values"]
    return [min(6., max(-6., ratio)), b-a]


def family(case):
    return (case["originOpponent"], case["originSeed"])


def gains(cases, points, choices, opponent, comparison):
    by_family = defaultdict(list)
    for c in cases:
        scores = points[c["index"], opponent]
        by_family[family(c)].append(scores[int(choices[c["index"]])] - scores[comparison])
    return {k: mean(v) for k, v in by_family.items()}


def interval(values):
    rng = np.random.default_rng(2201119901)
    strata = sorted({k[0] for k in values})
    draws = np.zeros(5000)
    for opponent in strata:
        data = np.array([values[k] for k in sorted(values) if k[0] == opponent])
        draws += rng.choice(data, size=(len(draws),len(data))).sum(axis=1)
    return np.quantile(draws / len(values), [.025, .975]).tolist()


def fit(cases, points):
    x = np.array([c["privateFeatures"] for c in cases])
    counts = Counter(map(family, cases))
    weights = np.array([1. / (len(counts) * counts[family(c)]) for c in cases])
    y = np.array([mean(points[c["index"], o][1] - points[c["index"], o][0] for o in OPPONENTS)
                  for c in cases])
    center = weights @ x
    scale = np.sqrt(weights @ ((x-center)**2))
    scale[scale < 1e-9] = 1.
    z = (x-center)/scale
    intercept = float(weights @ y)
    coef = np.linalg.solve(z.T @ (weights[:,None]*z) + .25*np.eye(z.shape[1]),
                           z.T @ (weights*(y-intercept)))
    return dict(center=center.tolist(), scale=scale.tolist(), intercept=intercept, coef=coef.tolist())


def predict(model, c):
    return model["intercept"] + sum(b*(x-u)/s for x,u,s,b in
        zip(c["privateFeatures"],model["center"],model["scale"],model["coef"],strict=True))


def compare(plan, rows):
    assert len(rows) == len(plan["jobs"]) == 16*len(plan["cases"])
    entries = {}
    for r in rows:
        j = r["job"]
        assert j == plan["jobs"][j["index"]]
        key = j["parent"], j["opponent"], j["repeat"], j["action"]
        assert key not in entries and r["status"] in ("complete","censored")
        entries[key] = r
    points = {}
    counts = Counter(r["status"] for r in rows)
    for c in plan["cases"].values():
        for o in OPPONENTS:
            totals = [0.,0.]
            for rep in range(4):
                a,b = [entries[c["index"],o,rep,i] for i in (0,1)]
                assert a["receipt"] == b["receipt"] and a["job"]["seed"] == b["job"]["seed"]
                for i,r in enumerate((a,b)):
                    if r["status"] == "censored":
                        assert r["result"] == "*"
                        continue
                    y = r["result"]
                    assert y in ("1-0","0-1","1/2-1/2")
                    totals[i] += .5 if y=="1/2-1/2" else float((y=="1-0") == (c["side"]=="white"))
            points[c["index"],o] = [p/4 for p in totals]
    result = dict(passed=False, branches=len(rows), statuses=dict(counts), testOpened=False)
    if counts["censored"]:
        return dict(result, reason="censored continuations")
    train, valid, test = [[c for c in plan["cases"].values() if c["split"]==s]
                          for s in ("train","validation","test")]
    if not all((train,valid,test)):
        return dict(result, reason="empty partition")
    model = fit(train, points)
    policies = []
    for threshold in (0., .025, .05):
        choices = {c["index"]:predict(model,c)>threshold for c in valid}
        gain = {o:mean(gains(valid,points,choices,o,0).values()) for o in OPPONENTS}
        policies.append(dict(threshold=threshold,gain=gain,switches=sum(choices.values())))
    winner = max(policies,key=lambda p:(min(p["gain"].values()), p["threshold"]))
    result.update(model=model,validation=policies,
                  splits={c[0]["split"]:len(set(map(family,c))) for c in (train,valid,test)})
    if min(winner["gain"].values())<=0:
        return dict(result,reason="validation favors keeping all moves against at least one opponent")
    choices = {c["index"]:predict(model,c)>winner["threshold"] for c in test}
    switches = {family(c) for c in test if choices[c["index"]]}
    keeps = {family(c) for c in test if not choices[c["index"]]}
    coverage = (len(switches|keeps)>=6 and min(len(switches),len(keeps))>=3 and
                len({c["originOpponent"] for c in test})==3)
    result.update(testOpened=True,threshold=winner["threshold"],switchFamilies=len(switches),
                  keepFamilies=len(keeps),testCases=len(test),switches=sum(choices.values()),test={})
    for o in OPPONENTS:
        keep = gains(test,points,choices,o,0)
        switch = gains(test,points,choices,o,1)
        bounds = interval(keep)
        totals = [sum(4*points[c["index"],o][p(c)] for c in test)
                  for p in (lambda c:0, lambda c:1, lambda c:int(choices[c["index"]]))]
        result["test"][o] = dict(keepSwitchSelectedPoints=totals,comparisons=4*len(test),
            vsKeep=mean(keep.values()),vsAlwaysSwitch=mean(switch.values()),vsKeepInterval=bounds,
            passed=coverage and bounds[0]>0 and mean(switch.values())>0 and mean(keep.values())>0)
    result["passed"] = all(v["passed"] for v in result["test"].values())
    return result
