"""Independent closed audit of distillation artifacts and CPU predictions.

Never fits a model, changes a selected checkpoint, or launches a playing game.
Recomputes every held-out action distribution through the incremental private
interface, and audits timing arithmetic from the original pinned Linux run.
"""
import argparse
from collections import defaultdict
import fcntl
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from research.selfplay.model import Policy
from research.selfplay.private import PrivateStream, pad_actions


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def close(a, b, tolerance=1e-6):
    assert math.isfinite(float(a)) and math.isfinite(float(b))
    assert math.isclose(float(a), float(b), abs_tol=tolerance, rel_tol=tolerance), (a, b)


def summary(rows):
    labels = [r for r in rows if r['eligible']]
    assert labels
    late = [r for r in labels if r['ply'] >= 24]
    return dict(decisions=len(labels), nll=sum(r['nll'] for r in labels) / len(labels),
                uniformNll=sum(r['uniformNll'] for r in labels) / len(labels),
                top1=sum(r['correct'] for r in labels) / len(labels),
                top3=sum(r['top3'] for r in labels) / len(labels),
                postOpeningDecisions=len(late),
                postOpeningTop3=sum(r['top3'] for r in late) / len(late) if late else None)


def check_private_rows(model, private, recorded):
    tracker = PrivateStream(private['side'] == 'white')
    hidden = model.initial_state(1)
    cursor = 0
    with torch.no_grad():
        for ply, view in enumerate(private['observations']):
            event = tracker.observe(view)
            hidden, spatial = model.observe(torch.from_numpy(event.features.copy())[None], hidden)
            if not event.own_turn:
                continue
            actions, mask = pad_actions([event])
            logits, value = model.decision(hidden, spatial, torch.from_numpy(actions), torch.from_numpy(mask))
            assert torch.isfinite(value).all()
            logp = logits.log_softmax(-1)[0].numpy().astype(np.float64)
            row = recorded[cursor]
            decision = private['decisions'][str(ply)]
            own = private['ownMoves'][str(ply)]
            assert row['ply'] == ply and list(event.moves) == decision['legal']
            assert row['eligible'] == decision['targetEligible']
            assert row['legalActions'] == len(event.moves)
            assert row['target'] == event.moves.index(own) and decision['move'] == own
            probabilities = np.asarray(row['logProbabilities'], dtype=np.float64)
            assert np.isfinite(probabilities).all() and probabilities.shape == logp.shape
            assert np.allclose(probabilities, logp, atol=2e-5, rtol=2e-5)
            close(np.exp(probabilities).sum(), 1., 2e-6)
            close(row['nll'], -probabilities[row['target']])
            close(row['uniformNll'], math.log(len(event.moves)))
            assert row['correct'] == (int(np.argmax(probabilities)) == row['target'])
            # Recorded float32 softmax can preserve ties. Derive top-three from
            # logits using the same declared tie semantics; near ties are not
            # evidence of changed weights or an alternative selection rule.
            order = logits[0].topk(min(3, len(event.moves))).indices.tolist()
            assert row['top3'] == (row['target'] in order)
            tracker.record_move(own)
            cursor += 1
    assert cursor == len(recorded)


