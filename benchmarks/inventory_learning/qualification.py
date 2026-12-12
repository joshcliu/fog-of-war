"""Bounded private-export and optimization contracts, not model selection."""
import argparse
from copy import deepcopy
from pathlib import Path
import platform
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.data import audit_export, facts_from_private, make_masks
from benchmarks.inventory_learning.learning_data import ARMS, batch, game_loss, predict, read, save, sha
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_decoder_contracts import tiny_case
from research.selfplay.inventory_decoder import InventoryConstraints, log_prob, sample
from research.selfplay.joint_belief import Constraints, JointBelief


def synthetic_games():
    games = []
    for index, length in enumerate((25, 32)):
        streams = []
        for offset, side in enumerate(('white', 'black')):
            f, _, labels = tiny_case([36, 58, 62], side == 'white', 0)
            if index:
                labels[[58, 62]] = labels[[62, 58]]
            features = f[0].numpy().astype(bool)[None].repeat(length, 0)
            features[:, 21] = (np.arange(length) % 2 == offset)[:, None, None]
            steps = np.arange(offset, length, 2)
            targets = labels.numpy()[None].repeat(len(steps), 0)
            private = dict(features=features, enemy_totals=np.full(length, 16, dtype=np.int64),
                           captured_counts=np.zeros((length, 7), dtype=np.int64), decisions=steps)
            raw, constrained = make_masks(private, targets, side)
            streams.append(dict(**private, targets=targets, masks=raw, inventory_masks=constrained, side=side))
        games.append(dict(id='synthetic-'+str(index), group=str(index), split='train', streams=streams))
    return games


