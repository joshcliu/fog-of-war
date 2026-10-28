"""24 fresh games of the already validated 4096 + recovery + anytime + adaptive timing candidate.

No rebuild, automatic confirmation, resumption, replacement seeds or promotion.
Run once on Sketch5 through remote_compute --managed-lock.
"""
from datetime import datetime, timezone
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
from run_coverage_value_study import aggregate, screen_passed
from modeled_belief_budget.audit import interval
from adaptive_search_time.audit import audit_metrics, work_summary as inherited_work_summary
from modeled_belief_budget.audit import quantile
from run_aux_recovery_study import game_review

PLAN = ROOT / 'benchmarks/plans/sketch5-adaptive-time-screen-2026-10-27.json'


def paired_scores(games, seed_pairs):
    lo, hi = seed_pairs
    pairs = {}
    for game in games:
        if game['score'] not in (0, .5, 1):
            raise ValueError('Invalid game score')
        pairs.setdefault(game['seed'], []).append(game)
    if len(games) != 24 or hi - lo + 1 != 12 or set(pairs) != set(range(lo, hi + 1)) or any(
        len(pair) != 2 or {g['color'] for g in pair} != {'black', 'white'}
        for pair in pairs.values()
    ):
        raise ValueError('Screen requires exactly the twelve registered color pairs')
    return [sum(g['score'] for g in pairs[seed]) / 2 for seed in sorted(pairs)]


def command_for(plan, seed, color, game_path):
    spec = plan['screen']
    return [sys.executable, '-u', ROOT / 'benchmarks/reference_match.py',
        '--candidate', 'research', '--opponent', 'research',
        '--candidate-root', ROOT / plan['candidateRoot'],
        '--baseline-root', ROOT / plan['opponentRoot'],
        '--pairs', '1', '--colors', color, '--seed', seed,
        '--seconds', '1', '--worlds', '4096', '--opponent-worlds', '256',
        '--capacity', '1000000', '--retained-worlds', '4096', '--recovery-checkpoints', '0',
        '--base-time', spec['baseSeconds'], '--increment', spec['incrementSeconds'],
        '--max-plies', spec['maxPlies'],
        '--opponent-arg=--retained-worlds', '--opponent-arg=4096',
        '--candidate-arg=--aux-recovery', '--candidate-arg=--budget-model',
        '--candidate-arg=--model-particles', '--candidate-arg=4096',
        '--candidate-arg=--model-cap', '--candidate-arg=0.25',
        '--candidate-arg=--anytime-search', '--candidate-arg=--adaptive-search-time', '--output', game_path]


def work_summary(games):
    result = inherited_work_summary(games)
    rows = [m for g in games for m in g['metrics']]
    timed = [m for m in rows if 'adaptiveLoopSeconds' in m]
    def stats(key, selected):
        values = [m[key] for m in selected]
        return {'mean': sum(values) / len(values) if values else 0,
                'p50': quantile(values, .5), 'p95': quantile(values, .95),
                'max': max(values, default=0)}
    result.update(adaptiveLoopAboveOneSecond=sum(m['adaptiveLoopSeconds'] > 1 for m in timed),
                  adaptiveLoopSeconds=stats('adaptiveLoopSeconds', timed),
                  completedLoopElapsedSeconds=stats('completedLoopElapsedSeconds', timed),
                  decisionSeconds=stats('decisionSeconds', rows),
                  turnAllowanceSeconds=stats('turnBudget', rows))
    return result


