"""Sealed forecast review, with missing predictions retained in aggregate loss."""
from collections import Counter,defaultdict
import math
from pathlib import Path
import random
import statistics
from referee import FowBoard,observation
from benchmarks.submission_composition.study import read,sha
from benchmarks.weighted_belief.histories import private_case,read_gz
from benchmarks.weighted_frontier.history_metrics import Metrics
from benchmarks.endpoint_first.history_review import score
from benchmarks.persistent_bridge.histories import private_only
from benchmarks.frontier_bridge.reference import choices

ROOT=Path(__file__).resolve().parents[2]
mean=lambda xs:statistics.mean(xs) if xs else None


def trace(row,case,endpoint,odds,head,cache):
    """Independent proposal-path check, conditional on recorded source metadata."""
    part=row['source'];depth=part['depth'];fen=part['fen'];reps=part['repetitions']
    assert row['targetDepth']==endpoint and row['sourceEndpoint']<=endpoint
    assert depth==row['originDepth'] and depth<=row['sourceEndpoint']
    assert row['upper']>0 and part['mass']>0 and part['mass']<=row['upper']*(1+1e-12)
    factors=[];used=0;logw=row['sourceLogEvidence']+math.log(row['upper']);zero=False
    side=case['side']=='white'
    for event in case['events'][depth:endpoint]:
        remaining=part['remaining'] if used==0 and part['kind']==2 else None
        key=(fen,reps,depth+used,tuple(remaining) if remaining is not None else None)
        if key not in cache:cache[key]=choices(fen,reps,event,side,1,odds,head,remaining)
        options,z=cache[key];factors.append(z)
        if not z:zero=True;break
        logw+=math.log(z);action=row['actions'][used];assert action in options
        fen,reps,_=options[action];used+=1
    assert used==len(row['actions']) and len(factors)==len(row['factors'])
    assert (fen,reps,depth+used)==(row['fen'],row['repetitions'],row['depth'])
    for x,y in zip(factors,row['factors']):assert math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-14)
    if zero:assert row['globalLogWeight'] is None
    else:assert row['depth']==endpoint and math.isclose(logw,row['globalLogWeight'],rel_tol=1e-9,abs_tol=1e-11)


