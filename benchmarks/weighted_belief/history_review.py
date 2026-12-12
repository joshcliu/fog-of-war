"""Post-seal referee audit and prospective inference/cost gate; no native calls."""
import argparse
from collections import Counter,defaultdict
import json
import math
from pathlib import Path
import random
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,observation,fow_moves
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_belief.histories import read_gz,private_case


def probabilities(boards,view,side,truth,played,complete):
    total=math.fsum(boards.values());assert total>0
    marg=[[0.]*7 for _ in range(64)];risk=0.;present=False;truth_mass=0.
    king=[0.]*64;truth_king=truth.king(not side)
    assert truth_king is not None
    for fen,mass in boards.items():
        assert mass>0 and math.isfinite(mass)
        b=FowBoard(fen);weight=mass/total
        assert b.turn==side and observation(b,side)==view
        target=b.king(not side);assert target is not None
        king[target]+=weight
        match=b.board_fen()==truth.board_fen()
        present|=match;truth_mass+=weight*match
        for sq in range(64):
            piece=b.piece_at(sq);kind=piece.piece_type if piece and piece.color!=side else 0
            marg[sq][kind]+=weight
        move=chess.Move.from_uci(played);assert move in fow_moves(b)
        b.push(move);ours=b.king(side)
        risk+=weight*(ours is None or b.is_attacked_by(not side,ours))
    if complete:assert present,'completed exact posterior excluded the actual placement'
    hidden=[sq for sq,c in enumerate(view) if c=='?'];assert hidden
    errors=[]
    for sq in hidden:
        piece=truth.piece_at(sq);kind=piece.piece_type if piece and piece.color!=side else 0
        errors.append(sum((v-int(i==kind))**2 for i,v in enumerate(marg[sq])))
    t=truth.copy(stack=False);t.push_uci(played);ours=t.king(side)
    actual_risk=int(ours is None or t.is_attacked_by(not side,ours))
    return dict(brier=statistics.mean(errors),kingBrier=sum((v-int(sq==truth_king))**2 for sq,v in enumerate(king)),
                riskBrier=(risk-actual_risk)**2,risk=risk,actualRisk=actual_risk,
                actualPlacementPresent=present,actualPlacementMass=truth_mass,positions=len(boards))


def mean(values):return statistics.mean(values) if values else None


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan['remoteHashes']}
    for name,digest in pins.items():assert sha(ROOT/name)==digest,name
    seal=read(out/'sealed.json')
    for name,digest in seal.items():assert sha(out/name)==digest,name
    assert read(out/'preflight.json')['passed']
    lanes=read(out/'hardware.json')['lanes'];all_scores=[];timings=[];counts={m:Counter() for m in (0,1)}
    grouped=defaultdict(list);common_games=set()
    for i,spec in enumerate(plan['cases']):
        case=read(out/f'private-{i:02}.json')
        assert case==private_case(ROOT/spec['folder'],spec['side'],plan['maxPly'])
        side=case['side']=='white';replay=read(ROOT/spec['folder']/'replay.json')
        f=[read_gz(out/f'forecast-{i:02}-model{m}.json.gz') for m in (0,1)]
        for m,forecast in enumerate(f):
            assert forecast['case']==i and forecast['model']==m
            assert forecast['affinity'] in [sorted(l) for l in lanes]
            assert forecast['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
            assert [r['ply'] for r in forecast['rows']]==[r['ply'] for r in case['turns']]
            counts[m]['capacityStreams']+=int(any(r['refusal']=='state_capacity' for r in forecast['rows']))
            for r in forecast['rows']:
                if not r['refusal']:
                    timings.append((r['seconds']+r['projectionSeconds'])/r['allowance'])
        by_ply=[{r['ply']:r for r in forecast['rows']} for forecast in f]
        turns={r['ply']:r for r in case['turns']};board=FowBoard();game_scores=[]
        for frame in replay['frames']:
            ply=frame['ply']
            if ply:board.push_uci(frame['move'])
            if ply not in turns or not by_ply[0][ply]['query']:continue
            assert board.turn==side
            view=frame[case['side']];played=replay['frames'][ply+1]['move']
            native=Counter(turns[ply]['baseline']);row=dict(case=i,seed=spec['seed'],ply=ply,nativeLive=bool(native),models={})
            for m in (0,1):
                r=by_ply[m][ply];counter=counts[m];counter['queries']+=1
                counter['current']+=int(r['current']>0);counter['complete']+=int(r['complete'])
                if ply>=40:
                    counter['lateQueries']+=1;counter['lateCurrent']+=int(r['current']>0);counter['lateComplete']+=int(r['complete'])
                if native:
                    counter['nativeLiveQueries']+=1;counter['currentOnNativeLive']+=int(r['current']>0)
                    counter['completeOnNativeLive']+=int(r['complete'])
                if r.get('boards'):
                    row['models'][m]=probabilities(r['boards'],view,side,board,played,r['complete'])
            if native:row['native']=probabilities(native,view,side,board,played,False)
            row['commonComplete']=all(by_ply[m][ply]['complete'] and m in row['models'] for m in (0,1))
            if row['commonComplete']:
                game_scores.append(row);common_games.add(i)
            all_scores.append(row)
        if game_scores:
            grouped[spec['seed']].append({metric:mean([r['models'][0][metric]-r['models'][1][metric] for r in game_scores])
                                        for metric in ('brier','kingBrier','riskBrier')})
    paired=[mean([r['brier'] for r in values]) for _,values in sorted(grouped.items())]
    rng=random.Random(plan['bootstrapSeed']);boots=sorted(mean(rng.choices(paired,k=len(paired))) for _ in range(20000)) if paired else []
    interval=[boots[500],boots[19499]] if boots else [None,None]
    metrics={m:{metric:mean([r['models'][m][metric] for r in all_scores if r['commonComplete']])
                for metric in ('brier','kingBrier','riskBrier')} for m in (0,1)}
    cost={}
    for m,c in counts.items():
        cost[m]=dict(c)
        cost[m].update(currentFraction=c['currentOnNativeLive']/max(1,c['nativeLiveQueries']),
                       completeFraction=c['completeOnNativeLive']/max(1,c['nativeLiveQueries']),
                       lateCompleteFraction=c['lateComplete']/max(1,c['lateQueries']))
    times=sorted(timings);p95=times[min(len(times)-1,int(.95*len(times)))]
    gates=dict(integrity=True,coverage=all(c['currentFraction']>=.9 and c['completeFraction']>=.75 and c['lateCompleteFraction']>=.5 and c['capacityStreams']==0 for c in cost.values()),
               clock=p95<=1.1,pairedCoverage=len(common_games)==len(plan['cases']),
               predictive=bool(paired and interval[0]>0 and metrics[1]['brier']<=.99*metrics[0]['brier'] and metrics[1]['kingBrier']<=metrics[0]['kingBrier'] and metrics[1]['riskBrier']<=metrics[0]['riskBrier']))
    return dict(passed=all(gates.values()),gates=gates,cost=cost,p95UpdateAndReadoutBudgetRatio=p95,
                commonCompleteQueries=sum(r['commonComplete'] for r in all_scores),commonGames=len(common_games),
                pairedGroups=len(paired),uniformMinusLearnedBrier95=interval,metrics=metrics,
                sourcePins=len(pins),sealedFiles=len(seal),scores=all_scores,strengthEvidence=False,
                interpretation='Archived development histories, exact-posterior component only; failures do not authorize trace rerolls or playing integration.')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    from benchmarks.compute_slot import compute_slot
    with compute_slot('weighted history independent review'):save(a.output,review(a.plan))
