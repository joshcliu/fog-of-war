"""Verify the sealed projections against actual private wire messages and inspect each exposure."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.contextual_search.king_hunt_study import OUT,P,score,read,sha,save
from benchmarks.leaf_learning.closed_review import danger, material
from referee import FowBoard,fow_moves


def main():
    seals=read(OUT/"sealed.json")["games"]
    totals=Counter()
    losses=[]
    changed=[]
    for folder in sorted((ROOT/P["panel"]).glob("release-population-*/game")):
        spec,rows,_,_=score(folder,seals[folder.parent.name])
        full=read(folder/"replay.json")
        frames=full["frames"]
        color=spec["color"]
        events=[e for e in full["protocol"]["events"] if e["side"]==color]
        views=[e["text"] for e in events if e["direction"]=="input" and len(e["text"])==64]
        assert views==[frame[color] for frame in frames[:len(views)]]
        own=[e["text"][5:] for e in events if e["direction"]=="output" and e["text"].startswith("move ")]
        assert own==[frames[p+1]["move"] for p in range(int(color=="black"),len(frames)-1,2)]
        board=FowBoard();by_ply={r["ply"]:r for r in rows}
        for frame in frames:
            if frame["ply"]:
                board.push_uci(frame["move"])
            rec=by_ply.get(frame["ply"])
            if not rec:
                continue
            assert frame["ply"]<len(views)
            row=rec["row"]; pred=row["risks"]
            best=rec["choices"][-1]
            if rec["played"]:
                escape=sorted(m.uci() for m in fow_moves(board) if not danger(board,m,board.turn))
                estimates=[r[0] for r in pred]
                losses.append(dict(game=spec["id"],ply=row["ply"],move=row["actions"][0],
                                   native=estimates[0],hunt=estimates[-1],effectiveParents=row["parents"],
                                   material=material(board,board.turn), escapes=escape,
                                   escapeInShortlist=bool(set(escape)&set(row["actions"]))))
                totals["existingGuardNonzero"]+=estimates[0]>0
                totals["safeMoveOnBoard"]+=bool(escape)
                totals["safeShortlisted"]+=bool(set(escape)&set(row["actions"]))
            if best:
                totals["introduced"]+=rec["exposed"][-1] and not rec["played"]
                totals["prevented"]+=rec["played"] and not rec["exposed"][-1]
                changed.append(dict(game=spec["id"],ply=row["ply"],played=row["actions"][0],
                                    alternative=row["actions"][best],wasExposed=rec["played"],
                                    nowExposed=int(rec["exposed"][-1])))
            for i, (a,b) in enumerate(zip(pred[2],pred[4])):
                totals["scoredOptions"]+=1
                totals["shiftOverFivePoints"]+=abs(a-b)>=.05
    report=dict(exposures=len(losses),counts={key:int(value) for key,value in totals.items()},examples=losses,changes=changed,
                interpretation="Immediate king-capture counterfactual at the recorded position, independent of eventual match result.")
    save(OUT/"game-review.json",report)
    print(report["counts"])


if __name__=="__main__":
    main()
