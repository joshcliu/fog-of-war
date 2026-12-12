"""Verify full private-history witnesses while varying one earlier rival move."""
from collections import Counter
from pathlib import Path

from benchmarks.v7_target_structure.forcing_material import OUT, ROOT, certify, digest, material, read, ref, write


def compatible_tail(parent,ledger,index,variant,prefix,side):
    board = parent.copy(stack=False)
    counts = ledger.copy()
    for i in range(index,len(prefix)):
        move = variant if i==index else ref.chess.Move.from_uci(prefix[i]['move'])
        if move not in ref.fow_moves(board): return None
        material.push(board,move,counts)
        if ref.outcome(board,counts) or ref.observation(board,side=='white')!=prefix[i][side]: return None
    return board,counts


def run():
    fixtures=OUT.with_name(OUT.name+'-historical-fixtures.json')
    r, = [x for x in read(fixtures)['cases'] if x['certificate']]
    f=ROOT/r['file']
    prefix=read(f)['frames'][:r['ply']+1]
    side='white' if r['ply']%2==0 else 'black'
    board=ref.FowBoard()
    ledger=Counter([ref.position_key(board)])
    tried=0
    survivors=[]
    for i in range(1,len(prefix)):
        actual=board.parse_uci(prefix[i]['move'])
        if board.turn!=(side=='white'):
            for other in ref.fow_moves(board):
                if other==actual: continue
                tried+=1
                result=compatible_tail(board,ledger,i,other,prefix,side)
                if result is None: continue
                rival,counts=result
                certificate=certify([result],rival.parse_uci(r['action']))
                survivors.append(dict(atPly=i,original=actual.uci(),alternative=other.uci(),fen=rival.fen(en_passant='fen'),
                    king=ref.chess.square_name(rival.king(not rival.turn)),
                    queens=[ref.chess.square_name(s) for s in rival.pieces(ref.chess.QUEEN,not rival.turn)],
                    certified=bool(certificate)))
        material.push(board,actual,ledger)
    assert certify([(board,ledger)],board.parse_uci(r['action']))
    report=dict(replay=digest(f),fixture=digest(fixtures),kernel=read(fixtures)['kernel'],reader=digest(Path(__file__)),
                move=r['action'],tested=tried,indistinguishable=len(survivors),
                rejected=sum(not c['certified'] for c in survivors),paths=survivors,
                interpretation='Mechanism check on a historical fixture. Each alternative changes exactly one earlier opponent move, verifies legality and ongoing status throughout and reproduces every sight shown to the acting seat after each ply. The later recorded moves restrict the witnesses found. Enumeration frequencies are not probabilities.')
    write(OUT.with_name(OUT.name+'-transcript-edits.json'),report)
    print({k:report[k] for k in ('tested','indistinguishable','rejected')})


if __name__=='__main__':
    run()
