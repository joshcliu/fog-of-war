"""Independent post-seal accounting, private-rules checks and forecast scoring."""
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
from benchmarks.persistent_bridge.history_review import trace
from benchmarks.carried_histories import reference as carried_ref

ROOT=Path(__file__).resolve().parents[2]
ARMS=('rebuilt','retained')
mean=lambda values:statistics.mean(values) if values else None


def close(a,b):
    assert math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-11),(a,b)


def selections(records):
    positive=[r for r in records if r['globalLogWeight'] is not None]
    zero=[r for r in records if r['globalLogWeight'] is None]
    return positive,zero,positive[:1]+(positive[-1:] if len(positive)>1 else [])+zero[:1]


def arithmetic(records,endpoint,carried):
    for row in records:
        assert row['targetDepth']==endpoint and row['depth']<=endpoint
        factors=row['factors']
        assert all(0<=z<=1+1e-12 for z in factors)
        if row['globalLogWeight'] is None:
            assert factors and factors[-1]==0 and all(z>0 for z in factors[:-1])
        else:
            assert row['depth']==endpoint and all(z>0 for z in factors)
            base=row['originLogWeight'] if carried else row['sourceLogEvidence']+math.log(row['upper'])
            close(row['globalLogWeight'],base+math.fsum(math.log(z) for z in factors))


def projection(table,endpoint):
    if not table:return {},dict(ess=0.,current=0.,pending=0.,scale=None,complete=True)
    scale=max(r['globalLogWeight'] for r in table.values());mass=defaultdict(float);weights=[];pending=[]
    for row in table.values():
        assert row['depth']<=endpoint
        w=math.exp(row['globalLogWeight']-scale)
        if row['depth']==endpoint:mass[row['fen']]+=w;weights.append(w)
        else:pending.append(w)
    s=math.fsum(weights);q=math.fsum(w*w for w in weights)
    return dict(mass),dict(ess=s*s/q if q else 0.,current=s,pending=math.fsum(pending),scale=scale,complete=not pending)


def equal_boards(a,b):
    assert a.keys()==b.keys()
    for key,value in a.items():close(value,b[key])


def audit_stream(out,forecast,case,arm,plan,odds,head):
    table={};trials=0;zeros=0;rejected=0;path_checks=0;carry_checks=0;queries={};cache={};counters=Counter()
    for row in forecast['rows']:
        ply=row['ply'];ev=read_gz(out/row['evidencePath'])
        fresh=ev['fresh'];carried=ev['carried'];arithmetic(fresh,ply,False);arithmetic(carried,ply,True)
        fp,fz,fs=selections(fresh);cp,cz,cs=selections(carried)
        assert row['sampling']['positive']==len(fp) and row['sampling']['zero']==len(fz)
        assert row['carried']==len(carried)
        # All weights and lineage edges are checked; a fixed first/last-positive
        # and first-zero subset is independently replayed through Python rules.
        for record in fs:trace(record,case,ply,odds,head,cache);path_checks+=1
        for record in cs:
            carried_ref.check(record,dict(case,side=case['side']=='white'),1,odds,head,cache=None);carry_checks+=1
        if len(cache)>50000:cache.clear()
        counters['freshPositive']+=len(fp);counters['freshZero']+=len(fz)
        counters['carriedPositive']+=len(cp);counters['carriedZero']+=len(cz)
        if arm=='retained':
            before=row['beforeBank'];assert before['trials']==trials and before['live']==len(table)
            assert before['pending']==sum(r['depth']!=ply for r in table.values())
            for record in carried:carried_ref.apply_record(table,record)
            rejected+=len(cz)
            for record in fresh:
                assert record['bankId']==trials
                if record['globalLogWeight'] is not None:
                    table[trials]=dict(id=trials,**{k:record[k] for k in ('fen','repetitions','depth','globalLogWeight')})
                else:zeros+=1
                trials+=1
            after=row['afterBank']
            assert after['trials']==trials and after['live']==len(table)
            assert after['initialZeros']==zeros and after['rejected']==rejected
            assert after['current']==sum(r['depth']==ply for r in table.values())
            assert after['pending']+after['current']==len(table)
            assert after['live']+zeros+rejected==trials
            expected,cloud=projection(table,ply)
            for key in ('ess','current','pending'):close(cloud[key],row['cloud'][key])
            assert cloud['complete']==row['cloud']['complete']
            if cloud['scale'] is not None:close(cloud['scale'],row['cloud']['scale'])
            close(row['cloud']['estimateMass'],math.exp(cloud['scale'])*cloud['current']/trials if cloud['scale'] is not None and trials else 0.)
        else:
            assert not carried and row['afterBank'] is None
            expected,cloud=projection({i:dict(r,id=i) for i,r in enumerate(fp)},ply)
            close(cloud['ess'],row['sampling']['ess'])
        if row['query']:
            boards=read_gz(out/row['boardsPath'])
            if arm=='retained':carried_ref.compare(table,ev['bank'])
            if row['source'] in ('samples','bank'):equal_boards(expected,boards)
            else:close(math.fsum(boards.values()),row['bounds']['current'])
            assert row['source'] in (('exact','partial_exact','bank') if arm=='retained' else ('exact','partial_exact','samples'))
            assert (row['source']=='exact')==row['complete']
            queries[ply]=boards
    return dict(counters=counters,sourcePaths=path_checks,carryPaths=carry_checks,queries=queries)


