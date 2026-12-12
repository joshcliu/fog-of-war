"""Evaluate one precommitted king-risk ordering on every eligible turn, including games won."""
import argparse
from pathlib import Path
from collections import Counter
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, outcome, position_key, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save

def pick(row):
    guard=row.get("kingGuard") or {}
    if not guard.get("completed") or (guard["endpoint"],guard["digest"])!=(row["endpoint"],row["digest"]):
        return None
    played=row["move"]
    seen,risk=guard["counts"].get(played,(0,0))
    if not seen or seen!=guard["worlds"] or not risk:
        return None
    eligible=[m for m,(n,danger) in guard["counts"].items() if n==seen and danger<risk]
    return min(eligible,key=lambda m:(guard["counts"][m][1],-guard["values"].get(m,float("-inf")),m),default=None)

def review(version):
    base=ROOT/("results/sketch5-paired-rollouts-2026-11-14-"+version)
    assert read(base/"gate.json")["results"]["release"]["games"]==24
    counts=Counter();cases=[]
    for d in sorted(base.glob("population-*/game")):
        s=read(d/"summary.json");board=FowBoard();reps=Counter({position_key(board):1})
        rows={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
        for ply,f in enumerate(read(d/"replay.json")["frames"][1:]):
            row=rows.get(ply)
            if row is not None:
                counts["turns"]+=1
                alt=pick(row)
                if alt:
                    legal={m.uci() for m in fow_moves(board)}
                    lost=[]
                    for m in (row["move"],alt):
                        assert m in legal
                        b=board.copy(stack=False);b.push_uci(m)
                        counter=reps.copy();counter[position_key(b)]+=1
                        end=outcome(b,counter)
                        lost.append(bool(end and end[1]=="King capturable"))
                    group="avoidsImmediateLoss" if lost==[True,False] else "introducesImmediateLoss" if lost==[False,True] else "bothLose" if all(lost) else "neither"
                    counts["substitutions"]+=1;counts[group]+=1
                    cases.append(dict(game=s["id"],ply=ply,original=row["move"],alt=alt,group=group))
            board.push_uci(f["move"]);reps[position_key(board)]+=1
    out=dict(summary=dict(counts),cases=cases,scope="One-step outcome; does not measure final match points.")
    save(ROOT/("results/paired-rollouts-"+version+"-risk-rank-all-turns.json"),out)
    print(json.dumps(counts))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("version",choices=("rc1","rc2"))
    args=parser.parse_args()
    with compute_slot("whole-cohort private risk-ranking diagnostic "+args.version):review(args.version)

