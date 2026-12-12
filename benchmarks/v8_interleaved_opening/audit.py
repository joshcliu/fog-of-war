"""Recompute paired points, clock charges and actual-reply coverage from the terminal replays."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median


def read(path):
    return json.loads(path.read_bytes())


def audit(folder):
    result = read(folder / "result.json")
    plan = read(folder / "protocol.json")
    arms = ("wide", "deep", "alternating")
    points, hits, returns = Counter(), Counter(), Counter()
    colors = Counter()
    same_lines = {a:Counter() for a in arms[:2]}
    same_move_deltas = Counter()
    stops = Counter()
    work = []
    charges = []
    failures = []
    missed = []
    for index, spec in enumerate(plan["origins"]):
        origin = folder / "forks" / str(index)
        r = read(origin / "receipt.json")
        side = spec["side"]
        assert r["side"] == side and r["index"] == index and r["block"] == spec["block"]
        if not r["enrolled"]:
            missed.append((index, r["reason"]))
            continue
        colors[("white","black")[side]] += 1
        ply = r["targetPly"]
        receipt = read(origin / "fork.json")
        charge = max(1., *receipt["elapsed"].values())
        assert charge == receipt["charge"] == r["charge"]
        charges.append(charge)
        before = receipt["before"]
        after = receipt["afterCharge"]
        assert after[side] == before[side] - charge and after[1-side] == before[1-side]
        scores, moves, replies = {}, {}, {}
        for arm in arms:
            with gzip.open(origin / (arm + ".json.gz"), "rt") as f:
                game = json.load(f)
            assert game["outcome"] == r["outcomes"][arm]
            probe = receipt["probes"][arm]
            assert probe == r["probes"][arm]
            moves[arm] = probe["selected"]
            frames = game["frames"]
            trace = game["trace"]
            assert trace[ply]["move"] == frames[ply+1]["move"] == moves[arm]
            assert frames[ply+1]["clocks"] == [round(c + 2 * (i==side),6) for i,c in enumerate(after)]
            terminal = game["outcome"]
            scores[arm] = .5 if terminal["result"] == "1/2-1/2" else float((terminal["result"]=="1-0") == (side==0))
            points[arm] += scores[arm]
            if terminal.get("failedSide"):
                failures.append((index,arm,terminal))
            if len(trace) > ply+2:
                actual = frames[ply+2]["move"]
                turn = trace[ply+2]
                assert actual == trace[ply+1]["move"] and turn["ply"] == ply+2
                seen = set(turn.get("priorDeepReplyMoves","").split()) if turn["decisionSource"]=="search" else set()
                hit = actual in seen
                replies[arm] = (actual,hit)
                returns[arm] += 1
                hits[arm] += hit
                assert r["replies"][arm]["followup"] == hit and r["replies"][arm]["move"] == actual
            else:
                assert r["replies"][arm] is None
        for ref, counts in same_lines.items():
            if moves[ref] == moves["alternating"]:
                same_move_deltas[ref] += scores["alternating"] - scores[ref]
                if ref in replies and "alternating" in replies and replies[ref][0] == replies["alternating"][0]:
                    counts["pairs"] += 1
                    counts[ref] += replies[ref][1]
                    counts["alternating"] += replies["alternating"][1]
        probe = receipt["probes"]["alternating"]
        work.append(probe)
        stops[probe["stop"]] += 1
    assert len(work) == result["enrolled"] and len(missed) + len(work) == result["scheduled"]
    assert len(failures) + sum(bool(read(folder/"forks"/str(index)/"receipt.json").get("outcome",{}).get("failedSide"))
                               for index,_ in missed) == len(result["forfeits"])
    for a in arms:
        assert (points[a], hits[a], returns[a]) == tuple(result["stats"][a][k] for k in ("points","covered","returns"))
    return dict(enrolledByColor=colors, missing=missed, points=points, returns=returns, coverage=hits,
                sameOwnMoveAndReply=same_lines, netPointsOnSameOwnMove=same_move_deltas, stopReasons=stops,
                medians={k:median(p[k] for p in work) for k in ("bursts","compared","integratedFollowups",
                          "completedUpdates","solverSeconds","expansionSeconds")} if work else {},
                medianClockCharge=median(charges) if charges else None, continuationForfeits=failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(audit(parser.parse_args().folder), indent=2))
