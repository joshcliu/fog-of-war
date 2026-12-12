"""Locate lasting material deficits in the closed direct games; use private roots only for the bot's estimates."""
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import material
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard


def review(plan):
    out=ROOT/plan["output"]
    games=[]
    for spec in plan["games"]:
        if spec["arm"]!="live" or spec["opponent"]!="frozen" or spec["stage"]!="population": continue
        folder=out/spec["arm"]/spec["id"]/"game"
        game=read(folder/"summary.json")
        replay=read(folder/"replay.json")
        rows=metrics(folder/"candidate.jsonl")
        board=FowBoard()
        side=spec["color"]=="white"
        material_by_ply=[material(board,side)]
        for frame in replay["frames"][1:]:
            board.push_uci(frame["move"])
            material_by_ply.append(material(board,side))
        start=len(material_by_ply)
        while start>0 and material_by_ply[start-1]<=-5:
            start-=1
        final=rows[-1]
        hist=dict(id=spec["id"],score=game["score"],closingPly=final["ply"],
                  finalMaterial=material_by_ply[final["ply"]],terminalPly=game["plies"],durableDeficitPly=None)
        if start<len(material_by_ply):
            hist["durableDeficitPly"]=start
            hist["pliesAfterDeficit"]=game["plies"]-start
            after=next((row for row in rows if row["ply"]>=start),None)
            if after and after["roots"]:
                m=[material(FowBoard(fen),side) for fen in after["roots"]]
                hist.update(firstPrivateDecisionPly=after["ply"],worlds=after["currentWorlds"],
                            privateMaterialMedian=median(m),privateFractionBehind=sum(v<0 for v in m)/len(m))
        games.append(hist)
    assert len(games)==24
    losses=[g for g in games if g["score"]==0]
    sustained=[g for g in losses if g["durableDeficitPly"] is not None]
    record=dict(games=games,losses=len(losses),lossesDownAtLeastSeven=sum(g["finalMaterial"]<=-7 for g in losses),
                lossesWithSustainedDeficit=len(sustained),medianRemainingPliesAfterDeficit=median(g["pliesAfterDeficit"] for g in sustained),
                lossesWithPrivateMeasurementOnFirstDecision=sum("privateMaterialMedian" in g for g in sustained),
                lossesPrivateMedianAlreadyBehind=sum(g.get("privateMaterialMedian",0)<0 for g in sustained))
    dest=out/"direct-material-review.json"
    if dest.exists():assert read(dest)==record
    else:save(dest,record)
    print({k:v for k,v in record.items() if k!="games"})


if __name__=="__main__":
    with compute_slot("trace lasting material swings in all completed head-to-head games"):
        review(read(Path(sys.argv[1])))
