"""Verify each recorded frame and compare opening choices at identical private histories."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.greek_gift_model.opening_book import OpeningBook

OUT=ROOT/"results/sketch5-v7-prepared-opening-positions-2026-11-22-v1"
EVIDENCE=ROOT/"results/local-v7-prepared-opening-match-review-2026-11-22-v1.json"


def main():
    result=json.loads((OUT/"result.json").read_bytes())
    plan=json.loads((OUT/"protocol.json").read_bytes())
    keys={x["key"] for x in json.loads((ROOT/plan["inputs"]).read_bytes())}
    assert result["games"]==72
    seats=defaultdict(dict)
    by_color=defaultdict(Counter)
    key_hits=Counter()
    audit=[]
    for dest in sorted((OUT/"match").iterdir()):
        row=json.loads((dest/"audited.json").read_bytes())
        with gzip.open(dest/"replay.json.gz","rt") as f:game=json.load(f)
        audit_frames(game,800)
        side=row["color"]
        frames=game["frames"]
        prefix=OpeningBook({},side,0)
        decisions={}
        for obs in row["opening"]:
            ply=int(side=="black")+2*(obs["turn"]-1)
            key=prefix.observe([f[side] for f in frames[max(0,ply-1):ply+1]])
            assert obs["key"]==key and obs["supported"]==(key in keys)
            move=frames[ply+1]["move"]
            assert move==obs["move"]
            prefix.commit(move)
            decisions[key]=obs
            if obs["used"]:key_hits[key]+=1
        seats[row["opponent"],row["seed"],side][row["arm"]]=(row["points"],decisions,row["id"])
        by_color[side,row["opponent"]][row["arm"]]+=row["points"]
        audit.append(dict(id=row["id"],plies=len(frames)-1,forfeit=row["forfeit"]))
    compared=[]
    for (opp,seed,color),arms in sorted(seats.items()):
        pts,prepared,game_id=arms["prepared"]
        move_points,control,control_id=arms["moves"]
        shared=[k for k in prepared if k in control and prepared[k]["used"]]
        differences=[dict(key=k,prepared=prepared[k]["move"],control=control[k]["move"])
                     for k in shared if prepared[k]["move"]!=control[k]["move"]]
        compared.append(dict(opponent=opp,seed=seed,color=color,preparedGame=game_id,controlGame=control_id,
                             pairedPoints=pts-move_points,sharedActive=len(shared),actionDifferences=differences))
    assert len(seats)==24 and all(len(s)==3 for s in seats.values())
    report=dict(games=len(audit),verifiedPlies=sum(r["plies"] for r in audit),forfeits=[r["id"] for r in audit if r["forfeit"]],
        hitKeys=dict(key_hits),pointsBySeatAndOpponent={s+"-"+o:dict(arms) for (s,o),arms in by_color.items()},
        sharedActive=sum(x["sharedActive"] for x in compared),changedAtSharedActive=sum(len(x["actionDifferences"]) for x in compared),pairs=compared)
    EVIDENCE.write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":main()
