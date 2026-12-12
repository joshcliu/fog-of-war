"""Separate locked Mac mechanism pilot, never a Linux strength result."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    with locked_job(a.plan) as job:
        results = {}
        for trial in plan['diagnostics']:
            folder = job.run(trial['id'], [job.runtime['pythonPath'],
                ROOT/'benchmarks/misty_time_allocation/probe.py', '--plan', a.plan.resolve(),
                *trial['args'], '--output', job.out/trial['id']], 60)
            results[trial['id']] = json.loads((folder/'result.json').read_text())
            assert results[trial['id']]['passed']
        for seed in plan['paritySeeds']:
            assert results[f'parity-{seed}-parent']['fingerprint'] == results[f'parity-{seed}-off']['fingerprint']
        groups = []
        for i, case in enumerate(plan['cases']):
            arms = {arm:results[f'case-{i}-{arm}'] for arm in ('parent','conservative','moderate','aggressive')}
            assert all(v['before'] == arms['parent']['before'] for v in arms.values())
            assert all(v['fingerprint']['roots'] == arms['parent']['fingerprint']['roots'] for v in arms.values())
            groups.append(dict(case=case['id'], arms=arms))
        save(job.out/'gate.json', dict(passed=True, processes=len(results), groups=groups,
            studyProtocolSha256=sha(ROOT/plan['studyProtocol']),
            diagnosticsOnly=True, strengthEvidence=False, next='Separate Linux validation before any full-game screen.'))


if __name__ == '__main__': main()
