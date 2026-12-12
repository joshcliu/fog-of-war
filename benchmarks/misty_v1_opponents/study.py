"""Preregistered 20-game checks per opponent; no 100-game continuation or upload."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.run_misty_resolve_confirmation_thp import paired_interval


def schedule(plan, stage):
    pairs = 1 if stage == 'smoke' else 10
    result = []
    names = list(plan['opponents'])
    for i in range(pairs):
        rotated = names[i % len(names):] + names[:i % len(names)]
        for name in rotated:
            seed = plan['opponents'][name][stage + 'SeedStart'] + i
            for color in ('black', 'white'):
                result.append((name, seed, color))
    return result


def summarize(games, audits, attempts, expected):
    keys = [(g['opponent'], g['seed'], g['color']) for g in games]
    if len(keys) != len(set(keys)):
        raise ValueError('Duplicate game')
    scores = [g['score'] for g in games if g['score'] is not None]
    clean = (len(games) == len(audits) == len(attempts)
             and all(a.get('returncode') == 0 for a in attempts)
             and all(a.get('passed') is True for a in audits)
             and all(not g['failure'] and g['score'] is not None for g in games))
    balanced = all(sum(g['color'] == c for g in games) == expected // 2 for c in ('black', 'white'))
    complete = len(games) == expected and balanced and len({g['seed'] for g in games}) == expected // 2
    return dict(games=len(games), expectedGames=expected, points=sum(scores),
                wins=scores.count(1.), draws=scores.count(.5), losses=scores.count(0.),
                failures=sum(bool(g['failure']) for g in games), cleanAudits=clean,
                partial=not complete, pairedBootstrap95=paired_interval(games) if complete else None,
                candidateEmergencyDecisions=sum(a.get('candidateEmergencyDecisions', 0) for a in audits),
                favorableForProvisionalV1=bool(expected == 20 and complete and clean and sum(scores) >= 12),
                confirmationPassed=False, promotion=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', type=Path, required=True)
    args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered'
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting for compute', stages={}, attempts=[], activeGame=None,
                    pendingGame=None, promotion=False, uploaded=False, candidateChanged=False)

    def checkpoint(**kw):
        progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            manifest_path = ROOT / plan['manifest']
            assert sha(manifest_path) == plan['manifestSha256']
            manifest = json.loads(manifest_path.read_text())
            verify_files(manifest)
            identity = json.loads((ROOT / plan['frozenCandidate']).read_text())
            assert identity['manifestSha256'] == plan['manifestSha256']
            assert identity['flags'] == plan['bots']['candidate']['flags']
            verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            source_lock = json.loads((ROOT / plan['auxiliaryLock']).read_text())
            frozen_aux = {k:v for k,v in source_lock['expectedFilesSha256'].items()
                          if k.startswith(plan['auxiliaryFrozenRoot'] + '/')}
            assert len(frozen_aux) == plan['auxiliaryFrozenFiles']
            verify_files(dict(expectedFilesSha256=frozen_aux))
            stop = json.loads((ROOT / plan['stoppedEvaluationAudit']).read_text())
            assert stop['passed'] and stop['userStopped'] and stop['games'] >= 20
            verify_files(dict(expectedFilesSha256=stop['hashes']))
            prior_job = json.loads((ROOT / 'results/remote-jobs' / plan['stoppedJob'] / 'state.json').read_text())
            assert prior_job['status'] == 'failed' and prior_job['exitCode'] == -2
            proc = Path('/proc') / str(prior_job['pid']) / 'cmdline'
            assert not proc.exists() or plan['stoppedJob'].encode() not in proc.read_bytes()
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'provenance.json', dict(protocolSha256=sha(args.plan),
                manifestSha256=sha(manifest_path), candidateSha256=sha(ROOT / plan['frozenCandidate']),
                auxiliaryLockSha256=sha(ROOT / plan['auxiliaryLock']), auxiliaryFrozenFiles=len(frozen_aux)))
            from benchmarks.misty_v1_opponents.preflight import checks
            save(out / 'preflight.json', checks(plan, manifest))
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out / 'host-admission')
            for stage in ('smoke', 'screen'):
                games = {n: [] for n in plan['opponents']}
                audits = {n: [] for n in plan['opponents']}
                attempts = {n: [] for n in plan['opponents']}
                spec = plan[stage]

                def record():
                    totals = {n: summarize(games[n], audits[n], attempts[n], spec['gamesPerOpponent'])
                              for n in plan['opponents']}
                    save(out / (stage+'-summary.json'), dict(results=totals, games=games, audits=audits))
                    for name, total in totals.items():
                        progress['stages'][stage+':'+name] = total
                    checkpoint(admissionSecondsCharged=admission.waited)
                    return totals

                record()
                for name, seed, color in schedule(plan, stage):
                    verify_files(plan)
                    verify_files(manifest)
                    verify_files(dict(expectedFilesSha256=frozen_aux))
                    hardware_gate()
                    label = f'{stage}-{name}-{seed}-{color}'
                    checkpoint(status='waiting for host readiness', activeGame=None,
                               pendingGame=dict(stage=stage, opponent=name, seed=seed, color=color))
                    admission.wait(label)
                    attempt = dict(stage=stage, opponent=name, seed=seed, color=color, status='running')
                    attempts[name].append(attempt)
                    progress['attempts'].append(attempt)
                    checkpoint(status=stage, activeGame=attempt, pendingGame=None)
                    folder = out / 'matches' / label
                    execution = run_logged([manifest['python'], ROOT / 'benchmarks/misty_thp/launch.py',
                        '--mode', 'off', '--', manifest['python'], ROOT / 'benchmarks/misty_v1_opponents/match.py',
                        '--plan', args.plan.resolve(), '--opponent', name, '--stage', stage,
                        '--seed', seed, '--color', color, '--output', folder / 'game'],
                        folder, 0, timeout=spec['maxGameSeconds'], slot_fd=slot)
                    attempt.update(status='completed' if execution['returncode'] == 0 else 'failed',
                                   returncode=execution['returncode'])
                    checkpoint()
                    game = json.loads((folder / 'game/summary.json').read_text())['games'][0]
                    audit = json.loads((folder / 'game/audit.json').read_text())
                    game['replay'] = str((folder / 'game' / game['replay']).relative_to(out))
                    games[name].append(game)
                    audits[name].append(audit)
                    totals = record()  # Every outcome is preserved before gate decisions.
                    if not totals[name]['cleanAudits']:
                        raise RuntimeError('Game failed; preserve all outcomes and stop')
                    checkpoint(activeGame=None)
                    print(stage, name, json.dumps(totals[name]), flush=True)
                assert all(not r['partial'] and r['cleanAudits'] for r in totals.values())
            verify_files(plan)
            verify_files(manifest)
            verify_files(dict(expectedFilesSha256=frozen_aux))
            checkpoint(status='complete; review before packaging or upload',
                       favorableForProvisionalV1=all(v['favorableForProvisionalV1'] for v in totals.values()))
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
