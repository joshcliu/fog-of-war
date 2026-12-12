"""Bounded own-process native CPU profiles; no elevated profiler access."""
import argparse
import json
from pathlib import Path
import shutil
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
    with compute_slot(plan['id']) as fd:
        try:
            verify_files(plan)
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            verify_files(manifest)
            save(out/'hardware.json', hardware_gate())
            save(out/'protocol.json', plan)
            save(out/'provenance.json', dict(protocolSha256=sha(args.plan), manifestSha256=sha(ROOT/plan['manifest'])))
            perf = shutil.which('perf')
            flag = Path('/proc/sys/kernel/perf_event_paranoid')
            save(out/'profiler-access.json', dict(perf=perf, paranoid=flag.read_text().strip() if flag.exists() else None))
            if perf is None:
                save(out/'progress.json', dict(status='unavailable; perf not installed; no replay launched', strengthEvidence=False))
                return
            def profile(command, folder, timeout):
                return run_logged([perf, 'record', '--no-inherit', '-e', 'cpu-clock:u', '-F', '199',
                    '--call-graph', 'dwarf,8192', '-o', folder/'perf.data', '--', *command],
                    folder/'process', 0, timeout=timeout, slot_fd=fd)
            fixture = out/'fixture'
            fixture.mkdir()
            result = profile([manifest['python'], '-c',
                'import time; end=time.process_time()+.2\nwhile time.process_time()<end: pass'], fixture, 20)
            if result['returncode']:
                save(out/'progress.json', dict(status='unavailable; profiler fixture failed; no replay launched',
                    execution=result, strengthEvidence=False))
                return
            summaries = []
            for index, case in enumerate(plan['cases']):
                name = Path(case).stem
                folder = out/name
                folder.mkdir()
                save(out/'progress.json', dict(status='profiling private history', case=name, completed=len(summaries)))
                result = profile([manifest['python'], ROOT/'benchmarks/misty_deadline_trace/trace.py',
                    '--case', ROOT/case, '--seed', plan['seed']+index, '--stockfish', manifest['stockfish'],
                    '--output', folder/'replay'], folder, plan['perCaseTimeout'])
                if result['returncode']:
                    raise RuntimeError('Native profiling failed; no retry')
                if (folder/'perf.data').stat().st_size > plan['maxProfileBytes']:
                    raise RuntimeError('Profile output exceeded declared bound; stop')
                report = run_logged([perf, 'report', '--stdio', '--no-children', '--sort', 'dso,symbol',
                    '-i', folder/'perf.data'], folder/'report', 0, timeout=60, slot_fd=fd)
                if report['returncode']:
                    raise RuntimeError('Profile decoding failed')
                summary = json.loads((folder/'replay/summary.json').read_text())
                if summary['maxVAS'] >= 6*1024**3:
                    raise RuntimeError('Measured memory gate failed')
                summaries.append(summary)
            verify_files(plan)
            verify_files(manifest)
            save(out/'progress.json', dict(status='complete; native diagnostic only', results=summaries, strengthEvidence=False))
        except BaseException as exc:
            save(out/'progress.json', dict(status='failed; review required; no retries', error=repr(exc), strengthEvidence=False))
            raise


if __name__ == '__main__':
    main()
