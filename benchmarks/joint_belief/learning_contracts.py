"""Synthetic qualification of batching, weighting and optimizer plumbing."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from benchmarks.joint_belief.foundation import toy, mechanics
from benchmarks.joint_belief.learning_data import batch, game_loss, predict, save
from benchmarks.joint_belief.fit import setup
from research.selfplay.joint_belief import Constraints, JointBelief


def synthetic_games():
    features, targets = toy()
    games = []
    for g, length in enumerate((25, 32)):
        streams = []
        for offset, side in enumerate(('white', 'black')):
            f = features[0].numpy().astype(bool)[None].repeat(length, 0)
            f[:, 21] = (np.arange(length) % 2 == offset)[:, None, None]
            steps = np.arange(offset, length, 2)
            t = targets[g].numpy()[None].repeat(len(steps), 0)
            facts = Constraints.from_private(torch.tensor(f[steps], dtype=torch.float32), [3]*len(steps))
            streams.append(dict(features=f, enemy_totals=np.full(length, 3), decisions=steps, targets=t,
                                masks=facts.masks(torch.tensor(t)).numpy(), side=side))
        games.append(dict(id=str(g), group=str(g), split='train', streams=streams))
    return games


def run(device, seed):
    setup()
    torch.manual_seed(seed)
    games = synthetic_games()
    results = {}
    for conditioned in (False, True):
        torch.manual_seed(seed)
        model = JointBelief().to(device)
        nll, valid, counts = batch(model, games, device, conditioned)
        reference = []
        for game in games:
            side_values = []
            for stream in game['streams']:
                f = torch.tensor(stream['features'], dtype=torch.float32, device=device)[:, None]
                h, z = model.sequence(f)
                times = torch.as_tensor(stream['decisions'], device=device)
                facts = Constraints.from_private(f[times, 0], stream['enemy_totals'][stream['decisions']])
                target = torch.tensor(stream['targets'], device=device)
                value = -model.log_prob(h[times, 0], z[times, 0], target, facts, conditioned=conditioned)/2
                side_values.append(value.mean())
            reference.append(torch.stack(side_values).mean())
        loss = game_loss(nll, valid, counts)
        torch.testing.assert_close(loss, torch.stack(reference).mean(), rtol=2e-5, atol=2e-5)
        prediction = predict(model, games, device, conditioned)
        assert len(prediction) == 2 and all(r['values']['post'] is not None for r in prediction)
        optimizer = torch.optim.Adam(model.parameters(), lr=.01)
        before = float(loss.detach().cpu())
        for _ in range(20):
            model.train()
            optimizer.zero_grad()
            x, k, c = batch(model, games, device, conditioned)
            loss = game_loss(x, k, c)
            loss.backward()
            assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
            optimizer.step()
        after = float(loss.detach().cpu())
        assert after < before
        results[str(conditioned)] = dict(before=before, after=after, directConditionalScoreAgreement=True)
    bad = deepcopy(games)
    bad[0]['streams'][0]['masks'][0] = False
    x, k, c = batch(model, bad, device, True)
    assert not torch.isfinite(game_loss(x, k, c))
    return dict(passed=True, device=device, weightingAndPadding=True, outcomesAbsent=True,
                emptyConstraintRowRejected=True, fits=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--seed', type=int, required=True)
    args = parser.parse_args()
    save(args.output, run(args.device, args.seed))
