"""Blindly select reached turns in a complete confirmation and audit material reply coverage."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_branches.proposal import line
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save


def audit():
    source=ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1'
    rows=[]
    games=sorted((source/'wide').glob('population-*/game/replay.json'))
    assert len(games)==100
    for f in games:
        game=f.parents[1].name
        replay=read(f)
        boards=[]
        board=FowBoard()
        for frame in replay['frames']:
            if frame['ply']:
                board.push_uci(frame['move'])
            assert len(boards)==frame['ply']
            boards.append(board.fen(en_passant='fen'))
        for arm,log in [('128','candidate'),('v5','opponent')]:
            decisions=[r for r in metrics(f.with_name(log+'.jsonl')) if r['ply']>=12]
            # The hash uses only the game identity, seat and decision index.
            def draw(r):
                return sha256(f"{game}:{log}:{r['ply']}:exchange-audit-1".encode()).digest()
            for r in sorted(decisions,key=draw)[:8]:
                t=r['ply']
                action=r['move']
                move=chess.Move.from_uci(action)
                assert replay['frames'][t+1]['move']==action
                truth=FowBoard(boards[t])
                cls,witness=line(truth,move)
                root_counts=Counter()
                match=0
                for fen in r.get('roots',[]):
                    b=FowBoard(fen)
                    assert b.turn==truth.turn
                    root_type,other=line(b,move)
                    root_counts[root_type]+=1
                    match+=bool(witness and other==witness)
                next_move=replay['frames'][t+2]['move'] if t+2<len(boards) else None
                rows.append(dict(game=game,arm=arm,ply=t,action=action,outcome=replay['result'],rootCount=sum(root_counts.values()),
                                 trueClass=cls,trueWitness=witness,playedReply=next_move,
                                 someMaterialWarning=root_counts[1]+root_counts[2],sameWorstReply=match,
                                 quiet=not truth.is_capture(move),rootClasses=dict(root_counts)))
    return rows


def summarize(rows):
    result={}
    for arm in ('128','v5'):
        sample=[r for r in rows if r['arm']==arm]
        risk=[r for r in sample if r['trueClass'] in (1,2)]
        with_roots=[r for r in risk if r['rootCount']]
        witnessed=[r for r in with_roots if r['trueWitness']==r['playedReply']]
        result[arm]=dict(turns=len(sample),games=len(set(r['game'] for r in sample)),withoutRoots=sum(not r['rootCount'] for r in sample),
                  actualMaterialOpportunity=len(risk),opportunityWithRoots=len(with_roots),
                  warningMissing=sum(not r['someMaterialWarning'] for r in with_roots),
                  worstReplyMissing=sum(not r['sameWorstReply'] for r in with_roots),
                  quietWithOpportunity=sum(r['quiet'] for r in risk),actualWorstReplyPlayedWithRoots=len(witnessed),
                  actualWorstReplyPlayedAndMissing=sum(not r['sameWorstReply'] for r in witnessed))
    return result


if __name__=='__main__':
    with compute_slot('postgame verification of material coverage in the 100-game width confirmation'):
        rows=audit()
        report=dict(selection='Up to eight plies per seat and game with ply >=12, ordered by a deterministic hash of game/seat/ply. Both seats from the same 100 games. Postgame audit only. Heavy captures losing material after a safe same-square recapture or decline. A king capture on the current or following move takes precedence.',summary=summarize(rows),rows=rows)
        dest=ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1/material-witness-sample.json'
        if dest.exists(): assert read(dest)['summary']==report['summary']
        else: save(dest,report)
        print(report['summary'])
