"""Locate the first incompatible sighting in archived recovery panels, using private information."""
from collections import Counter
from pathlib import Path
import json
import sys
from time import monotonic
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def locate(roots, views, own, side, limit):
    frontier=[(FowBoard(f),Counter({position_key(FowBoard(f)):1})) for f in roots]
    report=[]
    for i,actual in enumerate(views[1:]):
        prior=len(frontier)
        next_states=[]
        best=65;examples=Counter();possible=0;terminals=0
        for board,counts in frontier:
            if monotonic()>=limit:
                return dict(reason="time limit",levels=report)
            if outcome(board,counts):
                terminals+=1
                continue
            moves=fow_moves(board)
            if board.turn==side:moves=[m for m in moves if m.uci()==own[i]]
            for move in moves:
                board.push(move)
                predicted=observation(board,side)
                possible+=1
                if predicted==actual:
                    new=counts.copy();new[position_key(board)]+=1
                    next_states.append((board.copy(stack=False),new))
                elif not next_states:
                    diff=tuple((chess.square_name(j),pred,truth) for j,(pred,truth) in enumerate(zip(predicted,actual)) if pred!=truth)
                    if len(diff)<best:best=len(diff);examples.clear()
                    if len(diff)==best:examples[diff]+=1
                board.pop()
        report.append(dict(previous=prior,survivors=len(next_states),possible=possible,terminalParents=terminals))
        if not next_states:
            return dict(reason="first incompatible observation",offset=i+1,levels=report,minSquareDifferences=best if possible else None,
                        examples=[dict(squares=list(d),paths=n) for d,n in examples.most_common(3)])
        frontier=next_states
    return dict(reason="current boards",levels=report)


def main():
    folder=ROOT/"results/local-residual-depletion-witnesses-2026-11-17-v1"
    source=folder/"sealed.json"
    cohort=ROOT/"results/sketch5-residual-clock-origins-2026-11-17-v1/observer"
    rows=[]
    for e in read(source):
        if e["supply"]!="available":continue
        game=cohort/e["game"]/"game";side=e["side"]=="white"
        frames=read(game/"replay.json")["frames"];begin=e["begin"];end=e["end"]
        with (game/"candidate.jsonl").open() as f:r=next(r for r in map(json.loads,f) if r["ply"]==begin)
        roots=r["roots"]+r["residualSample"]["extra"];views=[fr[e["side"]] for fr in frames[begin:end+1]]
        own={i:frames[begin+i+1]["move"] for i in range(end-begin) if ((begin+i)%2==0)==side}
        result=locate(roots,views,own,side,monotonic()+2.)
        rows.append(dict(game=e["game"],begin=begin,end=end,side=e["side"],**result))
    save(folder/"contradictions.json",dict(prior=sha(source),secondsPerPosition=2,diagnosticOnly=True,rows=rows))
    print(dict(Counter(r["reason"] for r in rows)))


if __name__=="__main__":
    with compute_slot("locate first contradictory private sightings"):
        main()
