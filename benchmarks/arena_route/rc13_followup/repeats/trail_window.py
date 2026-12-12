"""Size the reversible history needed to recognize a threefold draw on archived worlds."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hidden_recapture.study import referee, sources


def trace(game, color):
    board=referee.FowBoard()
    occurrences=defaultdict(list)
    first_key=referee.position_key(board)
    occurrences[first_key].append(0)
    moves=[]
    irreversible=[]
    for ply,frame in enumerate(game['frames'][1:],1):
        move=referee.chess.Move.from_uci(frame['move'])
        if move not in referee.fow_moves(board):
            raise ValueError(('Illegal move',game['id'],ply))
        irreversible.append(board.is_capture(move) or board.piece_type_at(move.from_square)==referee.chess.PAWN)
        moves.append(move)
        board.push(move)
        key=referee.position_key(board)
        occurrences[key].append(ply)
        if len(occurrences[key])>=3 and ply!=len(game['frames'])-1:
            raise ValueError(('Earlier repetition',game['id'],ply))
    if referee.outcome(board,Counter({k:len(v) for k,v in occurrences.items()}))!=('1/2-1/2','Threefold repetition'):
        raise ValueError(('Terminal mismatch',game['id']))
    a,b,c=occurrences[referee.position_key(board)][-3:]
    if any(irreversible[a:c]):
        raise ValueError(('Irreversible move in cycle',game['id']))
    def undoes(x,y):
        return (x.from_square,x.to_square)==(y.to_square,y.from_square)
    def shuttle(lo,hi):
        return hi-lo==4 and undoes(moves[lo],moves[lo+2]) and undoes(moves[lo+1],moves[lo+3])
    own_closed=(not board.turn)==(color=='white')
    return dict(visits=[a,b,c],span=c-a,selfClosed=own_closed,shuttles=shuttle(a,b) and shuttle(b,c),
                neededBeforeOurLastTurn=c-a-(1 if own_closed else 2))


def summarize(rows):
    spans=[v['span'] for v in rows]
    return dict(draws=len(spans),median=median(spans) if spans else None,maximum=max(spans,default=None),
                within={str(q):sum(x<=q for x in spans) for q in (8,12,16)},
                shuttles=sum(x['shuttles'] for x in rows))


def main(paths,arena):
    by=defaultdict(list)
    cases={}
    all_games=set()
    for panel,slot,color,game in sources(paths,arena):
        key=panel+'/'+slot
        if key in all_games:raise ValueError(('Duplicate slot',key))
        all_games.add(key)
        if game['reason']=='Threefold repetition':
            cases[key]=trace(game,color)
            by[panel].append(cases[key])
    if len(all_games)!=815:raise ValueError('Incomplete archive')
    out={p:dict(all=summarize(v),own=summarize([r for r in v if r['selfClosed']]),
                other=summarize([r for r in v if not r['selfClosed']])) for p,v in by.items()}
    passed=all(out[p]['all']['draws']>0 and 2*out[p]['all']['within']['12']>=out[p]['all']['draws']
               for p in ('A3-v10','RC7-v10'))
    return dict(advance=passed,panels=out,cases=cases,
                hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [*paths,arena]})


if __name__=='__main__':
    dest,arena,*paths=map(Path,sys.argv[1:])
    report=main(paths,arena)
    with gzip.open(dest,'xt') as f:json.dump(report,f,separators=(',',':'))
    print(json.dumps({p:v['all'] for p,v in report['panels'].items()}))
