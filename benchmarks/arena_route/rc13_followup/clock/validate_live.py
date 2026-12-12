"""Check the frozen simulator on the clock arms' own observed game paths."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics
import sys

import simulator


def validate(calibration, records):
    frozen = json.loads(calibration.read_text())['phasesEfficiency']
    games, excluded = simulator.read([records])
    grouped = defaultdict(list)
    for key, moves, failure in games:
        study, arm, pair, color = key
        if study != 'clock-phase-h2h' or arm not in ('T2', 'T3'):
            raise ValueError(key)
        if failure:
            excluded[str(key)] = str(failure)
            continue
        estimate = simulator.grade(simulator.POLICIES[arm], key, moves, frozen)
        if len(estimate['moveSeconds']) != len(moves):
            raise ValueError(('simulated clock expired', key))
        absolute_phase_error = defaultdict(list)
        for move, prediction in zip(moves, estimate['moveSeconds']):
            absolute_phase_error[move['phase']].append(abs(prediction - move['total']))
        grouped[arm].append(dict(pair=pair, color=color, turns=len(moves), actual=estimate['actual'],
            predicted=estimate['final'], delta=estimate['delta'], meanTrajectoryError=estimate['trajectoryMAE'],
            absolutePhaseError={phase:[sum(values),len(values)] for phase,values in absolute_phase_error.items()}))
    summary = {}
    for arm, rows in grouped.items():
        errors = [r['delta'] for r in rows]
        by_phase = defaultdict(list)
        for r in rows:
            for phase, pair in r['absolutePhaseError'].items():
                by_phase[phase].append(pair)
        summary[arm] = dict(games=len(rows), medianActual=statistics.median(r['actual'] for r in rows),
            medianPredicted=statistics.median(r['predicted'] for r in rows),
            medianError=statistics.median(errors), meanAbsoluteFinalError=statistics.mean(map(abs,errors)),
            phaseMeanAbsoluteSeconds={stage:sum(x for x,_ in values)/sum(n for _,n in values)
                                      for stage,values in by_phase.items()})
    return dict(summary=summary, excluded=excluded, games=grouped,
                hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (calibration,records)})


if __name__ == '__main__':
    print(json.dumps(validate(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
