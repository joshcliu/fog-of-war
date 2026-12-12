"""Post-choice referee audit. Never supplies truth to a playing decision."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def exposure(board, move):
    import chess
    from referee import fow_moves
    prices={chess.PAWN:1,chess.KNIGHT:3,chess.BISHOP:3,chess.ROOK:5,chess.QUEEN:9,chess.KING:0}
    assert move in list(fow_moves(board))
    captured=board.piece_at(move.to_square)
    gain=prices[captured.piece_type] if captured else (1 if board.is_en_passant(move) else 0)
    if move.promotion: gain+=prices[move.promotion]-1
    side=board.turn; after=board.copy();after.push(move)
    if after.king(not side) is None:
        return dict(winsNow=True,kingExposed=False,immediateGain=gain,maxReplyCapture=0)
    replies=list(fow_moves(after));king=after.king(side)
    values=[]
    for reply in replies:
        victim=after.piece_at(reply.to_square)
        values.append(prices[victim.piece_type] if victim else (1 if after.is_en_passant(reply) else 0))
    return dict(winsNow=False,kingExposed=any(m.to_square==king for m in replies),
        immediateGain=gain,maxReplyCapture=max(values,default=0))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];assert not out.exists()
    for name,h in plan['hashes'].items():assert sha(ROOT/name)==h,name
    study=read(ROOT/plan['studyPlan']);base=ROOT/study['output']
    assert read(base/'progress.json')['status']=='completed'
    assert read(ROOT/plan['review'])['passed']
    import chess
    from referee import FowBoard, observation, fow_moves
    manifest=read(base/'prepare/manifest.json');boards={};rows=[]
    for case in manifest['cases']:
        game=case['game']
        if game not in boards:
            replay=read(ROOT/plan['collectionOutput']/game/'replay.json'); b=FowBoard(); line=[b.copy()]
            for frame in replay['frames'][1:]:
                move=chess.Move.from_uci(frame['move']);assert move in list(fow_moves(b));b.push(move)
                assert frame['ply']==len(line)
                assert observation(b,True)==frame['white'] and observation(b,False)==frame['black']
                line.append(b.copy())
            boards[game]=line
        b=boards[game][case['ply']];fixture=read(base/'prepare'/case['file'])
        assert b.turn==(case['side']=='white') and observation(b,b.turn)==fixture['observations'][-1]
        present=any(FowBoard(f).board_fen()==b.board_fen() for f in fixture['worlds'])
        comparisons=[]
        for rep in range(2):
            u=read(base/f"probe-{case['index']:03d}-{rep}-uniform/decision.json")
            w=read(base/f"probe-{case['index']:03d}-{rep}-weighted/decision.json")
            ue=exposure(b,chess.Move.from_uci(u['move']));we=exposure(b,chess.Move.from_uci(w['move']))
            comparisons.append(dict(replica=rep,uniformMove=u['move'],weightedMove=w['move'],
                changed=u['move']!=w['move'],uniform=ue,weighted=we))
        rows.append(dict(case,truthPlacementInPreparedSupport=present,comparisons=comparisons,
            privateObservation=fixture['observations'][-1],legal=fixture['legal']))
    flat=[c for row in rows for c in row['comparisons']]
    result=dict(cases=len(rows),comparisons=len(flat),truthPlacementMissing=sum(not r['truthPlacementInPreparedSupport'] for r in rows),
        changedComparisons=sum(c['changed'] for c in flat),
        uniformExposed=sum(c['uniform']['kingExposed'] for c in flat),
        weightedExposed=sum(c['weighted']['kingExposed'] for c in flat),
        weightedAvoidedExposure=sum(c['uniform']['kingExposed'] and not c['weighted']['kingExposed'] for c in flat),
        weightedIntroducedExposure=sum(c['weighted']['kingExposed'] and not c['uniform']['kingExposed'] for c in flat),
        records=rows,strengthEvidence=False,postDecisionTruthOnly=True,
        limitations='One-ply truth audit of developer positions; no long-term value or win-rate inference. Material counts ignore exchange sequences and fog information. Neither condition selected cases or changed decisions.')
    for name,h in plan['hashes'].items():assert sha(ROOT/name)==h,name
    out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='records'}))


if __name__=='__main__':main()
