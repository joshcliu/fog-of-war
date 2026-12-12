"""Measure how early material deficits appear in the completed population games."""
from collections import defaultdict
import json
from pathlib import Path
import sys
import statistics

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.leaf_learning.closed_review import FowBoard,compute_slot,material,read,save


def run(path):
    plan=read(path);root=ROOT/plan["output"]
    assert read(root/"independent-review.json")["games"]==len(plan["games"])
    buckets=defaultdict(list)
    for g in plan["games"]:
        if g["stage"]!="population":continue
        folder=root/g["arm"]/g["id"]/"game"
        replay=read(folder/"replay.json");summary=read(folder/"summary.json")
        b=FowBoard();seat=g["color"]=="white";points=[0];moves=[]
        for fr in replay["frames"][1:]:
            b.push_uci(fr["move"]);moves.append(fr["move"])
            points.append(material(b,seat))
        # Eight consecutive half-moves give each side four opportunities to recapture.
        at=next((i for i in range(1,len(points)-7) if max(points[i:i+8])<=-5),None)
        name={0:"loss",.5:"draw",1:"win"}[summary["score"]]
        buckets[(g["arm"],name)].append(dict(id=g["id"],eligibleByPly={str(p):points[p] for p in (16,32,48,64,80) if p<len(points)},
                                              firstDurableRookDeficit=at,final=points[-1],plies=len(moves),
                                              sequence=moves[max(0,at-5):at+3] if at is not None else []))
    stats={}
    for key,games in buckets.items():
        deficits=[g["firstDurableRookDeficit"] for g in games if g["firstDurableRookDeficit"] is not None]
        phases={}
        for p in (16,32,48,64,80):
            values=[g["eligibleByPly"][str(p)] for g in games if str(p) in g["eligibleByPly"]]
            if values:phases[str(p)]=dict(games=len(values),medianMaterial=statistics.median(values),atLeastRookDown=sum(v<=-5 for v in values))
        stats["/".join(key)]=dict(games=len(games),durablyDown=len(deficits),
                                 medianFirstDeficitPly=statistics.median(deficits) if deficits else None,
                                 medianFinalMaterial=statistics.median(g["final"] for g in games),phases=phases)
    report=dict(definition="first ply with a deficit of at least five pawn units on eight consecutive half-moves",
                groups=stats,games={"/".join(k):v for k,v in buckets.items()})
    dest=root/"material-trajectories.json"
    if dest.exists():assert read(dest)==report
    else:save(dest,report)
    print(json.dumps({k:{j:v for j,v in d.items() if j!="phases"} for k,d in stats.items()}))


if __name__=="__main__":
    with compute_slot("material trends in verified learned-search cohort"):
        run(Path(sys.argv[1]))
