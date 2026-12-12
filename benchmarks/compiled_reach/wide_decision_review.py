"""Attribute immediate king exposures to the proposed action or a later change on closed games."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.leaf_learning.closed_review import danger, material
from benchmarks.submission_composition.study import read, sha, save


def review(study):
    plan=read(study/"protocol.json")
    games=[g for g in plan["games"] if g["stage"]=="population"]
    all_sides={"wide":Counter(),"v5":Counter()}
    cases=[]
    pins={}
    for spec in games:
        folder=study/"wide"/spec["id"]/"game"
        trace_names=["candidate.jsonl","opponent.jsonl"]
        assert read(folder/"audit.json")["passed"]
        assert read(folder/"summary.json")["failure"] is None and read(folder/"spec.json")==spec
        pins[spec["id"]]={n:sha(folder/n) for n in [*trace_names,"replay.json","summary.json","audit.json"]}
        frames=read(folder/"replay.json")["frames"]
        logs={}
        seats={}
        for i,(arm,filename) in enumerate(zip(all_sides,trace_names)):
            white=(spec["color"]=="white") != bool(i)
            seats[white]=arm
            logs[arm]={r["ply"]:r for r in map(json.loads,(folder/filename).read_text().splitlines())}
        b=FowBoard()
        for f,next_frame in zip(frames,frames[1:]):
            arm=seats[b.turn]
            r=logs[arm].pop(f["ply"])
            seat=b.turn
            assert observation(b,seat)==f["white" if seat else "black"]
            chosen=chess.Move.from_uci(r["move"])
            assert chosen.uci()==next_frame["move"]
            legal=set(fow_moves(b))
            assert chosen in legal
            cs=all_sides[arm]
            cs["turns"]+=1
            cs["empty"]+=r["currentWorlds"]==0
            cs["emergency"]+=r["source"]=="emergency"
            # First logged commit guard input is measured after initial policy selection.
            initial=chess.Move.from_uci(r["guards"][0]["input"]) if r.get("guards") else None
            actual=danger(b,chosen,seat)
            before=None
            if initial is not None:
                assert initial in legal
                before=danger(b,initial,seat)
                cs["recordedInitialChoice"]+=1
                cs["guardPipelineChangedMove"]+=initial!=chosen
                cs["removedImmediateLoss"]+=before and not actual
                cs["introducedImmediateLoss"]+=actual and not before
            if actual:
                root_count=len(r["roots"])
                actual_layout=b.board_fen()
                present=any(FowBoard(fen).board_fen()==actual_layout for fen in r["roots"])
                safe=sorted(m.uci() for m in legal if not danger(b,m,seat))
                guard=r.get("kingGuard") or {}
                worlds=guard.get("worlds",0)
                counts=guard.get("counts",{})
                qualified=(worlds>0 and guard.get("completed") and guard.get("endpoint")==r["endpoint"]
                           and guard.get("digest")==r["digest"])
                evidence=counts.get(chosen.uci()) if qualified else None
                if evidence and evidence[0]!=worlds:
                    evidence=None
                cs["exposures"]+=1
                cs["avoidable"]+=bool(safe)
                cs["avoidableWithNonemptyRoots"]+=bool(safe and root_count)
                cs["avoidableWithActualLayoutInRoots"]+=bool(safe and present)
                cs["avoidableGuardDetectedDanger"]+=bool(safe and evidence and evidence[1]>0)
                cs["avoidableCompleteGuard"]+=bool(safe and evidence)
                cases.append(dict(game=spec["id"],arm=arm,ply=f["ply"],move=r["move"],material=material(b,seat),
                                  initial=initial.uci() if initial is not None else None,initialExposed=before,
                                  safeMoves=safe,sample=root_count,actualPlacementSampled=present,support=r["currentWorlds"],
                                  guard=evidence,source=r["source"],guards=[(g["name"],g["input"],g["output"]) for g in r["guards"]]))
            b.push(chosen)
        assert all(not q for q in logs.values())
    return dict(normalGames=len(games),sides=all_sides,cases=cases,inputPins=pins,code=sha(Path(__file__)),
                interpretation="One-reply labels along recorded play. Root membership compares piece placement only. The first guard input can follow earlier policy processing. Counterfactual survival does not imply winning.")


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("study",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    report=review(args.study)
    save(args.output,report)
    print(json.dumps(report["sides"]))
