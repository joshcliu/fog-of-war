"""Verify instrumentation using the actual V7 controller and native guard."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_deadline_trace.trace import fixtures


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    a = parser.parse_args()
    plan = json.loads(a.plan.read_text())
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    a.output.mkdir(parents=True, exist_ok=False)
    fixtures(a.output/'counter-checks.json')
    parity = []
    for seed in range(plan['diagnosticSeed'], plan['diagnosticSeed']+2):
        rows = []
        for label, extra in [('frozen', []), ('instrumented', ['--instrumented'])]:
            command = [manifest['python'], str(ROOT/'benchmarks/misty_deadline_live/fixed_probe.py'),
                '--case', str(ROOT/plan['parityCase']), '--seed', str(seed),
                '--stockfish', manifest['stockfish'], *extra]
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            (a.output/f'{seed}-{label}.stdout').write_text(result.stdout)
            (a.output/f'{seed}-{label}.stderr').write_text(result.stderr)
            assert result.returncode==0, result.stderr[-2000:]
            rows.append(json.loads(result.stdout.strip().splitlines()[-1]))
        assert rows[0]==rows[1], 'instrumentation changed fixed-work result'
        assert rows[0]['roots']==32 and rows[0]['iterations']==8
        parity.append(dict(seed=seed, matched=True, roots=32, iterations=8))
    (a.output/'gate.json').write_text(json.dumps(dict(passed=True, parity=parity,
        actualV7ControllerAndRiskGuard=True, strengthEvidence=False), indent=2)+'\n')


if __name__ == '__main__':
    main()
