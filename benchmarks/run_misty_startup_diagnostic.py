"""One bounded frozen-source startup diagnostic, never a strength evaluation."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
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
    state = dict(status='waiting', trials=[], strengthEvidence=False)
    def checkpoint(**fields):
        state.update(fields, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)
    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan)
            manifest_path = ROOT/plan['manifest']
            manifest = json.loads(manifest_path.read_text())
            verify_files(manifest)
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            save(out/'provenance.json', dict(protocolSha256=sha(args.plan), manifestSha256=sha(manifest_path)))
            def probe(label, seed, side, fixture=None):
                output = out/(label+'.json')
                command = [manifest['python'], ROOT/'benchmarks/misty_startup_trace/probe.py',
                    '--manifest', manifest_path, '--seed', seed, '--side', side, '--output', output]
                if fixture:
                    command += ['--fixture', fixture]
                result = run_logged(command, out/label, 0, timeout=18, slot_fd=fd)
                if result['returncode']:
                    raise RuntimeError('Diagnostic process failure; preserve evidence, no retry')
                return json.loads(output.read_text())
            checkpoint(status='instrumentation fixtures')
            for i, fixture in enumerate(('success', 'stall')):
                probe('fixture-'+fixture, plan['seedStart']+i, 'white', fixture)
            checkpoint(status='startup trials')
            for i in range(plan['trials']):
                verify_files(manifest)
                row = probe('trial-'+str(i), plan['seedStart']+100+i, 'white' if i%2==0 else 'black')
                state['trials'].append(dict(trial=i, side=row['side'], seconds=row['seconds'], error=row['error']))
                checkpoint()
            checkpoint(status='private replay audit')
            result = run_logged([manifest['python'], ROOT/'benchmarks/misty_startup_trace/replay_audit.py',
                '--summary', ROOT/plan['safetySummary'], '--output', out/'replay-audit.json'],
                out/'replay-audit', 0, timeout=60, slot_fd=fd)
            if result['returncode']:
                raise RuntimeError('Replay integrity failure; stop')
            seconds = [r['seconds'] for r in state['trials']]
            checkpoint(status='complete; diagnostic only; no automatic games',
                failures=sum(r['error'] is not None for r in state['trials']),
                medianSeconds=statistics.median(seconds), maximumSeconds=max(seconds))
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