def mechanics(seed, steps):
    games = synthetic_games()
    torch.manual_seed(seed)
    template = JointBelief()
    initial = {k: v.clone() for k, v in template.state_dict().items()}
    results = {}
    for arm in ARMS:
        model = deepcopy(template)
        assert all(torch.equal(initial[k], v) for k, v in model.state_dict().items())
        losses, valid, counts = batch(model, games, 'cpu', arm)
        expected = []
        for game in games:
            sides = []
            for stream in game['streams']:
                features = torch.tensor(stream['features'], dtype=torch.float32)[:, None]
                h, z = model.sequence(features)
                times = torch.tensor(stream['decisions'])
                target = torch.tensor(stream['targets'])
                if arm == 'inventory_train':
                    constraint = InventoryConstraints(features[times, 0], facts_from_private(stream, stream['side']))
                    values = log_prob(model, h[times, 0], z[times, 0], target, constraint)
                else:
                    constraint = Constraints.from_private(features[times, 0], stream['enemy_totals'][times])
                    values = model.log_prob(h[times, 0], z[times, 0], target, constraint)
                hidden = (~torch.from_numpy(stream['features'][stream['decisions'], 12])).sum((1, 2))
                sides.append((-values / hidden.clamp_min(1))[hidden > 0].mean())
            expected.append(torch.stack(sides).mean())
        loss = game_loss(losses, valid, counts)
        torch.testing.assert_close(loss, torch.stack(expected).mean(), rtol=2e-5, atol=2e-5)
        before = float(loss.detach())
        # No shuffle or dropout: both arms have identical initial parameters,
        # minibatches, optimizer and work. This is toy overfitting only.
        optimizer = torch.optim.Adam(model.parameters(), lr=.005)
        for _ in range(steps):
            optimizer.zero_grad(set_to_none=True)
            x, keep, count = batch(model, games, 'cpu', arm)
            value = game_loss(x, keep, count)
            assert torch.isfinite(value)
            value.backward()
            assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
            norm = torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            assert torch.isfinite(norm)
            optimizer.step()
        with torch.no_grad():
            x, keep, count = batch(model, games, 'cpu', arm)
            after = float(game_loss(x, keep, count))
        assert after < before
        for inventory in (False, True):
            predictions = predict(model, games, 'cpu', inventory=inventory)
            assert len(predictions) == 2 and all(p['values']['post'] is not None for p in predictions)
        results[arm] = dict(before=before, after=after, finiteGradients=True,
                           independentConditionalLikelihoodAgrees=True, updates=steps)
    broken = deepcopy(games)
    broken[0]['streams'][0]['inventory_masks'][0] = False
    try:
        batch(template, broken, 'cpu', 'inventory_train')
    except ValueError:
        pass
    else:
        raise AssertionError('Excluded target mask accepted')
    # Compare the teacher calculation against generation and test that changing
    # future generated tokens cannot change any earlier mask/logit.
    f, facts, _ = tiny_case([36, 58, 62], True, 100)
    with torch.no_grad():
        h, z = template.sequence(f[None])
        constraints = InventoryConstraints(f.expand(32, -1, -1, -1), [facts]*32)
        hidden, spatial = h[-1].expand(32, -1), z[-1].expand(32, -1, -1)
        labels, generated = sample(template, hidden, spatial, constraints,
                                   generator=torch.Generator().manual_seed(seed))
        masks = constraints.masks(labels)
        teacher = log_prob(template, hidden, spatial, labels, constraints)
        torch.testing.assert_close(generated, teacher, rtol=2e-5, atol=2e-5)
        logits = template.teacher_logits(hidden, spatial, labels)
        comparisons = 0
        for i in range(1, len(labels)):
            changed = torch.where(labels[0] != labels[i])[0]
            if not len(changed):
                continue
            boundary = int(changed[0]) + 1
            assert torch.equal(masks[0, :boundary], masks[i, :boundary])
            torch.testing.assert_close(logits[0, :boundary], logits[i, :boundary], rtol=2e-5, atol=2e-5)
            comparisons += 1
        assert comparisons > 0
    return dict(passed=True, syntheticOnly=True, pairedInitializationAndOrder=True,
                malformedMaskRejected=True, prefixComparisons=comparisons,
                generationTeacherMaximumDifference=float((generated-teacher).abs().max()), fits=results)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    output = ROOT / plan['output']
    output.mkdir(exist_ok=False)
    started = time.monotonic()
    def timeout(*_):
        raise TimeoutError('Inventory-learning qualification wall limit')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            setup()
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            assert read(ROOT / plan['decoderQualification'])['passed']
            save(output / 'protocol.json', plan)
            save(output / 'environment.json', dict(python=sys.version, torch=torch.__version__,
                 numpy=np.__version__, platform=platform.platform(), device='cpu', threads=1))
            mechanics_report = mechanics(plan['seed'], plan['syntheticSteps'])
            save(output / 'mechanics.json', mechanics_report)
            entries = []
            for game in plan['games']:
                assert game['split'] == 'train' and sha(ROOT / game['path']) == game['sha256']
                replay = read(ROOT / game['path'])
                for side in ('white', 'black'):
                    stream, audit = audit_export(replay, side)
                    path = output / (game['id'] + '-' + side + '.npz')
                    with path.open('xb') as f:
                        np.savez_compressed(f, **stream)
                    entries.append(dict(game=game['id'], group=game['group'], side=side,
                        path=str(path.relative_to(ROOT)), sha256=sha(path), **audit))
            assert len(entries) == 2*len(plan['games'])
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            save(output / 'review.json', dict(passed=True, mechanics=mechanics_report, streams=entries,
                games=len(plan['games']), actualEndpointsAdmitted=sum(x['decisions'] for x in entries),
                maskedChoicesRemoved=sum(x['maskedChoicesRemoved'] for x in entries),
                trainingFamiliesOnly=True, predictionHoldoutOpened=False, learnedArtifactSelected=False,
                defaultChanged=False, arenaUpload=False, seconds=time.monotonic()-started))
            print('Inventory-learning qualification passed; no real model fit or strength claim.', flush=True)
    except BaseException as error:
        save(output / 'failure.json', dict(error=repr(error), traceback=traceback.format_exc()))
        raise
    finally:
        signal.alarm(0)


if __name__ == '__main__':
    main()
