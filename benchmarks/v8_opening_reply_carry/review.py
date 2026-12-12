"""Report only closed, archived games. Reject mismatched traces or paired assignments."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[2]
DEFAULT=ROOT/"results/sketch5-v8-opening-reply-carry-2026-11-26-v3"


def read_games(directory):
    ledger=directory/"match-closed.jsonl"
    if not ledger.exists(): return [],[]
    records=[json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    rows=[r["row"] for r in records if r["ok"]]
    assert len({r["id"] for r in rows})==len(rows)
    return rows,[r for r in records if not r["ok"]]


def independent(directory,row):
    game=directory/"match"/row["id"]
    with gzip.open(game/"replay.json.gz","rt") as f: replay=json.load(f)
    side=row["color"];offset=int(side=="black")
    log=game/(side+".jsonl.gz")
    turns={}
    if log.exists():
        with gzip.open(log,"rt") as f: turns={t["decision"]:t for t in map(json.loads,f)}
    frames=replay["frames"]
    counts=Counter()
    for i,f in enumerate(frames):
        if i==0 or (i-1)%2!=offset:continue
        n=(i-1)//2+1
        if n<=10 and i>len(row["opening"]):
            counts["openingTurns"]+=1
            counts["clockSeconds"]+=frames[i-1]["clocks"][offset]+2-f["clocks"][offset]
        if n>10 or i<=len(row["opening"]) or i+1>=len(frames):continue
        if i+2>=len(frames) and row["forfeit"]!=side:continue
        counts["opportunities"]+=1
        a,b=turns.get(n,{}),turns.get(n+1,{})
        if a.get("decisionSource")!="search" or b.get("decisionSource")!="search":continue
        assert a["move"]==f["move"]
        reply=frames[i+1]["move"]
        counts["responseHit"]+=int(b["priorResponsePaths"]>0)
        counts["actualMoveDeep"]+=int(reply in b["priorDeepReplyMoves"].split())
        counts["expandedPaths"]+=b["priorResponsePaths"]
        counts["matchingPaths"]+=b["priorViewPaths"]
    for k in ("openingTurns","clockSeconds","responseHit","actualMoveDeep","opportunities"):
        assert abs(counts[k]-row["openingAudit"].get(k,0))<1e-5,(row["id"],k)
    return counts


def report(directory,verify):
    rows,errors=read_games(directory)
    paths={}
    if verify:
        for r in rows:
            paths.setdefault(r["mode"],Counter()).update(independent(directory,r))
    groups={}
    pairs={}
    for mode in ("ordinary","prepared"):
        arm=[r for r in rows if r["mode"]==mode]
        counts=Counter()
        for r in arm:
            counts.update(r["openingAudit"])
            pairs.setdefault((r["seed"],r["color"]),{})[mode]=r
        denom=counts["opportunities"]
        groups[mode]={"games":len(arm),"points":sum(r["points"] for r in arm),"forfeits":sum(bool(r["forfeit"]) for r in arm),
          "nextTurns":denom,"privateViewResponseHits":counts["responseHit"],"moveSpecificResponseHits":counts["actualMoveDeep"],
          "coverageRefillTurns":counts["coverageRefillTurns"],
          "secondsPerFreeOpeningDecision":counts["clockSeconds"]/counts["openingTurns"] if counts["openingTurns"] else None}
    for mode,c in paths.items():
        groups[mode]["expandedShareOfMatchingPaths"]=c["expandedPaths"]/c["matchingPaths"] if c["matchingPaths"] else None
    deltas=[]
    for pair in pairs.values():
        if len(pair)!=2:continue
        a,b=pair["prepared"],pair["ordinary"]
        assert all(a[k]==b[k] for k in ("whiteSeed","blackSeed","opening","opponent","color"))
        deltas.append(a["points"]-b["points"])
    return dict(closed=len(rows),errors=errors,arms=groups,matchedAssignments=len(deltas),
                better=sum(v>0 for v in deltas),worse=sum(v<0 for v in deltas),same=sum(v==0 for v in deltas),
                netPoints=sum(deltas),pairedDifference=mean(deltas) if deltas else None)


if __name__=="__main__":
    args=argparse.ArgumentParser()
    args.add_argument("directory",type=Path,default=DEFAULT,nargs="?")
    args.add_argument("--verify",action="store_true")
    opt=args.parse_args()
    print(json.dumps(report(opt.directory,opt.verify),indent=2))
