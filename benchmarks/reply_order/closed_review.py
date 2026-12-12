"""Replay searched paths, independently count first/deep coverage, and measure the ceiling."""
import argparse
import math
import statistics
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.belief_value.data import read,save,sha
from benchmarks.compute_slot import compute_slot
from benchmarks.reply_order.audit import analyze
from benchmarks.reply_order.study import private_input
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent


def inspect(folder,receipt):
    p=read(folder/'protocol.json')
    assert all(sha(ROOT/file)==expected for file,expected in read(folder/'pins.json').items())
    comparison=read(folder/'comparison.json')
    assert analyze(folder)==comparison
    model=RolloutOpponent(ROOT/p['model'])
    detail=[]
    paths=updates=0
    for case,scored in zip(p['cases'],comparison['rows'],strict=True):
        out=folder/case['id']
        private=read(out/'private.json')
        g=read(ROOT/case['path'])
        assert private==private_input(g,case)
        n=case['ply']
        side=case['side']
        own,answer=scored['actions']
        hidden=g['frames'][n+1][side][chess.parse_square(answer[:2])]=='?'
        data=dict(id=case['id'],ply=n,side=side,own=own,reply=answer,hidden=hidden,
                  opponent=g['black' if side=='white' else 'white'],eligible='native' in scored)
        detail.append(data)
        if not data['eligible']:
            continue
        prob=[]
        source_ranks=[]
        modes={}
        for mode in ('learned','uniform','native'):
            s=read(out/(mode+'.json'))
            trees={int(k):FowBoard(fen) for k,fen in s['roots'].items()}
            complete={}
            exact={}
            prepared=set()
            for ordinal,root,path,count in s['trace']:
                key=(root,*path)
                assert key not in complete
                if path:
                    assert (root,*path[:-1]) in complete
                board=trees[root].copy(stack=False)
                for move in path:
                    move=chess.Move.from_uci(move)
                    assert move in fow_moves(board)
                    board.push(move)
                legal={m.uci() for m in fow_moves(board)}
                assert len(legal)==count
                exact[key]={m for m in legal if board.piece_type_at(chess.parse_square(m[2:4]))==chess.KING}
                complete[key]=ordinal
                paths+=1
            stats=dict(chosen=s['move'],worlds=len(trees),seconds=s['seconds'],budget=s['budget'],
                       eligible=s['eligible'],scheduled=len(s['interventions']),changes=sum(a!=b for _,_,a,b,_ in s['interventions']),
                       completed=s['completed'],iterations=s['iterations'],interrupt=s['interrupted'])
            for root in trees:
                base=trees[root]
                after=base.copy(stack=False)
                after.push_uci(own)
                menu=sorted(m.uci() for m in fow_moves(after))
                if answer not in menu:
                    continue
                prepared.add(root)
                if mode=='native':
                    v=model.probabilities(observation(after,after.turn),menu,after.turn,n+1)
                    prob.append(v[answer])
                    source_ranks.append(sorted(menu,key=lambda m:(-v[m],m)).index(answer)+1)
            for tag,cap in [('common',scored['common']),('full',s['completed'])]:
                first=deep=0
                for root in prepared:
                    k=(root,own)
                    if complete.get(k,math.inf)<=cap:
                        first+=1
                        deep+=int(answer in exact[k] or complete.get((root,own,answer),math.inf)<=cap)
                assert (len(prepared),first,deep)==tuple(scored[mode][tag][k] for k in ('represented','first','deep'))
            for root,move,old,new,size in s['interventions']:
                assert size>=2 and (root,move) in complete
                b=trees[root].copy(stack=False);b.push_uci(move)
                legal={m.uci() for m in fow_moves(b)}
                assert {old,new}<=legal
                updates+=1
            modes[mode]=stats
        data.update(representedWorlds=len(prob),worlds=modes['native']['worlds'],
                    meanPrivateProbability=statistics.mean(prob) if prob else None,
                    medianPrivateRank=statistics.median(source_ranks) if prob else None,modes=modes,
                    common={k:scored[k]['common'] for k in modes},recordedMoveWasNative=modes['native']['chosen']==own)
    save(receipt,dict(passed=True,checkedSeededPaths=paths,verifiedProposals=updates,
                      comparison=sha(folder/'comparison.json'),cases=detail))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('receipt',type=Path)
    a=parser.parse_args()
    with compute_slot('reply-order independent audit'):
        inspect(a.folder,a.receipt)