def audit(plan, output):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    study = ROOT / plan['output']
    assert read(study / 'terminal.json')['provenancePassed']
    assert not read(study / 'terminal.json')['failed']
    assert read(study / 'protocol.json') == plan
    actual = {p: sha(ROOT / p) for p in plan['hashes']}
    assert actual == plan['hashes'] == read(study / 'inputs-before.json') == read(study / 'inputs-after.json')
    collection = ROOT / plan['collection']
    specs = read(collection / 'protocol.json')['games']
    split_specs = {split: [s for s in specs if s['split'] == split] for split in ('train', 'validation', 'test')}
    assert [len(split_specs[s]) for s in split_specs] == [384, 64, 64]
    assert len({s['family'] for s in specs}) == 512
    selection = read(study / 'selection.json')
    expected_models, reviews = [], []
    artifact_paths = []
    for seed in plan['trainingSeeds']:
        folder = study / f'fit-{seed}'
        result = read(folder / 'result.json')
        assert result['seed'] == seed and result['testOpened'] is False
        epochs = result['epochs']
        assert [e['epoch'] for e in epochs] == list(range(1, plan['epochs'] + 1))
        for epoch in epochs:
            assert epoch == read(folder / f"epoch-{epoch['epoch']:03d}.json")
            assert sha(ROOT / epoch['checkpoint']) == epoch['sha256']
            artifact_paths.extend([ROOT / epoch['checkpoint'], folder / f"epoch-{epoch['epoch']:03d}.json"])
        chosen = min(epochs, key=lambda e: (e['validation']['nll'], e['epoch']))
        assert chosen == result['selected']
        expected_models.append(dict(chosen, seed=seed))
        inputs = read(folder / 'inputs.json')
        assert inputs['testOpened'] is False
        for split in ('train', 'validation'):
            expected = {str((collection / f"game-{s['index']:04d}" / (side + '-private.json')).relative_to(ROOT))
                        for s in split_specs[split] for side in ('white', 'black')}
            assert set(inputs[split]) == expected
            assert all(sha(ROOT / p) == h for p, h in inputs[split].items())
        execution = read(study / f'fit-execution-{seed}/execution.json')
        assert execution['passed'] and execution['returncode'] == 0 and not execution['timedOut']
        test = study / f'test-{seed}'
        test_result = read(test / 'result.json')
        assert test_result['checkpoint'] == chosen['checkpoint'] and test_result['sha256'] == chosen['sha256']
        state = torch.load(ROOT / chosen['checkpoint'], map_location='cpu', weights_only=True)
        assert state['seed'] == seed and state['epoch'] == chosen['epoch'] and state['memorySize'] == plan['memorySize']
        model = Policy(memory_size=plan['memorySize'])
        model.load_state_dict(state['state'], strict=True)
        model.eval()
        assert all(torch.isfinite(p).all() for p in model.parameters())
        rows = read(test / 'decisions.json')
        times = read(test / 'cpu-costs.json')
        grouped = defaultdict(list)
        identifiers = []
        for row, timing in zip(rows, times, strict=True):
            identity = (row['family'], row['side'], row['ply'])
            assert identity == (timing['family'], timing['side'], timing['ply'])
            assert math.isfinite(timing['seconds']) and timing['seconds'] >= 0.
            identifiers.append(identity)
            grouped[identity[:2]].append(row)
        assert len(identifiers) == len(set(identifiers))
        expected_groups, expected_private = set(), {}
        for spec in split_specs['test']:
            for side in ('white', 'black'):
                path = collection / f"game-{spec['index']:04d}" / (side + '-private.json')
                expected_private[str(path.relative_to(ROOT))] = sha(path)
                private = read(path)
                if not any(d['targetEligible'] for d in private['decisions'].values()):
                    continue
                key = (spec['family'], side)
                expected_groups.add(key)
                check_private_rows(model, private, grouped[key])
        assert set(grouped) == expected_groups and expected_private == test_result['privateFiles']
        assert test_result['families'] == [s['family'] for s in split_specs['test']]
        computed = summary(rows)
        for key, value in computed.items():
            if value is None:
                assert test_result['metrics'][key] is None
            else:
                close(value, test_result['metrics'][key])
        raw_seconds = [t['seconds'] for t in times]
        costs = test_result['cpuSeconds']
        for key, percentile in [('p50', .5), ('p95', .95), ('p99', .99)]:
            close(costs[key], np.quantile(raw_seconds, percentile))
        close(costs['maximum'], max(raw_seconds))
        assert costs['decisions'] == len(times)
        threshold = plan['offlineThresholds']
        checks = dict(nll=computed['nll'] <= threshold['nllRatio'] * computed['uniformNll'],
                      postOpening=computed['postOpeningDecisions'] >= threshold['minimumPostOpeningDecisions']
                      and computed['postOpeningTop3'] >= threshold['postOpeningTop3'],
                      cpuP99=costs['p99'] <= threshold['cpuP99Seconds'],
                      cpuMaximum=costs['maximum'] <= threshold['cpuMaximumSeconds'],
                      privateSequentialParity=test_result['privateSequentialParity'])
        assert checks == test_result['checks'] and all(checks.values()) == test_result['passed']
        assert test_result['testOpenedAfterSelection'] and not test_result['strengthEvidence']
        assert not test_result['outcomeValueQualified']
        execution = read(study / f'test-execution-{seed}/execution.json')
        assert execution['passed'] and execution['returncode'] == 0 and not execution['timedOut']
        reviews.append(dict(seed=seed, metrics=computed, cpu=costs, gatePassed=all(checks.values()),
                            checkedPrivateDecisions=len(rows), checkpoint=chosen['checkpoint']))
    assert selection['models'] == expected_models
    winner = min(expected_models, key=lambda m: (m['validation']['nll'], m['seed']))
    assert selection['validationWinner'] == winner
    gate = read(study / 'offline-gate.json')
    assert gate['passed'] == all(r['gatePassed'] for r in reviews)
    assert gate['selectedCheckpoint'] == winner['checkpoint'] and gate['gamesLaunched'] == 0
    assert read(study / 'terminal.json')['offlineGate'] == gate['passed']
    artifact_paths.extend(study.rglob('*.json'))
    report = dict(passed=True, sourceAndInputPins=len(actual), seeds=reviews,
                  offlineGate=gate['passed'], strengthEvidence=False, modelsRefit=0,
                  reviewerSha256=sha(Path(__file__)),
                  artifactHashes={str(p.relative_to(ROOT)): sha(p) for p in sorted(set(artifact_paths))})
    with (output / 'review.json').open('x') as f:
        json.dump(report, f, indent=2, allow_nan=False)
        f.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k != 'artifactHashes'}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    with (ROOT / 'results/.source-slot.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with compute_slot('independent-private-teacher-fit-review'):
            audit(read(args.plan), args.output)
