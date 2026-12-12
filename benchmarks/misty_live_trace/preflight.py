"""Check instrumentation identity and distinguish a known wait from CPU work."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_live_trace.instrument import Tracer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    args.output.mkdir(parents=True, exist_ok=False)
    tracer = Tracer()
    tracer.timed(lambda: time.sleep(.08), 'known-wait')()
    def work():
        end = time.process_time() + .08
        while time.process_time() < end:
            pass
        return 17
    assert tracer.timed(work, 'known-work')() == 17
    wait, cpu = tracer.stats['known-wait'], tracer.stats['known-work']
    assert wait['maxWall'] >= .075 and wait['cpuAtMaxWall'] < .025
    assert cpu['cpuAtMaxWall'] >= .075
    def fail():
        raise ValueError('sentinel')
    try:
        tracer.timed(fail, 'exception')()
    except ValueError as exc:
        assert str(exc) == 'sentinel'
    else:
        raise AssertionError('instrumentation masked exception')
    (args.output/'counter-checks.json').write_text(json.dumps(tracer.stats, indent=2)+'\n')
    parity = []
    for seed in range(plan['diagnosticSeed'], plan['diagnosticSeed']+2):
        results = []
        for label, script, extra in (
            ('frozen', 'benchmarks/misty_uci/multiroot_probe.py', []),
            ('instrumented', 'benchmarks/misty_live_trace/adapter.py', ['--fixed-probe']),
        ):
            command = [manifest['python'], str(ROOT/script), *extra, '--bounded',
                '--case', str(ROOT/plan['parityCase']), '--seed', str(seed), '--stockfish', manifest['stockfish']]
            result = subprocess.run(command, capture_output=True, text=True, timeout=120)
            (args.output/f'{seed}-{label}.stdout').write_text(result.stdout)
            (args.output/f'{seed}-{label}.stderr').write_text(result.stderr)
            assert result.returncode == 0, result.stderr[-2000:]
            results.append(json.loads(result.stdout.strip().splitlines()[-1]))
        assert results[0] == results[1], 'Instrumentation changed fixed-work result'
        assert results[0]['roots'] == 32 and results[0]['iterations'] == 8
        parity.append(dict(seed=seed, matched=True, roots=32, iterations=8))
    (args.output/'gate.json').write_text(json.dumps(dict(passed=True, parity=parity,
        countersSeparateKnownWaitAndWork=True, strengthEvidence=False), indent=2)+'\n')


if __name__ == '__main__':
    main()
