"""Validate the full sample and estimate point gain using matched seed families."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random

from comparison import ARMS, COLORS, FAMILIES, REPEATS, checked_pair, seeds, sha256


def read(path):
    return json.loads(path.read_text())


def unzip(path):
    with gzip.open(path, "rt") as handle:
        return json.load(handle)


def points(color, result):
    value = {"1-0": 1., "1/2-1/2": .5, "0-1": 0.}[result]
    return value if color == "white" else 1. - value


def check_frames(frames):
    for before, after in zip(frames, frames[1:]):
        side = before["ply"] % 2
        if (after["ply"] != before["ply"] + 1 or not after["move"]
                or after["clocks"][1-side] != before["clocks"][1-side]
                or not 0 <= after["clocks"][side] <= before["clocks"][side] + 2.000001):
            raise ValueError(("Broken replay clocks", after["ply"]))


def verify_origin(build, pair, color, audit_sha):
    d = build / f"origin-{pair:02d}-{color}"
    end = read(d / "result.json")
    if ((d / "error.json").exists() or end["pair"] != pair or end["color"] != color or end["stage"] != "origin"
            or end["seatSeeds"] != seeds(pair, color) or end["gate"] != audit_sha
            or end["build"] != sha256(build / "build.json")):
        raise ValueError(("Contaminated or incomplete origin", pair, color))
    prefix = unzip(d / "prefix.json.gz")
    frames = prefix["frames"]
    check_frames(frames)
    if list(frames[0]["clocks"]) != [180., 180.] or len(frames) != len(prefix["trace"]) + 1:
        raise ValueError("Missing beginning of the baseline trajectory")
    report = dict(pair=pair, color=color, counts=end["counts"], changed=end["disagreement"],
                  incomplete=0, complete=0, coverage=dict.fromkeys(ARMS, 0),
                  cost={a: dict(nodes=0, evaluatorCalls=0, nativeMicros=0, elapsed=0.) for a in ARMS},
                  originPly=None, points=dict.fromkeys(ARMS, 0.), higherLowerTied=[0, 0, 0],
                  fallbackTurns=dict.fromkeys(ARMS, 0), minBank=dict.fromkeys(ARMS), forfeits=0)
    origin = read(d / "origin.json") if end["disagreement"] else {}
    target_side = COLORS.index(color)
    decisions = sorted(d.glob("decision-*.json"))
    receipt_by_seq = {}
    for filename in decisions:
        detail = read(filename)
        seq = int(filename.stem.split("-")[1])
        ply = (seq-1)*2 + target_side
        row = origin["row"] if ply == origin.get("ply") else prefix["trace"][ply]
        valid = checked_pair(detail["answers"], row, detail["proposalSeed"], 2, 8)
        if any(detail[k] != v for k, v in valid.items()):
            raise ValueError(("Comparison classification differs", pair, color, seq))
        receipt_by_seq[seq] = detail
        if valid["incomplete"]:
            report["incomplete"] += 1
            continue
        report["complete"] += 1
        for arm in ARMS:
            native = detail["answers"][arm]
            report["coverage"][arm] += valid["completedCoverage"][arm]
            stats = report["cost"][arm]
            stats["nodes"] += native["nodesAfter"] - native["nodesBefore"]
            stats["evaluatorCalls"] += native["evaluatorCallsAfter"] - native["evaluatorCallsBefore"]
            stats["nativeMicros"] += native["workMicros"]
            stats["elapsed"] += detail["workSeconds"][arm]
    if (len(decisions) + end["counts"]["unavailableSnapshot"] != end["counts"]["opportunities"]
            or end["counts"]["incomplete"] != report["incomplete"]
            or sum(d["changed"] for d in receipt_by_seq.values()) != int(end["disagreement"])):
        raise ValueError(("Prefix enrollment count differs", d))
    if not end["disagreement"]:
        if end["pointGain"] != 0 or "repeats" in end or not end["terminal"][0] in ("1-0","0-1","1/2-1/2"):
            raise ValueError(("Invalid zero origin", d))
        report["pointGain"] = 0.
    else:
        if len(end["repeats"]) != REPEATS or origin["ply"] != frames[-1]["ply"] or origin["ply"]%2 != target_side:
            raise ValueError(("Invalid fork origin", d))
        report["originPly"] = origin["ply"]
        decision = receipt_by_seq[origin["row"]["decision"]]
        if not decision["changed"] or origin["commonDebit"] != max(decision["workSeconds"].values()):
            raise ValueError(("Invalid common charge", d))
        expected_bank = list(origin["postStockClocks"])
        expected_bank[target_side] += 2 - origin["commonDebit"]
        for repeat, match in enumerate(end["repeats"]):
            key = seeds(pair, color, repeat)
            twins = {arm: unzip(d / f"tail-{repeat}-{arm}.json.gz") for arm in ARMS}
            a, b = (twins[arm] for arm in ARMS)
            if (match["repeat"] != repeat or match["seatSeeds"] != key
                    or any(a[k] != b[k] for k in ("resume","signatures","startClocks"))):
                raise ValueError(("Fork seeds or snapshots changed", d, repeat))
            scores = {}
            for arm, tail in twins.items():
                if (tail["ending"] != match["results"][arm] or tail["ending"]["failedSide"] is not None
                        or tail["move"] != decision["answers"][arm]["move"] or tail["frames"][0]["move"] != tail["move"]
                        or any(abs(x-y)>1.e-6 for x,y in zip(tail["startClocks"],expected_bank,strict=True))
                        or any([r["seed"] for r in rows] != [value]*2 for rows,value in zip(tail["resume"],key,strict=True))):
                    raise ValueError(("Fork result or forced action differs", d, repeat, arm))
                check_frames([frames[-1], *tail["frames"]])
                if len(tail["trace"]) != len(tail["frames"]):
                    raise ValueError(("Missing post-fork decisions", d, repeat, arm))
                scores[arm] = points(color, tail["ending"]["result"])
                report["points"][arm] += scores[arm]
                report["fallbackTurns"][arm] += sum(r["decisionSource"] != "search" for r in tail["trace"][1:])
                minimum = min(frame["clocks"][target_side] for frame in tail["frames"])
                was = report["minBank"][arm]
                report["minBank"][arm] = minimum if was is None else min(was, minimum)
            diff = scores["paired"] - scores["independent"]
            report["higherLowerTied"][0 if diff>0 else 1 if diff<0 else 2] += 1
        report["pointGain"] = (report["points"]["paired"] - report["points"]["independent"]) / REPEATS
    report["evidence"] = {f.name: sha256(f) for f in sorted(d.iterdir()) if f.is_file()}
    return report


def final(rows):
    keyed = {(r["pair"], r["color"]): r for r in rows}
    if len(rows) != FAMILIES*2 or set(keyed) != {(p,c) for p in range(FAMILIES) for c in COLORS}:
        raise ValueError("Need every balanced-color origin")
    families = [sum(keyed[p,c]["pointGain"] for c in COLORS)/2 for p in range(FAMILIES)]
    rng = random.Random(212102)
    sample = sorted(sum(rng.choices(families,k=FAMILIES))/FAMILIES for _ in range(20_000))
    ci = [sample[499],sample[19499]]
    def summarize(subset):
        completed = sum(r["complete"] for r in subset)
        cover = {a:sum(r["coverage"][a] for r in subset) for a in ARMS}
        return dict(games=len(subset),completeComparisons=completed,coverage=cover,
                    coverageDelta=(cover["paired"]-cover["independent"])/completed if completed else None,
                    changedOrigins=sum(r["changed"] for r in subset),
                    incompleteComparisons=sum(r["incomplete"] for r in subset),
                    busySnapshots=sum(r["counts"]["unavailableSnapshot"] for r in subset),
                    forkPoints={a:sum(r["points"][a] for r in subset) for a in ARMS},
                    forkHigherLowerTied=[sum(r["higherLowerTied"][i] for r in subset) for i in range(3)],
                    pointGainPerGame=sum(r["pointGain"] for r in subset)/len(subset),
                    cost={a:dict(sum((Counter(r["cost"][a]) for r in subset),Counter())) for a in ARMS},
                    fallbackTurns={a:sum(r["fallbackTurns"][a] for r in subset) for a in ARMS},
                    minimumBank={a:min((r["minBank"][a] for r in subset if r["minBank"][a] is not None), default=None) for a in ARMS})
    result = summarize(rows)
    result.update(families=FAMILIES,openingPaired95=ci,forfeits=sum(r["forfeits"] for r in rows),
                  byColor={c:summarize([r for r in rows if r["color"]==c]) for c in COLORS})
    result["passed"] = bool(result["completeComparisons"] and result["coverageDelta"] > 0 and ci[0] > 0 and result["forfeits"] == 0)
    return result
