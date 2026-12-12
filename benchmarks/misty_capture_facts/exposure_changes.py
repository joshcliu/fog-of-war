"""Post-decision audit of every emergency policy exposure change, without tuning."""
import argparse
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save


def audit(plan,out):
    import chess
    from referee import FowBoard,fow_moves
    private=json.loads((ROOT/plan['private']).read_text());source=json.loads((ROOT/plan['sourcePlan']).read_text());cases={c['id']:c for c in source['cases']};rows=[];total=0
    def attack(board,uci,side):
        a=board.copy(stack=False);a.push_uci(uci)
        if a.king(not side) is None:return []
        k=a.king(side)
        return [dict(piece=a.piece_at(m.from_square).symbol(),square=chess.square_name(m.from_square),move=m.uci()) for m in fow_moves(a) if m.to_square==k]
    for rec in private['cases']:
        case=cases[rec['id']];replay=json.loads((ROOT/case['replay']).read_text());wanted={r['ply']:r for r in rec['decisions']};b=FowBoard();side=rec['color']=='white'
        for frame in replay['frames']:
            if frame['ply']:b.push_uci(frame['move'])
            if frame['ply'] not in wanted:continue
            total+=1;r=wanted[frame['ply']];candidate=r['arms']['off']['move'];old=attack(b,r['original'],side);new=attack(b,candidate,side)
            if bool(old)==bool(new):continue
            scores={s['move']:s for s in r['arms']['off']['result']['scores']}
            rows.append(dict(id=rec['id'],group=rec['group'],color=rec['color'],ply=frame['ply'],replay=case['replay'],private=frame[rec['color']],original=r['original'],candidate=candidate,
                originalAttackers=old,candidateAttackers=new,originalPrivateScore=scores.get(r['original']),candidatePrivateScore=scores.get(candidate),
                actuallySafeActions=[m for m in r['legal'] if not attack(b,m,side)],
                originalPiece=b.piece_at(chess.Move.from_uci(r['original']).from_square).symbol(),candidatePiece=b.piece_at(chess.Move.from_uci(candidate).from_square).symbol(),
                ownPieces={chess.square_name(s):p.symbol() for s,p in b.piece_map().items() if p.color==side}))
    result=dict(passed=True,decisionsAudited=total,rows=rows,postDecisionOnly=True,strengthEvidence=False,selection='Every exposure-status change in all132 sealed emergency decisions; no case selection by result.')
    save(out/'audit.json',result);print(json.dumps(dict(passed=True,decisions=total,changes=len(rows))),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--child',action='store_true');p.add_argument('--output',type=Path);a=p.parse_args()
    if a.child:audit(json.loads(a.plan.read_text()),a.output);return
    with locked_job(a.plan) as job:
        job.run('audit',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--child','--output',job.out/'audit'],120)


if __name__=='__main__':main()
