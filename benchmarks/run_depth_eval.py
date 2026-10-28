"""Run the locked adaptive-depth safety gate and balanced screen, one pair at a time.

Keep all scored results. A partial pair, provenance error or large native versus
referee clock discrepancy stops this runner for review without rerolling games.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from compute_slot import compute_slot

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'results/adaptive-depth-2026-10-22'
DEFAULT_PLAN = ROOT / 'benchmarks/plans/adaptive-depth-2026-10-22.json'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def log(message):
    print(message, flush=True)
    with (OUTPUT / 'depth-eval-run.log').open('a') as handle:
        handle.write(f'{datetime.now(timezone.utc).isoformat()} {message}\n')


def audit_pair(folder, increment, expected_games=2):
    data = json.loads((folder / 'summary.json').read_text())
    games = data['games']
    if len(games) != expected_games:
        raise ValueError(f'Incomplete pair: {folder}. Preserve it for single-color recovery.')
    if expected_games == 2 and {g['color'] for g in games} != {'white', 'black'}:
        raise ValueError('Color balance mismatch: ' + str(folder))
    report = {'games': len(games), 'points': sum(g['score'] for g in games),
              'wins': sum(g['score'] == 1 for g in games),
              'draws': sum(g['score'] == .5 for g in games),
              'losses': sum(g['score'] == 0 for g in games),
              'candidateForfeits': 0, 'opponentForfeits': 0,
              'clockAnomalies': [], 'candidateFallbacks': 0,
              'candidateDecisions': 0, 'candidateChargedSeconds': 0.0}
    for game in games:
        if game.get('provenanceErrors') or game['result'] == '*':
            raise ValueError('Provenance or infrastructure failure: ' + str(folder))
        if game.get('failure'):
            key = 'candidateForfeits' if game['failure'] == game['color'] else 'opponentForfeits'
            report[key] += 1
        replay = json.loads((folder / game['replay']).read_text())
        frames = replay['frames']
        other = 'black' if game['color'] == 'white' else 'white'
        other_file = folder / f"{game['seed']}-{game['color']}-opponent-metrics.jsonl"
        other_metrics = [json.loads(line) for line in other_file.read_text().splitlines()] if other_file.exists() else []
        for color, metrics in [(game['color'], game['metrics']), (other, other_metrics)]:
            index = 0 if color == 'white' else 1
            if color == game['color']:
                report['candidateDecisions'] += len(metrics)
                report['candidateFallbacks'] += sum(m.get('fallback', False) for m in metrics)
            for own_move, metric in enumerate(metrics):
                ply = 2 * own_move + index + 1
                if ply >= len(frames):
                    # A failed move may have a metric but no accepted frame.
                    if not game.get('failure'):
                        raise ValueError('Unexpected extra decision metric')
                    continue
                if metric.get('move') != frames[ply]['move']:
                    raise ValueError('Replay/metric alignment error')
                charged = frames[ply - 1]['clocks'][index] + increment - frames[ply]['clocks'][index]
                if color == game['color']:
                    report['candidateChargedSeconds'] += charged
                elapsed = metric.get('decisionSeconds')
                if elapsed is not None and abs(elapsed - charged) > 5.0:
                    report['clockAnomalies'].append({
                        'seed': game['seed'], 'candidateColor': game['color'], 'side': color,
                        'ply': ply, 'move': metric['move'], 'nativeSeconds': elapsed,
                        'refereeChargedSeconds': charged, 'fallback': metric.get('fallback'),
                        'events': metric.get('resourceEvents', [])})
    return report


def verify_files(plan):
    for name, expected in plan['expectedFilesSha256'].items():
        path = ROOT / name
        if not path.is_file() or digest(path) != expected:
            raise ValueError('Locked source or artifact changed: ' + name)


def audit_regression_checks():
    smoke = audit_pair(ROOT / 'results/time-management-2026-10-21/clock-smoke-46501/game', 2, 1)
    if len(smoke['clockAnomalies']) != 1 or smoke['clockAnomalies'][0]['ply'] != 87:
        raise AssertionError('Clock audit did not detect known sleep-affected move')
    clean = audit_pair(ROOT / 'results/research-round-2026-10-20/confirm-roots128-44001', 2)
    if clean['clockAnomalies']:
        raise AssertionError('Clock audit falsely flagged known clean pair')
    result = {'knownSleepDetected': True, 'cleanBothColorsAccepted': True,
              'checkedAt': datetime.now(timezone.utc).isoformat()}
    save(OUTPUT / 'depth-eval-audit-validation.json', result)
    return result


def audit_depth(folder):
    """Validate that every recorded decision followed the locked policy."""
    summary = json.loads((folder / 'summary.json').read_text())
    counts = {str(d): 0 for d in (1, 2, 4)}
    for game in summary['games']:
        previous = {d: (0, 0) for d in (1, 2, 4)}
        for metric in game['metrics']:
            clock = metric['clockAtPrompt']
            expected = 4 if clock >= 120 else 2 if clock >= 40 else 1
            if metric.get('depthPolicy') != 'clock' or metric.get('evalDepth') != expected:
                raise ValueError('Candidate violated declared clock-depth policy')
            if metric.get('outerSearchSeconds') != 1:
                raise ValueError('Outer search budget changed')
            counts[str(expected)] += 1
            for d in (1, 2, 4):
                requested = metric[f'stockfishCallsDepth{d}']
                completed = metric[f'stockfishCompletedDepth{d}']
                if not (requested >= previous[d][0] and previous[d][1] <= completed <= requested):
                    raise ValueError('Inconsistent evaluator accounting')
                if d != expected and (requested, completed) != previous[d]:
                    raise ValueError('Evaluation ran at a depth other than the declared depth')
                previous[d] = requested, completed
    return {'depthDecisions': counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=DEFAULT_PLAN)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    OUTPUT.mkdir(parents=True, exist_ok=True)
    progress_file = OUTPUT / 'depth-eval-progress.json'
    lock = (OUTPUT / '.depth-eval.lock').open('a+')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('This depth evaluation already has a live runner.')
    if progress_file.exists() and not args.resume:
        raise SystemExit('Existing evaluation state. Inspect it before using --resume.')
    plan_hash = digest(args.plan)
    if args.resume and progress_file.exists():
        previous = json.loads(progress_file.read_text())
        if previous['planSha256'] != plan_hash:
            raise SystemExit('Cannot resume after a plan change.')
    progress = {'startedAt': datetime.now(timezone.utc).isoformat(), 'pid': os.getpid(),
                'status': 'waiting for compute slot', 'plan': str(args.plan),
                'planSha256': plan_hash, 'runnerSha256': digest(Path(__file__)),
                'stages': {}, 'activeJob': None, 'idleSleepPrevention': False,
                'promotion': False, 'automationsResumed': False}
    preflight = json.loads((ROOT / plan['preflight']).read_text())
    if not preflight['passed'] or preflight['binarySha256'] != plan['candidateBinarySha256']:
        raise ValueError('Missing or mismatched candidate preflight')
    inhibitor = None
    try:
        if shutil.which('caffeinate'):
            inhibitor = subprocess.Popen(['caffeinate', '-i', '-w', str(os.getpid())])
            progress['idleSleepPrevention'] = True
        save(progress_file, progress)
        validated = False
        for stage in plan['stages']:
            reports = []
            for job in stage['jobs']:
                progress.update(activeJob=job['name'], status='waiting for compute slot',
                                checkedAt=datetime.now(timezone.utc).isoformat())
                save(progress_file, progress)
                with compute_slot('adaptive-depth: ' + job['name']) as slot_fd:
                    verify_files(plan)
                    if not validated:
                        progress['auditValidation'] = audit_regression_checks()
                        validated = True
                    folder = ROOT / job['output']
                    if folder.exists():
                        if not args.resume:
                            raise ValueError('Existing output; refusing duplicate: ' + str(folder))
                        if not (folder / 'summary.json').exists():
                            raise ValueError('Partial output needs documented recovery: ' + str(folder))
                        log('Reusing completed pair: ' + job['name'])
                    else:
                        progress['status'] = 'running ' + stage['id']
                        save(progress_file, progress)
                        command = [sys.executable, '-u', str(ROOT / 'benchmarks/reference_match.py'),
                                   *job['args'], '--output', str(folder)]
                        save(OUTPUT / (job['name'] + '-command.json'), command)
                        log('Running ' + job['name'])
                        with (OUTPUT / (job['name'] + '-run.log')).open('w') as handle:
                            result = subprocess.run(command, cwd=ROOT, stdout=handle,
                                                    stderr=subprocess.STDOUT, pass_fds=(slot_fd,))
                        progress['lastExitCode'] = result.returncode
                    report = audit_pair(folder, stage['incrementSeconds'])
                    report.update(audit_depth(folder))
                    verify_files(plan)
                    save(folder / 'clock-audit.json', report)
                    reports.append(report)
                    total = {key: sum(r[key] for r in reports) for key in
                             ('games', 'points', 'wins', 'draws', 'losses', 'candidateForfeits',
                              'opponentForfeits', 'candidateFallbacks', 'candidateDecisions',
                              'candidateChargedSeconds')}
                    total['depthDecisions'] = {str(d): sum(r['depthDecisions'][str(d)] for r in reports) for d in (1, 2, 4)}
                    total['clockAnomalies'] = [a for r in reports for a in r['clockAnomalies']]
                    total['complete'] = total['games'] == stage['expectedGames']
                    progress['stages'][stage['id']] = total
                    save(progress_file, progress)
                    if report['clockAnomalies']:
                        raise RuntimeError('Clock discrepancy detected. Pair retained; review required before more games.')
                    log(f"Finished {job['name']}: {report['points']}/2; "
                        f"candidate forfeits {report['candidateForfeits']}")
                time.sleep(.05)  # Release the shared slot between complete pairs.
            if not total['complete']:
                raise RuntimeError('Incomplete stage cannot advance')
            total['passesGate'] = total['candidateForfeits'] == 0 and not total['clockAnomalies']
            if stage['id'] == 'screen':
                total['passesGate'] &= total['points'] >= stage['gate']['minimumPoints']
            save(progress_file, progress)
            if not total['passesGate']:
                progress.update(status=stage['id'] + ' completed; gate failed', activeJob=None)
                save(progress_file, progress)
                log(progress['status'])
                return
            log(stage['id'] + ' gate passed')
        progress.update(status='screen complete; qualifies for fresh confirmation; no promotion', activeJob=None,
                        completedAt=datetime.now(timezone.utc).isoformat())
        save(progress_file, progress)
        log(progress['status'])
    except BaseException as error:
        progress.update(status='stopped; review required', error=repr(error),
                        checkedAt=datetime.now(timezone.utc).isoformat())
        save(progress_file, progress)
        raise
    finally:
        if inhibitor is not None:
            inhibitor.terminate()
            inhibitor.wait(timeout=5)
        lock.close()


if __name__ == '__main__':
    main()
