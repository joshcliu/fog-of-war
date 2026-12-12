"""Stress a time-budget rule using past completed own turns and frozen cost traces."""
from collections import deque
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import sys

import simulator


def replay(moves, settings, efficiency, guard):
    early, cap, cutoff, reserve, share = settings
    history = deque(maxlen=5)
    bank = minimum = 180.
    middle = []
    active_turns = 0
    for m in moves:
        extra = 20*max(0., median(history)-1.) if guard and len(history)==5 else 0.
        overhead = m['total'] - m['refine']
        spent = m['total']
        if m['hadSearch']:
            original = simulator.budget(settings,m['n'],bank,m['belief'],m['setup'])
            new = (early,cap,cutoff,reserve+extra,share)
            budget = simulator.budget(new,m['n'],bank,m['belief'],m['setup'])
            spent = overhead + efficiency[m['phase']]*budget
            active_turns += budget < original-1e-8
        if 11<=m['n']<=30:
            middle.append(spent)
        bank -= spent
        minimum = min(minimum,bank)
        if bank<=0:
            break
        bank += 2.
        history.append(overhead)
    return dict(minimum=minimum, flag=minimum<=0, activeTurns=active_turns, middle=mean(middle) if middle else None)


def main(paths, calibration):
    efficiency=json.loads(calibration.read_text())['phasesEfficiency']
    outcomes={}
    for path in paths:
        games,quarantine=simulator.read([path])
        for policy in ('T2','T3'):
            records=[]
            for key,moves,failed in games:
                if failed:
                    raise ValueError(('failed archived game',key))
                base=replay(moves,simulator.POLICIES[policy],efficiency,False)
                candidate=replay(moves,simulator.POLICIES[policy],efficiency,True)
                records.append(dict(key=key,baseline=base,guard=candidate))
            ordinary=[r for r in records if r['baseline']['minimum']>20 and r['baseline']['middle'] is not None]
            deltas=[r['guard']['middle']-r['baseline']['middle'] for r in ordinary]
            result=dict(games=len(records),quarantine=quarantine,changedGames=sum(r['guard']['activeTurns']>0 for r in records),
                        baselineFlags=[r['key'] for r in records if r['baseline']['flag']],
                        prevented=[r['key'] for r in records if r['baseline']['flag'] and not r['guard']['flag']],
                        newFlags=[r['key'] for r in records if r['guard']['flag'] and not r['baseline']['flag']],
                        guardFlags=[r['key'] for r in records if r['guard']['flag']],
                        ordinaryGames=len(ordinary),medianMiddleDelta=median(deltas),records=records)
            outcomes[path.name,policy]=result
    passed=all(not x['guardFlags'] and x['medianMiddleDelta']>=-.25 for x in outcomes.values())
    return dict(advance=passed, arms={k+'/'+p:v for (k,p),v in outcomes.items()},
                hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [*paths,calibration]})


if __name__=='__main__':
    print(json.dumps(main([Path(x) for x in sys.argv[2:]],Path(sys.argv[1])),separators=(',',':')))
