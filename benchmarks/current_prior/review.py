"""Seal-first private-history/target audit and family-balanced late forecasts."""
from collections import Counter, defaultdict
import math
import statistics

import chess
from benchmarks.submission_composition.study import ROOT, read, save, sha
from benchmarks.particle_gibbs.review import scores, placement
from benchmarks.particle_gibbs_prior.reference import Auditor
from benchmarks.history_particles.guidance_review import DirectScorer
from research.history_particles import FowBoard, fow_moves

ARMS=('uniform','prior1','prior2','fast1','fast2')


def risk_profile(fen):
    board=FowBoard(fen);side=board.turn;values={}
    for move in fow_moves(board):
        child=board.copy(stack=False);child.push(move);king=child.king(side)
        values[move.uci()]=int(king is None or child.is_attacked_by(not side,king))
    return values


def risk_metrics(weighted,private,true_board,cache):
    if true_board.turn != (private['side']=='white'):return None
    true=risk_profile(true_board.fen(en_passant='fen',promoted=True));pred=Counter()
    for item,w in weighted:
        fen=item['fen']
        if fen not in cache:cache[fen]=risk_profile(fen)
        probabilities=cache[fen];assert set(probabilities)==set(true)
        for a,v in probabilities.items():pred[a]+=w*v
    return dict(brier=statistics.mean((pred[a]-y)**2 for a,y in true.items()),
        trueExposures=sum(true.values()),actions=len(true),
        missedExposures=sum(y and pred[a]==0 for a,y in true.items()),
        predictions=dict(pred),truth=true)


def audit_case(plan,case):
    out=ROOT/plan['output'];spec=plan['cases'][case];sealed=read(out/'sealed.json')
    assert all(sha(out/name)==h for name,h in sealed.items())
    private=read(ROOT/spec['query'])
    assert len(private['observations'])==49
    initial=Auditor(private).check(spec['referenceActions'])
    assert initial['pathId']==spec['referencePathId']
    # Referee truth is read only after all private samples are immutable.
    frames=read(ROOT/spec['replay'])['frames'];frame=next(f for f in frames if f['ply']==48)
    assert frame[private['side']]==private['observations'][-1]
    true_board=FowBoard()
    for f in frames[1:49]:true_board.push(chess.Move.from_uci(f['move']))
    assert placement(true_board.fen())==frame['board']
    arms={};risk_cache={}
    for arm in ARMS:
        scorer=None if arm=='uniform' else DirectScorer(ROOT/plan['models'][int(arm[-1])-1])
        auditor=Auditor(private,scorer)
        weighted=[];rows=[];audited=set();earlier=False
        for chain in range(plan['chains']):
            row=read(out/f'chain-{case:02}-{arm}-{chain}.json');rows.append(row)
            assert (row['case'],row['arm'],row['chain'])==(case,arm,chain)
            assert row['seed']==plan['sampleSeed']+case*100000+chain*10000
            assert row['initializedFrom']==initial['pathId']
            assert len(row['samples'])==len(row['sweeps']) and all(s['complete'] for s in row['sweeps'])
            assert row['pending'] is None or not row['pending']['complete']
            assert row['cacheSize']<=plan['cacheCapacity']
            if arm!='uniform':
                assert row['policy']['mixture']==.5 and row['policy']['cacheSize']<=4096
                assert row['policy']['prefixCacheSize']<=4096
            for h in row['samples']:
                # Every record is compared, even if an identical path repeats.
                auditor.check(h['actions'],h);audited.add(h['pathId'])
            samples=row['samples'] or [initial]
            weighted.extend((h,1/plan['chains']/len(samples)) for h in samples)
            earlier |= any(h['actions'][:24]!=initial['actions'][:24] for h in row['samples'])
        stats=[s for row in rows for s in row['sweeps']+([row['pending']] if row['pending'] else [])]
        arms[arm]=dict(**scores(weighted,private,frame['board']),
            risk=risk_metrics(weighted,private,true_board,risk_cache),
            sweeps=[len(row['samples']) for row in rows],seconds=[row['seconds'] for row in rows],
            maxAtomicSeconds=max((s['maximumAtomicSeconds'] for s in stats),default=0),
            peakRssKiB=max(row['peakRssKiB'] for row in rows),changedEarlyHistory=earlier,
            changedAncestry=sum(s['changedAncestry'] for s in stats),
            modelCalls=sum((row['policy'] or {}).get('calls',0) for row in rows),
            modelInferences=sum((row['policy'] or {}).get('inferences',0) for row in rows),
            auditedUniquePaths=len(audited),auditedOutputs=sum(len(row['samples']) for row in rows))
    save(out/f'audit-case-{case:02}.json',dict(case=case,id=spec['id'],family=spec['family'],
        arms=arms,integrityPassed=True,initial=scores([(initial,1)],private,frame['board'])))


