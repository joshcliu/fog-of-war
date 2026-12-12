"""Count naturally occurring opportunities in a full panel of unmodified v6 games."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys


def summarize(rows):
    return dict(n=len(rows),points=sum(r["points"] for r in rows),
                withReserve=sum(r["width"]>0 for r in rows),
                attempted=sum(r["attempted"] for r in rows),
                recovered=sum(r["recovered"] for r in rows),
                anyFailedRecovery=sum(r["observedFailure"] for r in rows),
                observedFailureLosses=sum(r["observedFailure"] and r["points"]==0 for r in rows),
                observedFailureDraws=sum(r["observedFailure"] and r["points"]==.5 for r in rows),
                forfeitedGames=sum(bool(r["failedSide"]) for r in rows),
                gapsInCumulativeReports=sum(r["gaps"] for r in rows))


def audit(panel):
    rows=[]
    opponents=defaultdict(list)
    for p in sorted((panel/"match").glob("*/receipt.json")):
        receipt=json.loads(p.read_text())
        for seat,role in enumerate(receipt["roles"]):
            if role!="reserve":
                continue
            color=("white","black")[seat]
            with gzip.open(p.parent/(color+".jsonl.gz"),"rt") as f:
                turns=[json.loads(l) for l in f]
            with gzip.open(p.parent/"replay.json.gz","rt") as f:
                game=json.load(f)
            assert len(turns) in range(len(game["frames"][1+seat::2])-1,len(game["frames"][1+seat::2])+2)
            last_attempt=last_success=gaps=0
            failed=False
            for turn in turns:
                if "reserveAttempts" not in turn:
                    continue
                a,s=int(turn["reserveAttempts"]),int(turn["reserveSuccesses"])
                assert a>=last_attempt and s>=last_success and a-last_attempt>=s-last_success
                failed |= (a-last_attempt)>(s-last_success)
                gaps+=int(a-last_attempt>1)
                last_attempt,last_success=a,s
            points=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(seat==0))
            row=dict(id=p.parent.name,color=color,opponent=receipt["roles"][1-seat],points=points,
                     width=max((int(t.get("reserveBoards",0)) for t in turns),default=0),
                     attempted=last_attempt>0,recovered=last_success>0,observedFailure=failed,gaps=gaps,
                     decisionSources=dict(Counter(t["decisionSource"] for t in turns)),failedSide=game.get("failedSide"))
            rows.append(row)
            opponents[row["opponent"]].append(row)
    return dict(panel=str(panel),scope="Only seats running the unmodified submitted v6 binary; all archived main games.",
                all=summarize(rows),byOpponent={k:summarize(v) for k,v in opponents.items()},rows=rows)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
