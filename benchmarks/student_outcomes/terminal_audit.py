"""Descriptive audit of all student king losses against the frozen release."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,fow_moves,observation
from benchmarks.belief_value.data import read,save
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher.shadow_actions import exposed
from research.selfplay.private_tactics import certify


def run(source):
    rows=[]
    for p in sorted(source.glob('game-*/game.json')):
        g=read(p)
        spec=g['spec']
        side=spec['studentWhite']
        if spec['opponent']!='release' or g['reason']!='King capturable' or (g['result']=='1-0')==side:
            continue
        board=FowBoard()
        for move in g['moves'][:-1]:
            board.push_uci(move)
        ply=len(g['moves'])-1
        view=observation(board,side)
        assert side==board.turn and view==g['observations'][-1]
        legal=tuple(sorted(m.uci() for m in fow_moves(board)))
        move=g['moves'][-1]
        safe=[m for m in legal if not exposed(board,m)]
        assert move not in safe
        certain=certify(view,side,move,legal)
        after=board.copy(stack=False)
        after.push_uci(move)
        attackers=list(after.attackers(not side,after.king(side)))
        rows.append(dict(index=spec['index'],ply=ply,move=move,legal=len(legal),
            trueSafe=len(safe),exampleSafe=safe[:3],alreadyAttacked=board.is_attacked_by(not side,board.king(side)),
            privatelyCertified=bool(certain.certified_loss),
            anyAttackerVisible=any(view[s]!='?' for s in attackers),
            visibleAttackers=[chess.square_name(s) for s in attackers if view[s]!='?']))
    counts=Counter(games=len(rows),safeAlternative=sum(bool(r['trueSafe']) for r in rows),
        preventableByPrivateVeto=sum(r['privatelyCertified'] and bool(r['trueSafe']) for r in rows),
        allAttackersHidden=sum(not r['anyAttackerVisible'] for r in rows),
        alreadyAttacked=sum(r['alreadyAttacked'] for r in rows))
    return dict(counts=dict(counts),rows=rows)


if __name__=='__main__':
    with compute_slot('student vs search terminal decisions'):
        target=ROOT/'results/local-student-outcomes-review-2026-11-14-v1/terminal-losses.json'
        result=run(ROOT/'results/sketch5-student-outcomes-2026-11-14-v1')
        save(target,result)
        print(result['counts'])
        print(next(r for r in result['rows'] if r['index']==113))
