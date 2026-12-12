"""Engine-free closed-result audit, including independent timing-gate arithmetic."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_live_objective.closed_review import run as base_review


def run(path):
    report = base_review(path)
    plan = json.loads(path.read_text())
    out = ROOT/plan['output']
    contracts = json.loads((out/'contracts/result.json').read_text())
    assert contracts['cache']['passed'] and len(contracts['cache']['rejected']) == 5
    cached = reference = 0.
    details = []
    for index in range(2):
        result = json.loads((out/f'probe-{index}-observer/result.json').read_text())
        trace = result['trace']
        assert trace['referenceMatches'] == trace['readouts'] == 4
        bench = trace['benchmark']
        assert bench['readsPerBlock'] == 128 and bench['blocksPerArm'] == 4
        assert bench['actionUnaffected'] and not bench['strengthEvidence']
        assert len(bench['seconds']['cached']) == len(bench['seconds']['reference']) == 4
        c, r = [sum(bench['seconds'][name]) for name in ('cached', 'reference')]
        assert c > 0 and r > 0 and abs(c/r-bench['ratio']) < 1e-12
        assert c/r <= 1.1
        cached += c
        reference += r
        details.append(dict(index=index,ratio=c/r,cachedSeconds=c,referenceSeconds=r))
    gate = json.loads((out/'preflight.json').read_text())
    assert cached/reference <= .8 and abs(gate['cachedRatio']-cached/reference) < 1e-12
    assert abs(gate['cachedReadoutSeconds']-cached) < 1e-12
    assert abs(gate['referenceReadoutSeconds']-reference) < 1e-12
    report.update(cachedReadoutRatio=cached/reference,referenceEqualityChecks=8,readoutComparisons=details)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    report = run(args.plan)
    with args.output.open('x') as handle:
        json.dump(report, handle, indent=2)
        handle.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'games'}))
