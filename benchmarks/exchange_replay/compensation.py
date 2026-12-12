"""Postgame material and off-square counters when a sampled, sound heavy capture was played."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_branches.proposal import VALUE
from benchmarks.submission_composition.study import read,save
import chess

def material(b,side):
    return sum(VALUE[t]*(len(b.pieces(t,side))-len(b.pieces(t,not side))) for t in range(1,6))

def audit():
    base=ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1'
    data=read(base/'material-witness-sample.json')
    rows=[]
    for v in data['rows']:
        if v['trueClass'] not in (1,2) or v['playedReply']!=v['trueWitness']:continue
        game=read(base/'wide'/v['game']/'game/replay.json')
        t=v['ply']
        frames=game['frames']
        b=FowBoard()
        for frame in frames[1:t+1]: b.push_uci(frame['move'])
        side=b.turn
        before=material(b,side)
        delta=[]
        moves=[]
        third_away=False
        for j,frame in enumerate(frames[t+1:t+9],start=1):
            m=chess.Move.from_uci(frame['move'])
            if j==3:
                victim=b.piece_type_at(m.to_square)
                third_away=b.is_capture(m) and victim!=chess.KING and m.to_square!=chess.Move.from_uci(v['playedReply']).to_square
            b.push(m)
            moves.append(m.uci())
            # A king capture has no material score.
            delta.append(material(b,side)-before if all(b.king(c) is not None for c in chess.COLORS) else None)
        rows.append(dict(game=v['game'],ply=t,arm=v['arm'],result=game['result'],moves=moves,
                         materialChange=delta,thirdPlyOffSquareCapture=third_away))
    counts={}
    for horizon in (2,3,4,6,8):
        sample=[r['materialChange'][horizon-1] for r in rows if len(r['materialChange'])>=horizon and r['materialChange'][horizon-1] is not None]
        counts[horizon]=dict(available=len(sample),recoveredOrAhead=sum(v>=0 for v in sample))
    return dict(horizons=counts,playedWitnesses=len(rows),thirdPlyOtherSquares=sum(r['thirdPlyOffSquareCapture'] for r in rows),rows=rows)

if __name__=='__main__':
    with compute_slot('measure realized tactical compensation across subsequent turns'):
        r=audit()
        save(ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1/material-witness-compensation.json',r)
        print({k:v for k,v in r.items() if k!='rows'})
