"""Independent exact-support and saved-parent backlog bots; one serial cohort.

Sketch5 only. Unique output and data claim; no resumption, overwrite, automatic
confirmation or default promotion. All stages acquire the parent compute slot.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import LINUX, hardware_gate, run_logged, save, sha
from run_depth_eval import audit_pair, verify_files
from run_coverage_value_study import aggregate, screen_passed
from belief_preservation.build import build
from belief_preservation.audit import audit_metrics

PLAN = ROOT/'benchmarks/plans/sketch5-belief-preservation-2026-10-27.json'


def review_packet(out, games, mode):
    selected = [];won_colors = set()
    for game in games:
        if game['score'] != 0 and game['color'] in won_colors:
            continue
        if game['score'] == 1:
            won_colors.add(game['color'])
        path = out/'matches'/f"screen-{mode}-{game['seed']}"/'game'/game['replay']
        replay = json.loads(path.read_text());decisions = []
        for i, metric in enumerate(game['metrics']):
            ply = 2*i + (game['color'] == 'black')
            if ply >= len(replay['frames']):
                continue
            frame = replay['frames'][ply]
            decisions.append({'ply': ply, 'privateView': frame[game['color']], 'move': metric.get('move'),
                              **{k:v for k,v in metric.items() if k.startswith('preservation') or
                                 k in ('fallback', 'positions', 'rootWorlds', 'clockAtPrompt', 'decisionSeconds')}})
        selected.append({'seed': game['seed'], 'color': game['color'], 'score': game['score'],
                         'reason': game['reason'], 'replay': str(path.relative_to(ROOT)), 'decisions': decisions})
    save(out/('screen-'+mode+'-review.json'), {'causalClaims': False, 'games': selected})


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    parser.add_argument('--preflight-only', action='store_true')
    args = parser.parse_args()
    plan = json.loads(PLAN.read_text())
    out = (args.output or ROOT/plan['output']).resolve()
    if out.parent != ROOT/'results' or not out.name.startswith('sketch5-belief-preservation-'):
        raise ValueError('Use a new versioned preservation output')
    out.mkdir(exist_ok=False)
    progress = dict(startedAt=datetime.now(timezone.utc).isoformat(), pid=os.getpid(),
                    protocolSha256=sha(PLAN), stages={}, promotion=False, confirmationLaunched=False)

    def checkpoint(**values):
        progress.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)

    checkpoint(status='waiting for source/compute slot')
    try:
        with compute_slot('Independent exact-support and deferred-parent cohort') as fd:
            hardware_gate()
            start = time.monotonic()
            end = start + plan['resources']['hardWallSeconds']
            frozen = json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            checkpoint(status='building independent candidate modes')
            result = run_logged([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                                 '-p', 'test_belief_preservation.py', '-v'], out/'audit-tests', 0,
                                slot_fd=fd, timeout=180)
            if result['returncode']:
                raise ValueError('Audit/gate tests failed')
            candidate = build(out, fd)
            # Include the launcher/harness and every frozen experiment input.
            files = [PLAN, Path(__file__), ROOT/'tests/test_belief_preservation.py',
                     ROOT/'benchmarks/reference_match.py', ROOT/'benchmarks/run_depth_eval.py',
                     ROOT/'benchmarks/run_coverage_value_study.py', ROOT/'benchmarks/run_aux_recovery_study.py',
                     ROOT/'benchmarks/sketch5_parallel.py', ROOT/'benchmarks/compute_slot.py',
                     ROOT/'benchmarks/run_clock_smoke.py', ROOT/'benchmarks/time_management/replay_probe.cpp',
                     ROOT/'reference/belief.py', ROOT/'agent/belief.py', ROOT/'vendor/mit-starter/referee.py',
                     ROOT/'scripts/remote_worker.py']
            for folder in (candidate, out/'preflight', ROOT/'benchmarks/belief_preservation'):
                files.extend(p for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
            locked = {'expectedFilesSha256': {str(p.relative_to(ROOT)): sha(p) for p in files}}
            save(out/'locked-artifacts.json', locked)

            def verify():
                verify_files(frozen);verify_files(locked)
                if time.monotonic() >= end:
                    raise TimeoutError('Registered study wall budget exhausted; preserve partial')

            verify()
            checkpoint(status='native regressions/default-off parity passed',
                       candidateBinarySha256=sha(candidate/'reference/assets/obscuro'))
            if args.preflight_only:
                checkpoint(status='preflight complete; no diagnostic or games launched');return
            with (ROOT/'results/.belief-preservation-v1-data-claim.json').open('x') as handle:
                json.dump({'output': str(out), 'protocolSha256': sha(PLAN)}, handle)
            checkpoint(status='independent Python private-history checks')
            result = run_logged([sys.executable, '-u', ROOT/'benchmarks/belief_preservation/diagnostic.py',
                                 out, PLAN, fd], out/'diagnostic-driver', 0, slot_fd=fd,
                                timeout=min(plan['preflight']['maxSeconds']-(time.monotonic()-start), end-time.monotonic()))
            if result['returncode']:
                raise ValueError('Private diagnostic failed; no strength games')
            diagnostic = json.loads((out/'diagnostic-summary.json').read_text())['arms']
            verify()
            if time.monotonic()-start > plan['preflight']['maxSeconds']:
                raise TimeoutError('Preflight/diagnostic limit exhausted')
            active = [arm for arm in plan['hypotheses'] if diagnostic[arm['id']]['passesGate']]
            if not active:
                checkpoint(status='complete; both engineering availability gates failed; no games');return
            reports = {};records = {}
            for arm in active:
                save(out/('arm-'+arm['id']+'.json'), {**arm,
                    'binarySha256': progress['candidateBinarySha256'],
                    'sourceManifest': 'locked-artifacts.json', 'combinedWithOtherArm': False})

            def play(arm, stage, seed):
                verify();hardware_gate()
                mode = arm['id'];spec = plan[stage]
                folder = out/'matches'/f'{stage}-{mode}-{seed}'
                checkpoint(status=stage, activeGame={'candidate': mode, 'seed': seed, 'colors': 'both'})
                command = [sys.executable, '-u', ROOT/'benchmarks/reference_match.py',
                           '--candidate', 'research', '--opponent', 'research',
                           '--candidate-root', candidate, '--baseline-root', LINUX/'incumbent',
                           '--pairs', 1, '--colors', 'both', '--seed', seed, '--seconds', 1,
                           '--worlds', 256, '--opponent-worlds', 256, '--capacity', 1000000,
                           '--retained-worlds', 4096, '--recovery-checkpoints', 0,
                           '--base-time', spec['baseSeconds'], '--increment', spec['incrementSeconds'],
                           '--max-plies', 1000, '--opponent-arg=--retained-worlds', '--opponent-arg=4096',
                           '--candidate-arg=--belief-storage', '--candidate-arg='+mode,
                           '--output', folder/'game']
                result = run_logged(command, folder, 0, slot_fd=fd,
                                    timeout=min(plan['resources']['maxPairSeconds'], end-time.monotonic()))
                # Audit/count results before reacting to process failures.
                if not (folder/'game/summary.json').exists():
                    raise ValueError('No match summary; preserve failed process')
                data = json.loads((folder/'game/summary.json').read_text())
                report = audit_pair(folder/'game', spec['incrementSeconds'])
                report.update(result);save(folder/'clock-audit.json', report)
                key = stage+'-'+mode
                reports.setdefault(key, []).append(report)
                records.setdefault(key, []).extend(data['games'])
                total = aggregate(reports[key], spec['gamesPerArm'])
                progress['stages'][key] = total;checkpoint(activeGame=None)
                work = [audit_metrics(game['metrics'], mode) for game in data['games']]
                save(folder/'tracking-audit.json', work)
                verify()
                print(key, total['games'], 'games;', total['points'], 'points', flush=True)
                if result['returncode'] or not total['clean']:
                    raise ValueError('Process/forfeit/clock failure; preserve all results')
                return total

            # Interleave arms by seed-pair index; never run timed games together.
            for stage in ('safety', 'screen'):
                count = plan[stage]['gamesPerArm']//2
                for index in range(count):
                    for arm in active:
                        total = play(arm, stage, arm[stage+'SeedPairs'][0]+index)
                for arm in active:
                    key = stage+'-'+arm['id'];total = progress['stages'][key]
                    total['passesGate'] = (total['complete'] and total['clean']) if stage == 'safety' else screen_passed(total)
                    save(out/(key+'-summary.json'), total)
                    if stage == 'screen':
                        review_packet(out, records[key], arm['id'])
                checkpoint()
            eligible = [arm for arm in active if progress['stages']['screen-'+arm['id']]['passesGate']]
            selected = min(eligible, key=lambda arm: (
                -progress['stages']['screen-'+arm['id']]['points'],
                progress['stages']['screen-'+arm['id']]['candidateFallbacks'],
                plan['hypotheses'].index(arm))) if eligible else None
            save(out/'selection.json', {'selected': selected['id'] if selected else None,
                 'rule': plan['selection'], 'candidateBinarySha256': progress['candidateBinarySha256'],
                 'promotion': False, 'confirmationLaunched': False})
            checkpoint(status='complete; independent screens finished; '+
                       ('fresh confirmation protocol needed' if selected else 'no candidate advanced'))
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error));raise


if __name__ == '__main__':
    main()
