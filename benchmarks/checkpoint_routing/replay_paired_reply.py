"""Trace the largest favorable and unfavorable switches through the full private belief after scoring."""
from collections import Counter
from pathlib import Path
from statistics import mean
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.checkpoint_routing.paired_reply import restore,setup
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def inspect(p,case,branch,depth):
    from referee import FowBoard, fow_moves, observation, outcome
    from benchmarks.correction_returns.branch import position
    from benchmarks.leaf_learning.closed_review import danger
    study=read(ROOT/p['origins'])
    source=ROOT/study['output']/f"branch-{branch['index']:04d}"
    game=read(source/'result.json')
    original=study['cases'][str(case['index'])]
    board,_,_,_=position(study,original)
    side=board.turn
    query=read(ROOT/p['output']/f"case-{case['index']:03d}/choice.json")
    request=read(ROOT/p['inputs'][case['index']])
    belief,_=restore(request['private'],p['seed']+100*case['index'])
    assert belief.size()==query['worlds']
    pool=belief.get_by_index(list(range(belief.size())))
    assert all(set(draw)<=set(pool) for draw in query['rootSamples'])
    # Future private views and the true board are consulted only after choices are sealed.
    raw=[json.loads(l)['move'] for l in (source/'moves.jsonl').read_text().splitlines()][:depth]
    assert raw[0]==original['actions'][branch['action']]
    actual=[]
    for uci in raw:
        menu={m.uci():m for m in fow_moves(board)}
        assert uci in menu
        a=menu[uci]
        survivors=sorted(m.uci() for m in menu.values() if not danger(board,m,board.turn))
        actual.append(dict(action=uci,piece=board.piece_at(a.from_square).symbol(),
            taken=board.piece_at(a.to_square).symbol() if board.piece_at(a.to_square) else None,
            sideToMove='white' if board.turn else 'black',survivors=survivors))
        board.push(a)
        actual[-1]['privateAfter']=observation(board,side)
    counts={}
    for label,fens in [('main',pool),('first',query['rootSamples'][0]),('second',query['rootSamples'][1])]:
        levels=[Counter() for _ in raw]
        for fen in fens:
            b=FowBoard(fen)
            matching=True
            for k,step in enumerate(actual):
                if outcome(b,Counter()) is not None:
                    break
                move=next((m for m in fow_moves(b) if m.uci()==step['action']),None)
                if move is None:
                    break
                # A matching UCI alone can denote a different piece or a quiet move.
                identity=(b.piece_at(move.from_square).symbol()==step['piece'] and
                          (b.piece_at(move.to_square).symbol() if b.piece_at(move.to_square) else None)==step['taken'])
                levels[k]['legalPrefix']+=1
                if k==0:
                    same_pieces=True
                same_pieces &= identity
                levels[k]['samePiecesPrefix']+=same_pieces
                b.push(move)
                matching &= observation(b,side)==step['privateAfter']
                levels[k]['privatePrefix']+=matching
                levels[k]['privateAndPieces']+=matching and same_pieces
        counts[label]=dict(boards=len(fens),steps=[dict(r) for r in levels])
    points=case['points']
    return dict(index=case['index'],branch=branch['index'],branchFolder=str(source.relative_to(ROOT)),
                result=game['result'],reason=game['reason'],actions=case['actions'],points=points,actual=actual,
                support=counts,hiddenStateUsedForSelection=False)


def main(plan_path):
    p=read(plan_path)
    setup(ROOT/p['parent'],True)
    out=ROOT/p['output']
    scores=read(out/'terminal-audit.json')
    s=read(ROOT/p['origins'])
    changed=[c for c in scores['cases'] if c['chosen']['paired']!=c['chosen']['native']]
    def gain(c):return sum(v['paired']-v['native'] for v in c['points'].values())
    extremes=[min(changed,key=lambda c:(gain(c),c['index'])),min(changed,key=lambda c:(-gain(c),c['index']))]
    data=[]
    for c in extremes:
        for action in (0,1):
            j=next(j for j in s['jobs'] if j['parent']==c['index'] and j['action']==action and j['opponent']=='release' and j['repeat']==0)
            data.append(inspect(p,c,j,6))
    result=dict(cases=data,source=sha(out/'terminal-audit.json'),script=sha(Path(__file__)),
                meaning='Matching a factual prefix tests representation only. These two post hoc extremes do not estimate frequency.')
    path=out/'extreme-branch-replay.json'
    if path.exists():assert read(path)==result
    else:save(path,result)
    for row in data:
        print(row['index'],[a['action'] for a in row['actual']],row['result'],
              {k:[dict(boards=v['boards']),*v['steps'][:2]] for k,v in row['support'].items()})


if __name__=='__main__':
    with compute_slot('replay the largest paired-reply win and loss'):
        main(Path(sys.argv[1]))
