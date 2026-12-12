"""Independently match private views, moves, debits and terminal scores to archived replays."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys


def read(path):
    return json.loads(path.read_bytes())


def check_pair(folder, row, detail, prefix):
    games = {}
    index = row["targetPly"]
    for arm in ("before", "after"):
        with gzip.open(folder/(prefix+arm+".json.gz"), "rt") as f:
            games[arm] = json.load(f)
    a, b = games.values()
    start = index + 2
    assert a["frames"][:start+1] == b["frames"][:start+1]
    assert [f["move"] for f in a["frames"][start-1:start+1]] == [row["ownMove"], row["sharedReply"]]
    side = row["side"]
    sight = ("white","black")[side]
    assert [f[sight] for f in a["frames"][start-1:start+1]] == row["privateViews"]
    assert a["frames"][start]["clocks"] == [round(c,6) for c in row["commonClocks"]]
    offset = next((i for i,(x,y) in enumerate(zip(a["trace"][start:], b["trace"][start:]))
                   if x["move"] != y["move"]), None)
    split = detail["firstDifference"]
    assert (offset is None) == (split is None)
    if split:
        assert offset % 2 == 0 and start+offset == split["ply"] and offset//2+1 == split["turn"]
        assert a["frames"][:split["ply"]+1] == b["frames"][:split["ply"]+1]
        for arm, game in games.items():
            assert game["trace"][split["ply"]]["move"] == split["moves"][arm]
    for reply in detail["sharedReplies"]:
        ply = reply["ply"]
        assert start < ply and (ply-start)%2 == 1 and (split is None or ply < split["ply"])
        assert abs(a["frames"][ply]["clocks"][1-side] - reply["bank"]) < .000002
        if reply["move"]:
            assert a["frames"][ply+1] == b["frames"][ply+1]
            assert a["trace"][ply] == b["trace"][ply] and a["trace"][ply]["move"] == reply["move"]
            debit = a["frames"][ply]["clocks"][1-side] + 2 - a["frames"][ply+1]["clocks"][1-side]
            assert abs(debit-reply["paid"]) < .000002
    for d in detail["decisions"]:
        if all(d["moves"].values()):
            for arm, game in games.items():
                after = game["frames"][d["ply"]+1]
                assert after["move"] == d["moves"][arm]
                assert abs(after["clocks"][side] - (d["bank"]+2-max(d["seconds"].values()))) < .000002
    if not prefix:
        assert all(game["outcome"] == row["outcomes"][arm] for arm, game in games.items())
        if not split and not any(o.get("failedSide") for o in row["outcomes"].values()):
            assert a["frames"] == b["frames"] and a["outcome"] == b["outcome"]
    if split:
        fields = ("move", "decisionSource", "iterations", "carriedWorlds", "rootWorlds", "empty")
        return {arm:{k:g["trace"][split["ply"]].get(k) for k in fields} for arm,g in games.items()}


def audit(out):
    cases = []
    drift = Counter()
    controls_at_split = []
    paired = Counter()
    credits = {"before":0., "after":0.}
    results = read(out/"result.json")
    plan = read(out/"protocol.json")
    segments = ([out.parent / Path(plan["segmentOne"]).name] if "segmentOne" in plan else []) + [out]
    indexed = {}
    missing = {}
    for segment in segments:
        path = segment/"forks-closed.jsonl"
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            e = json.loads(line)
            index = e["row"]["index"] if e["ok"] else e["spec"]
            assert index not in indexed and index not in missing
            if e["ok"]:
                indexed[index] = (e["row"], segment/"forks"/str(index))
            else:
                missing[index] = e["error"]
    assert set(indexed)|set(missing) == set(range(results["scheduled"]))
    assert {str(k):v for k,v in missing.items()} == results.get("missingOutcomes", {})
    for r,folder in indexed.values():
        assert read(folder/"receipt.json") == r
        if not r["enrolled"]:
            continue
        coupling = read(folder/"coupling.json")
        split_actions = check_pair(folder,r,coupling,"")
        assert r["firstDifference"] == coupling["firstDifference"]
        f = r["firstDifference"]
        seen = "".join(r["privateViews"])
        scores = {}
        for arm in ("before","after"):
            work = r["probes"][arm]
            assert (work["menus"],work["completedUpdates"]) == (128,64)
            assert r["expansionsOnObservedHistory"][arm] == work["privateMenus"].get(seen,0)
            if arm == "after":
                assert set(work["privateMenus"]) <= {seen}
            outcome = r["outcomes"][arm]["result"]
            assert outcome in ("1-0","0-1","1/2-1/2")
            scores[arm] = .5 if outcome=="1/2-1/2" else float(outcome==("1-0","0-1")[r["side"]])
            credits[arm] += scores[arm]
        if r["placebo"] is not None:
            shadow_rows = check_pair(folder,r,read(folder/"placebo.json"),"placebo-")
            if shadow_rows:
                controls_at_split.append(shadow_rows)
            shadow = r["placebo"]["firstDifference"]
            changed = bool(f and f["turn"]<=3)
            assert not shadow or shadow["turn"]<=3
            drift["both" if changed and shadow else "treatmentOnly" if changed else "identicalOnly" if shadow else "neither"] += 1
        category = "sameLine" if not f else ("immediate" if f["turn"]==1 else "later")
        paired[category+"Count"] += 1
        paired[category+"NetAfter"] += scores["after"]-scores["before"]
        if f and scores["after"] != scores["before"]:
            cases.append(dict(index=r["index"], seat=("white","black")[r["side"]], turn=f["turn"],
                              moves=f["moves"], points=scores, searchAtSplit=split_actions))
    assert credits == results["points"]
    ratios = []
    sources = Counter()
    for arms in controls_at_split:
        x, y = (arms[a] for a in ("before", "after"))
        sources[str(x["decisionSource"])+"/"+str(y["decisionSource"])] += 1
        if x["iterations"] and y["iterations"]:
            ratios.append(min(x["iterations"],y["iterations"])/max(x["iterations"],y["iterations"]))
    return dict(replayPairs=results["enrolled"],missingOrigins=sorted(missing),pairedPoints=credits,outcomesByFirstDifference=paired,
                firstThreeOwnTurnsPairedDrift=drift, identicalSourcesAtSplit=sources,
                medianSmallerOverLargerIterationsAtIdenticalSplit=median(ratios) if ratios else None,
                changedOutcomeExamples=sorted(cases,key=lambda c:c["index"]))


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))

