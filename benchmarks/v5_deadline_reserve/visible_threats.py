"""Postmortem of the final move using only the mover's pre-move sight for the proof."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'vendor/mit-starter'))
import chess
import referee


def proven_attack(view, move, side):
    # Only actual own actions are checked. Every unknown square can stop a ray.
    known=list(view)
    own=chess.Piece.from_symbol(known[move.from_square])
    captured=known[move.to_square]
    if captured.lower()=='k':
        return []
    known[move.from_square]='-'
    if own.piece_type==chess.KING and abs(move.to_square-move.from_square)==2:
        step=1 if move.to_square>move.from_square else -1
        rook_square=chess.square(7 if step==1 else 0, chess.square_rank(move.from_square))
        known[move.from_square+step]=known[rook_square]
        known[rook_square]='-'
    if own.piece_type==chess.PAWN and captured=='-' and chess.square_file(move.to_square)!=chess.square_file(move.from_square):
        known[move.to_square+(-8 if side else 8)]='-'
    known[move.to_square]=chess.Piece(move.promotion or own.piece_type,side).symbol()
    king=known.index('K' if side else 'k')
    occupied=0
    board=chess.Board(None)
    for square, symbol in enumerate(known):
        if symbol!='-':
            occupied|=chess.BB_SQUARES[square]
        if symbol not in '?-':
            board.set_piece_at(square,chess.Piece.from_symbol(symbol))
    return [chess.square_name(sq) for sq in board.attackers(not side,king,occupied)]


def review(directories):
    groups={}
    for directory in directories:
        for path in sorted(directory.glob('*/replay.json.gz')):
            spec=json.loads((path.parent/'spec.json').read_text())
            with gzip.open(path,'rt') as f:game=json.load(f)
            if game['reason']!='King capturable':
                continue
            side=game['result']=='0-1'
            color='white' if side else 'black'
            role='focal' if color==spec['color'] else 'opponent'
            panel=spec.get('opponent','frozen')
            label=f'{directory.parent.name}/{panel}/{role}'
            group=groups.setdefault(label,dict(total=0,known=0,source=Counter(),escapable=0,
                                                playedKing=0,visibleAttacker=0,examples=[]))
            board=referee.FowBoard()
            for frame in game['frames'][1:-1]:
                board.push(board.parse_uci(frame['move']))
            assert board.turn==side
            before=game['frames'][-2]
            sight=before[color]
            assert sight==referee.observation(board,side)
            action=board.parse_uci(game['frames'][-1]['move'])
            group['playedKing']+=int(board.piece_type_at(action.from_square)==chess.KING)
            proof=proven_attack(sight,action,side)
            # Referee truth only below, to audit the proof and count real escapes.
            safe=[]
            for legal in list(referee.fow_moves(board)):
                board.push(legal)
                king=board.king(side)
                attacked=bool(board.attackers(not side,king))
                if not attacked:safe.append(legal.uci())
                board.pop()
            board.push(action)
            attackers=board.attackers(not side,board.king(side))
            assert attackers and all(chess.parse_square(s) in attackers for s in proof)
            group['visibleAttacker']+=int(any(sight[s] not in '?-' for s in attackers))
            after=game['frames'][-1]
            z=path.parent/(color+'.jsonl.gz')
            with gzip.open(z,'rt') as f:rows=list(map(json.loads,f))
            i=(after['ply']-1)//2
            row=rows[i] if i<len(rows) else {}
            assert not row or row['move']==action.uci()
            source=row.get('decisionSource','native' if row else 'unlogged')
            group['source'][source]+=1
            group['escapable']+=bool(safe)
            group['known']+=bool(proof)
            group['total']+=1
            group['examples'].append(dict(id=spec['id'],side=color,ply=after['ply'],action=action.uci(),
                certificate=proof,attackers=[chess.square_name(s) for s in attackers],safeLegalCount=len(safe),
                source=source,positions=row.get('positions'),roots=row.get('rootWorlds'),bank=before['clocks'][int(not side)]))
    return groups


if __name__=='__main__':
    print(json.dumps(review([Path(s) for s in sys.argv[1:]]),indent=2))
