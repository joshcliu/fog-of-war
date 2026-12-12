"""Audit support on the White opening actually proposed for the v7 intervention."""
from collections import Counter, defaultdict
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, PLAN, grade, inventory, read, save, train_book


def main():
    train, fresh = inventory()
    field, general = train_book(train,field=True)
    book = read(OUT/"book.json")
    archive = read(ROOT/PLAN["historicalPilot"]["archive"])
    inputs = {r["id"]:ROOT/r["file"] for r in archive if r["side"]=="black" and r["version"]==30}
    for gid in fresh["black"]:
        assert gid not in inputs
        inputs[gid] = DATA/"replays"/(gid+".json")
    groups=defaultdict(list)
    for gid,path in inputs.items():
        g=read(path)
        audit=grade(g,"black",book,field,general)
        assert g["id"]==gid and g["black"]=="Greek Gift" and g["blackVersion"]==30
        # Only the post-decision audit may inspect the physical White moves.
        white=[r["move"] for r in g["frames"][1:4:2]]
        assert len(white)==2
        row=dict(id=gid,turns=len(audit["covered"]),actualInBook=sum(x["mass"]>0 for x in audit["covered"]),
                 possible=audit["opportunities"],opponent=audit["opponent"])
        groups["all"].append(row)
        groups["first-"+white[0]].append(row)
        groups["pair-"+"-".join(white)].append(row)
    results={}
    for label,group in groups.items():
        results[label]=dict(games=len(group),opponents=len({g["opponent"] for g in group}),
            decisions=sum(g["turns"] for g in group),possible=sum(g["possible"] for g in group),
            meanBookTurns=statistics.fmean(g["turns"] for g in group),
            coveredActions=sum(g["actualInBook"] for g in group))
    save(OUT/"white-intervention-coverage.json",dict(results=results,
        rowIds={k:[x["id"] for x in v] for k,v in groups.items()},
        developmentOnly=True,lookedAtOutcomes=False))
    print({l:results.get(l,{"games":0}) for l in ("all","first-e2e4","pair-e2e4-d2d4")})


if __name__=="__main__":
    with compute_slot("Measure off-book exposure on the proposed White opening"):
        main()
