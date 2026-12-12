"""Post-seal audit of current probability, deadlines and all-action forecasts."""
from collections import Counter,defaultdict
import math
import random
import statistics
from pathlib import Path
from referee import FowBoard,fow_moves,observation
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_belief.histories import read_gz,private_case
from benchmarks.weighted_frontier.history_metrics import Metrics
from benchmarks.endpoint_first.control import admission

ROOT=Path(__file__).resolve().parents[2]
mean=lambda x:statistics.mean(x) if x else None


def score(evaluator,boards,view,side,truth,complete):
    summary=evaluator.summarize(boards,view,side)
    hidden=[i for i,c in enumerate(view) if c=='?'];assert hidden
    errors=[]
    for sq in hidden:
        p=truth.piece_at(sq);kind=p.piece_type if p and p.color!=side else 0
        errors.append(sum((x-int(j==kind))**2 for j,x in enumerate(summary['pieces'][sq])))
    actual_king=truth.king(not side);assert actual_king is not None
    legal={m.uci():m for m in fow_moves(truth)};assert legal.keys()==summary['risks'].keys()
    risks=[]
    for action,move in sorted(legal.items()):
        truth.push(move);ours=truth.king(side)
        actual=int(ours is None or truth.is_attacked_by(not side,ours));truth.pop()
        prediction=summary['risks'][action]
        risks.append(dict(action=action,actual=actual,probability=prediction,brier=(prediction-actual)**2))
    present=any(fen.split()[0]==truth.board_fen() for fen in boards)
    if complete:assert present,'completed posterior excludes actual placement'
    return dict(brier=mean(errors),kingBrier=sum((x-int(sq==actual_king))**2 for sq,x in enumerate(summary['king'])),
                riskBrier=mean([r['brier'] for r in risks]),positiveRiskBrier=mean([r['brier'] for r in risks if r['actual']]),
                positiveActions=sum(r['actual'] for r in risks),actions=risks,positions=len(boards),actualPlacementPresent=present)


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan['remoteHashes']}
    for name,digest in pins.items():assert sha(ROOT/name)==digest,name
    seal=read(out/'sealed.json')
    for name,digest in seal.items():assert sha(out/name)==digest,name
    assert read(out/'preflight.json')['passed'] and read(ROOT/plan['qualification'])['passed']
    assert all(v['passed'] for v in read(out/'allocation-preflight.json').values())
    memory_peaks={arm:dict(virtual=0,resident=0) for arm in ('mass','catchup')};growth_streams=set();grants=0;retirement_streams=set()
    for arm,spec in read(out/'build.json')['libraries'].items():assert sha(out/(arm+'.so'))==spec['binarySha256']
    lanes=[sorted(l) for l in read(out/'hardware.json')['lanes']]
    evaluator=Metrics(out/'metrics.so');counts={arm:Counter() for arm in ('mass','catchup')};times={arm:[] for arm in counts}
    scores=[];grouped=defaultdict(list);useful_games=set();positive_games=set()
    for i,spec in enumerate(plan['cases']):
        case=read(out/f'private-{i:02}.json');assert case==private_case(ROOT/spec['folder'],spec['side'],plan['maxPly'])
        side=case['side']=='white';forecasts={arm:read_gz(out/f'forecast-{i:02}-{arm}.json.gz') for arm in counts}
        rows={arm:{r['ply']:r for r in forecast['rows']} for arm,forecast in forecasts.items()}
        for arm,f in forecasts.items():
            assert f['arm']==arm and f['case']==i and f['affinity'] in lanes
            assert f['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
            assert [r['ply'] for r in f['rows']]==[t['ply'] for t in case['turns']]
            counts[arm]['capacityStreams']+=any(r['service']['stop']=='state_capacity' for r in f['rows'])
            counts[arm]['memoryStreams']+=any(r['service']['stop']=='memory_budget' for r in f['rows'])
            for r in f['rows']:
                times[arm].append((r['seconds']+r['projectionSeconds'])/r['allowance'])
                for key,value in r['service']['memoryPeak'].items():
                    memory_peaks[arm][key]=max(memory_peaks[arm][key],value)
                if arm=='catchup' and r['schedule']['catchup']>0 and r['schedule']['refinement']>0:retirement_streams.add(i)
                assert sum(d['nodes'] for d in r['depths'])==r['pending']
                assert abs(math.fsum(d['unresolved'] for d in r['depths'])-r['bounds']['unresolved'])<=1e-10*max(r['bounds']['upper'],1e-300)
                assert all(0<=d['depth']<r['stats']['events'] and d['nodes']>0 for d in r['depths'])
                assert r['service']['stop']!='state_capacity', 'both arms must admit by measured memory'
                for request in r['service']['growth']:
                    expected=admission(dict(states=request['liveStates'],capacity=request['currentCapacity']),request['measured'],plan['serviceMemoryBytes'])
                    assert expected==request and request['allowed']
                    grants+=1;growth_streams.add(i)
        replay=read(ROOT/spec['folder']/'replay.json');board=FowBoard();turns={t['ply']:t for t in case['turns']};game_scores=[]
        for frame in replay['frames']:
            ply=frame['ply']
            if ply:board.push_uci(frame['move'])
            if ply not in turns or not rows['mass'][ply]['query']:continue
            assert board.turn==side and observation(board,side)==frame[case['side']]
            baseline=Counter(turns[ply]['baseline']);row=dict(case=i,seed=spec['seed'],ply=ply,nativeLive=bool(baseline),arms={})
            for arm in counts:
                r=rows[arm][ply];boards=read_gz(out/r['boardsPath']);c=counts[arm];c['queries']+=1
                current=bool(boards);useful=current and r['bounds']['distanceBound']<=plan['maximumUnresolvedFraction']
                c['current']+=current;c['complete']+=r['complete'];c['useful']+=useful
                if baseline:
                    c['nativeLive']+=1;c['currentOnNativeLive']+=current;c['usefulOnNativeLive']+=useful
                if ply>=40:c['lateQueries']+=1;c['lateUseful']+=useful
                if current:
                    total=math.fsum(boards.values());assert abs(total-r['bounds']['current'])<=1e-10*max(total,1e-300)
                    assert r['bounds']['unresolved']>=0 and 0<=r['bounds']['distanceBound']<=1
                    if r['complete']:assert r['bounds']['unresolved']==0
                    row['arms'][arm]=dict(useful=useful,bound=r['bounds']['distanceBound'],
                        **score(evaluator,boards,frame[case['side']],side,board,r['complete']))
                del boards
            if baseline:row['native']=score(evaluator,baseline,frame[case['side']],side,board,False)
            if baseline and row['arms'].get('catchup',{}).get('useful'):
                useful_games.add(i);game_scores.append(row)
                if row['native']['positiveActions']:positive_games.add(i)
            scores.append(row)
        if game_scores:
            grouped[spec['seed']].append(mean([r['native']['brier']-r['arms']['catchup']['brier'] for r in game_scores]))
        print('audited history',i,flush=True)
    costs={}
    for arm,c in counts.items():
        costs[arm]=dict(c,currentFraction=c['currentOnNativeLive']/max(1,c['nativeLive']),
                       usefulFraction=c['usefulOnNativeLive']/max(1,c['nativeLive']),lateUsefulFraction=c['lateUseful']/max(1,c['lateQueries']))
    selected=[r for r in scores if r.get('native') and r['arms'].get('catchup',{}).get('useful')]
    metrics={arm:{key:mean([(r['native'] if arm=='native' else r['arms']['catchup'])[key] for r in selected]) for key in ('brier','kingBrier','riskBrier')}
             for arm in ('native','catchup')}
    positive=sum(r['native']['positiveActions'] for r in selected)
    pair=[mean(v) for _,v in sorted(grouped.items())];rng=random.Random(plan['bootstrapSeed'])
    boot=sorted(mean(rng.choices(pair,k=len(pair))) for _ in range(20000)) if pair else []
    ci=[boot[500],boot[19499]] if boot else [None,None]
    p95={a:sorted(v)[min(len(v)-1,int(.95*len(v)))] for a,v in times.items()}
    candidate=costs['catchup'];control=costs['mass'];m=metrics
    gates=dict(integrity=True,clock=all(v<=1.1 for v in p95.values()),
               memory=all(max(v.values())<=plan['serviceMemoryBytes']+plan['memoryOvershootAllowanceBytes'] for v in memory_peaks.values()),
               mechanism=len(retirement_streams)>=4,
               usefulCoverage=candidate['currentFraction']>=.9 and candidate['usefulFraction']>=.75 and candidate['lateUsefulFraction']>=.5,
               coverageGain=candidate['usefulFraction']>=control['usefulFraction']+.10,
               representative=len(useful_games)==len(plan['cases']) and positive>=20 and len(positive_games)>=4,
               predictive=bool(pair and ci[0]>0 and m['catchup']['brier']<=.99*m['native']['brier'] and
                   m['catchup']['kingBrier']<=m['native']['kingBrier'] and m['catchup']['riskBrier']<=m['native']['riskBrier']+.005))
    return dict(passed=all(gates.values()),gates=gates,cost=costs,p95BudgetRatio=p95,metrics=metrics,
                usefulGames=len(useful_games),positiveHazards=positive,positiveGames=len(positive_games),pairedGroups=len(pair),
                nativeMinusFrontierBrier95=ci,sourcePins=len(pins),sealedFiles=len(seal),scores=scores,playingStrength=False,
                serviceMemoryPeaks=memory_peaks,growthStreams=len(growth_streams),growthGrants=grants,catchupAndRefinementStreams=len(retirement_streams),
                interpretation='Fresh archived development streams, same learned prior, retirement, memory and clock. Both arms use identical measured-memory capacity admission. Control uses global mass priority; candidate first prioritizes deepest work only while current support is empty, then mass priority. Extra queue index and readout costs are charged. Projection serialization outside decision budget on both sides; measured readout charged. Bounds conditional on model. All-action metric is geometric king exposure, not win probability; terminal draw/winning king-capture semantics are not modeled by this diagnostic. No automatic integration or games.')
