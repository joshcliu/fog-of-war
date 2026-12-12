"""Replay a fixed half-second clock increase on archived private RC13 and RC12 paths."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import simulator


def project(archive, stress, fit):
    efficiency = json.loads(fit.read_text())['phasesEfficiency']
    policies = {'stock': simulator.POLICIES['stock'], 'plus': (8.5, 8.5, 0, 20, 20)}
    games, excluded = simulator.read([archive, stress])
    panels = defaultdict(list)
    for key, moves, failure in games:
        if failure is not None:
            raise ValueError(('Archived infrastructure or player failure', key, failure))
        panel = key[0]
        if panel == 'attack-confirm-v10' and key[2] < 60:
            continue
        outcomes = {arm: simulator.grade(policy, key, moves, efficiency) for arm, policy in policies.items()}
        panels[panel].append((key, outcomes))
    result = {}
    for panel, samples in panels.items():
        common = defaultdict(list)
        for _, arms in samples:
            for turn, (a,b) in enumerate(zip(arms['stock']['moveSeconds'], arms['plus']['moveSeconds']),1):
                common[simulator.phase(turn)].append(b-a)
        report = {}
        for arm in policies:
            records = [(key, a[arm]) for key, a in samples]
            report[arm] = dict(medianFinal=median(r['final'] for _,r in records),
                minimumBeforeIncrement=min(r['lowestBeforeIncrement'] for _,r in records),
                flags=[key for key,r in records if r['timeLoss']])
        result[panel] = dict(games=len(samples), arms=report,
            changeSeconds={phase:mean(values) for phase,values in common.items()})
    return dict(inputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (archive,stress,fit)},
                excluded=excluded, panels=result)


if __name__ == '__main__':
    dest,archive,stress,fit=map(Path,sys.argv[1:])
    study=project(archive,stress,fit)
    with dest.open('x') as output:
        json.dump(study,output,indent=2,allow_nan=False)
