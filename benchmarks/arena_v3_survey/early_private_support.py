"""Exact six-ply private-history reconstruction, not a production search replay.

No opponent actions or true boards enter the enumerator. Uniform counts describe
compatible support and are not calibrated opponent probabilities.
"""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import chess
from referee import FowBoard, fow_moves, observation
OUT=ROOT/'results/arena-fogitos-v3-monitor'

def main():
    r=json.loads((OUT/'replays/wdf97lu3.json').read_text())
    # Build a strict input object before inference; this is the only data passed.
    history=[dict(ply=f['ply'],observation=f['white'],
        ownMove=f['move'] if f['ply']%2 else None) for f in r['frames'][:7]]
    support=[FowBoard()];sizes=[];earlier=None
    for event in history:
        new={}
        if event['ply']==0:
            assert observation(support[0],True)==event['observation']
            sizes.append(1);continue
        for board in support:
            actions=[chess.Move.from_uci(event['ownMove'])] if event['ownMove'] else fow_moves(board)
            for move in actions:
                if move not in fow_moves(board):continue
                child=board.copy(stack=False);child.push(move)
                if observation(child,True)==event['observation']:
                    new[child.fen(en_passant='xfen')]=child
        assert 0<len(new)<=100000,'Bounded audit must not silently prune'
        support=list(new.values());sizes.append(len(support))
        if event['ply']==4:
            assert len(support)==1
            earlier=support[0].copy(stack=False)
    legal=sorted(fow_moves(support[0]),key=lambda m:m.uci())
    assert all(set(fow_moves(b))==set(legal) for b in support)
    risks=[]
    for move in legal:
        unsafe=0;unsafe_queens=[]
        for board in support:
            child=board.copy(stack=False);child.push(move)
            hit=child.is_attacked_by(False,child.king(True));unsafe+=hit
            if hit:
                unsafe_queens.extend(chess.square_name(s) for s in board.pieces(chess.QUEEN,False))
        risks.append(dict(move=move.uci(),unsafeWorlds=unsafe,worlds=len(support),unsafeQueenSquares=unsafe_queens))
    # One earlier private decision: can each ensuing observation admit a
    # response safe in ALL compatible one-opponent-move worlds?
    earlier_actions=[]
    for own in sorted(fow_moves(earlier),key=lambda m:m.uci()):
        after=earlier.copy(stack=False);after.push(own)
        if after.is_attacked_by(False,after.king(True)):
            earlier_actions.append(dict(move=own.uci(),immediateLoss=True));continue
        groups={}
        for opp in fow_moves(after):
            child=after.copy(stack=False);child.push(opp)
            if child.king(False) is None or child.is_attacked_by(True,child.king(False)):
                continue  # The opponent would already lose before our response.
            groups.setdefault(observation(child,True),[]).append(child)
        ambiguous=[]
        for obs,worlds in groups.items():
            actions=fow_moves(worlds[0]);assert all(set(fow_moves(w))==set(actions) for w in worlds)
            safe=[]
            for action in actions:
                good=True
                for world in worlds:
                    child=world.copy(stack=False);child.push(action)
                    if child.is_attacked_by(False,child.king(True)):
                        good=False;break
                if good:safe.append(action.uci())
            if not safe:
                ambiguous.append(dict(worlds=len(worlds),observation=obs))
        earlier_actions.append(dict(move=own.uci(),immediateLoss=False,
            observationGroups=len(groups),groupsWithoutGuaranteedOnePlySurvival=ambiguous))
    out=dict(game='wdf97lu3',decisionPly=6,source='only White observations and own actions',
        supportSizes=sizes,complete=True,pruned=False,
        queenSquares={chess.square_name(sq):sum(b.piece_at(sq)==chess.Piece(chess.QUEEN,False) for b in support)
            for sq in range(64) if any(b.piece_at(sq)==chess.Piece(chess.QUEEN,False) for b in support)},
        risks=risks,earlierDecisionPly=4,earlierActionAudit=earlier_actions,
        interpretation='Exact compatible support, not calibrated probabilities; production sampled roots/seed and chosen-action values are unavailable. This is posthoc diagnosis, not a strength test.')
    (OUT/'survey-early-private-support-2026-11-05.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
