"""Train, cross-check, and freeze population action preferences before any new game."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.population_advantage import decide, fit

DEFENDERS = ("release", "misty-resolve")
ARMS = {"population": DEFENDERS, "releaseOnly": DEFENDERS[:1], "resolveOnly": DEFENDERS[1:]}


def examples(plan):
    protocols = {}
    training = read(ROOT / plan["trainingRows"])
    for row in training:
        name = row["study"]
        if name not in protocols:
            spec = read(ROOT / "results" / name / "protocol.json")
            by_id = {c["id"]: c for c in spec["cases"].values()}
            jobs = defaultdict(list)
            for job in spec["jobs"]:
                jobs[job["parent"]].append(job)
            protocols[name] = by_id, jobs
        cases, jobs = protocols[name]
        case = cases[row["id"]]
        native = row["native"]
        assert native in case["actions"] and set(case["actions"]) == set(row["features"])
        raw = {s: defaultdict(dict) for s in DEFENDERS}
        receipts = {}
        for j in jobs[case["index"]]:
            f = ROOT / "results" / name / f"branch-{j['index']:04d}" / "result.json"
            r = read(f)
            assert r["status"] == "complete" and r["job"] == j
            side, repeat = j["opponent"], j["repeat"]
            key = side, repeat
            assert receipts.setdefault(key, r["receipt"]) == r["receipt"]
            move = case["actions"][j["action"]]
            assert repeat not in raw[side][move]
            assert r["reason"] in ("King capturable", "Threefold repetition", "50-move rule", "No legal moves")
            assert r["result"] in ("1-0", "0-1", "1/2-1/2")
            raw[side][move][repeat] = .5 if r["result"] == "1/2-1/2" else float((r["result"] == "1-0") == (case["side"] == "white"))
        repeats = sorted(raw[DEFENDERS[0]][native])
        assert len(repeats) >= 2 and all(set(raw[s]) == set(case["actions"]) for s in DEFENDERS)
        assert all(sorted(v) == repeats for side in raw.values() for v in side.values())
        row["returns"] = {s: {m: [v[r] for r in repeats] for m, v in arm.items()} for s, arm in raw.items()}
        for m in case["actions"]:
            assert sum(row["returns"]["release"][m]) / len(repeats) == row["points"][m]
        row["seed"] = case.get("originSeed", case.get("seed"))
        assert row["seed"] is not None
    return training


def run(plan):
    out = ROOT / plan["output"]
    out.mkdir(exist_ok=False)
    save(out / "protocol.json", plan)
    assert all(sha(ROOT / f) == h for f, h in plan["hashes"].items())
    rows = examples(plan)
    assert len({r["privateDigest"] for r in rows}) == len(rows)
    assert not {r["seed"] for r in rows} & set(plan["reservedSeeds"])
    assert not {r["family"] for r in rows} & set(plan["reservedOpenings"])
    groups = sorted({r["study"] for r in rows})
    cross = {}
    for source in groups:
        held = [r for r in rows if r["study"] == source]
        seeds = {r["seed"] for r in held}
        families = {r["family"] for r in held}
        prior = [r for r in rows if r["study"] != source and r["seed"] not in seeds and r["family"] not in families]
        models = {k: fit(prior, v) for k, v in ARMS.items()}
        changes = Counter()
        totals = {s: Counter() for s in DEFENDERS}
        for row in held:
            native = row["native"]
            selected = {"native": native, **{k: decide(m, row["features"], native)[0] for k, m in models.items()}}
            for k, a in selected.items():
                changes[k] += int(a != native)
                for s in DEFENDERS:
                    returns = row["returns"][s][a]
                    totals[s][k] += sum(returns) / len(returns)
        cross[source] = dict(held=len(held), train=len(prior), changes=changes, points=totals)
    models = {k: fit(rows, v) for k, v in ARMS.items()}
    save(out / "models.json", models)
    choices = {}
    for case, item in read(ROOT / plan["targetFeatures"]).items():
        native = item["actions"]["native"]
        assert set(item["features"]) == {native, item["actions"]["diverse"]}
        decisions = {k: decide(model, item["features"], native) for k, model in models.items()}
        choices[case] = dict(native=native, four=item["actions"]["diverse"],
                             moves={k: v[0] for k, v in decisions.items()},
                             gains={k: v[1] for k, v in decisions.items()})
    save(out / "choices.json", choices)
    save(out / "source-held-out.json", cross)
    training_games = sum(len(repeats) for row in rows for side in row["returns"].values() for repeats in side.values())
    summary = dict(trainingGames=training_games, positions=len(rows), openingFamilies=len({r["family"] for r in rows}),
                   targetPositions=len(choices), distinctMenus=sum(r["four"] != r["native"] for r in choices.values()),
                   switches={k: sum(r["moves"][k] != r["native"] for r in choices.values()) for k in ARMS},
                   crossStudyPoints={s: {arm: sum(v["points"][s][arm] for v in cross.values())
                                         for arm in ("native", *ARMS)} for s in DEFENDERS},
                   modelHash=sha(out / "models.json"), choiceHash=sha(out / "choices.json"))
    assert all(sha(ROOT / f) == h for f, h in plan["hashes"].items())
    save(out / "fit.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("fit paired population move preferences"):
        run(read(Path(sys.argv[1])))
