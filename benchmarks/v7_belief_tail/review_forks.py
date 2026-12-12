"""Recount the paired continuations directly from their referee and decision logs."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

from benchmarks.v7_belief_tail.engine_study import save

ROOT = Path(__file__).resolve().parents[2]
PLAN = Path(__file__).with_name("fork-protocol.json")


def read(path):
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as handle:
            return json.load(handle)
    return json.loads(path.read_bytes())


def game_arm(game, start, side):
    frames, trace, terminal = game["frames"], game["trace"], game["outcome"]
    assert len(frames) == len(trace) + 1
    assert [r["move"] for r in frames[1:]] == [r["move"] for r in trace]
    seat = int(side == "black")
    rows = [r for r in trace[start:] if r["side"] == side]
    score = {"1-0": float(seat == 0), "0-1": float(seat == 1), "1/2-1/2": .5}
    return dict(points=score[terminal["result"]], terminal=terminal,
                decisions=dict(Counter(r["decisionSource"] for r in rows)),
                beliefSeconds=sum(r.get("beliefSeconds", 0) for r in rows),
                firstUpdate=rows[0].get("beliefSeconds") if rows else None,
                firstMove=rows[0]["move"] if rows else None,
                firstIterations=rows[0].get("iterations") if rows else None,
                endBank=game["endClocks"][seat], continuationPlies=len(trace) - start)


def main():
    plan = read(PLAN)
    folder = ROOT / plan["output"]
    rows = []
    for i, case in enumerate(plan["cases"]):
        pair = folder / "pairs" / str(i)
        origin = read(pair / "origin.json")
        fixed = read(folder / "fixed" / str(i) / "result.json")["arms"]
        for field in ("signature", "clocks", "decision"):
            assert fixed["combined"][field] == fixed["ordinary"][field]
        games = [read(pair / (name + ".json.gz")) for name in ("ordinary", "combined")]
        start = origin["ply"]
        assert games[0]["frames"][:start+1] == games[1]["frames"][:start+1]
        assert games[0]["frames"][start]["clocks"] == origin["clocks"]
        results = {name: game_arm(game, start, case["side"])
                   for name, game in zip(("ordinary", "combined"), games)}
        divergence = next((a["ply"] for a,b in zip(games[0]["trace"][start:], games[1]["trace"][start:])
                           if a["move"] != b["move"]), None)
        rows.append(dict(index=i, side=case["side"], turn=case["turn"],
                         group=case["group"], origin=case["folder"], firstDivergencePly=divergence,
                         delta=results["combined"]["points"]-results["ordinary"]["points"], **results))
    points = {arm: sum(r[arm]["points"] for r in rows) for arm in ("ordinary","combined")}
    assert points == read(folder / "result.json")["points"]
    strata = {k:sum(r["delta"] for r in rows if r["group"]==k) for k in {r["group"] for r in rows}}
    new_forfeits = [r["index"] for r in rows if r["combined"]["terminal"]["failedSide"]
                    and r["combined"]["terminal"]["failedSide"] != r["ordinary"]["terminal"]["failedSide"]]
    savings = [r["ordinary"]["firstUpdate"] - r["combined"]["firstUpdate"] for r in rows
               if r["ordinary"]["firstUpdate"] is not None and r["combined"]["firstUpdate"] is not None]
    summary = dict(points=points, deltaByStratum=strata, newForfeits=new_forfeits,
                   medianSecondsSavedOnFirstUpdate=median(savings) if savings else None,
                   qualifiesForField=(points["combined"]>points["ordinary"] and
                                      min(strata.values())>=0 and not new_forfeits))
    save(ROOT / "results/local-v7-exact-belief-forks-review-2026-11-23.json", dict(summary=summary, rows=rows))
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
