"""Enroll known forced lines for diagnosis. The replay actor never receives these labels before choosing."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.v6_blocked_walks.review import earlier_position
from benchmarks.compute_slot import compute_slot

SRC=Path("results/sketch5-v6-misty-issues-8-16-2026-11-21-v1/match")
def game(folder):
    with gzip.open(folder/"replay.json.gz","rt") as f:return json.load(f)
def record(folder,side,t,label,reply):
    frame=game(folder)["frames"][2*(t-1)+int(side=="black")+1]
    return dict(folder=str(folder),side=side,turn=t,action=frame["move"],reply=reply,label=label)

def roster():
    dev=SRC/"control-2243702014-black"
    cases=[record(dev,"white",54,"development","h5h2")]
    used={2243702014}
    wins=[]
    flags=[]
    for folder in sorted(SRC.glob("control-*")):
        s=json.loads((folder/"score.json").read_bytes());side="black" if s["color"]=="white" else "white"
        if s["forfeit"]:continue
        with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:rows=list(map(json.loads,f))
        frames=game(folder)["frames"];eligible=[]
        for r in rows:
            if r["decisionSource"]!="search" or r["seq"]!=r["decision"]:break
            i=2*(r["seq"]-1)+int(side=="black")
            if r["seq"]>=8 and i+2<len(frames):eligible.append((r["seq"],r["positions"]))
        if s["points"]==0:
            wins.extend((t,pos,side,s["seed"],folder) for t,pos in eligible)
        elif s["points"]==1 and s["seed"] not in used and len(flags)<6:
            for t,pos in eligible[-4:][::-1]:
                q=earlier_position(dict(folder=str(folder),side=side,turn=t+1))
                reply=q["forcingReply"]
                if reply and len(reply) in (4,5) and q["escapesWithinHorizon"]:
                    flags.append((record(folder,side,t,"loss",reply),t,pos))
                    used.add(s["seed"]);break
    for case,t,pos in flags:
        choices=[w for w in wins if w[2]==case["side"] and w[3] not in used]
        if not choices:continue
        u,_,s,seed,folder=min(choices,key=lambda w:(abs(w[0]-t),abs(math.log1p(w[1])-math.log1p(pos)),w[4].name))
        used.add(seed);frames=game(folder)["frames"]
        cases.extend([case,record(folder,s,u,"win",frames[2*(u-1)+int(s=="black")+2]["move"])])
    return cases

if __name__=="__main__":
    with compute_slot("v6-forcing-frontier-roster"):
        dest=Path(sys.argv[1])
        with dest.open("x") as f:json.dump(roster(),f,indent=2)
