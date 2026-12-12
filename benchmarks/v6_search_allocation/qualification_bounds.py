"""Bound the registered cross-future allocation score over all remaining game results."""
from collections import defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path
from statistics import mean
import gzip
import json
import sys

from benchmarks.v6_forced_pairs.family import opening_key
from benchmarks.v6_live_forks.study import points
from benchmarks.v6_search_allocation.repeat_signal import ARMS,crossfit,tag


def bounds(directory):
    protocol=json.loads((directory/"protocol.json").read_bytes())
    groups=defaultdict(list)
    receipts={}
    unresolved={}
    unenrolled=[]
    for spec in protocol["families"]:
        if spec["stage"]!="terminal":
            continue
        origin=directory/spec["id"]
        if not (origin/"boundary.json").is_file():
            result=json.loads((origin/"result.json").read_bytes())
            if result["status"]!="unenrolled":
                raise ValueError("Enrollment not final for "+spec["id"])
            unenrolled.append(spec["id"])
            continue
        with gzip.open(origin/"origin.json.gz","rt") as f:
            family=opening_key([r["move"] for r in json.load(f)["trace"]])
        cells=[[None]*len(ARMS) for _ in range(4)]
        missing=[]
        for future in range(4):
            for mode in (*ARMS,"repeat"):
                key=tag(future,mode);record=origin/(key+".json")
                if not record.is_file() or not (origin/(key+".json.gz")).is_file():
                    if mode in ARMS:missing.append((future,ARMS.index(mode)))
                    continue
                payload=record.read_bytes();row=json.loads(payload)
                assert row["tag"]==key and row["outcome"]["result"] in ("1-0","1/2-1/2","0-1")
                receipts[str(record.relative_to(directory))]=sha256(payload).hexdigest()
                if mode in ARMS:cells[future][ARMS.index(mode)]=points(row["outcome"],spec["side"])
        if len(missing)>10:raise ValueError("Too early for exact enumeration")
        if missing:unresolved[spec["id"]]=[tag(i,ARMS[j]) for i,j in missing]
        possibilities=[]
        for outcomes in product((0.,.5,1.),repeat=len(missing)):
            for (i,j),v in zip(missing,outcomes,strict=True):cells[i][j]=v
            gains,_=crossfit(cells)
            possibilities.append(gains)
        groups[family].append([(min(g[j] for g in possibilities),max(g[j] for g in possibilities)) for j in range(3)])
    ranges={a:[mean(mean(row[j][edge] for row in rows) for rows in groups.values()) for edge in (0,1)]
            for j,a in enumerate(ARMS)}
    return dict(completed=len(receipts),registeredThreshold=.02,enrolled=sum(map(len,groups.values())),
                distinctOpenings=len(groups),unenrolled=unenrolled,remainingPrimary=unresolved,
                gainBoundsVsFixed=ranges,pointGateStillPossible=all(x[1]>=.02 for x in ranges.values()),
                inputReceiptHashes=receipts,protocolSha256=sha256((directory/"protocol.json").read_bytes()).hexdigest(),
                scope="Exact marginal bounds for each opening-balanced gain. The independent ordinary repeat is used for a separate control. Its unfinished result cannot alter these point bounds.")


if __name__=="__main__":
    data=bounds(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x") as f:
        json.dump(data,f,indent=2);f.write("\n")
    print(data["completed"],data["gainBoundsVsFixed"])