def audit_samples(samples,row,boards,case,plan,odds,head,cache):
    positive=[s for s in samples if s['globalLogWeight'] is not None]
    zero=[s for s in samples if s['globalLogWeight'] is None]
    assert len(positive)==row['sampling']['positive'] and len(zero)==row['sampling']['zero']
    if positive:
        scale=max(s['globalLogWeight'] for s in positive);mass=defaultdict(float);weights=[]
        for s in positive:
            assert s['depth']==s['targetDepth']==row['ply']
            assert s['sourceEndpoint']<=row['ply'] and all(v>0 for v in s['factors'])
            expected=s['sourceLogEvidence']+math.log(s['upper'])+math.fsum(math.log(v) for v in s['factors'])
            assert math.isclose(expected,s['globalLogWeight'],rel_tol=1e-10,abs_tol=1e-10)
            w=math.exp(s['globalLogWeight']-scale);mass[s['fen']]+=w;weights.append(w)
        assert row['source']=='samples' and mass.keys()==boards.keys()
        for k,v in mass.items():assert math.isclose(v,boards[k],rel_tol=1e-9,abs_tol=1e-12)
        ess=math.fsum(weights)**2/math.fsum(w*w for w in weights)
        assert math.isclose(ess,row['sampling']['ess'],rel_tol=1e-9)
        assert len(mass)==row['sampling']['distinct']
    for s in zero:
        assert s['targetDepth']==row['ply'] and s['weight']==0 and 0 in s['factors']
    # Fixed before evaluation: first/last positive and first rejection per query.
    selected=([positive[0]] if positive else [])+([positive[-1]] if len(positive)>1 else [])+zero[:1]
    for s in selected:trace(s,case,row['ply'],odds,head,cache)
    return len(selected)


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan['remoteHashes']}
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    seal=read(out/'sealed.json')
    for name,h in seal.items():assert sha(out/name)==h,name
    assert read(out/'preflight.json')['passed'] and read(out/'allocation-preflight.json')['passed']
    for name,h in read(out/'build.json')['libraries'].items():assert sha(out/name)==h
    assert sha(out/'bridge.so')==sha(ROOT/plan['library'])
    lanes=[sorted(v) for v in read(out/'hardware.json')['lanes']];assert len(set(sum(lanes,[])))==len(sum(lanes,[]))
    evaluator=Metrics(out/'metrics.so');odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    counts={a:Counter() for a in ('exact','sampled')};ratios={a:[] for a in counts};peaks={a:0 for a in counts}
    scores=[];groups=defaultdict(list);sampled_games=set();supported_games=set();hazard_games=set()
    trace_checks=0;max_overrun=0.;positive_hazards=0;resume_games=set();whole_turns=0
    for i,spec in enumerate(plan['cases']):
        full=private_case(ROOT/spec['folder'],spec['side'],plan['maxPly']);case=read(out/f'private-{i:02}.json');assert case==private_only(full)
        assert all(set(t)=={'ply','seconds'} for t in case['turns'])
        fs={a:read_gz(out/f'forecast-{i:02}-{a}.json.gz') for a in counts};rows={a:{r['ply']:r for r in f['rows']} for a,f in fs.items()}
        side=case['side']=='white';cache={}
        for a,f in fs.items():
            assert f['arm']==a and f['case']==i and f['affinity'] in lanes
            assert f['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
            assert [r['ply'] for r in f['rows']]==[t['ply'] for t in case['turns']]
            for r in f['rows']:
                whole_turns+=1;ratios[a].append(r['seconds']/r['allowance']);peaks[a]=max(peaks[a],max(r['memoryPeak'].values()))
                max_overrun=max(max_overrun,r['maxAtomicOverrunSeconds'])
                assert sum(d['nodes'] for d in r['depths'])==r['pending']
                assert abs(math.fsum(d['unresolved'] for d in r['depths'])-r['bounds']['unresolved'])<=1e-10*max(r['bounds']['upper'],1e-300)
                if r['complete']:assert r['bounds']['unresolved']==0
                if a=='sampled':
                    counts[a]['positiveDraws']+=r['sampling']['positive'];counts[a]['zeroDraws']+=r['sampling']['zero']
                    if r['source']=='samples':sampled_games.add(i)
                    if r['afterSampler']['extensions']>0:resume_games.add(i)
            counts[a]['memoryStreams']+=any(r['service']['stop']=='memory_budget' or r['sampleStop']=='memory_budget' for r in f['rows'])
        board=FowBoard();turns={t['ply']:t for t in full['turns']};game_scores=[]
        for frame in read(ROOT/spec['folder']/'replay.json')['frames']:
            ply=frame['ply']
            if ply:board.push_uci(frame['move'])
            if ply not in turns or not rows['exact'][ply]['query']:continue
            assert board.turn==side and observation(board,side)==frame[case['side']]
            native=Counter(turns[ply]['baseline']);entry=dict(case=i,seed=spec['seed'],ply=ply,nativeLive=bool(native),arms={})
            for a in counts:
                row=rows[a][ply];positions=read_gz(out/row['boardsPath']);current=bool(positions)
                if a=='sampled':trace_checks+=audit_samples(read_gz(out/row['trialsPath']),row,positions,case,plan,odds,head,cache)
                sampled=row['source']=='samples'
                supported=current and ((sampled and row['sampling']['ess']>=plan['minimumESS']) or
                                       (not sampled and row['bounds']['distanceBound']<=plan['maximumUnresolvedFraction']))
                c=counts[a];c['queries']+=1;c['current']+=current;c['supported']+=supported;c['complete']+=row['complete']
                if native:c['nativeLive']+=1;c['currentOnNativeLive']+=current;c['supportedOnNativeLive']+=supported
                if ply>=40:c['lateQueries']+=1;c['lateSupported']+=supported
                item=dict(current=current,supported=supported,source=row['source'],ess=row['sampling']['ess'],bound=row['bounds']['distanceBound'])
                if current:
                    if not sampled:assert math.isclose(math.fsum(positions.values()),row['bounds']['current'],rel_tol=1e-10)
                    item.update(score(evaluator,positions,frame[case['side']],side,board,row['complete']))
                else:item.update(brier=2.,kingBrier=2.,riskBrier=1.,positions=0,missingPenalty=True)
                entry['arms'][a]=item
            if native:
                entry['native']=score(evaluator,native,frame[case['side']],side,board,False);game_scores.append(entry)
                if entry['arms']['sampled']['supported']:supported_games.add(i)
                positive_hazards+=entry['native']['positiveActions']
                if entry['native']['positiveActions']:hazard_games.add(i)
            scores.append(entry)
        if game_scores:groups[spec['seed']].append(mean([e['native']['brier']-e['arms']['sampled']['brier'] for e in game_scores]))
        print('audited history',i,flush=True)
    cost={a:dict(c,currentFraction=c['currentOnNativeLive']/max(1,c['nativeLive']),
                 supportedFraction=c['supportedOnNativeLive']/max(1,c['nativeLive']),
                 lateSupportedFraction=c['lateSupported']/max(1,c['lateQueries'])) for a,c in counts.items()}
    selected=[e for e in scores if e.get('native')]
    metrics={a:{k:mean([(e['native'] if a=='native' else e['arms'][a])[k] for e in selected]) for k in ('brier','kingBrier','riskBrier')} for a in ('native','exact','sampled')}
    values=[mean(v) for _,v in sorted(groups.items())];rng=random.Random(plan['bootstrapSeed'])
    boot=sorted(mean(rng.choices(values,k=len(values))) for _ in range(20000)) if values else []
    ci=[boot[500],boot[19499]] if boot else [None,None]
    p95={a:sorted(v)[min(len(v)-1,int(.95*len(v)))] for a,v in ratios.items()};maxratio={a:max(v) for a,v in ratios.items()}
    can=cost['sampled'];control=cost['exact'];m=metrics
    gates=dict(integrity=True,clock=all(v<=1.1 for v in p95.values()) and all(v<=1.5 for v in maxratio.values()),
        memory=all(v<=plan['serviceMemoryBytes']+plan['memoryOvershootAllowanceBytes'] for v in peaks.values()),
        mechanism=len(sampled_games)>=4,
        coverage=can['currentFraction']>=.9 and can['supportedFraction']>=.75 and can['lateSupportedFraction']>=.5,
        coverageGain=can['supportedFraction']>=control['supportedFraction']+.10,
        representative=len(supported_games)==len(plan['cases']) and positive_hazards>=20 and len(hazard_games)>=4,
        predictive=bool(values and ci[0]>0 and m['sampled']['brier']<=.99*m['native']['brier'] and
                        m['sampled']['kingBrier']<=m['native']['kingBrier'] and m['sampled']['riskBrier']<=m['native']['riskBrier']+.005))
    return dict(passed=all(gates.values()),gates=gates,cost=cost,metrics=metrics,p95BudgetRatio=p95,maxBudgetRatio=maxratio,
        maximumSampleAtomicOverrunSeconds=max_overrun,memoryPeaks=peaks,independentPathChecks=trace_checks,
        sampledGames=len(sampled_games),resumedAcrossObservationsGames=len(resume_games),supportedGames=len(supported_games),
        positiveHazards=positive_hazards,positiveGames=len(hazard_games),pairedGroups=len(values),nativeMinusSampledBrier95=ci,
        sourcePins=len(pins),sealedFiles=len(seal),turns=whole_turns,scores=scores,playingStrength=False,
        interpretation='New archived development streams for this sampler; not held-out strength data. Same model/memory/time; sample arm spends half service time on exact enumeration. ESS is a pilot support criterion, not a posterior-accuracy bound. Missing forecasts receive declared maximal Brier penalties in aggregate prediction. All sample accounting and projections checked; first/last positive and first zero per query independently path-checked. No automatic games or integration.')
