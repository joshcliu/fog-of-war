"""Optimistic fixed-history bound when the low-bank update skips engine weighting."""
import hashlib
import json
from pathlib import Path
import sys

import simulator


def replay(moves, settings, efficiency):
    bank = minimum = 180.
    saved = 0.
    affected = 0
    for m in moves:
        credit = min(m['engineDelta'],m['belief']) if bank<30 else 0.
        if not 0 <= credit <= m['total']:
            raise ValueError(('inconsistent timing',m['n'],credit))
        saved += credit
        affected += credit>0
        spent = m['total']-credit
        if m['hadSearch']:
            allowance = simulator.budget(settings,m['n'],bank,m['belief']-credit,m['setup'])
            spent += allowance*efficiency[m['phase']]-m['refine']
        if spent<0:
            raise ValueError(('negative projected turn',m['n']))
        bank -= spent
        minimum = min(minimum,bank)
        if bank<=0:
            break
        bank += 2.
    return dict(flag=minimum<=0,minimum=minimum,creditedSeconds=saved,affected=affected)


def main(paths, calibration):
    efficiency=json.loads(calibration.read_text())['phasesEfficiency']
    arms={}
    for path in paths:
        games,bad=simulator.read([path])
        for arm in ('T2','T3'):
            records=[]
            for key,moves,failure in games:
                if failure:
                    raise ValueError(('failed input',key))
                settings=simulator.POLICIES[arm]
                base=simulator.grade(settings,key,moves,efficiency)
                r=replay(moves,settings,efficiency)
                records.append(dict(key=key,baselineMinimum=base['lowestBeforeIncrement'],**r))
            arms[path.name+'/'+arm]=dict(games=len(games),quarantine=bad,records=records,
                changed=sum(r['affected']>0 for r in records),
                rescued=[r['key'] for r in records if r['baselineMinimum']<=0 and not r['flag']],
                stillFlag=[r['key'] for r in records if r['baselineMinimum']<=0 and r['flag']],
                introduced=[r['key'] for r in records if r['baselineMinimum']>0 and r['flag']])
    return dict(advance=all(not r['stillFlag'] and not r['introduced'] for r in arms.values()),
                arms=arms, hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [*paths, calibration]})


if __name__=='__main__':
    print(json.dumps(main([Path(x) for x in sys.argv[2:]],Path(sys.argv[1])),separators=(',',':')))
