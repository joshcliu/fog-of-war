"""Post-seal support-loss examples; no influence on decisions or selection."""
from collections import Counter
from pathlib import Path
import statistics
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.belief_value.data import read,save
from research.history_particles import FowBoard
import chess


def main():
    plan=read(ROOT/'benchmarks/plans/sketch5-streaming-rollouts-2026-11-14-v1.json')
    output=ROOT/plan['output'];rows=read(output/'results.json')
    with compute_slot('post-seal-stream-support-analysis'):
        strata={};examples=[];first=[];active_times=[];preparations=[]
        for row,job in zip(rows,plan['jobs']):
            private=read(ROOT/job['private']);raw=read(ROOT/job['truth'])
            work=read(ROOT/job['output']/'work.json')
            depleted=next((w for w in work if w['state']=='exhausted'),None)
            if depleted:
                p=depleted['ply'];previous=private['observations'][max(0,p-2)];current=private['observations'][p]
                first.append(dict(game=raw['id'],side=private['side'],firstExhaustedDecisionPly=p,
                    exhaustedGeneration=depleted['completed'],
                    changedSquares=[dict(square=chess.square_name(s),before=a,after=b) for s,(a,b) in enumerate(zip(previous,current)) if a!=b]))
            active_times.extend(w['seconds'] for w in work if w['state']!='exhausted')
            for q in row['queries']:
                stage=str(q['ply']//8*8)
                table=strata.setdefault(stage,{name:Counter() for name in ('stream','cold')})
                for name in ('stream','cold'):
                    run=q['runs'][name];c=table[name];c['queries']+=1;c[run['state']]+=1
                    c['actualPlacement']+=run['truth']['actualPlacementPresent'];c['atLeast32Rounds']+=run['search']['rounds']>=32
                run=q['runs']['stream']
                if run['search']['available']:preparations.append(run['search']['preparationSeconds'])
                if run['state']!='complete' or run['truth']['actualPlacementPresent']:continue
                folder=ROOT/job['output']/f"ply-{q['ply']:03d}"
                export=read(folder/'stream-histories.json');view=private['observations'][q['ply']]
                actual=raw['frames'][q['ply']]['board'];boards=[(FowBoard(h['fen']),h['weight']) for h in export['histories']]
                missing=[]
                for square,piece in enumerate(actual):
                    if view[square]!='?' or piece=='-' or piece.isupper()==(private['side']=='white'):continue
                    probability=sum(w for b,w in boards if b.piece_at(square) and b.piece_at(square).symbol()==piece)
                    if probability==0:missing.append(dict(square=chess.square_name(square),actualPiece=piece,sampledProbability=0.))
                if missing:
                    examples.append(dict(game=raw['id'],side=private['side'],ply=q['ply'],hiddenUnsupported=missing,
                        distinctEndpoints=run['audit']['distinctEndpoints'],actualPlacementPresent=False,
                        chosen=run['search']['snapshot']['chosen'],rounds=run['search']['rounds'],
                        link=f"https://www.mit.edu/~6.7980/fow/?tab=arena&game={raw['id']}"))
        save(ROOT/'results/streaming-rollouts-support-analysis-20261114-v1.json',dict(
            strata=strata,firstExhaustions=first,unsupportedHiddenPieces=examples,
            medianActiveUpdateSeconds=statistics.median(active_times),
            medianRootPreparationSeconds=statistics.median(preparations),
            interpretation='Posthoc reference-board support audit, not actor inputs, causal move-quality evidence or a calibrated real-opponent posterior.'))


if __name__=='__main__':main()
