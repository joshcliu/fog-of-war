"""Compare sustainable refinement budgets on fixed private game trajectories."""
from collections import defaultdict, deque
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

from simulator import POLICIES, budget, read


def replay(moves, policy, efficiency, treatment):
    bank = 180.
    lowest = bank
    residuals = deque(maxlen=5)
    cut = 0
    subsecond = 0
    mid = []
    for m in moves:
        charged = m['total']
        elapsed = 0.
        if m['hadSearch']:
            allowance = budget(policy, m['n'], bank, m['belief'], m['setup'])
            ordinary = allowance
            if treatment:
                raw = 2. + (bank-12.)/40. - m['belief'] - m['setup']
                raw -= median(residuals) if residuals else 0.
                allowance = min(ordinary, max(.1, raw))
            cut += allowance < ordinary - 1e-9
            subsecond += allowance < .999 and allowance < ordinary - 1e-9
            elapsed = allowance * efficiency[m['phase']]
            charged = m['total'] - m['refine'] + elapsed
        if 11 <= m['n'] <= 45:
            mid.append(elapsed)
        if charged < 0:
            raise ValueError('Invalid measured turn')
        bank -= charged
        lowest = min(lowest, bank)
        if bank <= 0:
            break
        bank += 2.
        residuals.append(max(0., m['total'] - m['belief'] - m['setup'] - m['refine']))
    return dict(lowest=lowest, final=bank, flag=lowest<=0, cut=cut, shortenedBelowSecond=subsecond, mid=mid)


def run(calibration, paths):
    efficiency = json.loads(calibration.read_text())['phasesEfficiency']
    games, exclusions = read(paths)
    groups = defaultdict(list)
    for (study, arm, pair, color), moves, failed in games:
        if failed:
            raise ValueError('Unexpected failed source game')
        panel = study.rsplit('-', 1)[-1] if arm == 'A3' else 'packaged RC12'
        for name in ('T2','T3'):
            base, changed = [replay(moves, POLICIES[name], efficiency, setting) for setting in (False, True)]
            count = min(len(base['mid']), len(changed['mid']))
            for side in (base, changed):
                side['middleRefinement'] = sum(side.pop('mid')[:count])
            groups[name,panel].append(dict(opening=[study,arm,pair,color],baseline=base,guard=changed))
    summary = {}
    for name in ('T2','T3'):
        panels = {}
        for (setting,panel), records in groups.items():
            if setting != name:
                continue
            def total(key, metric):
                return sum(r[key][metric] for r in records)
            worst = min(records, key=lambda r:r['guard']['lowest'])
            panels[panel] = dict(games=len(records), baseFlags=total('baseline','flag'), flags=total('guard','flag'),
                baselineMinimum=min(r['baseline']['lowest'] for r in records), minimum=worst['guard']['lowest'],
                worst=worst['opening'], below10=sum(r['guard']['lowest']<10 for r in records),
                shorter=total('guard','cut'), shortenedBelowSecond=total('guard','shortenedBelowSecond'),
                midRetention=total('guard','middleRefinement')/total('baseline','middleRefinement'))
        if sum(r['games'] for r in panels.values()) != 589 or len(panels)!=4:
            raise ValueError('Incomplete panels')
        summary[name]=dict(panels=panels, passed=all(r['minimum']>=10 and (k=='packaged RC12' or r['midRetention']>=.9)
                                                     for k,r in panels.items()))
    return dict(summary=summary,exclusions=exclusions,
                inputs={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in [calibration,*paths]},
                games={k+'/'+p:records for (k,p),records in groups.items()})


if __name__ == '__main__':
    calibration, first, second, target = map(Path,sys.argv[1:])
    results=run(calibration,[first,second])
    with target.open('xb') as f:
        f.write(gzip.compress(json.dumps(results,separators=(',',':')).encode(),mtime=0))
    for name,r in results['summary'].items():
        print(name,r['passed'],[(key,z['games'],z['baseFlags'],z['flags'],z['below10'],round(z['minimum'],2),
                                  round(z['midRetention'],3),z['shortenedBelowSecond']) for key,z in r['panels'].items()])
