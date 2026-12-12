"""Sealed-model prediction: matched decoding plus the raw-model reference."""
import argparse
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.learning_data import load_games, metric, predict, read, save, sha
from benchmarks.joint_belief.evaluate import check_observation, context_indices
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_review import possible
from research.selfplay.inventory_decoder import InventoryConstraints, sample
from research.selfplay.inventory_feasibility import analyze_placement
from research.selfplay.joint_belief import Constraints, JointBelief


@torch.no_grad()
def draw(model, stream, index, decoder, seed):
    ply = int(stream['decisions'][index])
    features = torch.tensor(stream['features'][:ply+1], dtype=torch.float32)[:, None]
    h, z = model.sequence(features)
    facts = facts_from_private(stream, stream['side'], [ply])[0]
    current = features[-1].expand(64, -1, -1, -1)
    hidden, spatial = h[-1].expand(64, -1), z[-1].expand(64, -1, -1)
    generator = torch.Generator().manual_seed(seed)
    if decoder == 'inventory':
        constraints = InventoryConstraints(current, [facts]*64)
        tokens, _ = sample(model, hidden, spatial, constraints, generator=generator)
    elif decoder == 'raw':
        constraints = Constraints.from_private(current, [facts.enemy_total]*64)
        tokens, _ = model.sample(hidden, spatial, constraints, generator=generator)
    else:
        raise ValueError('Unknown decoder')
    result = tokens.numpy()
    check_observation(result, stream, ply)
    valid = np.asarray([not analyze_placement(row, facts)['reasons'] for row in result])
    independent = np.asarray([possible(row, facts.captures, stream['side'], ply) for row in result])
    assert np.array_equal(valid, independent)
    if decoder == 'inventory':
        assert valid.all()
    return result.astype(np.int8), valid


@torch.no_grad()
def sampling(model, games, decoder, seed):
    rows, contexts, arrays = [], [], {}
    context_number = 0
    for game in games:
        sides = []
        for stream in game['streams']:
            examples = []
            for index in context_indices(stream):
                ply = int(stream['decisions'][index])
                raw, valid = draw(model, stream, index, decoder, seed+context_number)
                key = str(context_number)
                arrays[key] = raw
                target = stream['targets'][index]  # post-proposal supervision only
                hidden = ~stream['features'][ply, 12].reshape(64)
                probabilities = (raw[:, :, None] == np.arange(7)[None, None]).mean(0)
                error = ((probabilities-np.eye(7)[target])**2).sum(-1)
                values = {name: float(error[mask].mean()) if mask.any() else None
                          for name, mask in (('all', hidden), ('occupied', hidden & (target > 0)))}
                examples.append(dict(index=index, ply=ply, rawKey=key, seed=seed+context_number,
                    values=values, proposalCount=64, invalidInventories=int((~valid).sum()),
                    uniquePlacements=len(np.unique(raw, axis=0)), currentObservationPassed=True,
                    histogram=(probabilities*64).astype(int).tolist()))
                contexts.append((ply, game['id'], stream['side'], stream, index, seed+context_number))
                context_number += 1
            sides.append(dict(side=stream['side'], examples=examples))
        aggregate = {}
        for field in ('all', 'occupied'):
            means = []
            for side in sides:
                values = [x['values'][field] for x in side['examples'] if x['values'][field] is not None]
                if values:
                    means.append(float(np.mean(values)))
            aggregate[field] = float(np.mean(means)) if means else None
        rows.append(dict(id=game['id'], group=game['group'], values=aggregate, streams=sides))
    return rows, arrays, sorted(contexts, key=lambda x: (-x[0], x[1], x[2]))[:32]


def evaluate(plan, arm, seed, decoder, output):
    setup()
    folder = ROOT / plan['output']
    selected = read(folder / 'selected-before-test.json')
    key = f'{arm}-{seed}'
    chosen = selected[key]
    assert sha(ROOT / chosen['checkpoint']) == chosen['sha256']
    weights = torch.load(ROOT / chosen['checkpoint'], map_location='cpu', weights_only=True)
    assert (weights['arm'], weights['seed'], weights['epoch']) == (arm, seed, chosen['epoch'])
    model = JointBelief().eval()
    model.load_state_dict(weights['state'])
    games, opened = load_games(folder, {'test'})
    start = time.monotonic()
    predictions = predict(model, games, 'cpu', inventory=decoder=='inventory')
    save(output / 'test-likelihoods.json', predictions)
    rows, arrays, contexts = sampling(model, games, decoder, plan['evaluation']['samplingSeed'])
    save(output / 'test-samples.json', rows)
    with (output / 'draws.npz').open('xb') as f:
        np.savez_compressed(f, **arrays)
    assert len(contexts) == 32
    for _, _, _, stream, index, draw_seed in contexts:
        draw(model, stream, index, decoder, draw_seed)
    timings = []
    for repetition in range(3):
        for _, game, side, stream, index, draw_seed in contexts:
            before = time.perf_counter()
            tokens, valid = draw(model, stream, index, decoder, draw_seed)
            elapsed = time.perf_counter()-before
            key = str(draw_seed-plan['evaluation']['samplingSeed'])
            assert np.array_equal(tokens, arrays[key])
            timings.append(dict(game=game, side=side, ply=int(stream['decisions'][index]),
                                repetition=repetition, seconds=elapsed))
    all_examples = [e for r in rows for s in r['streams'] for e in s['examples']]
    save(output / 'result.json', dict(arm=arm, seed=seed, decoder=decoder, selected=chosen,
        games=len(games), postNll=metric(predictions), sampledContexts=len(all_examples),
        invalidInventories=sum(e['invalidInventories'] for e in all_examples),
        meanUniquePlacements=float(np.mean([e['uniquePlacements'] for e in all_examples])),
        drawsSha256=sha(output/'draws.npz'), openedDataFiles=opened, seconds=time.monotonic()-start,
        latency=timings, latencyP95Seconds=float(np.percentile([x['seconds'] for x in timings],95)),
        latencyIncludes='Full private-prefix encoding, private constraints,64draws,official observation and two inventory audits',
        strengthEvidence=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--arm', choices=('raw_train', 'inventory_train'), required=True)
    parser.add_argument('--decoder', choices=('raw', 'inventory'), required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    evaluate(read(args.plan), args.arm, args.seed, args.decoder, args.output)
