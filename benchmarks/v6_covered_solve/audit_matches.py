"""Summarize recorded game outcomes and on-turn telemetry after a completed stage."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys


def audit(directory, stage):
    panel = json.loads((directory / f"{stage}-fixtures.json").read_bytes())
    scores = {}
    traces = {}
    game_moves = {}
    for spec in panel:
        folder = directory / stage / spec["id"]
        result = json.loads((folder / "score.json").read_bytes())
        assert all(result[k] == v for k,v in spec.items())
        color = spec["color"]
        with gzip.open(folder / "replay.json.gz", "rt") as file:
            game = json.load(file)
        with gzip.open(folder / f"{color}.jsonl.gz", "rt") as file:
            rows = [json.loads(line) for line in file]
        game_moves[spec["id"]] = [f["move"] for f in game["frames"][1:]]
        frames = game["frames"][1+int(color=="black")::2]
        assert len(rows) >= len(frames)-1
        rows = rows[:len(frames)]
        assert [r["move"] for r in rows] == [f["move"] for f in frames[:len(rows)]]
        early = [r for r in rows if r.get("earlyUsed")]
        assert all(r["earlyCovered"] and r["rootWorlds"] >= 256 and r["freshWorlds"]==0
                   and r["decisionSource"]=="search" for r in early)
        assert spec["arm"]=="overlap" or not early
        assert len(early)==result["seats"][color]["reused"]
        key = spec["seed"], color
        members = scores.setdefault(key, {})
        assert spec["arm"] not in members
        members[spec["arm"]] = result
        traces[spec["id"]] = dict(turns=len(rows), early=len(early),
            firstAttemptPly=next((2*(r["decision"]-1)+1+int(color=="black") for r in rows
                                  if r.get("earlyAttempt")),None),
            firstUsePly=next((2*(r["decision"]-1)+1+int(color=="black") for r in early),None),
            missingFinal=len(frames)-len(rows), overlapSeconds=sum(r["overlappedSeconds"] for r in early),
            sources=dict(Counter(r["decisionSource"] for r in rows)),
            stale=sum(r["discardedStale"] for r in rows),lastMove=rows[-1]["move"] if rows else None,
            lastSource=rows[-1]["decisionSource"] if rows else None,
            lastEarly=bool(rows and rows[-1].get("earlyUsed")),
            lastBank=rows[-1]["bank"] if rows else None,
            lastPositions=rows[-1].get("positions") if rows else None)
    summary = {}
    comparisons = Counter()
    divergence = Counter()
    for pair in scores.values():
        a,b=pair["overlap"],pair["control"]
        assert all(a[k]==b[k] for k in ("color","seed","whiteSeed","blackSeed"))
        x,y=game_moves[a["id"]],game_moves[b["id"]]
        first=next((i for i,(u,v) in enumerate(zip(x,y),1) if u!=v),None)
        if first is None and len(x)!=len(y): first=min(len(x),len(y))+1
        attempt=traces[a["id"]]["firstAttemptPly"]
        if first is None: divergence["identicalMoveSequence"]+=1
        elif attempt is None or first<attempt:divergence["beforeFirstLoggedAttempt"]+=1
        else:divergence["atOrAfterFirstLoggedAttempt"]+=1
        diff=a["points"]-b["points"]
        comparisons["better" if diff>0 else "worse" if diff<0 else "equal"]+=1
    for arm in ("overlap","control"):
        results=[r[arm] for r in scores.values()]
        peers=[traces[r["id"]] for r in results]
        sources=Counter()
        for t in peers: sources.update(t["sources"])
        summary[arm]=dict(games=len(results),points=sum(r["points"] for r in results),
            wins=sum(r["points"]==1 for r in results),draws=sum(r["points"]==.5 for r in results),
            losses=sum(r["points"]==0 for r in results),
            byColor={c:sum(r["points"] for r in results if r["color"]==c) for c in ("white","black")},
            forfeits=sum(bool(r["forfeit"]) for r in results),
            reasons=dict(Counter(r["reason"] for r in results)),moves=sum(t["turns"] for t in peers),
            earlyMoves=sum(t["early"] for t in peers),gamesWithEarlyMoves=sum(t["early"]>0 for t in peers),
            overlapSeconds=sum(t["overlapSeconds"] for t in peers),medianMoves=median(t["turns"] for t in peers),
            sources=dict(sources),missingFinal=sum(t["missingFinal"] for t in peers))
    return dict(stage=stage,summary=summary,sameSeedAndSeat=dict(comparisons),firstDivergence=dict(divergence),traces=traces)


if __name__=="__main__":
    directory=Path(sys.argv[1])
    print(json.dumps(audit(directory,sys.argv[2]),indent=2))
