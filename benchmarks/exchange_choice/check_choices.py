"""Independently verify the proposed exchanges and compare their private reply forecasts to play."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.private_material_exchange import propose as previous_proposal

VALUES=(0,1,3,3,5,9,0)


def balance(b,side):
    return sum(VALUES[t]*(len(b.pieces(t,side))-len(b.pieces(t,not side))) for t in range(1,6))


def exposed_king(b):
    k=b.king(not b.turn)
    return k is None or b.is_attacked_by(b.turn,k)


def forecast(roots,name):
    payoff={};groups=defaultdict(list)
    move=chess.Move.from_uci(name)
    for fen,w in Counter(roots).items():
        board=FowBoard(fen);ours=board.turn
        initial=balance(board,ours)
        assert move in fow_moves(board)
        board.push(move)
        if exposed_king(board):
            payoff[fen]=-40;continue
        view=observation(board,not ours)
        scores={'':balance(board,ours)-initial}
        for reply in fow_moves(board):
            if not (board.is_capture(reply) or reply.promotion):continue
            board.push(reply)
            scores[reply.uci()]=40 if exposed_king(board) else balance(board,ours)-initial
            board.pop()
        groups[view].append((fen,w,scores))
    policy={}
    for view, rows in groups.items():
        legal=set.intersection(*(set(scores) for _,_,scores in rows))
        pick=min(legal,key=lambda m:(sum(w*scores[m] for _,w,scores in rows),m))
        policy[view]=pick
        for f,_,scores in rows:payoff[f]=scores[pick]
    return payoff,policy


def main(plan):
    rows=[];stats=Counter()
    for c in plan['cases'].values():
        dest=ROOT/c['sourceFolder']
        log=dest/'opponent.jsonl'
        assert sha(log)==plan['remoteHashes'][str(log.relative_to(ROOT))]
        r=next(row for row in map(json.loads,log.read_text().splitlines()) if row['ply']==c['ply'])
        first,second=c['actions']; prop=c['proposal']
        values, policy=forecast(r['roots'],first)
        other,_=forecast(r['roots'],second)
        diffs=[other[fen]-values[fen] for fen in r['roots']]
        assert min(diffs)>=0 and sum(x>0 for x in diffs)==prop['strictRoots'] and max(diffs)>0
        assert abs(sum(diffs)/len(diffs)-prop['meanGain'])<1e-10
        earlier=previous_proposal(r,prop['observation'])['move']
        stats['oldRuleSameAlternative' if earlier==second else 'oldRuleStayedNative' if earlier==first else 'oldRuleThirdMove']+=1
        # Actual board and enemy move are consulted only after both private predictions.
        frames=read(dest/'replay.json')['frames']
        board=FowBoard()
        for f in frames[1:c['ply']+1]: board.push_uci(f['move'])
        assert observation(board,board.turn)==prop['observation'] and frames[c['ply']+1]['move']==first
        initial=balance(board,board.turn)
        focal=board.turn
        first_capture=board.is_capture(chess.Move.from_uci(first))
        other_capture=board.is_capture(chess.Move.from_uci(second))
        board.push_uci(first)
        fact=None;pred=None
        if c['ply']+2 < len(frames):
            enemy_view=observation(board,board.turn)
            enemy_play=chess.Move.from_uci(frames[c['ply']+2]['move'])
            defensive=board.is_capture(enemy_play) or enemy_play.promotion is not None
            fact=enemy_play.uci() if defensive else ''
            pred=policy.get(enemy_view)
            stats['repliesObserved']+=1
            if pred is not None:
                stats['representedEnemyViews']+=1
                stats['matchingReplyClassOrMove']+=pred==fact
                stats['predictedTacticalResponse']+=bool(pred)
                stats['matchingTacticalMove']+=bool(pred) and pred==fact
            board.push(enemy_play)
        rows.append(dict(index=c['index'],ply=c['ply'],native=first,alternative=second,earlier=earlier,
            strictRootFraction=prop['strictRoots']/prop['roots'],privateGain=prop['meanGain'],
            recordedMaterialChange=balance(board,focal)-initial,recordedResponseClass=fact,forecastResponseClass=pred,
            nativeCapture=first_capture,alternativeCapture=other_capture))
    result=dict(cases=rows,stats=stats,medianPly=median(r['ply'] for r in rows),
                medianStrictFraction=median(r['strictRootFraction'] for r in rows),
                medianPrivateGain=median(r['privateGain'] for r in rows),
                strengthEvidence=False,planHash=sha(ROOT/'benchmarks/plans'/(plan['id']+'.json')))
    save(ROOT/'results/local-exchange-choice-2026-11-18-v1/independent-choices.json',result)
    print(dict(stats),result['medianPrivateGain'])

if __name__=='__main__':
    with compute_slot('recalculate private exchange forecasts'):
        main(read(Path(sys.argv[1])))
