"""Bounded instrumented live games to locate a frozen candidate's timing fault."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', startedAt=datetime.now(timezone.utc).isoformat(),
                    games=[], strengthEvidence=False, promotion=False)
    def checkpoint(**fields):
        progress.update(fields, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan)
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            verify_files(manifest)
            save(out/'protocol.json', plan)
            save(out/'provenance.json', dict(protocolSha256=sha(args.plan),
                                           manifestSha256=sha(ROOT/plan['manifest'])))
            save(out/'hardware.json', hardware_gate())
            flag = Path('/proc/sys/kernel/sched_schedstats')
            save(out/'scheduler-config.json', dict(schedstats=flag.read_text().strip() if flag.exists() else None))
            checkpoint(status='instrumentation integrity checks')
            result = run_logged([manifest['python'], ROOT/'benchmarks/misty_deadline_live/preflight.py',
                '--plan', args.plan, '--output', out/'preflight'], out/'preflight-process', 0,
                timeout=600, slot_fd=fd)
            if result['returncode']:
                raise RuntimeError('Instrumentation check failed; no games')
            gate = json.loads((out/'preflight/gate.json').read_text())
            assert gate['passed']
            checkpoint(status='diagnostic games', preflight=gate)
            for seed in range(plan['seedPairs'][0], plan['seedPairs'][1]+1):
                for color in ('black', 'white'):
                    verify_files(plan)
                    verify_files(manifest)
                    hardware_gate()
                    folder = out/f'matches/{seed}-{color}'
                    checkpoint(activeGame=dict(seed=seed, color=color))
                    result = run_logged([manifest['python'], ROOT/'benchmarks/misty_deadline_live/match.py',
                        '--manifest', ROOT/plan['manifest'], '--seed', seed, '--color', color,
                        '--base', plan['base'], '--increment', plan['increment'],
                        '--max-plies', plan['maxPlies'], '--output', folder/'game'], folder, 0,
                        timeout=plan['maxGameSeconds'], slot_fd=fd)
                    summary = json.loads((folder/'game/summary.json').read_text())['games'][0]
                    audit = json.loads((folder/'game/audit.json').read_text())
                    progress['games'].append(dict(seed=seed, color=color, score=summary['score'],
                        reason=summary['reason'], failure=summary['failure'], plies=summary['plies'],
                        audit=audit, replay=str((folder/'game'/summary['replay']).relative_to(out))))
                    checkpoint(activeGame=None)
                    if result['returncode']:
                        raise RuntimeError('Diagnostic infrastructure/provenance/forfeit failure; stop')
                    if audit['overshoots']:
                        checkpoint(status='complete; timing failure captured; review before any new work')
                        return
            checkpoint(status='complete; no overrun reproduced; no extension or games authorized')
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
