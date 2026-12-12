"""One-shot held-out CPU replay after validation-only model selection.

Uses private observations and recorded own actions, including excluded emergency
actions. It measures imitation and deployment cost, not closed-loop strength.
No referee positions are read here, and labels never enter the actor.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.private_teacher.fit import read, write, stream, batch, predict
from benchmarks.belief_value.data import sha
from research.selfplay.bot import load
from research.selfplay.private import PrivateStream, pad_actions


def replay(model, private, compare_sequence=False):
    tracker = PrivateStream(private['side'] == 'white')
    hidden = model.initial_state(1)
    rows, costs = [], []
    pending_seconds = 0.
    with torch.no_grad():
        for ply, view in enumerate(private['observations']):
            began = time.perf_counter()
            event = tracker.observe(view)
            hidden, spatial = model.observe(torch.from_numpy(event.features.copy())[None], hidden)
            pending_seconds += time.perf_counter() - began
            if not event.own_turn:
                continue
            began = time.perf_counter()
            actions, mask = pad_actions([event])
            logits, value = model.decision(hidden, spatial, torch.from_numpy(actions), torch.from_numpy(mask))
            logp = logits.log_softmax(-1)[0]
            assert torch.isfinite(logp).all() and torch.isfinite(value).all()
            assert abs(float(logp.exp().sum()) - 1.) < 2e-6
            # The model finishes before the recorded action/eligibility is read.
            record = private['decisions'][str(ply)]
            move = private['ownMoves'][str(ply)]
            assert tuple(record['legal']) == event.moves and record['move'] == move
            index = event.moves.index(move)
            row = dict(ply=ply, target=index, eligible=record['targetEligible'],
                       legalActions=len(event.moves), nll=-float(logp[index]),
                       uniformNll=float(np.log(len(event.moves))),
                       correct=int(logits.argmax(-1)) == index,
                       top3=index in logits[0].topk(min(3, len(event.moves))).indices.tolist(),
                       logProbabilities=logp.tolist())
            tracker.record_move(move)
            costs.append(pending_seconds + time.perf_counter() - began)
            pending_seconds = 0.
            rows.append(row)
        # Same history/weights through independently stepped deployment and
        # the batched training encoder must yield the same action probabilities.
        if compare_sequence:
            sample = stream(private, '*')
            if sample is not None:
                b = batch([sample], 'cpu')
                logits, _ = predict(model, b)
                reference = logits.log_softmax(-1)
                eligible = [r for r in rows if r['eligible']]
                assert len(eligible) == len(reference)
                for r, expected in zip(eligible, reference):
                    actual = torch.tensor(r['logProbabilities'])
                    assert torch.allclose(actual, expected[:len(actual)], atol=2e-5, rtol=2e-5)
    return rows, costs


def metrics(rows):
    eligible = [r for r in rows if r['eligible']]
    assert eligible
    late = [r for r in eligible if r['ply'] >= 24]
    return dict(decisions=len(eligible), nll=float(np.mean([r['nll'] for r in eligible])),
                uniformNll=float(np.mean([r['uniformNll'] for r in eligible])),
                top1=float(np.mean([r['correct'] for r in eligible])),
                top3=float(np.mean([r['top3'] for r in eligible])),
                postOpeningDecisions=len(late),
                postOpeningTop3=float(np.mean([r['top3'] for r in late])) if late else None)


def gates(result, thresholds):
    m = result['metrics']
    return dict(nll=m['nll'] <= thresholds['nllRatio'] * m['uniformNll'],
                postOpening=m['postOpeningDecisions'] >= thresholds['minimumPostOpeningDecisions']
                and m['postOpeningTop3'] >= thresholds['postOpeningTop3'],
                cpuP99=result['cpuSeconds']['p99'] <= thresholds['cpuP99Seconds'],
                cpuMaximum=result['cpuSeconds']['maximum'] <= thresholds['cpuMaximumSeconds'],
                privateSequentialParity=result['privateSequentialParity'])


def evaluate(plan, checkpoint, output):
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    output.mkdir(exist_ok=False)
    model = load(checkpoint)
    selected = read(ROOT / plan['output'] / 'selection.json')
    assert any(r['checkpoint'] == str(checkpoint.relative_to(ROOT)) and r['sha256'] == sha(checkpoint)
               for r in selected['models']), 'Both model selections must be frozen before test access'
    collection = ROOT / plan['collection']
    specs = [s for s in read(collection / 'protocol.json')['games'] if s['split'] == 'test']
    assert len(specs) == 64
    rows, costs, files, families = [], [], {}, []
    for spec in specs:
        folder = collection / f"game-{spec['index']:04d}"
        result = read(folder / 'result.json')
        assert result['spec'] == spec and result['audit']['passed']
        families.append(spec['family'])
        for side in ('white', 'black'):
            path = folder / (side + '-private.json')
            files[str(path.relative_to(ROOT))] = sha(path)
            assert files[str(path.relative_to(ROOT))] == result['files'][path.name]
            private = read(path)
            # Baseline-only streams never provided policy targets.
            if not any(r['targetEligible'] for r in private['decisions'].values()):
                continue
            current, elapsed = replay(model, private, compare_sequence=True)
            rows.extend(dict(r, family=spec['family'], side=side) for r in current)
            costs.extend(elapsed)
    result = dict(metrics=metrics(rows), privateSequentialParity=True,
                  cpuSeconds=dict(p50=float(np.quantile(costs, .5)), p95=float(np.quantile(costs, .95)),
                                  p99=float(np.quantile(costs, .99)), maximum=max(costs), decisions=len(costs)),
                  checkpoint=str(checkpoint.relative_to(ROOT)), sha256=sha(checkpoint),
                  families=families, privateFiles=files, strengthEvidence=False,
                  outcomeValueQualified=False, testOpenedAfterSelection=True)
    result['checks'] = gates(result, plan['offlineThresholds'])
    result['passed'] = all(result['checks'].values())
    write(output / 'decisions.json', rows)
    write(output / 'cpu-costs.json', [dict(family=r['family'], side=r['side'], ply=r['ply'], seconds=s)
                                    for r, s in zip(rows, costs)])
    write(output / 'result.json', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    # The registered parent owns source/compute locks and CPU affinity.
    evaluate(read(args.plan), args.checkpoint.resolve(), args.output)
