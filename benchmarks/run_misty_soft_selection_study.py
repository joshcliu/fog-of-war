"""Frozen soft-neighborhood selection with preregistered host admission; no promotion."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks'), str(ROOT / 'vendor/mit-starter')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.simulate import bootstrap_pairs
from benchmarks.host_admission import HostAdmission
from benchmarks.host_admission_checks import run as readiness_checks
from referee import Bot, BotFailure


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered'
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', stages={}, attempts=[], promotion=False,
                    goalPoints=20, goalAchieved=False)

    def checkpoint(**updates):
        progress.update(updates, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            manifest_path = ROOT / plan['baselineManifest']
            manifest = json.loads(manifest_path.read_text())
            verify_files(manifest)
            gate = json.loads((ROOT / plan['diagnosticGate']).read_text())
            assert gate['passed'] and gate['pairedPrivateDecisions'] == plan['expectedPrivateDecisions']
            assert gate['guardContract']['passed'] and len(gate['guardContract']['checks']) == 5
            assert gate['parityPairs'] == gate['retainedDeadlineCases'] == 2 and gate['wireTurns'] == 3
            assert sha(manifest_path) == plan['baselineManifestSha256']
            diagnostic = json.loads((ROOT / plan['diagnosticProgress']).read_text())
            assert diagnostic['status'] == 'complete; separate game protocol required'
            assert len(diagnostic['private']) == 4
            review = json.loads((ROOT / plan['diagnosticReview']).read_text())
            assert review['passed'] and review['remoteTerminalVerified']
            for pair in diagnostic['private']:
                assert pair['summaries']['on']['emergencies'] <= pair['summaries']['off']['emergencies']
            assert not manifest['nativeRebuilt']
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'frozen-candidate.json', dict(
                protocolSha256=sha(args.plan), manifestSha256=sha(manifest_path),
                manifest=manifest, flags=plan['flags'],
                profileDelta={'gadget_opening_plies': [14, 0]},
                treeRefinement=True, softNeighborhood=True, nativeRebuilt=False,
                candidateFiles=plan['expectedFilesSha256']))
            save(out / 'admission-checks.json', readiness_checks(plan['hostAdmission']))
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'],
                                      out / 'host-admission')
            checkpoint(status='waiting for initial host readiness')
            admission.wait('initial')
            starts = []
            for i in range(plan['startupPreflight']['trials']):
                seed = plan['startupPreflight']['seed'] + i
                color = 'white' if i % 2 == 0 else 'black'
                checkpoint(status='unchanged incumbent startup preflight', activeStartup=seed)
                command = [str(ROOT / 'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
                    '--mode', 'research', '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
                    '--retained-worlds', '4096', '--recovery-checkpoints', '0', '--seed', str(seed),
                    '--metrics', str(out / f'startup-{seed}-metrics.jsonl')]
                started = time.monotonic()
                bot = None
                row = dict(seed=seed, color=color, command=command, ready=False)
                try:
                    bot = Bot(command, color == 'white', 30., .5)
                    row.update(ready=True, seconds=time.monotonic() - started,
                               protocol=bot.protocol_snapshot())
                except BotFailure as error:
                    row.update(seconds=time.monotonic() - started, error=str(error),
                        stderr=getattr(error, 'private_diagnostics', ''),
                        protocol=getattr(error, 'protocol', None))
                finally:
                    if bot is not None:
                        bot.close()
                starts.append(row)
                save(out / 'startup-preflight.json', dict(trials=starts, strengthEvidence=False))
                assert row['ready'], 'Frozen incumbent startup failed; no retry or game launch'
                assert row['seconds'] <= plan['startupPreflight']['maximumReadySeconds'], 'Slow startup margin gate failed'
            checkpoint(activeStartup=None)
            for stage in ('safety', 'screen'):
                spec = plan[stage]
                games, audits = [], []
                checkpoint(status=stage)
                for seed in range(spec['seedPairs'][0], spec['seedPairs'][1] + 1):
                    for color in ('black', 'white'):
                        verify_files(plan)
                        verify_files(manifest)
                        hardware_gate()
                        checkpoint(status='waiting for host readiness', pendingGame=dict(stage=stage, seed=seed, color=color))
                        admission.wait(f'{stage}-{seed}-{color}')
                        checkpoint(status=stage, pendingGame=None)
                        folder = out / f'matches/{stage}-{seed}-{color}'
                        attempt = dict(stage=stage, seed=seed, color=color, status='running')
                        progress['attempts'].append(attempt)
                        checkpoint(activeGame=attempt)
                        result = run_logged([
                            manifest['python'], ROOT / 'benchmarks/misty_soft_selection/match.py',
                            '--manifest', manifest_path, '--seed', seed, '--color', color,
                            '--base', spec['base'], '--increment', spec['increment'],
                            '--max-plies', spec['maxPlies'], '--output', folder / 'game'],
                            folder, 0, timeout=spec['maxGameSeconds'], slot_fd=slot)
                        attempt.update(status='completed' if not result['returncode'] else 'failed',
                                       returncode=result['returncode'])
                        checkpoint()
                        game = json.loads((folder / 'game/summary.json').read_text())['games'][0]
                        audit = json.loads((folder / 'game/audit.json').read_text())
                        game['replay'] = str((folder / 'game' / game['replay']).relative_to(out))
                        games.append(game)
                        audits.append(audit)
                        scores = [game['score'] for game in games]
                        interval = bootstrap_pairs(games)
                        clean = not any(any(audit.get(key) for key in (
                            'candidateForfeits', 'opponentForfeits', 'clockAnomalies',
                            'overshoots', 'memoryViolations', 'missingMetrics', 'guardContractFailures')) for audit in audits)
                        total = dict(games=len(games), expectedGames=spec['games'],
                            points=sum(scores), wins=scores.count(1.), draws=scores.count(.5),
                            losses=scores.count(0.), failures=sum(g['failure'] is not None for g in games),
                            partial=len(games) != spec['games'], cleanAudits=clean,
                            pairedBootstrap95=interval,
                            emergencyDecisions=sum(a['emergencyDecisions'] for a in audits),
                            kingGuardOverrides=sum(a['kingGuardOverrides'] for a in audits),
                            goalPoints=20, goalAchieved=False, advancementEligible=False)
                        complete_clean = not total['partial'] and not total['failures'] and clean and not result['returncode']
                        if stage == 'screen' and complete_clean:
                            total['goalAchieved'] = total['points'] >= plan['goalPoints']
                            total['advancementEligible'] = total['points'] >= 15
                        progress['stages'][stage] = total
                        save(out / (stage + '-summary.json'), dict(results=total, games=games, audits=audits))
                        checkpoint(activeGame=None)
                        print(stage, total, flush=True)
                        if result['returncode'] or not clean:
                            raise RuntimeError('Match/integrity/clock/provenance failure; preserve and stop')
            verify_files(plan)
            verify_files(manifest)
            checkpoint(status='complete; no promotion',
                       goalAchieved=progress['stages']['screen']['goalAchieved'])
    except BaseException as error:
        if progress.get('activeGame'):
            progress['activeGame']['status'] = 'failed; no reroll'
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
