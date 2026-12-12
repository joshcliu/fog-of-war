"""Fresh safety and 100 games; unchanged bots under a validated process-local THP policy."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_soft_selection.startup_contract import audit_startup

AUDIT_FAILURES = ('candidateForfeits', 'opponentForfeits', 'clockAnomalies',
                  'overshoots', 'memoryViolations', 'missingMetrics', 'startupAuditFailures')


def paired_interval(games):
    groups = {}
    for game in games:
        group = groups.setdefault(game['seed'], {})
        if game['color'] in group:
            raise ValueError('Duplicate seed/color')
        group[game['color']] = game['score']
    means = [(g['black'] + g['white']) / 2 for g in groups.values()
             if set(g) == {'black', 'white'}]
    if len(means) < 2 or len(set(means)) == 1:
        return None
    rng = random.Random(7980)
    draws = sorted(sum(rng.choice(means) for _ in means) / len(means)
                   for _ in range(10000))
    return [draws[249], draws[9749]]


def summarize(games, audits, attempts, expected_games=100):
    scores = [g['score'] for g in games]
    clean = (len(games) == len(audits) == len(attempts)
             and all(all(k in a for k in AUDIT_FAILURES if k != 'startupAuditFailures')
                     for a in audits)
             and all(a.get('returncode') == 0 for a in attempts)
             and not any(g.get('failure') or g['result'] == '*' for g in games)
             and not any(any(a.get(k) for k in AUDIT_FAILURES) for a in audits))
    interval = paired_interval(games)
    complete = (len(games) == expected_games and len({g['seed'] for g in games}) == expected_games // 2
                and all(sum(g['color'] == c for g in games) == expected_games // 2
                        for c in ('black', 'white')))
    return dict(games=len(games), expectedGames=expected_games, points=sum(scores),
                wins=scores.count(1.), draws=scores.count(.5), losses=scores.count(0.),
                failures=sum(bool(g.get('failure')) for g in games),
                partial=not complete, cleanAudits=clean, pairedBootstrap95=interval,
                candidateForfeits=sum(a.get('candidateForfeits', 0) for a in audits),
                opponentForfeits=sum(a.get('opponentForfeits', 0) for a in audits),
                emergencyDecisions=sum(a.get('emergencyDecisions', 0) for a in audits),
                kingGuardOverrides=sum(a.get('kingGuardOverrides', 0) for a in audits),
                confirmationPassed=bool(expected_games == 100 and complete and clean and sum(scores) >= 60
                                        and interval and interval[0] > .5),
                promotion=False, goalAchieved=False)


def self_checks():
    """Result gates must reject partial, duplicate, failed and contaminated sets."""
    games = [dict(seed=i, color=c, score=float(i % 4 != 0), result='1-0', failure=None)
             for i in range(50) for c in ('black', 'white')]
    audits = [{k: 0 for k in AUDIT_FAILURES} for _ in games]
    attempts = [dict(returncode=0) for _ in games]
    assert summarize(games, audits, attempts)['confirmationPassed']
    safety = summarize(games[:8], audits[:8], attempts[:8], expected_games=8)
    assert not safety['partial'] and safety['cleanAudits'] and not safety['confirmationPassed']
    assert not summarize(games[:-1], audits[:-1], attempts[:-1])['confirmationPassed']
    for key in AUDIT_FAILURES:
        bad = [dict(a) for a in audits]
        bad[0][key] = 1
        assert not summarize(games, bad, attempts)['confirmationPassed'], key
    bad = [dict(a) for a in attempts]
    bad[0]['returncode'] = 1
    assert not summarize(games, audits, bad)['confirmationPassed']
    try:
        paired_interval(games + [games[0]])
    except ValueError:
        pass
    else:
        raise AssertionError('Duplicate result accepted')
    assert paired_interval(games[:3]) is None  # Only one complete pair.
    return dict(passed=True, partialRejected=True, duplicateRejected=True,
                failedAuditFields=list(AUDIT_FAILURES), failedProcessRejected=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered'
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    games, audits = [], []
    progress = dict(status='waiting', attempts=[], stages={}, promotion=False,
                    goalAchieved=False, changesToCandidate=False, environmentChange='THP disabled for owned match processes only')

    def checkpoint(**updates):
        progress.update(updates, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            parent_plan = json.loads((ROOT / plan['parentProtocol']).read_text())
            verify_files(parent_plan)
            environment = json.loads((ROOT / plan['environmentGate']).read_text())
            assert environment['passed'] and environment['treatmentFailures'] == 0
            assert environment['treatmentMaxSeconds'] <= 2
            assert plan['flags'] == parent_plan['flags']
            parent = ROOT / plan['parentOutput']
            completed = json.loads((parent / 'progress.json').read_text())
            assert completed['status'] == 'complete; no promotion'
            for stage, count in (('safety', 8), ('screen', 24)):
                result = json.loads((parent / (stage + '-summary.json')).read_text())['results']
                assert result['games'] == count and not result['partial']
                assert result['cleanAudits'] and not result['failures']
            assert result['points'] == 18.5
            manifest_path = ROOT / plan['baselineManifest']
            manifest = json.loads(manifest_path.read_text())
            verify_files(manifest)
            old_identity = json.loads((parent / 'frozen-candidate.json').read_text())
            assert old_identity['manifestSha256'] == sha(manifest_path)
            assert old_identity['flags'] == plan['flags']
            spec = plan['confirmation']
            assert spec['games'] == 100 and spec['seedPairs'][1] - spec['seedPairs'][0] == 49
            assert (spec['base'], spec['increment'], spec['maxPlies']) == (180, 2, 1000)
            save(out / 'protocol.json', plan)
            save(out / 'preflight.json', self_checks())
            save(out / 'hardware.json', hardware_gate())
            save(out / 'frozen-candidate.json', dict(
                parent=plan['parentOutput'], manifest=manifest, manifestSha256=sha(manifest_path),
                protocolSha256=sha(args.plan), flags=plan['flags'],
                profileDelta={'gadget_opening_plies': [14, 0]}, rebuilt=False,
                environmentChange='THP disabled symmetrically for referee and both bots; no global change',
                candidateFiles=parent_plan['expectedFilesSha256']))
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'],
                                      out / 'host-admission')
            for stage in ('safety', 'confirmation'):
                spec = plan[stage]
                games, audits, stage_attempts = [], [], []
                for seed in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1):
                    for color in ('black', 'white'):
                        verify_files(plan)
                        verify_files(manifest)
                        hardware_gate()
                        checkpoint(status='waiting for host readiness',
                                   pendingGame=dict(stage=stage, seed=seed, color=color))
                        admission.wait(f'{stage}-{seed}-{color}')
                        folder = out / f'matches/{stage}-{seed}-{color}'
                        attempt = dict(stage=stage, seed=seed, color=color, status='running')
                        progress['attempts'].append(attempt)
                        stage_attempts.append(attempt)
                        checkpoint(status=stage, pendingGame=None, activeGame=attempt)
                        execution = run_logged([
                            manifest['python'], ROOT / 'benchmarks/misty_thp/launch.py', '--mode', 'off', '--',
                            manifest['python'], ROOT / 'benchmarks/misty_resolve_throughout/match.py',
                            '--manifest', manifest_path, '--seed', seed, '--color', color,
                            '--base', spec['base'], '--increment', spec['increment'],
                            '--max-plies', spec['maxPlies'], '--output', folder / 'game'],
                            folder, 0, timeout=spec['maxGameSeconds'], slot_fd=slot)
                        attempt.update(status='completed' if execution['returncode'] == 0 else 'failed',
                                       returncode=execution['returncode'])
                        checkpoint()
                        game = json.loads((folder / 'game/summary.json').read_text())['games'][0]
                        audit = json.loads((folder / 'game/audit.json').read_text())
                        replay_path = folder / 'game' / game['replay']
                        game['replay'] = str(replay_path.relative_to(out))
                        games.append(game)
                        audits.append(audit)
                        # Preserve the scored attempt before any additional assertions.
                        total = summarize(games, audits, stage_attempts, spec['games'])
                        save(out / (stage + '-summary.json'), dict(results=total, games=games, audits=audits))
                        progress['stages'][stage] = total
                        checkpoint(activeGame=None)
                        if not total['cleanAudits']:
                            raise RuntimeError('Game/clock/provenance failure; every attempt retained; no reroll')
                        try:
                            game['initializationAudit'] = audit_startup(json.loads(replay_path.read_text()))
                        except (AssertionError, KeyError, ValueError) as error:
                            audit['startupAuditFailures'] = [repr(error)]
                            total = summarize(games, audits, stage_attempts, spec['games'])
                            progress['stages'][stage] = total
                            save(out / (stage + '-summary.json'), dict(results=total, games=games, audits=audits))
                            checkpoint()
                            raise
                        save(out / (stage + '-summary.json'), dict(results=total, games=games, audits=audits))
                        print(stage, json.dumps(total), flush=True)
                assert not total['partial'] and total['cleanAudits'], 'Incomplete stage cannot advance'
            verify_files(plan)
            verify_files(manifest)
            checkpoint(status='complete; no promotion',
                       confirmationPassed=progress['stages']['confirmation']['confirmationPassed'])
    except BaseException as error:
        if progress.get('activeGame'):
            progress['activeGame']['status'] = 'failed; no reroll'
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
