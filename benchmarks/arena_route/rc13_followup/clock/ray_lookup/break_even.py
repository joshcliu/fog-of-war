"""How much non-engine belief time would have to disappear to protect a fixed clock margin?"""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import simulator


def lowest(moves, schedule, efficiency, saved):
    bank = minimum = 180.
    for m in moves:
        avoidable = max(0., m['belief'] - max(0.,m['engineDelta']))
        reduction = saved * avoidable
        spend = m['total'] - reduction
        if m['hadSearch']:
            budget = simulator.budget(schedule,m['n'],bank,m['belief']-reduction,m['setup'])
            spend += budget*efficiency[m['phase']] - m['refine']
        if spend < 0:
            raise ValueError('Negative simulated elapsed time')
        bank -= spend
        minimum = min(minimum,bank)
        if bank <= 0:
            break
        bank += 2
    return minimum


def main(model, base, stress):
    efficiency = json.loads(model.read_text())['phasesEfficiency']
    # When the safety cap binds search can consume at most half the added bank.
    # With this condition, saved belief time cannot reduce the next bank.
    if not all(0 < value < 2 for value in efficiency.values()):
        raise ValueError('Cannot assume a monotone clock response')
    games, excluded = simulator.read([base,stress])
    panels = {'RC12-v10':[r for r in games if r[0][0]=='rc12-v10']}
    for opponent in ('v10','v9','v8'):
        panels['A3-'+opponent] = [r for r in games if r[0][:2]==('attack-confirm-'+opponent,'A3')]
    if [len(s) for s in panels.values()] != [190,200,100,99]:
        raise ValueError('Panel mismatch')
    out = {}
    for name, group in panels.items():
        out[name] = {}
        for policy in ('T2','T3'):
            schedule = simulator.POLICIES[policy]
            short = []
            for key,moves,failure in group:
                if failure:
                    raise ValueError(key)
                observed = lowest(moves,schedule,efficiency,0.)
                original = simulator.grade(schedule,key,moves,efficiency)['lowestBeforeIncrement']
                if abs(original-observed)>1e-6:
                    raise ValueError(('Baseline mismatch',key))
                if observed>=5:
                    continue
                threshold = None
                if lowest(moves,schedule,efficiency,1.)>=5:
                    lo,hi = 0.,1.
                    for _ in range(30):
                        mid = (lo+hi)/2
                        if lowest(moves,schedule,efficiency,mid)>=5:
                            hi = mid
                        else:
                            lo = mid
                    threshold = hi
                short.append(dict(key=key,initialMinimum=observed,neededFraction=threshold,
                                  floorAt10pct=lowest(moves,schedule,efficiency,.1)))
            out[name][policy] = dict(games=len(group), belowFive=short)
    return dict(arms=out,excluded=excluded,sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                                 for p in (model,base,stress)})


if __name__=='__main__':
    dest, *sources = map(Path,sys.argv[1:])
    result = main(*sources)
    with dest.open('x') as f:
        json.dump(result,f,indent=2,allow_nan=False)
    for name,arms in result['arms'].items():
        for policy,r in arms.items():
            print(name,policy,len(r['belowFive']),[x['neededFraction'] for x in r['belowFive']])
