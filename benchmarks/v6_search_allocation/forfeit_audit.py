"""Review recorded failures and bounds on allocation scores in a finished fork study."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v6_live_forks.study import points


def audit(panel):
    totals=defaultdict(Counter)
    failures=[]
    for origin in sorted(panel.glob("terminal-*")):
        spec=json.loads((origin/"spec.json").read_text())
        result=json.loads((origin/"result.json").read_text())
        if result["status"]!="complete":
            continue
        stderr=(origin/"worker"/"stderr.txt").read_text().splitlines()
        exceptions=[s for s in stderr if s.startswith("brain: ")]
        exits=[a for a in result["arms"] if a["outcome"]["reason"]=="native worker exited"]
        for arm in result["arms"]:
            t=arm["tag"]
            with gzip.open(origin/(t+".json.gz"),"rt") as f:
                game=json.load(f)
            outcome=game["outcome"]
            assert outcome==arm["outcome"]
            score=points(outcome,spec["side"])
            total=totals[t]
            total.update(dict(played=1,officialPoints=score))
            if not outcome["failedSide"]:
                total.update(dict(boardPoints=score))
                continue
            total["forfeits"]+=1
            seat=outcome["failedSide"];i=int(seat=="black")
            last=[r for r in game["trace"] if r["side"]==seat]
            failures.append(dict(origin=origin.name,tag=t,failedSide=seat,
                reason=outcome["reason"],failingRole=spec["opponent"] if i!=spec["side"] else "focal-v6",
                failedOnOwnTurn=len(last)+1,bankAtEnd=game["endClocks"][i],opponentLastMove=game["frames"][-1]["move"],
                previousMoves=[dict(move=r["move"],boards=r.get("positions"),overflows=r.get("overflowUpdates")) for r in last[-4:]],
                originWorkerMessages=exceptions,
                oneEmptyExceptionPerExitInOrigin=bool(exits) and exceptions==["brain: Native belief: empty"]*len(exits)))
    for t in totals.values():
        t["possiblePointsIfForfeitResultsUnknown"]=[t["boardPoints"],t["boardPoints"]+t["forfeits"]]
    return dict(arms={k:dict(v) for k,v in totals.items()},failures=failures,
                scope="Official points include all forfeits. Bounds allow each forfeited game to end either way independently. Stderr is recorded per origin, shared by its arms.")


if __name__=="__main__":
    report=audit(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
