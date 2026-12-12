"""Qualify private sequential deployment and CPU gate boundaries without fitting."""
import argparse
import copy
import fcntl
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher.heldout import replay, metrics, gates
from benchmarks.private_teacher.fit import write
from research.selfplay.model import Policy
from research.selfplay.bot import load


def run(output):
    torch.set_num_threads(1)
    torch.manual_seed(2111300001)
    fixture = ROOT / 'results/local-private-teacher-contracts-2026-11-14-v1/0/white-private.json'
    private = json.loads(fixture.read_text())
    model = Policy().eval()
    with (output / 'untrained.pt').open('xb') as f:
        torch.save(dict(state=model.state_dict(), memorySize=model.memory_size), f)
    restored = load(output / 'untrained.pt')
    original, costs = replay(model, private, compare_sequence=True)
    deployed, _ = replay(restored, private, compare_sequence=True)
    assert original == deployed, 'Saved deployment differs from in-memory weights'
    changed = copy.deepcopy(private)
    decision = next(iter(changed['decisions'].values()))
    decision.update(targetEligible=False, source='emergency')
    edited, _ = replay(restored, changed, compare_sequence=True)
    assert [r['logProbabilities'] for r in edited] == [r['logProbabilities'] for r in deployed]
    assert metrics(edited)['decisions'] == metrics(original)['decisions'] - 1
    # No gate can pass on merely fast but inaccurate predictions, or no late
    # decisions. Values here test selection arithmetic, not model competence.
    thresholds = dict(nllRatio=.8, minimumPostOpeningDecisions=500,
                      postOpeningTop3=.6, cpuP99Seconds=.1, cpuMaximumSeconds=.5)
    result = dict(metrics=dict(nll=2., uniformNll=3., postOpeningDecisions=500, postOpeningTop3=.6),
                  cpuSeconds=dict(p99=.1, maximum=.5), privateSequentialParity=True)
    assert all(gates(result, thresholds).values())
    result['metrics']['postOpeningDecisions'] = 499
    assert not gates(result, thresholds)['postOpening']
    result['metrics']['postOpeningDecisions'] = 500
    result['metrics']['postOpeningTop3'] = .59
    assert not gates(result, thresholds)['postOpening']
    result['metrics']['nll'] = 2.41
    assert not gates(result, thresholds)['nll']
    result['cpuSeconds']['p99'] = .101
    assert not gates(result, thresholds)['cpuP99']
    assert all(x >= 0 for x in costs)
    return dict(passed=True, modelSerializationParity=True, privateSequentialParity=True,
                eligibilityNotActorInput=True, gateBoundaryChecks=True, modelsTrained=0,
                realGameInputsConsumed=0, seed=2111300001)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    with (ROOT / 'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with compute_slot('private-teacher-deployment-contracts'):
            result = run(args.output)
            write(args.output / 'contracts.json', result)
            print(json.dumps(result))
