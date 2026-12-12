"""Identify same-capture alternatives from private views. Reconstruct truth separately to grade."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import referee
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha
from benchmarks.rc1_endings.incidence import games
from benchmarks.v5_deadline_reserve.study import read

def dataset(path):
    if path.suffix=='.gz':
        with gzip.open(path,'rt') as h:return json.load(h)
    return read(path)

def proposals(side,views,actions):
    actor=side=='white';tracker=ObservationTracker(actor);events=[]
    for i,view in enumerate(views):
        tracker.observe(view)
        if i not in actions:continue
        chosen=chess.Move.from_uci(actions[i])
        legal=list(tracker.legal_moves())
        assert chosen in legal
        target=view[chosen.to_square]
        if target.isalpha() and target.isupper()!=actor:
            alternatives=[m.uci() for m in legal if m.to_square==chosen.to_square and m.from_square!=chosen.from_square]
            if alternatives:events.append(dict(ply=i,chosen=chosen.uci(),target=target,alternatives=sorted(alternatives)))
        tracker.record_move(chosen)
    return events

def grade(board,action):
    b=board.copy(stack=False);move=b.parse_uci(action);b.push(move)
    unsafe=b.is_attacked_by(b.turn,b.king(not b.turn))
    answer=False
    if not unsafe and b.halfmove_clock<100:
        for reply in referee.fow_moves(b):
            if reply.to_square!=move.to_square:continue
            b.push(reply)
            answer=not b.is_attacked_by(b.turn,b.king(not b.turn))
            b.pop()
            if answer:break
    return dict(kingUnsafe=unsafe,capturerTakeable=answer)

def main():
    out=ROOT/'results/local-v6-same-target-captures-2026-11-19-v1'
    out.mkdir(exist_ok=False)
    saved=[]
    for panel,ident,side,path in games():
        g=dataset(path);frames=g['frames'];seat=int(side=='black')
        actions={i:frames[i+1]['move'] for i in range(seat,len(frames)-1,2)}
        events=proposals(side,[x[side] for x in frames],actions)
        saved.append(dict(panel=panel,game=ident,side=side,path=str(path.relative_to(ROOT)),sha256=sha(path),events=events))
    save(out/'private-choices.json',saved)
    scored=[];counts={}
    for row in saved:
        p=counts.setdefault(row['panel'],Counter())
        p['games']+=1;p['gamesWithChoice']+=bool(row['events'])
        g=dataset(ROOT/row['path']);b=referee.FowBoard();by_ply={e['ply']:e for e in row['events']}
        for i,f in enumerate(g['frames']):
            if i:b.push_uci(f['move'])
            if i not in by_ply:continue
            e=by_ply[i];a=grade(b,e['chosen']);options={m:grade(b,m) for m in e['alternatives']}
            p['decisions']+=1
            if not a['kingUnsafe']:continue
            assert i==len(g['frames'])-2 and g['reason']=='King capturable' and g['result']==('0-1' if row['side']=='white' else '1-0')
            p['terminalLosses']+=1
            safe=[m for m in options if not options[m]['kingUnsafe']]
            if safe:p['saveKingOneTurn']+=1
            if any(not options[m]['capturerTakeable'] for m in safe):p['saveKingAndCapturerOneTurn']+=1
            scored.append(dict(panel=row['panel'],game=row['game'],side=row['side'],**e,played=a,options=options))
    passes=sum(c['saveKingOneTurn'] for c in counts.values())>=4 and counts['arena-v5']['saveKingOneTurn']>0 and any(c['saveKingOneTurn'] for k,c in counts.items() if k.endswith('-reserve'))
    save(out/'terminal-choices.json',scored)
    save(out/'summary.json',dict(counts=counts,qualifies=passes,plan=sha(ROOT/'benchmarks/plans/local-v6-same-target-captures-2026-11-19.json'),source=sha(Path(__file__)),privateInputs=sha(out/'private-choices.json')))
    print(counts,passes)
if __name__=='__main__':
    with compute_slot('Same-target captures on completed v5 and v6 games'):main()
