"""Postgame referee fixtures for the two motivating queen losses and an equal rook trade."""
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_branches.proposal import line
from benchmarks.submission_composition.study import read,save

def main():
    base=ROOT/'results/sketch5-king-support-games-2026-11-17-rc1-package2/support'
    expected=[(729117206,35,'b6c7','h2c7',2),(729117208,67,'c6d5','a5d5',1),(729117210,45,'e8e1','g1e1',0)]
    rows=[]
    for seed,ply,first,reply,level in expected:
        frames=read(base/f'support-population-frozen-{seed}-black/game/replay.json')['frames']
        assert [f['move'] for f in frames[ply+1:ply+3]]==[first,reply]
        b=FowBoard()
        for frame in frames[1:ply+1]:
            b.push_uci(frame['move'])
        fen=b.fen()
        measure=line(b,chess.Move.from_uci(first))
        assert b.fen()==fen
        assert measure==(level,reply if level else None), (seed,measure)
        rows.append(dict(seed=seed,ply=ply,first=first,reply=reply,signature=measure))
    return rows

if __name__=='__main__':
    with compute_slot('verify actual exchange fixtures offline'):
        print(json.dumps(main()))
