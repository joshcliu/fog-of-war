"""Score search-guided rollouts by actual points on independent seeds."""
from collections import Counter, defaultdict
from itertools import islice
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.branch_iteration.private_rollout_targets import measure, private_views, score
from benchmarks.submission_composition.study import read, save, sha
from submission.fogitos_v5.arena_logging import PREFIX, decode_line


def private_value(folder, absolute_ply, wire_move, wire_view):
    with (folder / "stderr.txt").open() as stream:
        for line in stream:
            if not line.startswith(PREFIX):
                continue
            header = json.loads(line[len(PREFIX):])
            if header.get("event") != "decision" or header.get("ply") != absolute_ply:
                continue
            assert header["move"] == wire_move
            payload = decode_line(line).get("detail") or {}
            views = payload.get("privateObservations")
            if not views:
                return .5, "view unavailable"
            assert views[-1] == wire_view
            g = payload.get("kingGuard") or {}
            if (not g.get("completed") or g.get("endpoint") != absolute_ply
                    or g.get("digest") != payload.get("digest") or payload.get("error")):
                return .5, "unavailable scan"
            value = (g.get("values") or {}).get(wire_move)
            if value is None or not math.isfinite(value):
                return .5, "missing move value"
            return (1 + min(1., max(-1., value))) / 2, "native search"
    return .5, "unavailable record"


def run(path, stage):
    plan = read(path)
    spec = read(plan[stage])
    folder = Path(spec["output"])
    audit = folder / "wire-review.json"
    assert read(audit)["cleanExits"] == 2 * len(spec["jobs"])
    out = Path(plan["output"]) / stage
    out.mkdir(parents=True, exist_ok=False)
    save(out / "protocol.json", plan)
    inputs = [Path(path), Path(__file__), Path(plan[stage]), audit,
              Path("submission/fogitos_v5/arena_logging.py"), Path("benchmarks/branch_iteration/private_rollout_targets.py")]
    save(out / "pins.json", {str(f.resolve().relative_to(ROOT)):sha(f) for f in inputs})
    tables, statuses, receipts = {}, Counter(), []
    for job in spec["jobs"]:
        c = spec["cases"][str(job["parent"])]
        action = c["actions"][job["action"]]
        if action not in {c["policy"]["native"], c["policy"]["diverse"]}:
            continue
        case = tables.setdefault(c["id"], dict(family=c["originSeed"], native=c["policy"]["native"],
            returns=defaultdict(lambda: defaultdict(dict)), forecasts=defaultdict(lambda: defaultdict(dict))))
        branch = folder / f"branch-{job['index']:04d}"
        result = read(branch / "result.json")
        assert result["job"] == job and result["status"] == "complete"
        points = score(result["result"], c["side"] == "white")
        h = plan["horizon"]
        if result["plies"] <= h:
            value, status = points, "early terminal"
        else:
            with (branch / "moves.jsonl").open() as f:
                played = [json.loads(line)["move"] for line in islice(f, h+1)]
            assert played[0] == action and len(played) == h+1
            private = branch / c["side"]
            views = private_views(private / "private-rpc.jsonl")
            try:
                last = list(islice(views, h))
            finally:
                views.close()
            assert len(last) == h
            value, status = private_value(private, c["ply"] + h, played[-1], last[-1])
        statuses[status] += 1
        receipts.append(dict(index=job["index"], case=c["id"], action=action, points=points,
                             teacher=value, source=status))
        for name, target in (("returns", points), ("forecasts", value)):
            bucket = case[name][job["opponent"]][action]
            assert job["repeat"] not in bucket
            bucket[job["repeat"]] = target
    for case in tables.values():
        for name in ("returns", "forecasts"):
            for arms in case[name].values():
                for action, bucket in arms.items():
                    assert set(bucket) == set(range(spec["repeats"]))
                    arms[action] = [bucket[i] for i in range(spec["repeats"])]
    results, changes = measure(list(tables.values()))
    coverage = (statuses["early terminal"] + statuses["native search"]) / sum(statuses.values())
    passed = coverage >= .8 and all(r[k]["paired95"][0] > 0 for r in results.values()
                                    for k in ("short", "shortMinusTerminal"))
    save(out / "targets.json", receipts)
    save(out / "result.json", dict(coverage=coverage, statuses=statuses, results=results, changes=changes,
                                    qualifies=stage=="fresh" and passed))
    print(dict(coverage=coverage, statuses=statuses, pointsOverNative={d:r["short"]["gainPoints"]
        for d,r in results.items()}, pointsOverTerminal={d:r["shortMinusTerminal"]["gainPoints"]
        for d,r in results.items()}))


if __name__ == "__main__":
    path, stage = sys.argv[1:]
    assert stage in ("historical", "fresh")
    with compute_slot("search-leaf-returns-" + stage):
        run(path, stage)
