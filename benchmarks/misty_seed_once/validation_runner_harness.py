"""Test dispatch boundaries and replay persistence without running a bot."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_seed_once.validation import candidate_spec, validate_binding
from benchmarks.misty_seed_once.validation_study import review_contract
from benchmarks.misty_timing_validation.dispatch import STAGES, LIMITS, commands_for
from benchmarks.misty_timing_validation.runner_harness import persistence
from benchmarks.misty_validation.harness import rejected


def checks(spec):
    source = json.loads((ROOT/spec['sourceProtocol']).read_text())
    roster = json.loads((ROOT/spec['roster']).read_text())
    manifest = json.loads((ROOT/source['manifest']).read_text())
    remote = Path('/synthetic/fog-of-war')
    checks_count = 0
    for arm in source['arms']:
        plan = dict(status='registered', selectedArm=arm, sourceJob=source['id'], sourceProtocol=spec['sourceProtocol'],
            candidateManifest=str(Path(source['output'])/(arm+'-manifest.json')), manifest=source['manifest'],
            resources=deepcopy(source['resources']), hostAdmission=deepcopy(source['hostAdmission']),
            stageOrder=list(STAGES), confirmation=False, promotion=False,
            goalRule=dict(pointsPerOpponent=18, gamesPerOpponent=24, allOpponents=True),
            opponents={entry['id']: {stage+'SeedStart': 80000000+10000*i+100*j
                       for j, stage in enumerate(STAGES)} for i, entry in enumerate(roster['opponents'])},
            bots={entry['id']: deepcopy(entry) for entry in roster['opponents']}, **deepcopy(LIMITS))
        plan['bots']['candidate'] = candidate_spec(source, arm, remote, spec['sourceProtocol'])
        full = validate_binding(plan, source, roster, arm, remote)
        for stage, opponent, seed, color in full:
            paths = [Path('/synthetic/candidate-metrics'), Path('/synthetic/opponent-metrics')]
            commands, sides = commands_for(remote, plan, manifest, opponent, stage, seed, color, paths)
            candidate, other = (commands if color == 'white' else commands[::-1])
            assert candidate[2:2+len(plan['bots']['candidate']['flags'])] == plan['bots']['candidate']['flags']
            assert candidate.count('--seed-once') == candidate.count('--seed') == 1
            assert candidate[candidate.index('--correctness-arm')+1] == arm
            assert candidate[candidate.index('--seed')+1] == str(seed)
            assert other[other.index('--seed')+1] == str(seed+1000000)
            assert sides[color] == plan['bots']['candidate']
            other_color = 'white' if color == 'black' else 'black'
            assert sides[other_color] == plan['bots'][opponent]
            checks_count += 1
        review = dict(passed=True, terminalVerified=True, games=64, failures=0, selectedArm=arm,
                      sourceProtocolSha256='protocol', progressSha256='progress')
        harness = dict(passed=True, newGames=0, dispatchSourceSha256='runner')
        review_contract(plan, source, review, arm, 'protocol', 'progress', 'runner', harness)
        for field, value in [('passed', False), ('terminalVerified', False), ('games', 63), ('failures', 1),
                             ('selectedArm', None), ('sourceProtocolSha256', 'changed'), ('progressSha256', 'changed')]:
            bad = deepcopy(review)
            bad[field] = value
            rejected(lambda: review_contract(plan, source, bad, arm, 'protocol', 'progress', 'runner', harness))
        for field, value in [('passed', False), ('newGames', 1), ('dispatchSourceSha256', 'changed')]:
            bad = deepcopy(harness)
            bad[field] = value
            rejected(lambda: review_contract(plan, source, review, arm, 'protocol', 'progress', 'runner', bad))
        rejected(lambda: commands_for(remote, plan, manifest, 'adaptive', 'screen', -1, 'white', paths))
    return dict(passed=True, syntheticCommandCases=checks_count, terminalCorruptionsRejected=20,
                unregisteredCommandsRejected=2, newGames=0, candidateSelected=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--case')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.case:
        result = checks(plan) if args.case == 'contracts' else persistence(
            plan, next(item for item in plan['fixtures'] if item['id'] == args.case), ROOT/plan['output']/args.case)
        save(ROOT/plan['output']/args.case/'result.json', result)
        return
    with locked_job(args.plan) as job:
        results = []
        for case in ('contracts', *[item['id'] for item in plan['fixtures']]):
            folder = job.run(case, [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--case', case], 90)
            results.append(json.loads((folder/'result.json').read_text()))
        save(job.out/'gate.json', dict(passed=True, processes=len(results), newGames=0, strengthEvidence=False,
            commandCases=results[0]['syntheticCommandCases'], terminalCorruptionsRejected=20,
            unregisteredCommandsRejected=2, failedReplayCopiesPreserved=sum(x.get('failedReplayCopiesPreserved', 0) for x in results),
            dispatchSourceSha256=sha(ROOT/'benchmarks/misty_seed_once/validation_study.py'),
            candidateBound=False, dispatchAuthorized=False))


if __name__ == '__main__':
    main()