def interval(values,seed):
    if not values:return [None,None]
    rng=random.Random(seed);boot=sorted(mean(rng.choices(values,k=len(values))) for _ in range(20000))
    return [boot[500],boot[19499]]


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan['remoteHashes']}
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    seal=read(out/'sealed.json')
    for name,h in seal.items():assert sha(out/name)==h,name
    assert read(out/'preflight.json')['passed'] and read(out/'allocation-preflight.json')['passed']
    assert read(ROOT/plan['qualification'])['passed'] and read(ROOT/plan['sourceAudit'])['passed']
    assert read(ROOT/plan['cohortAudit'])['verified']
    for name,h in read(out/'build.json')['libraries'].items():assert sha(out/name)==h
    assert sha(out/'bridge.so')==sha(ROOT/plan['library'])
    lanes=[sorted(v) for v in read(out/'hardware.json')['lanes']];assert len(set(sum(lanes,[])))==len(sum(lanes,[]))
    metrics_native=Metrics(out/'metrics.so');odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    counts={a:Counter() for a in ARMS};ratios={a:[] for a in ARMS};peaks={a:0 for a in ARMS}
    scores=[];groups={a:defaultdict(list) for a in ('native','rebuilt')};carry_games=set();bank_games=set();supported_games=set();hazard_games=set()
    path_checks=0;carry_checks=0;max_overrun=0.;hazards=0;turn_count=0
    for i,spec in enumerate(plan['cases']):
        full=private_case(ROOT/spec['folder'],spec['side'],plan['maxPly']);case=read(out/f'private-{i:02}.json');assert case==private_only(full)
        assert all(set(t)=={'ply','seconds'} for t in case['turns'])
        fs={a:read_gz(out/f'forecast-{i:02}-{a}.json.gz') for a in ARMS};rows={a:{r['ply']:r for r in f['rows']} for a,f in fs.items()};audits={}
        for a,f in fs.items():
            assert f['arm']==a and f['case']==i and f['affinity'] in lanes
            assert f['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
            assert [r['ply'] for r in f['rows']]==[t['ply'] for t in case['turns']]
            audits[a]=audit_stream(out,f,case,a,plan,odds,head)
            counts[a].update(audits[a]['counters']);path_checks+=audits[a]['sourcePaths'];carry_checks+=audits[a]['carryPaths']
            for r in f['rows']:
                turn_count+=1;ratios[a].append(r['seconds']/r['allowance']);peaks[a]=max(peaks[a],max(r['memoryPeak'].values()))
                max_overrun=max(max_overrun,r['maxAtomicOverrunSeconds'])
                assert sum(d['nodes'] for d in r['depths'])==r['pending']
                close(math.fsum(d['unresolved'] for d in r['depths']),r['bounds']['unresolved'])
                if r['complete']:assert r['bounds']['unresolved']==0
                if r['carried']:carry_games.add(i)
                if r['source']=='bank':bank_games.add(i)
            counts[a]['memoryStreams']+=any(r['service']['stop']=='memory_budget' or r['sampleStop']=='memory_budget' for r in f['rows'])
        board=FowBoard();side=case['side']=='white';turns={t['ply']:t for t in full['turns']};game_scores=[]
        for frame in read(ROOT/spec['folder']/'replay.json')['frames']:
            ply=frame['ply']
            if ply:board.push_uci(frame['move'])
            if ply not in turns or not rows['rebuilt'][ply]['query']:continue
            assert board.turn==side and observation(board,side)==frame[case['side']]
            native=Counter(turns[ply]['baseline']);entry=dict(case=i,seed=spec['seed'],ply=ply,nativeLive=bool(native),arms={})
            for a in ARMS:
                row=rows[a][ply];positions=audits[a]['queries'][ply];current=bool(positions)
                if row['source']=='bank':supported=current and row['cloud']['complete'] and row['cloud']['ess']>=plan['minimumESS']
                elif row['source']=='samples':supported=current and row['sampling']['ess']>=plan['minimumESS']
                else:supported=current and row['bounds']['distanceBound']<=plan['maximumUnresolvedFraction']
                c=counts[a];c['queries']+=1;c['current']+=current;c['supported']+=supported;c['complete']+=row['complete']
                if native:c['nativeLive']+=1;c['currentOnNativeLive']+=current;c['supportedOnNativeLive']+=supported
                if ply>=40:c['lateQueries']+=1;c['lateSupported']+=supported
                item=dict(current=current,supported=supported,source=row['source'],ess=row['cloud']['ess'] if a=='retained' else row['sampling']['ess'])
                if current:item.update(score(metrics_native,positions,frame[case['side']],side,board,row['source']=='exact'))
                else:item.update(brier=2.,kingBrier=2.,riskBrier=1.,positions=0,missingPenalty=True)
                entry['arms'][a]=item
            if native:
                entry['native']=score(metrics_native,native,frame[case['side']],side,board,False);game_scores.append(entry)
                if entry['arms']['retained']['supported']:supported_games.add(i)
                hazards+=entry['native']['positiveActions']
                if entry['native']['positiveActions']:hazard_games.add(i)
            scores.append(entry)
        if game_scores:
            for a in groups:groups[a][spec['seed']].append(mean([(e['native'] if a=='native' else e['arms'][a])['brier']-e['arms']['retained']['brier'] for e in game_scores]))
        print('audited history',i,flush=True)
    costs={a:dict(c,currentFraction=c['currentOnNativeLive']/max(1,c['nativeLive']),supportedFraction=c['supportedOnNativeLive']/max(1,c['nativeLive']),lateSupportedFraction=c['lateSupported']/max(1,c['lateQueries'])) for a,c in counts.items()}
    selected=[e for e in scores if e.get('native')]
    metrics={a:{k:mean([(e['native'] if a=='native' else e['arms'][a])[k] for e in selected]) for k in ('brier','kingBrier','riskBrier')} for a in ('native',*ARMS)}
    ci={a:interval([mean(v) for _,v in sorted(g.items())],plan['bootstrapSeed']) for a,g in groups.items()}
    p95={a:sorted(v)[min(len(v)-1,int(.95*len(v)))] for a,v in ratios.items()};maximum={a:max(v) for a,v in ratios.items()}
    c=costs['retained'];b=costs['rebuilt'];m=metrics
    gates=dict(integrity=True,clock=all(v<=1.1 for v in p95.values()) and all(v<=1.5 for v in maximum.values()),
        memory=all(v<=plan['serviceMemoryBytes']+plan['memoryOvershootAllowanceBytes'] for v in peaks.values()),
        mechanism=len(carry_games)>=4 and len(bank_games)>=4,
        coverage=c['currentFraction']>=.9 and c['supportedFraction']>=.75 and c['lateSupportedFraction']>=.5,
        coverageGain=c['supportedFraction']>=b['supportedFraction']+.10,
        representative=len(supported_games)==len(plan['cases']) and hazards>=20 and len(hazard_games)>=4,
        predictive=bool(ci['native'][0] is not None and ci['native'][0]>0 and m['retained']['brier']<=.99*m['native']['brier'] and
                        m['retained']['kingBrier']<=m['native']['kingBrier'] and m['retained']['riskBrier']<=m['native']['riskBrier']+.005),
        controlNoninferiority=all(m['retained'][k]<=m['rebuilt'][k] for k in ('brier','kingBrier')) and m['retained']['riskBrier']<=m['rebuilt']['riskBrier']+.005)
    return dict(passed=all(gates.values()),gates=gates,cost=costs,metrics=metrics,p95BudgetRatio=p95,maxBudgetRatio=maximum,
        maximumAtomicOverrunSeconds=max_overrun,memoryPeaks=peaks,sourcePathChecks=path_checks,carriedPathChecks=carry_checks,
        carryGames=len(carry_games),bankGames=len(bank_games),supportedGames=len(supported_games),positiveHazards=hazards,
        positiveGames=len(hazard_games),pairedGroups={a:len(g) for a,g in groups.items()},controlMinusRetainedBrier95=ci,
        sourcePins=len(pins),sealedFiles=len(seal),turns=turn_count,scores=scores,playingStrength=False,
        interpretation='Same frozen model, exact updater, memory and maximum turn allowance. Retention conditions completed sampled histories before new draws. All weight/lineage accounting audited; fixed path subsets independently replayed. No resampling. Pending empirical mass and ESS do not bound true-posterior error; partial banks are never counted supported. Missing forecasts penalized. Clock-stopped sample estimates are not claimed unbiased. Archived development streams, not whole-game strength or automatic integration.')
