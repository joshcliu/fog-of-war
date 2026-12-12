"""Measure draw hazard after a hypothetical board returns to its position four plies ago."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'vendor/mit-starter'))
import referee


def measure(game):
    board = referee.FowBoard()
    keys = [referee.position_key(board)]
    counts = Counter(keys)
    reversible = 0
    cells = defaultdict(lambda: np.zeros((2,2),dtype=int))
    last = len(game['frames'])-1
    terminal_draw = game['reason']=='Threefold repetition'
    for frame in game['frames'][1:]:
        move = referee.chess.Move.from_uci(frame['move'])
        old_rights = board.clean_castling_rights()
        quiet = board.piece_type_at(move.from_square) != referee.chess.PAWN and not board.is_capture(move)
        if not board.is_pseudo_legal(move) and move not in referee.fow_moves(board):
            raise ValueError(('invalid replay move',game['id'],frame['ply']))
        board.push(move)
        key = referee.position_key(board)
        keys.append(key)
        counts[key]+=1
        t=frame['ply']
        if t!=len(keys)-1 or (counts[key]>=3 and t<last):
            raise ValueError(('invalid repetition or ply',game['id'],t))
        if t==last:
            end=referee.outcome(board,counts)
            if end!=(game['result'],game['reason']):
                if not (end is None and game['reason']=='Move limit reached'):
                    raise ValueError(('end mismatch',game['id'],end,game['reason']))
            break
        reversible=reversible+1 if quiet and key[2]==old_rights and keys[-2][3] is None else 0
        if reversible<4:continue
        hit=int(key==keys[-5])
        cells[t//10][hit]+=np.array([1,int(terminal_draw and last-t<=4)])
    total=sum(cells.values(),np.zeros((2,2),dtype=int))
    common=contrast=0.
    for bucket in cells.values():
        (nc,yc),(nf,yf)=bucket
        if nc and nf:
            common+=nf
            contrast+=yf-nf*yc/nc
    return [*total.reshape(-1).tolist(),common,contrast]


def summary(rows):
    raw=np.array([rec['counts'] for rec in rows])
    n0,y0,n1,y1,common,contrast=raw.sum(axis=0)
    ids=sorted({r['pair'] for r in rows})
    pair_sums=np.array([sum(np.array(r['counts'][-2:]) for r in rows if r['pair']==i) for i in ids])
    trials=np.random.default_rng(654029).integers(len(ids),size=(10000,len(ids)))
    counts,diff=pair_sums[trials].sum(axis=1).T
    return dict(games=len(rows),flaggedGames=int((raw[:,2]>0).sum()),flagged=int(n1),finished=int(y1),
                rate=y1/n1,other=int(n0),otherFinished=int(y0),otherRate=y0/n0,matchedFlagged=int(common),
                matchedDifference=contrast/common,paired95=np.quantile(diff[counts>0]/counts[counts>0],[.025,.975]).tolist())


def main(inputs, out):
    groups=defaultdict(list)
    for src in inputs:
        with tarfile.open(src) as tar:
            for m in tar:
                if not m.isfile() or not m.name.endswith('.json.gz'):continue
                path=Path(m.name)
                arm,pair,side=path.name.split('.')[0].split('-')
                panel=arm+'-'+('v10' if len(path.parts)==1 else path.parts[0].split('-')[-1])
                g=json.loads(gzip.decompress(tar.extractfile(m).read()))
                if g[side]!=arm or g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:
                    raise ValueError(('input mismatch',m.name))
                groups[panel].append(dict(pair=int(pair),side=side,id=g['id'],counts=measure(g)))
    summaries={}
    for panel,rows in groups.items():
        if len(rows)!=(200 if panel.endswith('v10') else 100) or len({(r['pair'],r['side']) for r in rows})!=len(rows):
            raise ValueError(('incorrect inventory',panel))
        summaries[panel]=summary(rows)
    if len(summaries)!=6:raise ValueError('missing panel')
    primary=[summaries[p] for p in ('A3-v10','rc12-v10')]
    passed=all(s['flaggedGames']>=30 and s['rate']>=.1 and s['paired95'][0]>0 for s in primary) and summaries['rc12-v9']['matchedDifference']>0
    result=dict(passed=bool(passed),coefficient=summaries['A3-v10']['rate'],panels=summaries,rows=groups,
                inputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs})
    with out.open('x') as f:json.dump(result,f)
    print(json.dumps(summaries,indent=1));print('Passed',passed)


if __name__=='__main__':main(list(map(Path,sys.argv[1:-1])),Path(sys.argv[-1]))
