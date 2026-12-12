"""Post-seal replay, timing and predictive development audit; no playing claims."""
from collections import Counter
import math
from pathlib import Path
import statistics

import chess
from benchmarks.submission_composition.study import read, save, sha, ROOT
from benchmarks.particle_gibbs.qualify import audit


def placement(fen):
    board = chess.Board(fen)
    return ''.join(board.piece_at(i).symbol() if board.piece_at(i) else '-' for i in range(64))


def old_record(item):
    return dict(actions=item['actions'], fen=item['fen'], pathId=item['pathId'],
        logTarget=item['logTarget'], whiteViews=item['white']['observations'],
        blackViews=item['black']['observations'])


def scores(weighted, private, truth):
    assert abs(math.fsum(w for _,w in weighted)-1) < 1e-8
    boards = [(placement(h['fen']), w) for h,w in weighted]
    hidden = [i for i,v in enumerate(private['observations'][-1]) if v=='?']
    def loss(square):
        mass = Counter()
        for board,w in boards: mass[board[square]] += w
        return math.fsum(v*v for v in mass.values()) - 2*mass[truth[square]] + 1
    def average(squares):
        return statistics.mean(loss(i) for i in squares) if squares else None
    king = 'k' if private['side']=='white' else 'K'
    mass = Counter()
    for board,w in boards:
        assert board.count(king)==1
        mass[board.index(king)] += w
    return dict(hiddenBrier=average(hidden),
        occupiedBrier=average([i for i in hidden if truth[i]!='-']),
        emptyBrier=average([i for i in hidden if truth[i]=='-']),
        kingBrier=math.fsum(v*v for v in mass.values())-2*mass[truth.index(king)]+1,
        actualPlacementMass=math.fsum(w for board,w in boards if board==truth),
        uniquePlacements=len({board for board,w in boards}),
        uniqueHistories=len({h['pathId'] for h,w in weighted}))


def audit_case(plan, case):
    out=ROOT/plan['output']; spec=plan['cases'][case]
    sealed=read(out/'sealed.json')
    assert all(sha(out/name)==digest for name,digest in sealed.items())
    private=read(ROOT/spec['query'])
    original=read(ROOT/spec['source'])['histories']
    initial=old_record(next(h for h in original if h['pathId']==spec['referencePathId']))
    assert initial['actions']==spec['referenceActions']
    audit(private, initial)
    # Referee information is read only after every private output has been sealed.
    frames=read(ROOT/spec['replay'])['frames']
    ply=len(private['observations'])-1
    frame=next(f for f in frames if f['ply']==ply)
    assert frame[private['side']]==private['observations'][-1]
    truth=frame['board']; arms={}
    for arm in ('pg','pgas'):
        weighted=[]; counts=[]; early=False; clocks=[]; max_atomic=[]; rss=[]; changed=0
        for chain in range(plan['chains']):
            row=read(out/f'chain-{case:02}-{arm}-{chain}.json')
            assert (row['case'],row['arm'],row['chain'])==(case,arm,chain)
            assert row['seed']==plan['sampleSeed']+case*100000+chain*10000
            assert row['initializedFrom']==spec['referencePathId']
            assert len(row['samples'])==len(row['sweeps'])
            assert all(s['complete'] for s in row['sweeps'])
            assert row['pending'] is None or not row['pending']['complete']
            for sample in row['samples']: audit(private,sample)
            samples=row['samples'] or [initial]
            weighted.extend((h,1/plan['chains']/len(samples)) for h in samples)
            early |= any(h['actions'][:ply//2]!=initial['actions'][:ply//2] for h in row['samples'])
            stats=row['sweeps']+([row['pending']] if row['pending'] else [])
            changed+=sum(s['changedAncestry'] for s in stats)
            max_atomic.append(max(s['maximumAtomicSeconds'] for s in stats))
            counts.append(len(row['samples']));clocks.append(row['seconds']);rss.append(row['peakRssKiB'])
            assert row['cacheSize']<=plan['cacheCapacity']
        arms[arm]=dict(**scores(weighted,private,truth),sweeps=counts,seconds=clocks,
            maxAtomicSeconds=max(max_atomic),peakRssKiB=max(rss),changedAncestry=changed,
            changedEarlyHistory=early, auditedOutputs=sum(counts))
    total=math.fsum(h['weight'] for h in original)
    row=dict(case=case,id=spec['id'],ply=ply,arms=arms,integrityPassed=True,
        initial=scores([(initial,1.)],private,truth),
        archivedPopulation=scores([(old_record(h),h['weight']/total) for h in original],private,truth))
    save(out/f'audit-case-{case:02}.json',row)


def review(plan,out):
    cases=[read(out/f'audit-case-{i:02}.json') for i in range(len(plan['cases']))]
    assert all(c['integrityPassed'] for c in cases)
    summary={}
    for arm in ('pg','pgas'):
        rows=[c['arms'][arm] for c in cases]
        summary[arm]={k:statistics.mean(r[k] for r in rows if r[k] is not None)
            for k in ('hiddenBrier','occupiedBrier','emptyBrier','kingBrier',
                      'actualPlacementMass','uniquePlacements','uniqueHistories')}
        summary[arm].update(completedSweeps=sum(sum(r['sweeps']) for r in rows),
            minimumSweeps=min(min(r['sweeps']) for r in rows),
            earlyChangedCases=sum(r['changedEarlyHistory'] for r in rows),
            changedAncestry=sum(r['changedAncestry'] for r in rows),
            maximumSeconds=max(max(r['seconds']) for r in rows),
            maximumAtomicSeconds=max(r['maxAtomicSeconds'] for r in rows),
            peakRssKiB=max(r['peakRssKiB'] for r in rows))
    initial=statistics.mean(c['initial']['hiddenBrier'] for c in cases)
    pg,as_=summary['pg'],summary['pgas']
    gates=dict(integrity=True,
        clocks=all(a['maximumSeconds']<=plan['seconds']+plan['clockTolerance'] and
                   a['maximumAtomicSeconds']<=plan['atomicLimitSeconds'] for a in summary.values()),
        memory=all(a['peakRssKiB']<plan['resources']['rssGateGiB']*1024**2 for a in summary.values()),
        completed=all(a['minimumSweeps']>=1 for a in summary.values()),
        earlyDiversity=as_['earlyChangedCases']>=plan['gates']['minimumEarlyChangedCases'],
        endpointDiversity=as_['uniquePlacements']>=pg['uniquePlacements']*plan['gates']['endpointRatio'],
        prediction=as_['hiddenBrier']<=pg['hiddenBrier'],
        initialGain=as_['hiddenBrier']<=initial*plan['gates']['initialBrierRatio'])
    seals={p.name:sha(p) for p in out.glob('audit-case-*.json')}
    return dict(passed=all(gates.values()),gates=gates,summary=summary,
        initialHiddenBrier=initial,
        archivedPopulationHiddenBrier=statistics.mean(c['archivedPopulation']['hiddenBrier'] for c in cases),
        cases=cases,auditSeals=seals,playingStrength=False,defaultChanged=False,
        limitations=['Consumed development histories conditional on an existing valid reference.',
          'Finite correlated Markov chains from approximate starting histories; no convergence claim.',
          'Uniform legal opponent prior, not learned plausibility.',
          'Stops between completed sweeps can introduce state-dependent timing bias.',
          'Only plies16/24; no inference about late-game recovery from an empty belief.',
          'No bot integration, matches or automatic promotion.'])
