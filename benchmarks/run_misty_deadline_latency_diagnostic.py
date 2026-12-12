"""One locked frozen-V7 profiling pass. Never launches games or changes limits."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args()
    plan = json.loads(a.plan.read_text())
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    with compute_slot(plan['id']) as fd:
        try:
            verify_files(plan)
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            verify_files(manifest)
            save(out/'hardware.json', hardware_gate())
            save(out/'protocol.json', plan)
            save(out/'provenance.json', dict(protocolSha256=sha(a.plan), manifestSha256=sha(ROOT/plan['manifest'])))
            probe = ROOT/'benchmarks/misty_deadline_trace/trace.py'
            result = run_logged([manifest['python'], probe, '--fixtures', '--output', out/'fixtures.json'],
                out/'fixtures-process', 0, timeout=30, slot_fd=fd)
            if result['returncode']:
                raise RuntimeError('Instrumentation fixture failed')
            summaries = []
            for i, case in enumerate(plan['cases']):
                name = Path(case).stem
                save(out/'progress.json', dict(status='profiling', case=name, completed=len(summaries)))
                result = run_logged([manifest['python'], probe, '--case', ROOT/case,
                    '--stockfish', manifest['stockfish'], '--seed', plan['seed']+i, '--output', out/name],
                    out/(name+'-process'), 0, timeout=plan['perCaseTimeout'], slot_fd=fd)
                if result['returncode']:
                    raise RuntimeError('Profiling process failed; no retries')
                summary = json.loads((out/name/'summary.json').read_text())
                if summary['maxVAS'] > 6*1024**3:
                    raise RuntimeError('Measured memory gate failed')
                summaries.append(summary)
            verify_files(plan)
            verify_files(manifest)
            save(out/'progress.json', dict(status='complete; diagnostic only', results=summaries, strengthEvidence=False))
        except BaseException as exc:
            save(out/'progress.json', dict(status='failed; review required; no retries', error=repr(exc), strengthEvidence=False))
            raise


if __name__ == '__main__':
    main()
