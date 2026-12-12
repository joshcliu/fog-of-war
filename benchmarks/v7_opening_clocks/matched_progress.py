"""Count only completed, identically assigned seats in an interim timing comparison."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
import sys

from benchmarks.greek_gift_model.qualify_opening import ROOT, compute_slot, read, save

STUDY = ROOT/"results/sketch5-v7-fitted-clock-reserve-2026-11-22-v3"


def main(study=STUDY):
    data=(study/"match-closed.jsonl").read_bytes()
    closed=[json.loads(line) for line in data.splitlines()]
    roster={r["id"]:r for r in read(study/"match-roster.json")}
    arms=sorted({r["arm"] for r in roster.values()})
    opponents=sorted({r["opponent"] for r in roster.values()})
    seen=set()
    cells=defaultdict(dict)
    n, points=Counter(), Counter()
    errors, forfeits=[],[]
    for entry in closed:
        if not entry["ok"]:
            errors.append(entry)
            continue
        row=entry["row"]
        gid=row["id"]
        assert gid not in seen and row==read(study/"match"/gid/"audited.json")
        seen.add(gid)
        spec=roster[gid]
        with gzip.open(study/"match"/gid/"replay.json.gz","rt") as file:
            game=json.load(file)
        assert spec==read(study/"match"/gid/"spec.json")
        assert game["id"]==gid and game["timeControl"]=={"baseSeconds":180,"incrementSeconds":2}
        arm, side, opponent = (spec[k] for k in ("arm","color","opponent"))
        assert game[side]=="Fogitos "+arm and game["black" if side=="white" else "white"]=="Fogitos "+opponent
        assert game["result"] in ("1-0","0-1","1/2-1/2") and game.get("failedSide")==row["forfeit"]
        val=.5 if game["result"]=="1/2-1/2" else float((game["result"]=="1-0")==(side=="white"))
        assert val==row["points"] and all(spec[k]==row[k] for k in ("arm","color","opponent","seed","blackSeed","whiteSeed"))
        if row["forfeit"]:
            forfeits.append(gid)
        n[arm]+=1
        points[arm]+=val
        cells[opponent,spec["seed"],side][arm]=val
    pairs={k:v for k,v in cells.items() if set(v)==set(arms)}
    totals={k:sum(p[k] for p in pairs.values()) for k in arms}
    both={k:v for k,v in pairs.items() if (k[0],k[1],"black" if k[2]=="white" else "white") in pairs}
    report=dict(complete=len(closed), errors=errors, forfeits=forfeits, games=n, points=points, matchedSeats=len(pairs),
                matchedPoints=totals, fullyColorPairedSeeds=len(both)//2,
                bothColorPoints={k:sum(p[k] for p in both.values()) for k in arms},
                byOpponent={o:dict(matched=sum(k[0]==o for k in pairs), points={arm:sum(v[arm] for k,v in pairs.items() if k[0]==o)
                            for arm in arms}) for o in opponents}, closedHash=sha256(data).hexdigest())
    save(study/f"matched-at-{len(closed)}-{report['closedHash'][:8]}.json",report)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    with compute_slot("Count matched color and seed assignments in the clock study"):
        main(ROOT / "results" / sys.argv[1] if len(sys.argv) > 1 else STUDY)
