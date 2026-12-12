"""Two pinned lanes, fixed work only; this does not authorize parallel timed games."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from sketch5_parallel import hardware_gate, run_logged, save, sha
from run_depth_eval import verify_files

PLAN = ROOT / 'benchmarks/plans/sketch5-misty-root-diagnostic-2026-10-29.json'


def main():
    plan = json.loads(PLAN.read_text())
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting for slot', startedAt=datetime.now(timezone.utc).isoformat(),
                    completed=0, expected=32, strengthEvidence=False)
    def checkpoint(**kw):
        progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)
    checkpoint()
    try:
        with compute_slot('Misty 32/256-root fixed-work diagnostic, two lanes') as fd:
            verify_files(plan)
            manifest = json.loads((ROOT / plan['installationManifest']).read_text())
            verify_files(manifest)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'protocol.json', plan)
            save(out / 'provenance.json', dict(protocolSha256=sha(PLAN),
                 installationManifestSha256=sha(ROOT / plan['installationManifest']),
                 expectedFilesSha256={**plan['expectedFilesSha256'], **manifest['expectedFilesSha256']}))
            deadline = time.monotonic() + plan['hardWallSeconds']
            rows = []
            for index, case in enumerate(plan['cases']):
                for roots in (32, 256):
                    # Alternate condition order to reduce systematic warmup/load bias.
                    for workers in ((1, 2) if (index + roots // 32) % 2 else (2, 1)):
                        hardware_gate()
                        def evaluate(lane):
                            target = out / f"{case['id']}-roots{roots}-workers{workers}-lane{lane}"
                            result = target / 'result.json'
                            command = [manifest['python'], ROOT / 'benchmarks/misty_variants/probe.py',
                                '--case', ROOT / case['path'], '--stockfish', manifest['stockfish'],
                                '--roots', str(roots), '--seed', str(1010001 + 2 * index + lane),
                                '--output', result]
                            remaining = deadline - time.monotonic()
                            if remaining <= 0:
                                raise TimeoutError('Registered diagnostic wall budget exhausted')
                            execution = run_logged(command, target, lane, timeout=min(180, remaining), slot_fd=fd)
                            if execution['returncode']:
                                raise RuntimeError('Probe failed; no silent reruns: ' + str(target))
                            row = json.loads(result.read_text())
                            return dict(row, lane=lane, workers=workers, execution=execution)
                        # Only the parent writes shared progress; worker outputs are separate.
                        checkpoint(status='diagnostic', currentCase=case['id'], roots=roots, workers=workers)
                        if workers == 1:
                            block = [evaluate(lane) for lane in range(2)]
                        else:
                            with ThreadPoolExecutor(max_workers=2) as pool:
                                block = list(pool.map(evaluate, range(2)))
                        rows.extend(block)
                        save(out / 'results.json', rows)
                        checkpoint(completed=len(rows))
            comparisons = []
            for case in plan['cases']:
                for roots in (32, 256):
                    for lane in range(2):
                        matching = [r for r in rows if r['case'] == case['id'] and r['requestedRoots'] == roots and r['lane'] == lane]
                        a = next(r for r in matching if r['workers'] == 1)
                        b = next(r for r in matching if r['workers'] == 2)
                        equal = all(a[k] == b[k] for k in ('actualRoots', 'iterations', 'treeNodes', 'move', 'policy', 'value', 'beliefSize'))
                        comparisons.append(dict(case=case['id'], roots=roots, lane=lane, fixedWorkEqual=equal,
                                                parallelToSoloSeconds=b['searchSeconds'] / a['searchSeconds']))
            verify_files(plan); verify_files(manifest)
            save(out / 'comparison.json', dict(comparisons=comparisons,
                fixedWorkParity=all(c['fixedWorkEqual'] for c in comparisons),
                parallelStrengthApproved=False, strengthEvidence=False))
            checkpoint(status='complete', fixedWorkParity=all(c['fixedWorkEqual'] for c in comparisons),
                       parallelStrengthApproved=False)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
