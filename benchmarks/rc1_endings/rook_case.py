"""Post hoc: what could White know before the only non-win in the wider ending cohort?"""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock.study import save,sha
from benchmarks.compute_slot import compute_slot

def run():
    s=ROOT/'results/sketch5-submitted-v5-field-belief-2026-11-19-v2'
    out=ROOT/'results/local-v5-private-endings-2026-11-19-v1/rook-case'
    out.mkdir(exist_ok=False)
    probe=out/'private_boards';src=Path(__file__).with_name('private_boards.cpp')
    subprocess.run(['c++','-O3','-std=c++17','-I',s,src,'-o',probe],check=True)
    game=ROOT/'data/public-top20-submitted-v5-2026-11-19-v1/replays/zc9lcvrk.json'
    frames=json.loads(game.read_text())['frames']
    lines=[]
    for i,frame in enumerate(frames[:105]):
        if i and i%2:lines.append('move '+frame['move'])
        lines.append(frame['white'])
    text='\n'.join(lines+['end'])+'\n'
    (out/'private.txt').write_text(text)
    fens=subprocess.check_output([probe,'white'],input=text,text=True).splitlines()
    assert len(fens)==len(set(fens))==99
    options={};rooks=Counter()
    for fen in fens:
        b=referee.FowBoard(fen);chess=referee.chess
        assert b.turn and referee.observation(b,True)==frames[104]['white']
        for sq in b.pieces(chess.ROOK,False):rooks[chess.square_name(sq)]+=1
        for m in referee.fow_moves(b):
            if m.from_square!=chess.D7:continue
            name=m.uci();v=options.setdefault(name,Counter())
            b.push(m)
            v["boards"]+=1
            king_lost=b.is_attacked_by(False,b.king(True))
            v["immediateKingLoss"]+=int(king_lost)
            v["attacksBlackKing"]+=int(b.is_attacked_by(True,b.king(False)))
            # Ignore a rook capture if the reply immediately hands its king to White.
            answers=[]
            for reply in referee.fow_moves(b):
                if reply.to_square!=m.to_square:continue
                b.push(reply)
                if not b.is_attacked_by(True,b.king(False)):answers.append(reply.uci())
                b.pop()
            v["liveAndRookTakeable"]+=int(not king_lost and bool(answers))
            b.pop()
    assert options['d7d8']['immediateKingLoss']==12
    save(out/'report.json',dict(game='zc9lcvrk',ply=104,exactBoards=len(fens),blackRookSquares=rooks,
            rookChoices=options,hashes={str(x.relative_to(ROOT)):sha(x) for x in (src,s/'belief.cpp',out/'private.txt',game)}))
    print(rooks,options['d7d8'])
if __name__=='__main__':
    with compute_slot('Private reconstruction of the wider-ending loss'):run()
