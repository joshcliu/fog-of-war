"""User-requested 100 fresh games of the frozen auxiliary-recovery candidate.

This does not reclassify the failed 24-game screen. No rebuild, parameter
selection, automatic promotion, resume, seed replacement, or outcome stopping.
"""
from datetime import datetime, timezone
import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'benchmarks'), str(ROOT / 'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate, run_logged, save, sha
from run_depth_eval import audit_pair, verify_files
from run_coverage_value_study import aggregate, confirmation_passed
from modeled_belief_budget.audit import interval
from aux_recovery.audit import audit_metrics, work_summary
from run_aux_recovery_study import game_review

PLAN = ROOT / 'benchmarks/plans/sketch5-aux-recovery-100-2026-10-27.json'


def revalidated_lock(original, updates):
    """Explicit launcher-only provenance revision; never rewrites an old lock."""
    result = {'expectedFilesSha256': dict(original['expectedFilesSha256'])}
    for path, spec in updates.items():
        if path != 'scripts/remote_worker.py':
            raise ValueError('Only the independently reviewed launcher may change')
        if result['expectedFilesSha256'].get(path) != spec['previousSha256']:
            raise ValueError('Unexpected original launcher hash')
        if sha(ROOT/path) != spec['currentSha256']:
            raise ValueError('Unexpected current launcher hash')
        result['expectedFilesSha256'][path] = spec['currentSha256']
    return result


def paired_scores(games):
    pairs = {}
    for game in games:
        pairs.setdefault(game['seed'], []).append(game)
    if len(games) != 100 or len(pairs) != 50 or any(
        len(pair) != 2 or {g['color'] for g in pair} != {'black', 'white'}
        for pair in pairs.values()
    ):
        raise ValueError('Evaluation requires 50 distinct complete color pairs')
    return [sum(g['score'] for g in pairs[seed]) / 2 for seed in sorted(pairs)]


def main():
    global PLAN
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=PLAN)
    args = parser.parse_args()
    PLAN = args.plan if args.plan.is_absolute() else ROOT/args.plan
    plan = json.loads(PLAN.read_text())
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    prior = ROOT / plan['priorStudy']
    candidate = ROOT / plan['candidateRoot']
    incumbent = ROOT / plan['opponentRoot']
    progress = {
        'startedAt': datetime.now(timezone.utc).isoformat(), 'pid': os.getpid(),
        'status': 'waiting for compute slot', 'protocolSha256': sha(PLAN),
        'stages': {}, 'activeGame': None, 'promotion': False,
        'automationsResumed': False, 'authorization': plan['authorization'],
        'interpretation': plan['interpretation'],
    }

    def checkpoint(**values):
        progress.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot('User-requested 100-game auxiliary recovery evaluation') as fd:
            save(out / 'hardware.json', hardware_gate())
            deadline = time.monotonic() + plan['resources']['hardWallSeconds']
            verify_files({'expectedFilesSha256': plan['expectedFilesSha256']})
            original_lock = json.loads((prior / 'locked-artifacts.json').read_text())
            old_lock = revalidated_lock(original_lock, plan.get('infrastructureUpdates', {}))
            save(out/'infrastructure-review.json', plan.get('infrastructureUpdates', {}))
            baseline_lock = json.loads((incumbent.parent / 'locked-plan.json').read_text())
            verify_files(old_lock)
            verify_files(baseline_lock)
            old_progress = json.loads((prior / 'progress.json').read_text())
            preflight = json.loads((prior / 'preflight/summary.json').read_text())
            safety = old_progress['stages']['safety']
            if not preflight['passed'] or not safety['complete'] or not safety['clean']:
                raise ValueError('Frozen candidate has not passed engineering and safety')
            if old_progress['stages']['screen']['points'] != 13.5:
                raise ValueError('Prior-screen evidence unexpectedly changed')
            if plan['candidate']['maxWorlds'] != 4096:
                raise ValueError('This evaluation reuses only the unchanged 4096-root configuration')
            spec = plan['evaluation']
            lo, hi = spec['seedPairs']
            if hi - lo + 1 != 50 or spec['games'] != 100:
                raise ValueError('Wrong evaluation size')
            if sha(candidate / 'reference/assets/obscuro') != plan['candidate']['binarySha256']:
                raise ValueError('Candidate binary changed')

            files = [PLAN, Path(__file__), ROOT / 'tests/test_coverage_value_study.py',
                     ROOT / 'tests/test_aux_recovery_extended.py',
                     ROOT / 'tests/test_aux_recovery_revalidation.py']
            locked = {'expectedFilesSha256': dict(old_lock['expectedFilesSha256'])}
            locked['expectedFilesSha256'].update({str(p.relative_to(ROOT)): sha(p) for p in files})
            save(out / 'locked-artifacts.json', locked)

            def verify():
                verify_files(locked)
                verify_files(baseline_lock)

            def execute(command, folder, timeout):
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError('Study wall budget exhausted; preserve partial results')
                return run_logged(command, out / folder, 0, timeout=min(timeout, left), slot_fd=fd)

            checkpoint(status='verifying frozen candidate and statistical checks')
            check = execute([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                             '-p', 'test_coverage_value_study.py', '-v'], 'preflight/gate-tests', 180)
            if check['returncode']:
                raise ValueError('Statistical gate regression failed')
            check = execute([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                             '-p', 'test_aux_recovery_extended.py', '-v'], 'preflight/pair-tests', 180)
            if check['returncode']:
                raise ValueError('Extended evaluation pairing regression failed')
            check = execute([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                             '-p', 'test_aux_recovery_revalidation.py', '-v'], 'preflight/provenance-tests', 180)
            if check['returncode']:
                raise ValueError('Launcher-only provenance regression failed')
            verify()
            save(out / 'preflight/summary.json', {
                'passed': True, 'rebuild': False, 'newCandidateTestsNeeded': False,
                'inheritedEngineering': str(prior / 'preflight/summary.json'),
                'inheritedSafety': safety, 'priorScreenPassed': False,
                'explicitUserExtension': True, 'frozenCandidateVerified': True,
                'binarySha256': plan['candidate']['binarySha256'],
            })
            claim = ROOT / 'results/.aux-recovery-100-v1-data-claim.json'
            with claim.open('x') as handle:
                json.dump({'output': str(out), 'protocolSha256': sha(PLAN),
                           'seedPairs': spec['seedPairs']}, handle)
            reports, games, durations = [], [], []
            checkpoint(status='evaluation', candidateBinarySha256=plan['candidate']['binarySha256'])
            for seed in range(lo, hi + 1):
                for color in ('black', 'white'):
                    verify()
                    hardware_gate()
                    folder = f'matches/evaluation-{seed}-{color}'
                    checkpoint(activeGame={'seed': seed, 'color': color})
                    command = [sys.executable, '-u', ROOT / 'benchmarks/reference_match.py',
                        '--candidate', 'research', '--opponent', 'research',
                        '--candidate-root', candidate, '--baseline-root', incumbent,
                        '--pairs', '1', '--colors', color, '--seed', seed,
                        '--seconds', '1', '--worlds', '4096', '--opponent-worlds', '256',
                        '--capacity', '1000000', '--retained-worlds', '4096',
                        '--recovery-checkpoints', '0', '--base-time', spec['baseSeconds'],
                        '--increment', spec['incrementSeconds'], '--max-plies', spec['maxPlies'],
                        '--opponent-arg=--retained-worlds', '--opponent-arg=4096',
                        '--candidate-arg=--aux-recovery', '--candidate-arg=--budget-model',
                        '--candidate-arg=--model-particles', '--candidate-arg=4096',
                        '--candidate-arg=--model-cap', '--candidate-arg=0.25',
                        '--output', out / folder / 'game']
                    execution = execute(command, folder, spec['maxGameSeconds'])
                    # Parse and save completed losses/forfeits before stopping on
                    # an error exit; failed games are never silently discarded.
                    game_path = out / folder / 'game'
                    data = json.loads((game_path / 'summary.json').read_text())
                    game = data['games'][0]
                    if game['seed'] != seed or game['color'] != color:
                        raise ValueError('Game identity mismatch')
                    audit = audit_pair(game_path, spec['incrementSeconds'], 1)
                    save(out / folder / 'clock-audit.json', audit)
                    reports.append(audit)
                    games.append(game)
                    durations.append(execution['elapsedSeconds'])
                    total = aggregate(reports, 100)
                    total['work'] = work_summary(games)
                    progress['stages']['evaluation'] = total
                    checkpoint(activeGame=None,
                        estimatedRemainingSeconds=(100 - len(games)) * sum(durations) / len(durations))
                    save(out / 'evaluation-summary.json', {'results': total, 'paired95': None,
                         'passesCriterion': None, 'partial': True, 'promotion': False})
                    verify()
                    if execution['returncode'] or not total['clean']:
                        raise ValueError('Process/forfeit/clock failure; all outcomes preserved')
                    audit_metrics(game['metrics'])
                    print('evaluation', seed, color, len(games), '/100 points', total['points'], flush=True)

            scores = paired_scores(games)
            ci = interval(scores, spec['bootstrapSeed']) if len(set(scores)) > 1 else None
            passed = confirmation_passed(total, ci)
            save(out / 'evaluation-summary.json', {
                'results': total, 'paired95': ci, 'pairScores': scores,
                'passesCriterion': passed, 'partial': False, 'priorScreenPassed': False,
                'explicitUserExtension': True, 'promotion': False,
                'interpretation': plan['interpretation'],
                'next': 'Independent replication and other-opponent checks required before any promotion.'
                        if passed else 'No promotion. Preserve negative result; no seed rerolls.',
            })
            game_review(out, games, 'evaluation')
            verify()
            checkpoint(status='complete; evaluation criterion passed; replication required' if passed
                       else 'complete; evaluation criterion failed', estimatedRemainingSeconds=0)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
