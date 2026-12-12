"""Second audited availability segment: retain 14 games, attempt the other 86.

Preserve both terminal predecessors. This worker cannot resume itself, rerun a
started game, alter the candidate, or reset the original cumulative wait budget.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission, HostNotReady, assess
from benchmarks.misty_soft_selection.startup_contract import audit_startup
from benchmarks.run_misty_resolve_confirmation_thp import summarize, self_checks


def prefix_remaining(games, attempts, schedule):
    actual = [(g['seed'], g['color']) for g in games]
    started = [(a['seed'], a['color']) for a in attempts]
    if actual != schedule[:len(actual)] or actual != started:
        raise ValueError('Missing, duplicate, reordered or already-started game')
    if len(set(actual)) != len(actual) or len(actual) > len(schedule):
        raise ValueError('Invalid result prefix')
    if any(a['status'] != 'completed' or a['returncode'] != 0 for a in attempts):
        raise ValueError('A launched game failed; continuation is forbidden')
    return schedule[len(actual):]


def prefix_checks():
    schedule = [(s, c) for s in range(50) for c in ('black', 'white')]
    games = [dict(seed=s, color=c) for s, c in schedule[:14]]
    attempts = [dict(**g, status='completed', returncode=0) for g in games]
    assert prefix_remaining(games, attempts, schedule) == schedule[14:]
    bad = [
        (games + [games[0]], attempts + [attempts[0]]),
        (games[:-1], attempts),
        ([games[1], games[0], *games[2:]], attempts),
        (games, attempts + [dict(seed=7, color='black', status='running', returncode=None)]),
        (games, [dict(a, returncode=1) if i == 0 else a for i, a in enumerate(attempts)]),
    ]
    for g, a in bad:
        try:
            prefix_remaining(g, a, schedule)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid continuation accepted')
    # Availability suspension creates no started-game record; same next entry.
    assert prefix_remaining(games, attempts, schedule)[0] == (7, 'black')
    return dict(passed=True, inherited=14, remaining=86, invalidCasesRejected=len(bad),
                noAttemptOnAdmissionSuspension=True)


def verify_archive_files(root, expected):
    actual = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()}
    assert actual == set(expected), 'Inherited artifact set changed'
    for name, digest in expected.items():
        assert sha(root / name) == digest, 'Inherited evidence changed: ' + name


def verify_archive(plan):
    for key, hashes in (('originalOutput', 'inheritedFilesSha256'),
                        ('previousOutput', 'previousFilesSha256')):
        root = ROOT / plan[key]
        expected = {str(Path(name).relative_to(plan[key])): digest
                    for name, digest in plan[hashes].items()}
        verify_archive_files(root, expected)


def archive_checks(out):
    with tempfile.TemporaryDirectory(prefix='archive-check-', dir=out) as d:
        root = Path(d)
        path = root / 'record.json'
        path.write_text('original')
        expected = {'record.json': sha(path)}
        verify_archive_files(root, expected)
        rejected = 0
        for kind in ('mutated', 'missing', 'extra'):
            path.write_text('original')
            if kind == 'mutated':
                path.write_text('changed')
            elif kind == 'missing':
                path.unlink()
            else:
                (root / 'unregistered.json').write_text('extra')
            try:
                verify_archive_files(root, expected)
            except AssertionError:
                rejected += 1
            else:
                raise AssertionError('Corrupt inherited archive accepted: ' + kind)
        assert rejected == 3
        return dict(passed=True, corruptionCasesRejected=rejected)


def inherited_wait(plan, prior, audited):
    charged = math.ceil(prior['admissionSecondsCharged'])
    assert charged == audited['inheritedAdmissionSecondsConservative']
    assert charged == plan['inheritedAdmissionSecondsConservative'] == 4481
    assert charged < plan['hostAdmission']['maximumTotalWaitSeconds'] == 10800
    return charged


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and plan['authorization']['approved'] is True
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', attempts=[], stages={}, activeGame=None, pendingGame=None,
                    inheritedGames=14, newlyCompletedGames=0, confirmationPassed=False,
                    promotion=False, goalAchieved=False, hostAdmissionFailures=1,
                    availabilitySuspensions=0, candidateChanged=False)

    def checkpoint(**kw):
        progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            checkpoint(status='continuation preflight')
            verify_files(plan)
            verify_archive(plan)
            if plan.get('diagnosticProvenance'):
                diagnostic = json.loads((ROOT / plan['diagnosticProvenance']).read_text())
                verify_files(diagnostic)
                for key in ('parentManifest', 'refinementManifest'):
                    verify_files(json.loads((ROOT / diagnostic[key]).read_text()))
                save(out / 'post-diagnostic-provenance.json', dict(
                    passed=True, diagnosticProtocol=plan['diagnosticProvenance'],
                    diagnosticProtocolSha256=sha(ROOT / plan['diagnosticProvenance']),
                    at=datetime.now(timezone.utc).isoformat(),
                    diagnosticGateRemainsFailed=True, strengthGamesAuthorizedByDiagnostic=False))
                print('Completed diagnostic artifacts rehashed; failed diagnostic remains failed.', flush=True)
            original = json.loads((ROOT / plan['originalProtocol']).read_text())
            verify_files(original)
            assert plan['confirmation'] == original['confirmation']
            assert plan['hostAdmission'] == original['hostAdmission']
            assert plan['resources'] == original['resources'] and plan['flags'] == original['flags']
            prior_root = ROOT / plan['previousOutput']
            prior = json.loads((prior_root / 'progress.json').read_text())
            assert prior['status'] == 'suspended before game; no attempt' and prior['activeGame'] is None
            assert prior['availabilitySuspensions'] == 1
            assert 'HostNotReady' in prior['error'] and 'no next game launched' in prior['error']
            previous = json.loads((ROOT / plan['previousProtocol']).read_text())
            verify_files(previous)
            assert previous['originalProtocol'] == plan['originalProtocol']
            assert previous['output'] == plan['previousOutput']
            worker = json.loads((ROOT / 'results/remote-jobs' / previous['id'] / 'state.json').read_text())
            assert worker['status'] == 'completed' and worker['exitCode'] == 0
            proc = Path('/proc') / str(worker['pid']) / 'cmdline'
            if proc.exists() and proc.parent.stat().st_uid == os.getuid():
                try:
                    command = proc.read_bytes()
                except PermissionError:
                    raise RuntimeError('Cannot verify original worker is absent')
                assert not (b'remote_worker.py' in command and previous['id'].encode() in command)
            audited = json.loads((ROOT / plan['stoppedAudit']).read_text())
            assert audited['passed'] and audited['totalConfirmationGames'] == 14
            assert audited['failedGameAttempts'] == 0 and audited['remainingGames'] == 86
            assert audited['previousOutput'] == plan['previousOutput']
            assert audited['previousFilesSha256'] == plan['previousFilesSha256']
            safety = json.loads((ROOT / plan['originalOutput'] / 'safety-summary.json').read_text())
            assert safety['results'] == prior['stages']['safety']
            assert safety['results']['games'] == 8 and safety['results']['cleanAudits']
            frozen = json.loads((prior_root / 'frozen-candidate.json').read_text())
            manifest_path = ROOT / original['baselineManifest']
            manifest = json.loads(manifest_path.read_text())
            assert sha(manifest_path) == frozen['manifestSha256']
            assert frozen['flags'] == plan['flags']
            verify_files(manifest)
            save(out / 'protocol.json', plan)
            save(out / 'preflight.json', dict(accounting=self_checks(), continuation=prefix_checks(),
                                             inheritedArchive=archive_checks(out)))
            save(out / 'hardware.json', hardware_gate())
            save(out / 'frozen-candidate.json', {**frozen,
                'continuationProtocolSha256': sha(args.plan),
                'previousContinuationProtocolSha256': frozen['continuationProtocolSha256'],
                'originalOutput': plan['originalOutput'], 'previousOutput': plan['previousOutput'],
                'amendment': plan['authorization']})
            old = json.loads((prior_root / 'confirmation-summary.json').read_text())
            games, audits = deepcopy(old['games']), deepcopy(old['audits'])
            attempts = [deepcopy(a) for a in prior['attempts'] if a['stage'] == 'confirmation']
            spec = plan['confirmation']
            schedule = [(s, c) for s in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1)
                        for c in ('black', 'white')]
            remaining = prefix_remaining(games, attempts, schedule)
            assert len(games) == 14 and len(remaining) == 86
            assert remaining[0] == (1592108, 'black')
            assert prior['pendingGame'] == dict(stage='confirmation', seed=1592108, color='black')
            assert not any((root / f'matches/confirmation-{s}-{c}').exists()
                           for root in (prior_root, ROOT / plan['originalOutput']) for s, c in remaining)
            assert summarize(games, audits, attempts)['cleanAudits']
            for game in games:
                game.setdefault('evidenceOutput', plan['previousOutput'])
                game.setdefault('evidenceReplay', game['replay'])
                game['replay'] = os.path.relpath(prior_root / game['replay'], out)
            progress['attempts'] = [deepcopy(a) for a in prior['attempts']]
            progress['stages']['safety'] = safety['results']
            inherited_seconds = inherited_wait(plan, prior, audited)
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out / 'host-admission')
            admission.waited = inherited_seconds

            def record():
                total = summarize(games, audits, attempts)
                save(out / 'confirmation-summary.json', dict(results=total, games=games, audits=audits,
                    originalOutput=plan['originalOutput'], previousOutput=plan['previousOutput'],
                    amendment=plan['authorization']))
                progress['stages']['confirmation'] = total
                checkpoint(admissionSecondsCharged=admission.waited,
                           newlyCompletedGames=len(games) - 14)
                return total

            record()
            for seed, color in remaining:
                verify_files(plan)
                verify_files(manifest)
                verify_archive(plan)
                hardware_gate()
                label = f'confirmation-{seed}-{color}'
                folder = out / 'matches' / label
                assert not folder.exists() and not (prior_root / 'matches' / label).exists()
                assert not (ROOT / plan['originalOutput'] / 'matches' / label).exists()
                assert prefix_remaining(games, attempts, schedule)[0] == (seed, color)
                checkpoint(status='waiting for host readiness', pendingGame=dict(stage='confirmation', seed=seed, color=color))
                try:
                    admission.wait(label)
                except HostNotReady as error:
                    # There is no game attempt. The original source remains
                    # immutable and cumulative waiting is charged, never reset.
                    verify_archive(plan)
                    checkpoint(status='suspended before game; no attempt', error=repr(error),
                               availabilitySuspensions=1, admissionSecondsCharged=admission.waited)
                    return
                attempt = dict(stage='confirmation', seed=seed, color=color, status='running')
                attempts.append(attempt)
                progress['attempts'].append(attempt)
                checkpoint(status='confirmation', activeGame=attempt, pendingGame=None)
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
                replay = folder / 'game' / game['replay']
                game['replay'] = str(replay.relative_to(out))
                games.append(game)
                audits.append(audit)
                total = record()  # Preserve every outcome before auditing.
                if not total['cleanAudits']:
                    raise RuntimeError('Launched game failed; preserve and stop, never reroll')
                try:
                    game['initializationAudit'] = audit_startup(json.loads(replay.read_text()))
                except (AssertionError, KeyError, ValueError) as error:
                    audit['startupAuditFailures'] = [repr(error)]
                    record()
                    raise
                total = record()
                checkpoint(activeGame=None)
                print('confirmation', json.dumps(total), flush=True)
            verify_files(plan)
            verify_files(manifest)
            verify_archive(plan)
            assert len(games) == 100 and not prefix_remaining(games, attempts, schedule)
            assert not total['partial'] and total['cleanAudits']
            checkpoint(status='complete; no promotion', confirmationPassed=total['confirmationPassed'])
    except BaseException as error:
        if progress.get('activeGame'):
            progress['activeGame']['status'] = 'failed; no reroll'
        checkpoint(status='stopped; review required', error=repr(error),
                   failedLaunchOrGameAttempts=sum(a['status'].startswith('failed')
                                                 for a in progress['attempts']))
        raise


if __name__ == '__main__':
    main()
