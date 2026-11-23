"""Audit complete fresh opening blocks, including terminal points and private telemetry per side."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean, median
import sys

from benchmarks.v7_hidden_mobility.field import SIDES, summarize

def read(p):return json.loads(p.read_bytes())

def summarize_group(rows,side):
    counts=Counter()
    endings=[]
    for row in rows:
        seat=row["color"] if side=="own" else ("white" if row["color"]=="black" else "black")
        s=row["seats"].get(seat)
        if not s:continue
        counts["loggedGames"]+=1
        counts["overflowObservedGames"]+=s.get("overflow",False)
        counts["emptyObservedGames"]+=s.get("empty",False)
        counts["fallbackTurns"]+=s.get("fallbackTurns",0)
        counts["beliefSeconds"]+=s.get("beliefSeconds",0.)
        counts["switches"]+=s.get("switches",0)
        counts["compared"]+=s.get("compared",0)
        counts["loggedTurns"]+=s.get("turns",0)
        endings.append(s["endClock"])
    return dict(counts,medianEndClock=median(endings) if endings else None)

def review(base):
    p=read(base/"protocol.json")
    rows=[read(f) for f in (base/"match").glob("*/audited.json")]
    sealed=read(base/"match-summary.json")
    score=summarize(p,"match",rows)
    assert score==sealed
    summaries={}
    for rival in p["opponents"]:
        summaries[rival]={}
        for arm in p["arms"]:
            g=[r for r in rows if r["opponent"]==rival and r["arm"]==arm]
            summaries[rival][arm]=dict(own=summarize_group(g,"own"),opponent=summarize_group(g,"opponent"),
                meanPlies=mean(r["plies"] for r in g),endings=dict(Counter(r["reason"] for r in g)))
    twins={(r["seed"],r["opponent"],r["color"],r["arm"]):r for r in rows}
    examples=[]
    for r in sorted(rows,key=lambda r:r["id"]):
        if r["arm"]!="challenger" or r["opponent"]!="v7":continue
        c=twins[r["seed"],r["opponent"],r["color"],"ordinary"]
        def turns(x):
            g=base/"match"/x["id"]
            with gzip.open(g/(x["color"]+".jsonl.gz"),"rt") as f: return [json.loads(l) for l in f]
        ct=turns(r)
        change=next(((i,t) for i,t in enumerate(ct) if i>=len(r["opening"])//2 and t.get("mobilitySwitch")),None)
        if change is None:continue
        i,t=change
        with gzip.open(base/"match"/r["id"]/"replay.json.gz","rt") as f: frames=json.load(f)["frames"]
        before=frames[i*2+SIDES.index(r["color"])]
        view=before[r["color"]]
        examples.append(dict(id=r["id"],control=c["id"],points=r["points"],controlPoints=c["points"],
                             turn=i+1,original=t["mobilityOriginal"],chosen=t["move"],
                             privateView=view,knownSquares=64-view.count("?"),privateBoards=t["positions"],
                             opponentBits=t["opponentBitsDelta"],ownBits=t["ownBitsDelta"],
                             nativeCost=t["nativeUtilityCost"],clock=t["bank"]))
    return dict(scores=score,telemetry=summaries,firstSwitchesAgainstV7=examples)
if __name__=="__main__":
    base=Path(sys.argv[1])
    result=review(base)
    output=Path(sys.argv[2]) if len(sys.argv)>2 else base.parent/"local-v7-hidden-mobility-field-review.json"
    output.write_text(json.dumps(result,indent=2)+"\n")
    print(output)
