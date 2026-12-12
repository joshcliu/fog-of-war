"""Could we have enrolled the fork before the frozen brain got stuck?"""
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_provisional_search.study import read,save,digest


def trace(directory,side):
    return {r["decision"]:r for r in map(json.loads,gzip.decompress((directory/(side+".jsonl.gz")).read_bytes()).splitlines())}


def main(path):
    plan=read(path)
    archive=ROOT/plan["archive"]
    rows=[]
    with compute_slot(plan["id"]):
        for spec in read(archive/"fixtures.json"):
            folder=archive/"match"/spec["id"]
            side="white" if spec["color"]=="black" else "black"
            other=spec["color"]
            idx=int(side=="black")
            receipt=read(folder/"receipt.json")
            argv=receipt["commands"][idx]
            assert argv[argv.index("--brain")+1].endswith("/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
            game=json.loads(gzip.decompress((folder/"replay.json.gz").read_bytes()))
            own,opp=trace(folder,side),trace(folder,other)
            entry=None
            # Derive the trigger using only receipts from both completed turns
            # and our bank. The current decision's receipt is unavailable here.
            for ply,frame in enumerate(game["frames"][:-1]):
                if ply%2!=idx or ply<2:continue
                t=1+ply//2
                previous=own.get(t-1,{})
                last_opponent=opp.get(t-1+idx,{})
                if (previous.get("decisionSource")=="search" and previous.get("positions",0)>=262144
                    and previous.get("backlog")==0 and last_opponent.get("backlog")==0
                    and frame["clocks"][idx]<=30):
                    entry=t
                    break
            deadlines=[t for t in sorted(own) if own[t]["decisionSource"]=="deadline"]
            first=deadlines[0] if deadlines else None
            rows.append(dict(id=spec["id"],side=side,entry=entry,firstDeadline=first,
                             caught=entry is not None and first is not None and entry<=first,
                             laterDeadlines=sum(t>=entry for t in deadlines) if entry is not None else 0))
        enrolled=sum(x["entry"] is not None for x in rows)
        affected=sum(x["firstDeadline"] is not None for x in rows)
        caught=sum(x["caught"] for x in rows)
        result=dict(games=len(rows),enrolled=enrolled,affected=affected,caught=caught,
                    enrolledWithoutLaterDeadline=sum(x["entry"] is not None and x["laterDeadlines"]==0 for x in rows),
                    qualifies=caught>=3 and 2*caught>=affected,gamesById=rows,protocol=digest(path))
        out=ROOT/plan["output"]
        if out.exists():assert read(out)==result
        else:save(out,result)
        print(json.dumps({k:v for k,v in result.items() if k!="gamesById"}))


if __name__=="__main__":
    main(Path(sys.argv[1]))