def main():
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
        'automationsResumed': False, 'confirmationLaunched': False,
        'authorization': plan['authorization'],
    }

    def checkpoint(**values):
        progress.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot('24-game adaptive timing screen') as fd:
            save(out / 'hardware.json', hardware_gate())
            deadline = time.monotonic() + plan['resources']['hardWallSeconds']
            verify_files({'expectedFilesSha256': plan['expectedFilesSha256']})
            old_lock = json.loads((prior / 'locked-artifacts.json').read_text())
            baseline_lock = json.loads((incumbent.parent / 'locked-plan.json').read_text())
            verify_files(old_lock)
            verify_files(baseline_lock)
            preflight = json.loads((prior / 'preflight/summary.json').read_text())
            safety = json.loads((prior / 'safety-summary.json').read_text())
            if not preflight['passed'] or not safety['passesGate'] or safety['games'] != 8:
                raise ValueError('Candidate engineering/safety qualification missing')
            if sha(candidate / 'reference/assets/obscuro') != plan['candidate']['binarySha256']:
                raise ValueError('Candidate binary changed')
            spec = plan['screen']
            lo, hi = spec['seedPairs']
            if hi - lo + 1 != 12 or spec['games'] != 24:
                raise ValueError('Wrong screen size')
            locked = {'expectedFilesSha256': dict(old_lock['expectedFilesSha256'])}
            locked['expectedFilesSha256'].update(plan['expectedFilesSha256'])
            locked['expectedFilesSha256'][str(PLAN.relative_to(ROOT))] = sha(PLAN)
            save(out / 'locked-artifacts.json', locked)

            def verify():
                verify_files(locked)
                verify_files(baseline_lock)

            def execute(command, folder, timeout):
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError('Study wall budget exhausted; preserve partial results')
                return run_logged(command, out / folder, 0, timeout=min(timeout, left), slot_fd=fd)

            checkpoint(status='verifying frozen artifacts and screen runner')
            for name in ('test_coverage_value_study.py', 'test_adaptive_time_screen.py'):
                check = execute([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                    '-p', name, '-v'], 'preflight/' + name.removesuffix('.py'), 180)
                if check['returncode']:
                    raise ValueError('Screen runner/gate regression failed: ' + name)
            verify()
            save(out / 'preflight/summary.json', {
                'passed': True, 'rebuild': False, 'inheritedEngineering': str(prior / 'preflight/summary.json'),
                'inheritedSafety': safety, 'frozenCandidateVerified': True,
                'binarySha256': plan['candidate']['binarySha256'],
            })
            with (ROOT / 'results/.adaptive-time-screen-v1-data-claim.json').open('x') as handle:
                json.dump({'output': str(out), 'protocolSha256': sha(PLAN), 'seedPairs': spec['seedPairs']}, handle)
            reports, games, durations = [], [], []
            checkpoint(status='screen', candidateBinarySha256=plan['candidate']['binarySha256'])
            for seed in range(lo, hi + 1):
                for color in ('black', 'white'):
                    verify()
                    hardware_gate()
                    folder = f'matches/screen-{seed}-{color}'
                    checkpoint(activeGame={'seed': seed, 'color': color})
                    game_path = out / folder / 'game'
                    execution = execute(command_for(plan, seed, color, game_path), folder, spec['maxGameSeconds'])
                    # Keep raw outputs and every scored failure before stopping.
                    data = json.loads((game_path / 'summary.json').read_text())
                    if len(data['games']) != 1:
                        raise ValueError('Unexpected game count')
                    game = data['games'][0]
                    if game['seed'] != seed or game['color'] != color:
                        raise ValueError('Game identity mismatch')
                    audit = audit_pair(game_path, spec['incrementSeconds'], 1)
                    save(out / folder / 'clock-audit.json', audit)
                    reports.append(audit)
                    games.append(game)
                    durations.append(execution['elapsedSeconds'])
                    total = aggregate(reports, 24)
                    total['work'] = work_summary(games)
                    progress['stages']['screen'] = total
                    checkpoint(activeGame=None,
                        estimatedRemainingSeconds=(24 - len(games)) * sum(durations) / len(durations))
                    save(out / 'screen-summary.json', {**total, 'passesGate': None, 'partial': True})
                    verify()
                    if execution['returncode'] or not total['clean']:
                        raise ValueError('Process/forfeit/clock failure; all outcomes preserved')
                    audit_metrics(game['metrics'])
                    print('screen', seed, color, len(games), '/24 points', total['points'], flush=True)
            scores = paired_scores(games, spec['seedPairs'])
            ci = interval(scores, spec['bootstrapSeed']) if len(set(scores)) > 1 else None
            total.update(passesGate=screen_passed(total), partial=False, paired95=ci, pairScores=scores)
            progress['stages']['screen'] = total
            save(out / 'screen-summary.json', total)
            game_review(out, games, 'screen')
            # Save every deadline rescue with private-view context; no referee
            # board is fed to either decision maker or the policy checkpoint.
            events = []
            for game in games:
                path = out / f"matches/screen-{game['seed']}-{game['color']}/game" / game['replay']
                frames = json.loads(path.read_text())['frames']
                for i, m in enumerate(game['metrics']):
                    if not m.get('anytimeRescued'):
                        continue
                    ply = 2 * i + (game['color'] == 'black')
                    events.append({'seed': game['seed'], 'color': game['color'], 'ply': ply,
                        'replay': str(path.relative_to(ROOT)), 'privateView': frames[ply][game['color']],
                        'move': m['move'], 'stage': m['anytimePolicyStage'], 'stopPhase': m['anytimeStopPhase'],
                        'roots': m['anytimePolicyRoots'], 'iterations': m['anytimePolicyIterations']})
            save(out / 'anytime-rescue-evidence.json', {'causalClaims': False, 'events': events})
            verify()
            checkpoint(status='complete; screen passed; confirmation not launched' if total['passesGate']
                       else 'complete; screen gate failed; no confirmation', estimatedRemainingSeconds=0)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
