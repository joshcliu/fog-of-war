"""Join the passive timing receipt to the submitted bot's original search demand."""
import gzip
import json
from pathlib import Path
from statistics import median
import sys


def audit(study):
    plan=json.loads((study/"protocol.json").read_bytes())
    targets=json.loads((study/"summary.json").read_bytes())["targets"]
    root=Path(__file__).resolve().parents[2]
    rows=[]
    for i,s in enumerate(plan["streams"]):
        with gzip.open(root/s["folder"]/(s["side"]+".jsonl.gz"),"rt") as f:
            live={r["decision"]:r for r in map(json.loads,f)}
        for t in targets:
            if t["stream"]!=i or t["stratum"]=="ordinary":continue
            r=live[t["seq"]]
            assert r["decisionSource"]=="search" and abs(t["bank"]-r["bank"])<.00001
            carried=r["carriedWorlds"]-r["offPathWorlds"]
            assert r["rootWorlds"]==carried+r["freshWorlds"]
            rows.append(dict(stream=i,folder=s["folder"],side=s["side"],turn=t["seq"],
                carriedInActualHistory=carried,fresh=r["freshWorlds"],remainingFilter=t["withinBankS"],
                historicalSearch=r["searchSeconds"],historicalConstruction=r["constructionSeconds"]))
    covered=[r for r in rows if r["carriedInActualHistory"]>=256]
    assert len(rows)==94 and all(r["fresh"]==0 for r in covered)
    return dict(slow=len(rows),covered=len(covered),windowLongerThanHistoricalSearch=
        sum(r["remainingFilter"]>=r["historicalSearch"] for r in covered),
        medianHistoricalSearch=median(r["historicalSearch"] for r in covered),rows=rows)


if __name__=="__main__":print(json.dumps(audit(Path(sys.argv[1])),indent=2))

