"""Estimate shared and opponent-dependent terminal action value from independent repeats."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations, permutations
from pathlib import Path
import json
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.private_style_filter import fingerprint
from benchmarks.submission_composition.study import read, save, sha

PLAN = Path(__file__).with_name("paired_style_signal.json")
DEFENDERS = ("release", "misty-resolve")
NAMES = ("sharedSquared", "interactionSquared", "sharedMinusInteraction", "sameVsOther",
         "sameVsPooled", "pooledVsCoin", "sameVsCoin", "otherVsCoin")


def compare(table):
    """Rows are independent repeats, columns are the two defenders' action gaps."""
    shared = table.mean(axis=1)
    diff = (table[:, 0] - table[:, 1]) / 2
    estimates = []
    for i, j in permutations(range(len(table)), 2):
        # A chosen action gains half of its difference versus an unbiased tie.
        same = np.mean(np.sign(table[i]) * table[j]) / 2
        other = np.mean(np.sign(table[i, ::-1]) * table[j]) / 2
        pooled = np.sign(shared[i]) * shared[j] / 2
        common, style = shared[i] * shared[j], diff[i] * diff[j]
        estimates.append([common, style, common-style, same-other, same-pooled, pooled, same, other])
    return np.array(estimates).mean(axis=0)


def origin(data):
    name, c, folder, jobs = data
    root = ROOT / "results" / name
    prefix = read(folder / "prefix.json")
    base = FowBoard()
    prior = Counter({position_key(base): 1})
    for e in prefix:
        base.push_uci(e["move"])
        prior[position_key(base)] += 1
    assert len(prefix) == c["ply"] and base.turn == (c["side"] == "white")
    values, receipt, repeats = {}, {}, set()
    plies = 0
    hashes = {}
    reasons = Counter()
    for j in jobs:
        d = root / f"branch-{j['index']:04d}"
        result = read(d / "result.json")
        assert result["job"] == j and result["status"] == "complete"
        for side in ("white", "black"):
            assert read(d / side / "exit.json")["returncode"] == 0
        assert read(d / "execution/execution.json")["returncode"] == 0
        steps = [json.loads(l) for l in (d / "moves.jsonl").read_text().splitlines()]
        first = steps[0]
        action = c["actions"][j["action"]]
        assert first["source"] == "forced" and first["move"] == action and first["elapsed"] == c["rootSeconds"]
        k = (j["opponent"], j["repeat"])
        match = (result["receipt"], first["clocks"], j["seed"])
        assert receipt.setdefault(k, match) == match, (name, c["id"], k)
        assert len(steps) == result["plies"]
        b = base.copy(stack=False)
        counts = prior.copy()
        for step in steps:
            assert outcome(b, counts) is None
            b.push_uci(step["move"])
            counts[position_key(b)] += 1
        assert outcome(b, counts) == (result["result"], result["reason"])
        value = 0.5 if result["result"] == "1/2-1/2" else float((result["result"] == "1-0") == base.turn)
        assert (k, action) not in values
        values[k, action] = value
        repeats.add(j["repeat"])
        reasons[result["reason"]] += 1
        plies += len(steps)
        hashes[j["index"]] = [sha(d/"result.json"), sha(d/"moves.jsonl")]
    order = sorted(repeats)
    assert len(set(c["actions"])) == len(c["actions"])
    assert len(receipt) == len(order) * 2
    for op in DEFENDERS:
        assert len({receipt[op, r][2] for r in order}) == len(order)
        for a in c["actions"]:
            assert all(((op,r),a) in values for r in order)
    pairs = []
    for a, b in combinations(sorted(c["actions"]), 2):
        gap = np.array([[values[(op, r), a] - values[(op, r), b] for op in DEFENDERS] for r in order])
        pairs.append(dict(actions=[a,b], gap=gap.tolist(), measured=compare(gap).tolist()))
    return dict(cohort=name, id=c["id"], side=c["side"], ply=c["ply"], opening=fingerprint([e["move"] for e in prefix]),
                seed=c["originSeed"], n=len(jobs), plies=plies, reasons=reasons, hashes=hashes, pairs=pairs)


def summarize(rows, seed):
    groups = defaultdict(list)
    for c in rows:
        if c["pairs"]:
            groups[c["opening"]].append(np.mean([p["measured"] for p in c["pairs"]],axis=0))
    group = np.array([np.mean(v,axis=0) for v in groups.values()])
    rng = np.random.default_rng(seed)
    draws = group[rng.integers(len(group),size=(10000,len(group)))].mean(axis=1)
    bounds = np.quantile(draws,[.025,.975],axis=0).T
    return dict(openings=len(groups), origins=sum(bool(r["pairs"]) for r in rows), pairs=sum(len(r["pairs"]) for r in rows),
                metrics={k:dict(mean=float(x),interval=v.tolist()) for k,x,v in zip(NAMES,group.mean(axis=0),bounds,strict=True)})


def main():
    p = read(PLAN)
    out = ROOT / "results" / p["id"] / "registered-archives"
    out.mkdir(exist_ok=False)
    save(out/"protocol.json", p)
    try:
        jobs, pins = [], {}
        for n in p["cohorts"]:
            d = ROOT/"results"/n
            s = read(d/"protocol.json")
            registered = ROOT/"benchmarks/plans"/(n+".json")
            if n == "sketch5-residual-clock-returns-2026-11-17-v1":
                registered = ROOT/"results/sketch5-residual-clock-choices-2026-11-17-v1/returns-plan.json"
            assert read(registered) == s and s["opponents"] == list(DEFENDERS)
            pins[n] = dict(protocol=sha(d/"protocol.json"), review=sha(d/"review.json"))
            by = defaultdict(list)
            for j in s["jobs"]:
                by[j["parent"]].append(j)
            for parent, chunks in by.items():
                c = s["cases"][str(parent)]
                jobs.append((n,c,ROOT/s["discovery"]/c["id"],chunks))
        with ProcessPoolExecutor(4) as pool:
            rows = list(pool.map(origin, jobs, chunksize=3))
        save(out/"origins.json", rows)
        split = len(p["cohorts"]) // 2
        groups = dict(all=rows,first=[r for r in rows if r["cohort"] in p["cohorts"][:split]],
                             later=[r for r in rows if r["cohort"] in p["cohorts"][split:]])
        scores={label:summarize(data,p["seed"]) for label,data in groups.items()}
        per = {n:summarize([r for r in rows if r["cohort"]==n],p["seed"]) for n in p["cohorts"]}
        def gate(metrics):
            return all(scores["all"]["metrics"][m]["interval"][0]>0 and
                       all(scores[half]["metrics"][m]["mean"]>0 for half in ("first","later")) for m in metrics)
        summary=dict(branches=sum(r["n"] for r in rows), legalPlies=sum(r["plies"] for r in rows), statuses=dict(
            sum((Counter(r["reasons"]) for r in rows),Counter())), groups=scores, cohorts=per, pins=pins, rowsSha=sha(out/"origins.json"),
            protocolSha=sha(PLAN), codeSha=sha(Path(__file__)), eligibleSpecialization=gate(["interactionSquared","sameVsPooled"]),
            eligibleShared=gate(["sharedSquared","pooledVsCoin"]))
        save(out/"review.json",summary)
        print(summary["branches"],summary["legalPlies"],scores["all"],summary["eligibleSpecialization"],summary["eligibleShared"])
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)))
        raise


if __name__ == "__main__":
    with compute_slot("paired terminal action advantages by defender"):
        main()
