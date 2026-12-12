"""Audit clocks, decision sources and the guard status of all completed match offers."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

from benchmarks.v7_king_offers import private_support as private

study = private.study
read = private.replay_review.read


def run():
    result=read(study.OUT/'result.json')
    frozen=read(study.OUT/'frozen.json')
    plan=read(study.PLAN)
    blocks=len(plan['seeds'])
    replays=read(study.OUT/f'offer-replay-review-blocks-{blocks}.json')
    guards=read(study.OUT/f'private-offer-support-blocks-{blocks}.json')
    assert frozen['plan']==replays['protocol']==study.native.digest(study.PLAN)
    assert guards['replays']==study.native.digest(study.OUT/f'offer-replay-review-blocks-{blocks}.json')
    arms={}
    for arm in ('ordinary','specialist'):
        games=[g for g in replays['games'] if g['arm']==arm]
        assert sum(g['points'] for g in games)==result['arms'][arm]['points']
        sources, statuses, endings=Counter(),Counter(),Counter()
        costs, clocks=[],[]
        for g in games:
            f=study.OUT/f"{g['seed']}-{g['seat']}-{arm}"/'game.json.gz'
            assert study.native.digest(f)==g['replay']
            with gzip.open(f,'rt') as handle:
                played=json.load(handle)
            side=int(g['seat']=='black')
            clocks.append(played['endClocks'][side])
            endings[g['outcome']['reason']]+=1
            for t in played['trace']:
                if t['side']!=g['seat']:
                    continue
                sources[t['decisionSource']]+=1
                if 'offerStatus' in t:
                    statuses[t['offerStatus']]+=1
                    if 'offerSeconds' in t:
                        costs.append(t['offerSeconds'])
        arms[arm]=dict(sources=sources,statuses=statuses,terminations=endings,
                       medianEndClock=median(clocks),minimumEndClock=min(clocks))
        if costs:
            costs.sort()
            arms[arm].update(timedPasses=len(costs),medianIncrementalSeconds=median(costs),
                             p95IncrementalSeconds=costs[(len(costs)*95-1)//100],maxIncrementalSeconds=max(costs))
    offers=Counter((r['guarded'],r['response']) for r in guards['rows'] if r['offer'])
    takes=[r for r in guards['rows'] if r['response']=='king take']
    fields=dict(switches=replays['switches'],opportunities=replays['offeringPairs'],
                groups=[dict(guarded=g,response=s,count=n) for (g,s),n in sorted(offers.items())],
                kingTakes=len(takes),kingTakesPrivatelyImpossibleToGuard=sum(r['support']=='impossible' for r in takes),
                switchesWithNoPublishedMass=replays['chosenOutsideNativeStrategy'])
    study.native.write(study.OUT/'terminal-audit.json',dict(analysis=study.native.digest(Path(__file__)),
        originalResult=study.native.digest(study.OUT/'result.json'),replayAudit=guards['replays'],
        supportAudit=study.native.digest(study.OUT/f'private-offer-support-blocks-{blocks}.json'),
        clocksAndDecisions=arms,changedMoves=fields))


if __name__=='__main__':
    run()
