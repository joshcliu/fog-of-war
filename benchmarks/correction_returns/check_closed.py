"""Recompute final returns and the winner of every branch using the official referee."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def main():
    folder=ROOT/"results/sketch5-private-correction-returns-2026-11-14-v1"
    plan=read(folder/"protocol.json")
    published=read(folder/"comparison.json")
    assert plan == read(ROOT/"benchmarks/plans"/(plan["id"]+".json"))
    material=read(folder/"material.json")
    points={}
    receipts={}
    sources=Counter()
    all_results=Counter()
    cases={}
    for key,c in plan["cases"].items():
        idx=int(key)
        parent=ROOT/plan["discovery"]/c["id"]
        paths=[parent/(name+".json") for name in ("prefix","white-private","black-private")]
        assert all(sha(p)==plan["remoteHashes"][str(p.relative_to(ROOT))] for p in paths)
        prefix, white, black = map(read,paths)
        board=FowBoard()
        clocks=[180.,180.]
        reps=Counter({position_key(board):1})
        for ply in range(len(prefix)+1):
            assert all(observation(board,side)==data["observations"][ply] for side,data in ((True,white),(False,black)))
            if ply==len(prefix):
                break
            event=prefix[ply]
            move=chess.Move.from_uci(event["move"])
            assert move in fow_moves(board)
            clocks[ply%2]+=2.-event["elapsed"]
            board.push(move)
            reps[position_key(board)]+=1
        assert abs(clocks[0]-white["clock"])<1e-6 and abs(clocks[1]-black["clock"])<1e-6
        cases[idx]=(board,clocks,reps)
    for job in plan["jobs"]:
        branch=folder/f"branch-{job['index']:04d}"
        result=read(branch/"result.json")
        assert result["job"]==job
        c=plan["cases"][str(job["parent"])]
        b,clocks,reps=cases[job["parent"]]
        b=b.copy(stack=False)
        clocks=clocks.copy()
        reps=reps.copy()
        moves=[json.loads(line) for line in (branch/"moves.jsonl").read_text().splitlines()]
        assert len(moves)==result["plies"] and moves[0]["move"]==c["actions"][job["action"]]
        assert moves[0]["source"]=="forced" and moves[0]["elapsed"]==c["rootSeconds"]
        for step in moves:
            assert outcome(b,reps) is None
            turn=int(not b.turn)
            assert 0<=step["elapsed"]<clocks[turn]
            clocks[turn]+=2.-step["elapsed"]
            assert all(abs(a-z)<1e-7 for a,z in zip(clocks,step["clocks"],strict=True))
            move=chess.Move.from_uci(step["move"])
            assert move in fow_moves(b)
            b.push(move)
            reps[position_key(b)]+=1
            sources[step["source"]]+=1
        end=outcome(b,reps)
        assert (end == (result["result"],result["reason"]) and result["status"]=="complete") or (
            end is None and result["status"]=="censored" and len(moves)==plan["maxSuffixPlies"])
        key=(job["parent"],job["opponent"],job["repeat"])
        assert key not in receipts or receipts[key]==result["receipt"]
        receipts[key]=result["receipt"]
        assert result["clocks"]==clocks and (*key,job["action"]) not in points
        winner=result["result"]
        if winner=="*":
            interval=(0.,1.)
        else:
            score=.5 if winner=="1/2-1/2" else float((winner=="1-0")== (c["side"]=="white"))
            interval=(score,score)
        points[(*key,job["action"])]=interval
        all_results[result["reason"]]+=1
    by_opponent={}
    for opponent in ("release","misty-resolve"):
        report={}
        for selector in ("teacher","control","material"):
            chosen=original=0.
            gains=[0.,0.]
            chosen_by_parent={}
            for key,c in plan["cases"].items():
                diff=0.
                for rep in (2,3):
                    pick=int(material[key][opponent][rep] if selector=="material" else c[selector])
                    a=points[int(key),opponent,rep,0]
                    b=points[int(key),opponent,rep,pick]
                    chosen+=b[0]
                    original+=a[0]
                    if pick:
                        gains[0]+=b[0]-a[1]
                        gains[1]+=b[1]-a[0]
                        diff+=b[0]-a[1]
                chosen_by_parent[key]=diff
            assert gains[0]==published["estimates"][opponent][selector]["independentLower"]
            report[selector]=dict(selectedLower=chosen,originalLower=original,comparisonCount=2*len(cases),
                                  gainBounds=gains,positiveParents=sum(v>0 for v in chosen_by_parent.values()),
                                  negativeParents=sum(v<0 for v in chosen_by_parent.values()))
        by_opponent[opponent]=report
    admit=all(r["teacher"]["gainBounds"][0]>0 for r in by_opponent.values())
    assert published["admitFitting"]==admit and len(points)==672 and len(receipts)==336
    evidence=dict(completedBranches=len(points),matchedPairs=len(receipts),terminalReasons=all_results,
                  replayedMovesBySource=sources,independentRepeats=by_opponent,admitFitting=admit)
    save(ROOT/"results"/"private-correction-returns-independent-audit-2026-11-14.json",evidence)
    print(evidence)


if __name__=="__main__":
    with compute_slot("independent terminal branch replay"):
        main()
