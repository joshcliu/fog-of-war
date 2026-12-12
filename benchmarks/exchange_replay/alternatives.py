"""Audit whether a privately defensible alternative existed at audited material exposures."""
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,fow_moves
from benchmarks.exchange_branches.proposal import line
from benchmarks.compute_slot import compute_slot
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read,save


def audit():
    base=ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1'
    source=read(base/'material-witness-sample.json')
    rows=[]
    for v in source['rows']:
        if v['trueClass'] not in (1,2) or not v['rootCount']:
            continue
        game=base/'wide'/v['game']/'game'
        logfile='candidate.jsonl' if v['arm']=='128' else 'opponent.jsonl'
        decision=next(r for r in metrics(game/logfile) if r['ply']==v['ply'])
        worlds=[FowBoard(fen) for fen in decision['roots']]
        menu=set(fow_moves(worlds[0]))
        assert all(set(fow_moves(b))==menu for b in worlds)
        played=chess.Move.from_uci(v['action'])
        # Prefer capture of their king, then survival of our king, then avoid a losing heavy exchange.
        # For each alternative require pointwise weak dominance on EVERY private root and one strict improvement.
        order={4:-1,0:0,1:1,2:2,3:3}
        before=[order[line(b,played)[0]] for b in worlds]
        better=[]
        for m in sorted(menu,key=lambda m:m.uci()):
            if m==played:continue
            wins=0
            for b,old in zip(worlds,before,strict=True):
                new=order[line(b,m)[0]]
                if new>old:break
                wins+=new<old
            else:
                if wins:better.append((m,wins))
        # Open the referee state only after the complete shortlist is fixed.
        r=read(game/'replay.json')
        truth=FowBoard()
        for frame in r['frames'][1:v['ply']+1]:
            truth.push_uci(frame['move'])
        assert line(truth,played)[0]==v['trueClass']
        best=min(better,key=lambda p:(-p[1],p[0].uci()))[0] if better else None
        actual={m.uci():line(truth,m)[0] for m,_ in better}
        rows.append(dict(game=v['game'],arm=v['arm'],ply=v['ply'],played=v['action'],realReply=v['playedReply'],
                         witness=v['trueWitness'],warning=v['someMaterialWarning'],roots=len(worlds),legal=len(menu),
                         picked=best.uci() if best else None,alternativeCount=len(better),
                         eligible=[dict(move=m.uci(),improvesOn=k,trueClass=actual[m.uci()]) for m,k in better],
                         someClears=any(c in (0,4) for c in actual.values()),pickedClears=best is not None and actual[best.uci()] in (0,4)))
    sums={}
    for arm in ('128','v5'):
        sub=[r for r in rows if r['arm']==arm]
        sums[arm]=dict(opportunitiesWithRoots=len(sub),withPrivateDominatingAlternative=sum(bool(r['alternativeCount']) for r in sub),
                       someClears=sum(r['someClears'] for r in sub),fixedPrivateChoiceClears=sum(r['pickedClears'] for r in sub))
    return dict(summary=sums,positions=rows,scope='Retrospective diagnostic conditioned on a genuine heavy-piece exchange opportunity; ordinal immediate-tactics measure only. Every logged root gets one vote. Fixed private pick maximizes number strictly improved and breaks ties lexically. No alternative was played in these games.')


if __name__=='__main__':
    with compute_slot('private alternatives in actual heavy-piece exposures'):
        r=audit()
        save(ROOT/'results/sketch5-wide-refine-confirm-2026-11-17-v1/material-witness-alternatives.json',r)
        print(r['summary'])
