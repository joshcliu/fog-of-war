"""Inspect the first executed contingent attack with only the player's private branch."""
from collections import Counter
from pathlib import Path
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,fow_moves,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.survey import model_paths
from benchmarks.strategic_options.verify import ending,reply_edges
from benchmarks.submission_composition.study import read


def material(board,hero):
    return sum(w*(len(board.pieces(t,hero))-len(board.pieces(t,not hero)))
               for t,w in ((1,1),(2,3),(3,3),(4,5),(5,9)))


def details(board,text,odds,head):
    hero=board.turn;m=chess.Move.from_uci(text)
    assert m in fow_moves(board)
    b=board.copy(stack=False);b.push(m)
    leaves=ending(b,hero)
    stats=Counter()
    stats['immediateMaterial']=material(b,hero)
    stats['checks']=int(b.is_attacked_by(hero,b.king(not hero)))
    if leaves is not None:
        stats['terminal']=1
        stats['postReplyMaterial']=stats['immediateMaterial']
        return stats
    responses=reply_edges(b,odds,head)
    can_take=False;capture_p=0.;expected=0.
    for r,p in responses:
        captured=r.to_square==m.to_square and b.is_capture(r)
        is_king=b.piece_type_at(r.from_square)==chess.KING
        b.push(r)
        live=ending(b,hero)
        if captured and is_king and live!=1:
            can_take=True;capture_p+=p
        expected+=p*material(b,hero)
        if live==1:stats['winsOnReply']+=p
        if captured and live!=1:stats['pieceTakenByAnySurvivor']+=p
        b.pop()
    stats.update(kingCanTake=can_take,kingTakesProbability=capture_p,postReplyMaterial=expected)
    return stats


def main():
    previous=ROOT/'results/local-strategic-options-commit-audit-2026-11-17-v1'
    audited=read(previous/'review.json')
    sample,= [g for g in audited['games'] if g['changed']]
    events=sample['changed'];assert len(events)==2
    folder=ROOT/'results/sketch5-strategic-options-fast-2026-11-17-rc1/option'/sample['game']/'game'
    replay=read(folder/'replay.json')['frames']
    import json
    rows={r['ply']:r for r in map(json.loads,(folder/'candidate.jsonl').read_text().splitlines())}
    i=events[0]['ply'];r=rows[i];nextrow=rows[i+2]
    side=events[0]['seat'];hero=side=='white';first=r['move']
    odds,params=map(read,model_paths());head=params['weights']
    pairs=[]
    for fen in r['roots']:
        b=FowBoard(fen)
        assert observation(b,hero)==replay[i][side]
        if ending(b,hero) is None:pairs.append(b)
    branches=[]
    for root in pairs:
        b=root.copy(stack=False);b.push_uci(first)
        if ending(b,hero) is not None or observation(b,hero)!=replay[i+1][side]:continue
        for move,w in reply_edges(b,odds,head):
            child=b.copy(stack=False);child.push(move)
            if ending(child,hero) is None and observation(child,hero)==replay[i+2][side]:
                branches.append((child,w/len(pairs)))
    mass=sum(w for b,w in branches)
    assert abs(mass-nextrow['strategicOption']['mass'])<1e-9
    actions=[nextrow['move'],nextrow['strategicOption']['native']]
    group={}
    for m in actions:
        vals=Counter()
        available=sum(w for b,w in branches if chess.Move.from_uci(m) in fow_moves(b))
        if abs(available-mass)>1e-9:
            group[m]=dict(legalBranchMass=available/mass);continue
        for b,w in branches:
            for k,v in details(b,m,odds,head).items():vals[k]+=v*w/mass
        group[m]=dict(vals)
    truth=FowBoard()
    for f in replay[1:i+3]:truth.push_uci(f['move'])
    king=truth.king(not hero)
    actual={m:dict(details(truth,m,odds,head)) for m in actions}
    report=dict(game=str(folder.relative_to(ROOT)),first=first,followup=actions[0],ordinary=actions[1],
        firstPly=i,secondPly=i+2,startingRoots=len(pairs),survivingReplyEdges=len(branches),
        distinctSurvivors=len({b.fen(en_passant='fen') for b,w in branches}),observationMass=mass,
        actualKing=chess.square_name(king),conditionalMassOnActualKing=sum(w/mass for b,w in branches if b.king(not hero)==king),
        actualKingSeen=replay[i+2][side][king]!='?',conditional=group,refereeBoard=actual,
        actualReply=replay[i+4]['move'],actualGameScore=sample['score'])
    write_new(previous/'rook-branch.json',report)
    print(report)


if __name__=='__main__':
    with compute_slot('trace the first actual two-move rook attack and all privately possible recaptures'):
        main()
