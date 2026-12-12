"""Audit the full referee to label immediate outcomes only after sealing both choices."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN=ROOT/"benchmarks/plans/local-survival-first-step-2026-11-14-v1.json"


def main():
    plan=read(PLAN)
    parents=ROOT/plan["parents"]
    assert sha(parents)==plan["parentsSha"]
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    totals=Counter()
    decisions=[]
    for r in read(parents):
        directory="sketch5-recovery-confirmation-2026-11-13-v1" if r["opponent"]=="streaming-recovery" else "sketch5-private-openings-2026-11-14-v1"
        path=ROOT/"results"/directory/r["game"]/"game/replay.json"
        replay=read(path)
        frames=replay["frames"]
        board=FowBoard()
        reps=Counter({position_key(board):1})
        side=r["side"]=="white"
        for i,f in enumerate(frames[:r["ply"]+1]):
            if i:
                board.push_uci(f["move"])
                reps[position_key(board)]+=1
                if str(i-1) in r["privateHistory"]["ownMoves"]:
                    assert f["move"]==r["privateHistory"]["ownMoves"][str(i-1)]
            assert observation(board,side)==r["privateHistory"]["observations"][i] and outcome(board,reps) is None
        assert board.turn==side and r["original"]==frames[r["ply"]+1]["move"]
        labels=[]
        for field in ("original","alternative"):
            board.push_uci(r[field])
            k=position_key(board)
            reps[k]+=1
            ending=outcome(board,reps)
            label=("live" if ending is None else "draw" if ending[0]=="1/2-1/2"
                   else "win" if (ending[0]=="1-0")==side else "loss")
            labels.append(label)
            totals[field+"_"+label]+=1
            reps[k]-=1
            board.pop()
        decisions.append(dict(game=r["game"],ply=r["ply"],actions=[r["original"],r["alternative"]],
                         labels=labels,replaySha=sha(path),privateHash=r["privateHash"]))
    saved=sum(r["labels"][0]=="loss" and r["labels"][1]!="loss" for r in decisions)
    new=sum(r["labels"][0]!="loss" and r["labels"][1]=="loss" for r in decisions)
    result=dict(parents=len(decisions),totals=totals,immediateLossesAvoided=saved,immediateLossesIntroduced=new,
                survivingBranches=sum(r["labels"].count("live") for r in decisions),
                sourceSha=sha(Path(__file__)),protocolSha=sha(PLAN),parentsSha=sha(parents))
    save(out/"decisions.json",decisions)
    save(out/"result.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("counterfactual first-step outcomes for frozen private action pairs"):
        main()
