"""Freeze a private comparison of search proposals before scoring either cohort."""
from collections import defaultdict
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def select(case, row):
    native, four = case["policy"]["native"], case["policy"]["diverse"]
    if row["move"] != native or row["ply"] != case["ply"]:
        raise ValueError("Decision trace does not match the registered native choice")
    result = dict(id=case["id"], group=case["originSeed"], native=native, four=four, selected=native)
    if native == four:
        return dict(**result, reason="same move")
    g = row.get("kingGuard") or {}
    if (not g.get("completed") or row.get("error") or
            (g.get("endpoint"), g.get("digest")) != (row["ply"], row.get("digest"))):
        return dict(**result, reason="unavailable risk scan")
    options = (native, four)
    n = g.get("worlds", 0)
    if not n or any(g["counts"].get(a, [0])[0] != n or
                    not math.isfinite(g["values"].get(a, math.nan)) for a in options):
        return dict(**result, reason="missing move evidence")
    values = [g["values"][a] for a in options]
    risks = [g["counts"][a][1] for a in options]
    approved = values[1] > values[0] and risks[1] <= risks[0]
    result.update(selected=four if approved else native, reason="search agrees" if approved else "keep native",
                  nativeValues=values, sampledLosses=risks, worlds=n)
    return result


def freeze(plan, out, path):
    out.mkdir(exist_ok=False)
    pins = {Path(path), Path(__file__)}
    choices = {}
    for cohort in ("historical", "fresh"):
        panel_file, job_file = map(Path, plan[cohort])
        pins.update((panel_file, job_file))
        origins = {r["spec"]["id"]: r["spec"] for r in read(panel_file) if r["status"] == "complete"}
        rows = []
        games = read(job_file)["cases"]
        assert set(origins) == {c["id"] for c in games.values()}
        for c in games.values():
            spec = origins[c["id"]]
            f = Path(spec["directory"]) / "opponent.jsonl"
            pins.add(f)
            with f.open() as stream:
                row, = [r for r in map(json.loads, stream) if r["ply"] == c["ply"]]
            rows.append(select(c, row))
        choices[cohort] = rows
    save(out / "protocol.json", plan)
    save(out / "pins.json", {str(f.resolve().relative_to(ROOT)):sha(f) for f in pins})
    save(out / "choices.json", choices)
    save(out / "freeze.json", dict(choiceHash=sha(out / "choices.json"), planHash=sha(path)))
    print({k: sum(r["selected"] != r["native"] for r in rows) for k, rows in choices.items()})


def paired_interval(rows):
    import numpy as np
    by_seed = defaultdict(list)
    for seed, value in rows:
        by_seed[seed].append(value)
    groups = list(by_seed.values())
    values = np.array([sum(g) for g in groups])
    lengths = np.array([len(g) for g in groups])
    ids = np.random.default_rng(151163844).integers(0, len(groups), (20000, len(groups)))
    return np.quantile(values[ids].sum(axis=1) / lengths[ids].sum(axis=1), [.025, .975]).tolist()


def score(plan, cohort, out):
    assert sha(out / "choices.json") == read(out / "freeze.json")["choiceHash"]
    rows = {r["id"]:r for r in read(out / "choices.json")[cohort]}
    job_plan = read(plan[cohort][1])
    folder = Path(job_plan["output"])
    audit = folder / "wire-review.json"
    if not audit.exists():
        raise ValueError("Complete the parent independent wire review before scoring")
    reviewed = read(audit)
    assert reviewed["cleanExits"] == 2 * len(job_plan["jobs"])
    scores = defaultdict(lambda: defaultdict(dict))
    for job in job_plan["jobs"]:
        branch = read(folder / f"branch-{job['index']:04d}" / "result.json")
        case = job_plan["cases"][str(job["parent"])]
        assert branch["job"] == job and branch["status"] == "complete"
        outcome = branch["result"]
        assert outcome in ("1-0", "0-1", "1/2-1/2")
        points = .5 if outcome == "1/2-1/2" else float((outcome == "1-0") == (case["side"] == "white"))
        action = case["actions"][job["action"]]
        bucket = scores[job["opponent"]][(case["id"], action)]
        assert job["repeat"] not in bucket
        bucket[job["repeat"]] = points
    repeats = job_plan["repeats"]
    result = {}
    for defender, data in scores.items():
        totals = defaultdict(float)
        deltas = defaultdict(list)
        for r in rows.values():
            points = {}
            for arm in ("selected", "native", "four"):
                outcomes = data[(r["id"], r[arm])]
                assert set(outcomes) == set(range(repeats))
                points[arm] = sum(outcomes.values())
                totals[arm] += points[arm]
            for control in ("native", "four"):
                deltas[control].append((r["group"], (points["selected"] - points[control]) / repeats))
        result[defender] = dict(points=totals, denominator=len(rows) * repeats,
            paired95={k:paired_interval(v) for k, v in deltas.items()})
    changes = sum(r["selected"] != r["native"] for r in rows.values())
    passed = changes >= 4 and all(v[0] > 0 for r in result.values() for v in r["paired95"].values())
    answer = dict(cohort=cohort, changes=changes, result=result, wireAudit=sha(audit),
                  qualified=cohort == "fresh" and passed)
    save(out / (cohort + "-score.json"), answer)
    print(answer)


if __name__ == "__main__":
    plan_path, stage = sys.argv[1:]
    plan = read(plan_path)
    out = Path(plan["output"])
    with compute_slot(plan["id"] + "-" + stage):
        if stage == "freeze":
            freeze(plan, out, plan_path)
        elif stage in ("historical", "fresh"):
            score(plan, stage, out)
        else:
            raise ValueError("Unknown stage")
