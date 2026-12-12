"""Developmental census of actually lost games associated with the sampled private histories."""
from collections import Counter
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.full_belief.capture import ROOT as _ROOT
from benchmarks.full_belief.forecast import CAPTURE_ID
from benchmarks.full_belief.menus import reference
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def main():
    plan=read(ROOT/f"benchmarks/plans/{CAPTURE_ID}.json")
    rows=[]; totals=Counter()
    for case in plan["cases"]:
        game=ROOT/case["game"]
        s=read(game/"summary.json")
        totals[str(s["score"])]+=1
        if s["score"]!=0:
            continue
        frames=read(game/"replay.json")["frames"]
        decisions=[json.loads(t) for t in (game/"candidate.jsonl").read_text().splitlines()]
        last=decisions[-1]
        p=last["ply"];side=case["color"]=="white"
        row=dict(case=case["id"],game=case["game"],opponent=case["opponent"],reason=s["reason"],side=case["color"],
                 ply=p,played=last["move"],source=last["source"],belief=last["currentWorlds"],roots=len(last["roots"]))
        if s["reason"]!="King capturable" or p!=len(frames)-2:
            rows.append(row)
            continue
        board=FowBoard()
        for f in frames[1:p+1]:
            board.push_uci(f["move"])
        assert board.turn==side
        moves=sorted(m.uci() for m in fow_moves(board))
        label=dict(zip(moves,reference(board,moves)))
        action=last["move"]
        assert label[action]&1
        safe=[m for m in moves if not label[m]&1]
        king=last.get("kingGuard") or {}
        counts=king.get("counts") or {}
        values=king.get("values") or {}
        # The hypothetical alternative is sealed by the logged private ranking and risk counts alone.
        supported={m:danger/total for m,(total,danger) in counts.items() if total and total==king["worlds"] and m in values}
        choice=min(supported,key=lambda m:(supported[m],-values[m],m)) if supported else None
        by_root=[int(reference(FowBoard(fen),[action])[0]) for fen in last["roots"]]
        assert all(x!=16 for x in by_root)
        row.update(availableSafe=len(safe),menu=len(moves),rootWitnesses=sum(bool(x&1) for x in by_root),
                   guardResolved=king.get("completed",False),guardRisk=supported.get(action),
                   lowestRisk=choice,lowestRiskPred=supported.get(choice),
                   lowestRiskSurvives=choice in safe if choice else None,guardReason=king.get("reason"),
                   safeWithZeroGuard=[m for m in safe if supported.get(m)==0],
                   material=sum((1,3,3,5,9,0)[k-1]*(len(board.pieces(k,side))-len(board.pieces(k,not side))) for k in range(1,7)),
                   publicView=frames[p][case["color"]])
        rows.append(row)
    exposed=[r for r in rows if "rootWitnesses" in r]
    stats=dict(totalGames=len(plan["cases"]),points=sum(float(k)*v for k,v in totals.items()),scores=dict(totals),
               losses=len(rows),immediate=len(exposed),avoidable=sum(bool(r["availableSafe"]) for r in exposed),
               rootsRecognized=sum(r["rootWitnesses"]>0 for r in exposed),
               guardRecognized=sum((r["guardRisk"] or 0)>0 for r in exposed),
               emptyBelief=sum(r["belief"]==0 for r in exposed),noRoots=sum(r["roots"]==0 for r in exposed),
               guardComplete=sum(r["guardResolved"] for r in exposed),
               lowestRiskSurvives=sum(r["lowestRiskSurvives"] is True for r in exposed),
               lowestRiskTestable=sum(r["lowestRiskSurvives"] is not None for r in exposed))
    result=dict(summary=stats,cases=rows,code=sha(Path(__file__)))
    dest=ROOT/"results/local-full-belief-loss-census-2026-11-18-v1.json"
    if dest.exists():assert read(dest)==result
    else:save(dest,result)
    print(json.dumps(stats))


if __name__=="__main__":
    with compute_slot("audit all terminal defeats in the full-belief panel"):
        main()
