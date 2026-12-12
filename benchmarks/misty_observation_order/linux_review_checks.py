"""Corruption tests against sealed Mac evidence; no bot or native execution."""
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_observation_order.linux_review import native_summary, controller_summary, controller_labels


def read(p): return json.loads(Path(p).read_text())


def main():
    nplan = read(ROOT/'benchmarks/plans/local-misty-observation-order-2026-11-11-v3.json')
    native = read(ROOT/nplan['output']/'fixed-work-throughput/result.json')
    assert native_summary(nplan, native)['passed']
    cplan = read(ROOT/'benchmarks/plans/local-misty-observation-order-controller-2026-11-11-v1.json')
    out = ROOT/cplan['output']
    rows = {label: (read(out/label/'result.json'), read(out/label/'decision.json')) for label in controller_labels(cplan)}
    assert controller_summary(cplan, rows)['passed']
    rejected = []
    def reject(label, operation):
        try: operation()
        except (AssertionError, ValueError, KeyError, ZeroDivisionError): rejected.append(label)
        else: raise AssertionError('Corruption accepted: '+label)
    for label, alter in [
        ('missing native prefix', lambda d: d['cases'].pop()),
        ('missing paired trial', lambda d: d['cases'][0]['trials'].pop()),
        ('wrong native seed', lambda d: d['cases'][0]['trials'][0].update(seed=-1)),
        ('NaN timing', lambda d: d['cases'][0]['trials'][0].update(parentSeconds=float('nan'))),
        ('zero timing', lambda d: d['cases'][0]['trials'][0].update(candidateSeconds=0)),
        ('inflated speed', lambda d: d.update(geometricSpeedup=9.)),
        ('fake lower bound', lambda d: d.update(paired95Interval=[2.,3.])),
        ('wrong per-case median', lambda d: d['cases'][0].update(medianSpeedup=8.)),
    ]:
        data = copy.deepcopy(native); alter(data)
        reject(label, lambda: native_summary(nplan, data))
    for label, alter in [
        ('missing controller process', lambda d: d.pop('timed-3-1-off')),
        ('wrong controller seed', lambda d: d['fixed-0-0-on'][0].update(seed=-1)),
        ('changed pre-search support', lambda d: d['fixed-0-0-on'][0]['before'].update(digest='wrong')),
        ('changed off policy', lambda d: d['fixed-0-0-off'][0]['fingerprint'].update(rng='wrong')),
        ('partial checkpoint published', lambda d: d['fixed-0-0-checkpoint-cancel'][1].update(completedPolicyRetained=False)),
        ('root cancellation searched', lambda d: d['fixed-0-0-root-cancel'][1].update(iterations=1)),
        ('deadline overrun', lambda d: d['timed-0-0-on'][1].update(decisionSeconds=99.)),
        ('wrong work counter', lambda d: d['timed-0-0-on'][0].update(workUnits=999999)),
        ('engine crash hidden', lambda d: d['fixed-0-0-on'][1]['uci'].update(hardKills=1)),
    ]:
        data = copy.deepcopy(rows); alter(data)
        reject(label, lambda: controller_summary(cplan, data))
    print(json.dumps(dict(passed=True, rejectedCorruptions=len(rejected), cases=rejected,
        sourceSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        reviewerSha256=hashlib.sha256((ROOT/'benchmarks/misty_observation_order/linux_review.py').read_bytes()).hexdigest(),
        sourceEvidence='Sealed Mac diagnostics used only to test passive calculations; no Linux result claimed.',
        newGames=0, engineCalls=0), indent=2))


if __name__ == '__main__': main()