def family_mean(cases,field,arm):
    groups=defaultdict(list)
    for c in cases:
        row=c['arms'][arm]
        value=row['risk']['brier'] if field=='riskBrier' and row['risk'] is not None else row.get(field)
        if value is not None:groups[c['family']].append(value)
    return statistics.mean(statistics.mean(v) for v in groups.values()) if groups else None


def review(plan,out):
    cases=[read(out/f'audit-case-{i:02}.json') for i in range(len(plan['cases']))]
    assert all(c['integrityPassed'] for c in cases)
    summary={}
    for arm in ARMS:
        rows=[c['arms'][arm] for c in cases]
        summary[arm]={k:family_mean(cases,k,arm) for k in ('hiddenBrier','occupiedBrier',
            'emptyBrier','kingBrier','riskBrier','uniquePlacements','uniqueHistories','actualPlacementMass')}
        summary[arm].update(completedSweeps=sum(sum(r['sweeps']) for r in rows),
            minimumSweeps=min(min(r['sweeps']) for r in rows),
            earlyChangedCases=sum(r['changedEarlyHistory'] for r in rows),
            changedAncestry=sum(r['changedAncestry'] for r in rows),
            maximumSeconds=max(max(r['seconds']) for r in rows),
            maximumAtomicSeconds=max(r['maxAtomicSeconds'] for r in rows),
            peakRssKiB=max(r['peakRssKiB'] for r in rows),
            modelInferences=sum(r['modelInferences'] for r in rows),
            riskCases=sum(r['risk'] is not None for r in rows),
            riskActions=sum(r['risk']['actions'] for r in rows if r['risk']),
            trueExposures=sum(r['risk']['trueExposures'] for r in rows if r['risk']),
            missedExposures=sum(r['risk']['missedExposures'] for r in rows if r['risk']))
    integrity=dict(replays=True,
        clocks=all(r['maximumSeconds']<=plan['seconds']+plan['clockTolerance'] and
                   r['maximumAtomicSeconds']<=plan['atomicLimitSeconds'] for r in summary.values()),
        memory=all(r['peakRssKiB']<plan['resources']['rssGateGiB']*1024**2 for r in summary.values()))
    gates={};base=summary['uniform']
    for arm in ('fast1','fast2'):
        r=summary[arm];old=summary['prior'+arm[-1]]
        gates[arm]=dict(allIntegrity=all(integrity.values()) and read(out/'speed-review.json')['passed'],
            moreWork=r['completedSweeps']>old['completedSweeps'],
            beatsOldPrediction=r['hiddenBrier']<old['hiddenBrier'],
            allChainsComplete=r['minimumSweeps']>=1 and base['minimumSweeps']>=1,
            prediction=r['hiddenBrier']<=base['hiddenBrier']*plan['gates']['hiddenBrierRatio'],
            occupied=r['occupiedBrier']<=base['occupiedBrier'],empty=r['emptyBrier']<=base['emptyBrier'],
            king=r['kingBrier']<=base['kingBrier'],
            risk=r['riskBrier'] is not None and r['riskBrier']<=base['riskBrier'],
            dangerousCoverage=r['missedExposures']<=base['missedExposures'])
    return dict(passed=all(all(g.values()) for g in gates.values()),integrity=integrity,gates=gates,
        summary=summary,cases=cases,families=len({c['family'] for c in cases}),
        auditSeals={p.name:sha(p) for p in out.glob('audit-case-*.json')},
        playingStrength=False,defaultChanged=False,
        limitations=['Consumed development cases conditional on a complete archived reference.',
          '24 of40 late queries had no complete reference in the old study and are excluded explicitly.',
          'Three seconds excludes preexisting reference construction and resident model load.',
          'Finite chains may not converge; warm starts were sampled by old guidance arms.',
          'Old versus fast preserves target exactly; uniform comparisons also change target.',
          'Fast adds a second bounded4096-entry prefix cache; memory is measured.',
          'Immediate own-action risk is measured only in the White-to-act queries.',
          'No sequential-history append, zero-support recovery or playing integration.'])
