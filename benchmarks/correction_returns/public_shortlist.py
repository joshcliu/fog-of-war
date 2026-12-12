"""Can a separate, private move proposer supply a two-action learning problem?"""
from collections import Counter
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.public_prior.inference import Prior
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT/"benchmarks/plans/local-search-public-shortlist-2026-11-14-v1.json"


def private_pair(row, feature, prior, count):
    guard = row["kingGuard"]
    if (row["ply"] < 24 or row["source"] != "search" or row["error"] is not None or not guard
            or not guard.get("completed") or (row["endpoint"],row["digest"])!=(guard["endpoint"],guard["digest"])):
        return None
    n = guard["worlds"]
    original = row["move"]
    count["completedFromPly24"] += 1
    if n <= 0 or guard["counts"].get(original) != [n,0] or not math.isfinite(guard["values"].get(original,math.nan)):
        return None
    probabilities = prior(feature)
    assert set(probabilities) == set(feature["legal"]) and abs(sum(probabilities.values()) - 1.) < 1e-5
    proposed = min(probabilities,key=lambda m:(-probabilities[m],m))
    count["modelEvaluated"] += 1
    if proposed == original:
        return None
    count["differentMove"] += 1
    if guard["counts"].get(proposed) != [n,0]:
        return None
    value = guard["values"].get(proposed,math.nan)
    if not math.isfinite(value):
        return None
    count["bothZeroRiskAndValued"] += 1
    if value < guard["values"][original] - .10:
        return None
    return dict(original=original,alternative=proposed,worlds=n,values=[guard["values"][original],value],
                publicProbabilities=[probabilities[original],probabilities[proposed]])


def main():
    plan = read(PLAN)
    roster = read(ROOT/plan["input"])
    model_path = ROOT/plan["model"]
    prior = Prior(model_path)
    out = ROOT/plan["output"]
    if out.is_dir() and any(out.iterdir()):
        raise FileExistsError(out)
    parents, pins = [], {}
    count = Counter()
    for name in roster["gameFolders"]:
        folder = ROOT/name
        for f in ("summary.json", "replay.json", "candidate.jsonl"):
            k = str(Path(name)/f)
            assert sha(ROOT/k) == roster["hashes"][k]
            pins[k] = roster["hashes"][k]
        # Only these pre-game fields of the independently pinned metadata are used.
        metadata = read(folder/"summary.json")
        spec = {k:metadata[k] for k in ("id","opponent","seed","color")}
        frames = read(folder/"replay.json")["frames"]
        with (folder/"candidate.jsonl").open() as handle:
            rows = {r["ply"]:r for r in map(json.loads,handle)}
        side = spec["color"]
        actor = Stream(side)
        seat = int(side == "black")
        for ply, frame in enumerate(frames[:-1]):
            feature = actor.observe(frame[side],frame["clocks"][seat])
            if feature is None:
                continue
            row = rows.pop(ply)
            assert row["move"] in feature["legal"] and abs(row["inputClockSeconds"]-feature["clock"]) < 1e-5
            pair = private_pair(row,feature,prior,count)
            if pair is not None:
                parents.append(dict(game=spec["id"],seed=spec["seed"],side=side,opponent=spec["opponent"],ply=ply,**pair))
                break
            actor.record(row["move"])
        else:
            assert not rows
    assert len(roster["gameFolders"]) == 72
    families = {(r["opponent"],r["seed"]) for r in parents}
    colors = Counter(r["side"] for r in parents)
    opponents = Counter(r["opponent"] for r in parents)
    save(out/"parents.json",parents)
    save(out/"input-pins.json",pins)
    result = dict(games=72,parents=len(parents),families=len(families),colors=colors,opponents=opponents,
                  checksUntilFirst=count,modelSha=sha(model_path),sourceSha=sha(Path(__file__)),
                  protocolSha=sha(PLAN),parentsSha=sha(out/"parents.json"),
                  passed=len(families)>=24 and min(colors["white"],colors["black"])>=8 and len(opponents)>=3,
                  strengthGames=0)
    save(out/"result.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("private search and public-model shortlist supply"):
        main()
