"""Verify a composed position where randomizing creates a real one-move advantage."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.position_leverage.hidden_defenses import examine
from benchmarks.submission_composition.study import save


def main():
    b=FowBoard("k7/8/2K5/3Q4/8/8/8/8 w - - 0 1")
    assert outcome(b,Counter()) is None
    moves=["d5a5","d5d8"]
    metric=examine(b.fen(),observation(b,True),[m.uci() for m in fow_moves(b)],moves,True)[tuple(moves)]
    assert metric["hidden"] and metric["gain"]==.5
    verified={}
    views=[]
    for move in moves:
        b.push_uci(move)
        assert outcome(b,Counter()) is None
        views.append(observation(b,False))
        verified[move]={}
        for reply in fow_moves(b):
            b.push(reply)
            terminal=outcome(b,Counter())
            verified[move][reply.uci()]=terminal[0] if terminal else "continues"
            b.pop()
        b.pop()
    assert views[0]==views[1] and set(verified[moves[0]])==set(verified[moves[1]])
    assert metric["safeReplies"]==[[r for r,end in v.items() if end=="continues"] for v in verified.values()]
    result=dict(fen=b.fen(),actions=moves,sharedObservation=views[0],factual=verified,certificate=metric,
                scope="Constructed demonstration using the official referee; no tournament occurrence or long-term value claimed.")
    save(ROOT/"results/local-hidden-defenses-corner-example-2026-11-14.json",result)
    print(verified,metric)


if __name__=="__main__":
    with compute_slot("verify the deliberately constructed hidden queen attack"):
        main()
