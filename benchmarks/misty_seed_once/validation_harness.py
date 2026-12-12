"""Non-playing tests of repair selection and five-opponent identity binding."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_seed_once.validation import (
    candidate_spec, diagnostic_labels, select_completed, source_schedule, validate_binding,
)
from benchmarks.misty_timing_validation.dispatch import STAGES, LIMITS


def reject(call):
    try:
        call()
    except (AssertionError, KeyError, ValueError):
        return
    raise AssertionError('Invalid cohort or binding accepted')


def fixture(source, scores):
    records = {}
    for arm, phase, seed, color in source_schedule(source):
        rows = records.setdefault(arm+'-'+phase, [])
        target = scores[arm] if phase == 'screen' else 2
        index = len(rows)
        score = 1. if index < int(target) else .5 if index == int(target) and target % 1 else 0.
        rows.append(dict(seed=seed, color=color, opponent='parent', failure=None, score=score,
            result='1/2-1/2' if score == .5 else ('1-0' if (score == 1) == (color == 'white') else '0-1')))
    stages = {group: dict(games=len(rows), expectedGames=len(rows), points=sum(g['score'] for g in rows),
                         wins=sum(g['score'] == 1 for g in rows), draws=sum(g['score'] == .5 for g in rows),
                         losses=sum(g['score'] == 0 for g in rows), failures=0, partial=False)
              for group, rows in records.items()}
    eligible = [a for a in source['arms'] if scores[a] >= 15]
    selected = max(eligible, key=lambda a: (scores[a], a == 'combined')) if eligible else None
    labels = diagnostic_labels(source) + [f'{a}-{p}-{s}-{c}' for a, p, s, c in source_schedule(source)]
    progress = dict(status='completed; no automatic promotion or confirmation', active=None, pending=None,
        stages=stages, eligible=eligible, selected=selected,
        attempts=[dict(id=name, status='completed', returncode=0) for name in labels])
    return progress, records


def run(spec):
    source = json.loads((ROOT/spec['sourceProtocol']).read_text())
    roster = json.loads((ROOT/spec['roster']).read_text())
    # All numeric values below belong only to synthetic in-memory fixtures.
    # They allocate no real games or random streams.
    source = deepcopy(source)
    source.update(nativeSeed=101, contractSeed=201, oracleSeed=301, partitionSeed=401,
                  startupSeed=501, privateSeed=601)
    source['arms']['seed'].update(safetySeed=1001, screenSeed=2001)
    source['arms']['combined'].update(safetySeed=3001, screenSeed=4001)
    selected_cases = []
    for seed_points, combined_points, expected in (
        (15., 14.5, 'seed'), (15., 15., 'combined'), (18.5, 19., 'combined'),
        (14.5, 13., None), (18., 17., 'seed'),
    ):
        progress, records = fixture(source, dict(seed=seed_points, combined=combined_points))
        assert select_completed(source, progress, records) == expected
        selected_cases.append(dict(seedPoints=seed_points, combinedPoints=combined_points, selected=expected))
    base_progress, base_records = progress, records
    rejected_cohorts = []
    for mutation in ('partial', 'failed-attempt', 'missing-diagnostic', 'extra-attempt', 'foreign-seed',
                     'duplicate-game', 'forfeit', 'false-result', 'inflated-total', 'wrong-selection'):
        p, records = deepcopy(base_progress), deepcopy(base_records)
        if mutation == 'partial': p['status'] = 'running'
        elif mutation == 'failed-attempt': p['attempts'][-1]['returncode'] = 1
        elif mutation == 'missing-diagnostic': p['attempts'].pop(0)
        elif mutation == 'extra-attempt': p['attempts'].append(deepcopy(p['attempts'][-1]))
        elif mutation == 'foreign-seed': records['seed-screen'][0]['seed'] = -1
        elif mutation == 'duplicate-game': records['combined-screen'][1] = deepcopy(records['combined-screen'][0])
        elif mutation == 'forfeit': records['seed-screen'][0]['failure'] = 'white'
        elif mutation == 'false-result': records['seed-screen'][0]['result'] = '0-1'
        elif mutation == 'inflated-total': p['stages']['seed-screen']['points'] += .5
        else: p['selected'] = 'combined'
        reject(lambda: select_completed(source, p, records))
        rejected_cohorts.append(mutation)
    remote = '/synthetic/fog-of-war'
    plan = dict(status='registered', selectedArm='seed', sourceProtocol=spec['sourceProtocol'],
        candidateManifest=str(Path(source['output'])/'seed-manifest.json'), manifest=source['manifest'],
        resources=deepcopy(source['resources']), hostAdmission=deepcopy(source['hostAdmission']),
        stageOrder=list(STAGES), confirmation=False, promotion=False,
        goalRule=dict(pointsPerOpponent=18, gamesPerOpponent=24, allOpponents=True),
        opponents={entry['id']: {stage+'SeedStart': 70000000+10000*i+100*j
                   for j, stage in enumerate(STAGES)} for i, entry in enumerate(roster['opponents'])},
        bots={entry['id']: deepcopy(entry) for entry in roster['opponents']},
        **deepcopy(LIMITS))
    plan['bots']['candidate'] = candidate_spec(source, 'seed', remote, spec['sourceProtocol'])
    full = validate_binding(plan, source, roster, 'seed', remote)
    assert len(full) == 140 and len([g for g in full if g[0] == 'screen']) == 120
    rejected_bindings = []
    for mutation in ('feature', 'arm', 'native-manifest', 'missing-opponent', 'opponent-flags',
                     'clock', 'resources', 'old-seed', 'duplicate-seed', 'weakened-goal', 'confirmation'):
        p = deepcopy(plan)
        if mutation == 'feature': p['bots']['candidate']['flags'].remove('--seed-once')
        elif mutation == 'arm': p['selectedArm'] = 'combined'
        elif mutation == 'native-manifest': p['candidateManifest'] = str(Path(source['output'])/'combined-manifest.json')
        elif mutation == 'missing-opponent': p['opponents'].pop('misty-idle')
        elif mutation == 'opponent-flags': p['bots']['adaptive']['flags'].append('--aux-recovery')
        elif mutation == 'clock': p['screen']['base'] = 360
        elif mutation == 'resources': p['resources']['physicalCPUs'] = 4
        elif mutation == 'old-seed': p['opponents']['adaptive']['screenSeedStart'] = 2001
        elif mutation == 'duplicate-seed': p['opponents']['auxiliary'] = deepcopy(p['opponents']['adaptive'])
        elif mutation == 'weakened-goal': p['goalRule']['pointsPerOpponent'] = 15
        else: p['confirmation'] = True
        reject(lambda: validate_binding(p, source, roster, 'seed', remote))
        rejected_bindings.append(mutation)
    return dict(passed=True, syntheticOnly=True, newGames=0, dispatchAllowed=False,
                selectedCases=selected_cases, rejectedCohorts=rejected_cohorts,
                rejectedBindings=rejected_bindings, scheduledSyntheticGames=len(full),
                syntheticStrengthGames=120, opponents=5, strengthEvidence=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    spec = json.loads(args.plan.read_text())
    out = ROOT/spec['output']
    out.mkdir(parents=True, exist_ok=False)
    with compute_slot(spec['id']):
        for name, digest in spec['hashes'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest
        (out/'protocol.json').write_text(json.dumps(spec, indent=2)+'\n')
        result = run(spec)
        (out/'gate.json').write_text(json.dumps(result, indent=2)+'\n')
        print(json.dumps(result))


if __name__ == '__main__':
    main()
