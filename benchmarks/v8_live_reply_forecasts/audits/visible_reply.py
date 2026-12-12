"""Grade visually equivalent replies after the fact, using the archived referee board."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee


def observations(frames, side):
    board=referee.FowBoard()
    counts=Counter({referee.position_key(board):1})
    for frame in frames[1:-1]:
        board.push(board.parse_uci(frame['move']))
        counts[referee.position_key(board)]+=1
    assert board.turn==bool(side)
    labels={}
    for move in list(referee.fow_moves(board)):
        board.push(move)
        key=referee.position_key(board)
        counts[key]+=1
        end=referee.outcome(board,counts)
        observed=referee.observation(board,side==0)
        if move.uci()==frames[-1]['move']:
            assert observed==frames[-1][('white','black')[side]]
        labels[move.uci()]=('terminal',end[0]) if end else ('view',observed)
        counts[key]-=1
        board.pop()
    return labels


def audit(dest):
    reports={}
    rows=[json.loads(l)['row'] for l in (dest/'forks-closed.jsonl').read_bytes().splitlines()]
    for side,color in enumerate(('white','black')):
        grades=[]
        for row in rows:
            if row['side']!=side or row['reason']!='graded' or row['reply']=='END':continue
            folder=dest/'forks'/str(row['index'])
            pred=json.loads((folder/'forecast.json').read_bytes())['models']['full']
            with gzip.open(folder/'prefix.json.gz','rt') as f:frames=json.load(f)['frames']
            assert frames[-1]['move']==row['reply']
            labels=observations(frames,side)
            correct=labels[row['reply']]
            indistinct=[m for m,label in labels.items() if label==correct]
            modal=max(pred.values())
            modes=[m for m,w in pred.items() if w>=modal-1e-12]
            grades.append(dict(index=row['index'],reply=row['reply'],exactMass=pred.get(row['reply'],0.),
                sameViewMass=sum(pred.get(m,0.) for m in indistinct),
                legalMass=sum(pred.get(m,0.) for m in labels),equivalentMoves=len(indistinct),
                topMoveRight=sum(m==row['reply'] for m in modes)/len(modes),
                topMoveHasRightView=sum(m in indistinct for m in modes)/len(modes)))
        reports[color]=dict(nonterminalReplyLabels=len(grades),
            mean={k:mean(r[k] for r in grades) if grades else None
                  for k in ('exactMass','sameViewMass','legalMass','topMoveRight','topMoveHasRightView')},
            ambiguous=sum(r['equivalentMoves']>1 for r in grades),
            example=max(grades,key=lambda r:r['sameViewMass']-r['exactMass']) if grades else None)
    return reports

if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
