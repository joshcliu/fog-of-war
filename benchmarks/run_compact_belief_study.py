"""One independent compact-belief candidate: preflight, 8 safety, 24 screen.

Unique output, exclusive source/compute ownership, no automatic confirmation.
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
from compact_belief.build import build
from compact_belief.audit import audit_metrics

PLAN = ROOT/'benchmarks/plans/sketch5-compact-belief-v3-2026-10-28.json'


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, default=PLAN)
    args = parser.parse_args();plan_path = args.plan.resolve()
    plan = json.loads(plan_path.read_text());out = ROOT/plan['output']
    if out.parent != ROOT/'results' or not out.name.startswith('sketch5-compact-belief-'):
        raise ValueError('Use unique compact-belief output')
    out.mkdir(exist_ok=False)
    progress = dict(startedAt=datetime.now(timezone.utc).isoformat(), pid=os.getpid(),
                    protocolSha256=sha(plan_path), stages={}, promotion=False, confirmationLaunched=False)

    def checkpoint(**values):
        progress.update(values, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)

    checkpoint(status='waiting for compute slot')
    try:
        with compute_slot('Compact private knowledge backup: preflight and serial screen') as fd:
            hardware_gate();started = time.monotonic();end = started+plan['resources']['hardWallSeconds']
            frozen = json.loads((LINUX/'locked-plan.json').read_text());verify_files(frozen)
            checkpoint(status='building and validating compact backup')
            result = run_logged([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                                 '-p', 'test_compact_belief.py', '-v'], out/'audit-tests', 0,
                                slot_fd=fd, timeout=180)
            if result['returncode']:
                raise ValueError('Compact audit unit tests failed')
            candidate = build(out, fd)
            # Failed v2 history is a development regression only, never a rerun
            # of the forfeited game or part of v3's held-out strength evidence.
            regression = plan.get('engineRegression')
            if regression:
                source = ROOT/regression['privateHistory']
                if sha(source) != regression['sha256']:
                    raise ValueError('Development regression source changed')
                frames = json.loads(source.read_text())['frames'];lines = ['0']
                for i, frame in enumerate(frames):
                    lines.append('observe '+frame['black'])
                    if i%2 and i+1<len(frames):lines.append('move '+frames[i+1]['move'])
                result = run_logged([out/'preflight/engine-probe', candidate/'reference/assets/stockfish14'],
                                    out/'engine-regression', 0, slot_fd=fd, timeout=120,
                                    input_text='\n'.join(lines)+'\n')
                if result['returncode']:
                    raise ValueError('Evaluator regression process failed')
                row = json.loads((out/'engine-regression/stdout.txt').read_text())
                if row.get('error') or row.get('tested',0)<1024:
                    raise ValueError('Evaluator development regression failed: '+str(row))
            files = [plan_path, Path(__file__), ROOT/'tests/test_compact_belief.py',
                     ROOT/'benchmarks/reference_match.py', ROOT/'benchmarks/run_depth_eval.py',
                     ROOT/'benchmarks/run_coverage_value_study.py', ROOT/'benchmarks/run_aux_recovery_study.py',
                     ROOT/'benchmarks/sketch5_parallel.py', ROOT/'benchmarks/compute_slot.py',
                     ROOT/'benchmarks/run_clock_smoke.py', ROOT/'benchmarks/time_management/replay_probe.cpp',
                     ROOT/'benchmarks/belief_preservation/diagnostic.py', ROOT/'benchmarks/belief_preservation/audit.py',
                     ROOT/'reference/belief.py', ROOT/'agent/belief.py', ROOT/'vendor/mit-starter/referee.py',
                     ROOT/'scripts/remote_worker.py']
            files.extend(ROOT/case['source'] for case in plan['diagnostic']['authentic'])
            if regression:files.append(ROOT/regression['privateHistory'])
            for folder in (candidate, out/'preflight', ROOT/'benchmarks/compact_belief'):
                files.extend(p for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts)
            locked = {'expectedFilesSha256': {str(p.relative_to(ROOT)): sha(p) for p in files}}
            save(out/'locked-artifacts.json', locked)

            def verify():
                verify_files(frozen);verify_files(locked)
                if time.monotonic() >= end:
                    raise TimeoutError('Study wall budget exceeded; preserve partial')

            verify();checkpoint(status='private-history correctness and availability diagnostic',
                                candidateBinarySha256=sha(candidate/'reference/assets/obscuro'))
            with (ROOT/'results'/('.'+plan['id']+'-data-claim.json')).open('x') as handle:
                json.dump({'output': str(out), 'protocolSha256': sha(plan_path)}, handle)
            result = run_logged([sys.executable, '-u', ROOT/'benchmarks/compact_belief/diagnostic.py',
                                 out, plan_path, fd], out/'diagnostic-driver', 0, slot_fd=fd,
                                timeout=min(plan['preflight']['maxSeconds']-(time.monotonic()-started), end-time.monotonic()))
            if result['returncode']:
                raise ValueError('Private diagnostic failed; no games')
            diagnostic = json.loads((out/'diagnostic-summary.json').read_text());verify()
            if not diagnostic['passesGate']:
                checkpoint(status='complete; diagnostic availability gate failed; no games');return
            records = [];all_audits = []
            for stage in ('safety', 'screen'):
                spec = plan[stage];reports = []
                for seed in range(spec['seedStart'], spec['seedStart']+spec['games']//2):
                    verify();hardware_gate()
                    folder = out/'matches'/f'{stage}-{seed}'
                    checkpoint(status=stage, activeGame={'seed': seed, 'colors': 'both'})
                    command = [sys.executable, '-u', ROOT/'benchmarks/reference_match.py',
                               '--candidate', 'research', '--opponent', 'research',
                               '--candidate-root', candidate, '--baseline-root', LINUX/'incumbent',
                               '--pairs', 1, '--colors', 'both', '--seed', seed, '--seconds', 1,
                               '--worlds', 256, '--opponent-worlds', 256, '--capacity', 1000000,
                               '--retained-worlds', 4096, '--recovery-checkpoints', 0,
                               '--base-time', spec['baseSeconds'], '--increment', spec['incrementSeconds'],
                               '--max-plies', 1000, '--opponent-arg=--retained-worlds', '--opponent-arg=4096',
                               '--candidate-arg=--compact-backup', '--output', folder/'game']
                    result = run_logged(command, folder, 0, slot_fd=fd,
                                        timeout=min(plan['resources']['maxPairSeconds'], end-time.monotonic()))
                    if not (folder/'game/summary.json').exists():
                        raise ValueError('No match summary; preserve failed process')
                    data = json.loads((folder/'game/summary.json').read_text())
                    report = audit_pair(folder/'game', spec['incrementSeconds']);report.update(result)
                    save(folder/'clock-audit.json', report);reports.append(report)
                    total = aggregate(reports, spec['games']);progress['stages'][stage] = total
                    checkpoint(activeGame=None)
                    work = [audit_metrics(game['metrics']) for game in data['games']]
                    save(folder/'compact-audit.json', work)
                    verify()
                    print(stage, total['games'], 'games;', total['points'], 'points', flush=True)
                    if stage == 'screen':
                        records.extend(dict(game, folder=str((folder/'game').relative_to(ROOT))) for game in data['games'])
                        all_audits.extend(work)
                    if result['returncode'] or not total['clean']:
                        raise ValueError('Process/forfeit/clock failure; preserve all results')
                total['passesGate'] = screen_passed(total) if stage == 'screen' else total['complete'] and total['clean']
                save(out/(stage+'-summary.json'), total);checkpoint()
            save(out/'screen-compact-audit.json', {key: sum(x[key] for x in all_audits) for key in all_audits[0]})
            # All losses and one win per color, with private views for review.
            selected = [];won = set()
            for game in records:
                if game['score'] != 0 and game['color'] in won:
                    continue
                if game['score'] == 1:
                    won.add(game['color'])
                replay = json.loads((ROOT/game['folder']/game['replay']).read_text())
                decisions = []
                for i, metric in enumerate(game['metrics']):
                    ply = 2*i+(game['color']=='black');frame = replay['frames'][ply]
                    decisions.append(dict(ply=ply, privateView=frame[game['color']], **metric))
                selected.append(dict(seed=game['seed'], color=game['color'], score=game['score'],
                                     replay=game['folder']+'/'+game['replay'], decisions=decisions))
            save(out/'screen-review.json', dict(causalClaims=False, games=selected))
            checkpoint(status='complete; '+('eligible for separately registered confirmation' if total['passesGate']
                                           else 'screen below advancement gate'))
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error));raise


if __name__ == '__main__':
    main()
