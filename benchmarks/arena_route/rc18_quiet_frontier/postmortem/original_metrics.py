"""Postgame-only extraction; takes the sealed, local opportunity survey on stdin."""
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

FIELD=Path("/mnt/md0/jcliu/fow-arena-route/runs/rc12c-white-belief-confirmation-20261201-v1/field")
FIELDS=("choice","move","decision","decisionSource","bank","kingOverride","strategy","positions","rootWorlds",
        "freshWorlds","carriedWorlds","iterations","expansions","stoppedEarly","growthStopped","approximateBelief",
        "beliefRepairs","beliefTrims","overflowUpdates","weightedBelief","empty","searchSeconds","pmax")

def digest(b):
    return hashlib.sha256(b).hexdigest()

def audit(panel):
    ledger=(FIELD/"verified.jsonl").read_bytes()
    assert digest(ledger)==panel["ledgerSHA256"]
    indexed={(x["arm"],x["pair"],x["color"]):x for x in map(json.loads,ledger.splitlines())}
    cases=[c for c in panel["firstEvents"] if c["arm"]=="stock" and c["gamePoints"]<1 and abs(c["startingBalance"])<=2]
    assert len(cases)==43
    rows=[]
    for c in cases:
        row=indexed[c["arm"],c["pair"],c["color"]]
        tag=f"{c['arm']}-{c['pair']:03}-{c['color']}"
        prefix=FIELD/row["panel"]
        packed=(prefix/"games"/(tag+".json.gz")).read_bytes()
        assert digest(packed)==row["replaySHA256"]
        replay=json.loads(gzip.decompress(packed))
        blob=(prefix/"metrics"/(tag+".candidate.jsonl")).read_bytes()
        m,=[v for v in map(json.loads,blob.splitlines()) if v["decision"]==c["turn"]]
        p=2*c["turn"]-int(c["color"]=="white")
        assert m["move"]==m["choice"]==c["move"]==replay["frames"][p]["move"] and replay["frames"][p+1]["move"]==c["reply"]
        assert m["decisionSource"]=="search" and m["iterations"]>0 and m["expansions"]>0 and not m["empty"]
        assert "truthInBelief" not in m and "truthSampled" not in m
        rows.append(dict(**c,replaySHA256=row["replaySHA256"],metricFileSHA256=digest(blob),
                         actualMetrics={k:m.get(k) for k in FIELDS}))
    xs=[r["actualMetrics"] for r in rows]
    return dict(ledgerSHA256=digest(ledger),selection="First observed qualifying quiet landing lost >=3 net after our next move; <=2 absolute pre-move balance, terminal nonwin.",games=len(rows),
                searched=sum(m["decisionSource"]=="search" for m in xs),overrides=sum(m["kingOverride"] for m in xs),
                stops=sum(m["stoppedEarly"] or m["growthStopped"] for m in xs),repairs=sum(m["beliefRepairs"]>0 for m in xs),
                median={k:median(m[k] for m in xs) for k in ("positions","rootWorlds","iterations","expansions","bank","searchSeconds")},
                bankRange=[min(m["bank"] for m in xs),max(m["bank"] for m in xs)],cases=rows)

if __name__=="__main__":
    print(json.dumps(audit(json.load(sys.stdin)),indent=2))
