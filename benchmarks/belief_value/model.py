"""Matched marginal/joint world encoders for a predictive diagnostic only."""
import torch
from torch import nn
from torch.nn import functional as F


class Critic(nn.Module):
    def __init__(self, arm):
        super().__init__(); assert arm in ('calibration', 'history', 'marginal', 'joint'); self.arm = arm
        if arm == 'calibration':
            self.head = nn.Linear(32, 1)
        else:
            self.context = nn.Sequential(nn.Conv2d(29, 8, 3, padding=1), nn.ReLU(),
                nn.Conv2d(8, 8, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool2d((4, 4)),
                nn.Flatten(), nn.Linear(128, 32), nn.ReLU())
            if arm in ('marginal', 'joint'):
                self.world = nn.Sequential(nn.Linear(837, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU())
            self.head = nn.Sequential(nn.Linear(64+(48 if arm in ('marginal', 'joint') else 0), 32),
                                      nn.ReLU(), nn.Linear(32, 1))

    @staticmethod
    def world_inputs(pieces, attributes):
        piece_channels = F.one_hot(pieces.long(), 13)[..., 1:].float().flatten(-2)
        rights = attributes[..., :1].long()
        bits = torch.tensor([1, 2, 4, 8], device=rights.device, dtype=torch.long)
        rights = (rights.bitwise_and(bits) != 0).float()
        ep = F.one_hot(attributes[..., 1].long(), 65)[..., 1:].float()
        halfmove = attributes[..., 2:].float()/100.
        return torch.cat((piece_channels, rights, ep, halfmove), dim=-1)

    def forward(self, context, numeric, pieces, attributes, mask):
        if self.arm == 'calibration': return self.head(numeric).squeeze(-1)
        parts = [self.context(context), numeric]
        if self.arm in ('marginal', 'joint'):
            x = self.world_inputs(pieces, attributes)
            weights = mask.unsqueeze(-1).float(); count = weights.sum(dim=1).clamp_min(1.)
            present = mask.any(dim=1).unsqueeze(-1)
            if self.arm == 'marginal':
                # Encode the average board. This has the same parameters as
                # joint, but cannot see within-world piece relationships.
                average = self.world((x*weights).sum(dim=1)/count)*present
                deviation = torch.zeros_like(average); maximum = average
            else:
                embeddings = self.world(x)
                average = (embeddings*weights).sum(dim=1)/count
                # Variance, rather than sqrt at zero, keeps gradients finite.
                deviation = (((embeddings-average.unsqueeze(1))**2)*weights).sum(dim=1)/count
                maximum = embeddings.masked_fill(~mask.unsqueeze(-1), float('-inf')).max(dim=1).values
                maximum = torch.where(present, maximum, torch.zeros_like(maximum))
            parts += [average, deviation, maximum]
        return self.head(torch.cat(parts, dim=1)).squeeze(-1)


def contracts(seed):
    from benchmarks.belief_value.features import contracts as feature_contracts
    feature_contracts(); torch.manual_seed(seed)
    context = torch.zeros(2, 29, 8, 8); numeric = torch.zeros(2, 32)
    pieces = torch.zeros(2, 4, 64, dtype=torch.uint8); attributes = torch.zeros(2, 4, 3, dtype=torch.uint8)
    mask = torch.tensor([[True, True, False, False], [False]*4])
    pieces[0, 0, 2] = 11; pieces[0, 1, 4] = 12
    joint = Critic('joint'); marginal = Critic('marginal')
    marginal.load_state_dict(joint.state_dict())
    assert sum(p.numel() for p in joint.parameters()) == sum(p.numel() for p in marginal.parameters())
    args = (context, numeric, pieces, attributes, mask)
    result = joint(*args); assert torch.isfinite(result).all()
    permuted = joint(context, numeric, pieces[:, [1, 3, 0, 2]], attributes[:, [1, 3, 0, 2]], mask[:, [1, 3, 0, 2]])
    assert torch.allclose(result, permuted, rtol=0, atol=1e-7)
    # Missing-belief padding must have no influence, even if its contents change.
    changed = pieces.clone(); changed[~mask] = 7
    assert torch.allclose(result, joint(context, numeric, changed, attributes, mask), rtol=0, atol=1e-7)
    for model in (joint, marginal):
        model(*args).sum().backward()
        assert all(p.grad is None or torch.isfinite(p.grad).all() for p in model.parameters())
    # Same marginals, different co-occurrence: Q/K together versus separated.
    a = torch.zeros(1, 2, 64, dtype=torch.uint8); b = a.clone()
    a[0, 0, 0] = 11; a[0, 0, 7] = 12
    b[0, 0, 0] = 11; b[0, 1, 7] = 12
    att = torch.zeros(1, 2, 3, dtype=torch.uint8); m = torch.ones(1, 2, dtype=torch.bool)
    c, n = context[:1], numeric[:1]
    # A deterministic witness, rather than hoping random weights distinguish it:
    # one neuron activates only when Q and K coexist in the same world.
    with torch.no_grad():
        for p in joint.parameters(): p.zero_()
        joint.world[0].weight[0, 10] = 1.
        joint.world[0].weight[0, 7*12+11] = 1.
        joint.world[0].bias[0] = -1.5
        joint.world[2].weight[0, 0] = 1.
        joint.head[0].weight[0, 64] = 1.
        joint.head[2].weight[0, 0] = 1.
    marginal.load_state_dict(joint.state_dict())
    assert torch.allclose(marginal(c, n, a, att, m), marginal(c, n, b, att, m), rtol=0, atol=1e-7)
    assert not torch.allclose(joint(c, n, a, att, m), joint(c, n, b, att, m), rtol=0, atol=1e-7)
    return dict(passed=True, seed=seed, colorAndPrivateContracts=True, permutationInvariant=True,
                paddingInvariant=True, finiteEmptyBeliefGradients=True, sameParameterCounts=True,
                distinguishesJointRelationships=True)
