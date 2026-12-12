"""Show actual indistinguishable replies requiring mutually incompatible defenses."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import gzip
import json
from pathlib import Path
import sys
import tarfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[3]/'vendor/mit-starter'))
import referee


@contextmanager
def branch(board, counts, action):
    board.push_uci(action)
    key=referee.position_key(board)
    counts[key]+=1
    try:yield referee.outcome(board,counts)
    finally:
        counts[key]-=1
        board.pop()


def explain(g, seat, wanted, worlds):
    frames=g['frames']
    board=referee.FowBoard(); counts=Counter({referee.position_key(board):1})
    for f in frames[1:-2]:
        board.push_uci(f['move']);counts[referee.position_key(board)]+=1
    side=seat=='white'
    if board.turn==side:raise ValueError('Wrong anchor')
    cells=defaultdict(list)
    retained=0
    loss='0-1' if side else '1-0'
    for op in referee.fow_moves(board):
        with branch(board,counts,op.uci()) as end:
            if end or referee.observation(board,side)!=frames[-2][seat]:continue
            retained+=1
            with branch(board,counts,wanted) as end2:
                if end2:
                    if end2[0]==loss:raise ValueError('Should have an oracle escape')
                    continue
                first=referee.observation(board,side)
                for response in referee.fow_moves(board):
                    with branch(board,counts,response.uci()) as end3:
                        if end3:
                            if end3[0]==loss:raise ValueError('Should have an oracle escape')
                            continue
                        view=referee.observation(board,side)
                        safe=[]
                        for m in referee.fow_moves(board):
                            with branch(board,counts,m.uci()) as last:
                                if last is None or last[0]!=loss:safe.append(m.uci())
                        if not safe:raise ValueError('No full-information answer')
                        cells[first,view].append(dict(opponentPrevious=op.uci(),opponentNext=response.uci(),safe=sorted(safe)))
    if retained!=worlds:raise ValueError('Independent support mismatch')
    certificates=[]
    for (after_move,after_reply),branches in cells.items():
        branches.sort(key=lambda b:len(b['safe']))
        selected=[branches[0]]; shared=set(branches[0]['safe'])
        for b in branches[1:]:
            if shared<=set(b['safe']):continue
            selected.append(b);shared.intersection_update(b['safe'])
            if not shared:break
        if not shared:certificates.append(dict(afterOwn=after_move,afterOpponent=after_reply,scenarios=selected))
    if not certificates:raise ValueError('No conflict under the course referee')
    return min(certificates,key=lambda w:len(w['scenarios']))


if __name__=='__main__':
    out=Path(sys.argv[1]);summary=json.load(gzip.open(out/'decision.json.gz'))['positions']
    targets={'A3/v10/017/white','A3/v10/053/black','rc12/v10/011/white'};evidence={}
    for source in map(Path,sys.argv[2:]):
        with tarfile.open(source) as t:
            for e in t:
                if not e.isfile() or not e.name.endswith('.json.gz'):continue
                p=Path(e.name);arm,pair,seat=p.name.split('.')[0].split('-')
                key='/'.join([arm,p.parts[0].split('-')[-1] if len(p.parts)>1 else 'v10',pair,seat])
                if key in targets:
                    moves=summary[key]['allOracle']
                    if len(moves)!=1:raise ValueError(key)
                    g=json.loads(gzip.decompress(t.extractfile(e).read()))
                    evidence[key]=dict(move=moves[0],num=1+(g['frames'][-2]['ply']//2),worlds=summary[key]['compatible'],
                        witness=explain(g,seat,moves[0],summary[key]['compatible']))
    if set(evidence)!=targets:raise ValueError('Missing examples')
    with (out/'independent-witnesses.json').open('x') as f:json.dump(evidence,f,indent=2)
    print(json.dumps(evidence))
