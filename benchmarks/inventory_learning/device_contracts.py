"""Qualify the new masked objective on the actual CPU/CUDA fit device."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import torch
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.learning_data import ARMS, batch, game_loss, save
from benchmarks.inventory_learning.qualification import synthetic_games
from benchmarks.joint_belief.fit import setup
from research.selfplay.inventory_decoder import InventoryConstraints, log_prob
from research.selfplay.joint_belief import Constraints, JointBelief


def run(device, seed):
    setup()
    torch.manual_seed(seed)
    games = synthetic_games()
    template = JointBelief().to(device)
    evidence = {}
    for arm in ARMS:
        model = deepcopy(template)
        losses, valid, counts = batch(model, games, device, arm)
        reference = []
        for game in games:
            sides = []
            for stream in game['streams']:
                features = torch.tensor(stream['features'], dtype=torch.float32, device=device)[:, None]
                h, z = model.sequence(features)
                times = torch.tensor(stream['decisions'], device=device)
                labels = torch.tensor(stream['targets'], device=device)
                if arm == 'inventory_train':
                    constraints = InventoryConstraints(features[times, 0], facts_from_private(stream, stream['side']))
                    values = log_prob(model, h[times, 0], z[times, 0], labels, constraints)
                else:
                    constraints = Constraints.from_private(features[times, 0], stream['enemy_totals'][stream['decisions']])
                    values = model.log_prob(h[times, 0], z[times, 0], labels, constraints)
                hidden = (features[times, 0, 12] == 0).sum((1, 2))
                sides.append((-values / hidden.clamp_min(1))[hidden > 0].mean())
            reference.append(torch.stack(sides).mean())
        loss = game_loss(losses, valid, counts)
        torch.testing.assert_close(loss, torch.stack(reference).mean(), rtol=2e-5, atol=2e-5)
        optimizer = torch.optim.Adam(model.parameters(), lr=.0003)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
        optimizer.step()
        assert all(torch.isfinite(p).all() for p in model.parameters())
        evidence[arm] = dict(loss=float(loss.detach().cpu()), finiteGradientAndUpdate=True,
                             directConditionalAgreement=True)
    return dict(passed=True, device=device, seed=seed, arms=evidence)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--device', choices=('cpu', 'cuda'), required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    save(args.output, run(args.device, args.seed))
