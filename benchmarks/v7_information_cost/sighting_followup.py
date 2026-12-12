"""Grade information and cost at the first differing move in each paired field game."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from statistics import median

from benchmarks.public_policy.private_stream import chess, export_actor
from benchmarks.v7_information_cost.audit_sighting_response import private_targets
from benchmarks.v7_information_cost import queen_location as data

FIELD = data.ROOT/"results/sketch5-v7-sighting-response-2026-11-22-v1"


def load(path):
    with (gzip.open(path,"rt") if path.suffix==".gz" else path.open()) as f:
        return json.load(f)


def next_turn(folder, side, frames, ply):
    path=folder/(side+".jsonl.gz")
    if not path.is_file() or ply+1>=len(frames):
        return None
    with gzip.open(path,"rt") as f:
        for turn,line in enumerate(f):
            if 2*turn+int(side=="black") != ply: continue
            row=json.loads(line)
            assert row["move"]==frames[ply+1]["move"]
            return {k:row[k] for k in ("move","positions","approximateBelief","beliefSeconds","decisionSource")
                    if k in row}
    return None


def contrast(ordinary, weighted, side):
    a,b=load(ordinary/"replay.json.gz"),load(weighted/"replay.json.gz")
    af,bf=a["frames"],b["frames"]
    other="black" if side=="white" else "white"
    for ply in range(min(len(af),len(bf))-1):
        # Same entire referee path up to the first changed action. In normal timed
        # games CPU time can differ even while both players choose identical moves.
        assert af[ply]["white"]==bf[ply]["white"] and af[ply]["black"]==bf[ply]["black"]
        if af[ply+1]["move"]==bf[ply+1]["move"]: continue
        if ply%2!=int(side=="black"): return dict(status="opponent diverged first",ply=ply)
        branches={}
        for name,g,folder in (("off",a,ordinary),("weighted",b,weighted)):
            fs=g["frames"]
            features=next((r for r in export_actor(g,other,ply+1) if r["features"]["ply"]==ply+1),None)
            offered=None
            took=None
            if features:
                v=features["features"]
                choices=private_targets(fs[ply][other],v["view"],[chess.Move.from_uci(m) for m in v["legal"]],other=="white")
                offered=bool(choices);took=features["target"] in choices
            branches[name]=dict(move=fs[ply+1]["move"],bank=fs[ply]["clocks"][int(side=="black")],
                                newCheapOffer=offered,opponentTook=took,
                                ourNext=next_turn(folder,side,fs,ply+2))
        return dict(status="focal diverged first",ply=ply,
                    identicalOpposingViewAfter=af[ply+1][other]==bf[ply+1][other],branches=branches)
    return dict(status="common path to shorter endpoint")


def summarize(stage):
    rows=load(FIELD/(stage+"-roster.json"))
    grouped=defaultdict(dict)
    for r in rows:
        assert r["id"]==load(FIELD/stage/r["id"]/"audited.json")["id"]
        grouped[r["seed"],r["opponent"],r["color"]][r["arm"]]=FIELD/stage/r["id"]
    cases=[]
    for (seed,rival,side),arms in grouped.items():
        cases.append(dict(seed=seed,rival=rival,side=side,**contrast(arms["off"],arms["weighted"],side)))
    paired=defaultdict(list)
    for case in cases:
        if "branches" not in case: continue
        a,b=[case["branches"][k] for k in ("off","weighted")]
        if a["newCheapOffer"] is not None and b["newCheapOffer"] is not None:
            paired["newCheapOffer"].append(int(b["newCheapOffer"])-int(a["newCheapOffer"]))
        for k in ("beliefSeconds","positions","approximateBelief"):
            if all(k in (row["ourNext"] or {}) for row in (a,b)):
                paired[k].append(b["ourNext"][k]-a["ourNext"][k])
    return dict(cases=cases,counts=Counter(r["status"] for r in cases),
                changedPositionDifferences={k:dict(n=len(v),median=median(v),sum=sum(v)) for k,v in paired.items()},
                interpretation="First divergence on natural timed common paths. Clocks can differ and opponents respond freely. Descriptive, not isolated move values.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["safety","match"])
    args=parser.parse_args()
    with data.compute_slot("Read common-prefix cost and opponent response"):
        data.save(FIELD/(args.stage+"-sighting-audit.json"),summarize(args.stage))
