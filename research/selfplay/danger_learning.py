"""Experimental private-history auxiliary learning; unused by current studies.

Only the training caller supplies simulator labels. The actor is the unchanged
Policy, and its normal checkpoint contains no auxiliary head or truth inputs.
The coefficient-zero path delegates exactly to the existing PPO update.
"""
from dataclasses import dataclass
import math

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .episodes import state_digest
from .learner import audit_behavior, update as ppo_update
from .optimization import ppo_loss
from .private import CHANNELS
from .returns import advantages


@dataclass(frozen=True)
class DangerLabels:
    seed: int
    side: bool
    steps: np.ndarray
    actions: tuple[np.ndarray, ...]
    labels: tuple[np.ndarray, ...]

    def validate(self, episode):
        episode.validate()
        if (self.seed, self.side) != (episode.seed, episode.side):
            raise ValueError('Labels belong to a different private episode')
        if not np.array_equal(self.steps, episode.decision_steps):
            raise ValueError('Misaligned danger decision steps')
        if len(self.labels) != len(episode.actions) or len(self.actions) != len(episode.actions):
            raise ValueError('Incomplete danger targets')
        for actions, expected, labels in zip(self.actions, episode.actions, self.labels):
            if not np.array_equal(actions, expected):
                raise ValueError('Danger targets reordered the private action set')
            if labels.shape != (len(actions),) or not np.isin(labels, (0, 1)).all():
                raise ValueError('Danger targets must be one binary label per legal action')


def action_features(policy, hidden, spatial, actions):
    """Shared private recurrent/action representation, with no simulator input."""
    origin = spatial.gather(1, actions[:, :, 0, None].expand(-1, -1, 32))
    target = spatial.gather(1, actions[:, :, 1, None].expand(-1, -1, 32))
    return torch.cat((hidden[:, None, :].expand(-1, actions.shape[1], -1),
        origin, target, policy.promotion(actions[:, :, 2]),
        policy.square(actions[:, :, 0]), policy.square(actions[:, :, 1])), dim=-1)


class DangerHead(nn.Module):
    """Read shared PRIVATE features; never accept a board or label as input."""
    def __init__(self, memory_size=128):
        super().__init__()
        self.predictor = nn.Sequential(nn.Linear(memory_size + 64 + 8 + 16, 128),
                                       nn.ReLU(), nn.Linear(128, 1))

    def forward(self, policy, hidden, spatial, actions):
        return self.predictor(action_features(policy, hidden, spatial, actions)).squeeze(-1)


def prediction_loss(logits, labels, mask):
    """Unweighted BCE, mean over legal actions per decision, then decisions.

No positive reweighting or sampled-action weighting: the sigmoid predicts danger
under the collected private-history distribution. Padding contributes nothing.
"""
    if logits.ndim != 2 or labels.shape != logits.shape or mask.shape != logits.shape:
        raise ValueError('Misaligned danger loss tensors')
    if mask.dtype != torch.bool or not mask.any(-1).all():
        raise ValueError('Every danger decision needs a legal action')
    if not torch.isfinite(logits[mask]).all() or not ((labels[mask] == 0) | (labels[mask] == 1)).all():
        raise ValueError('Invalid danger prediction or target')
    # Select valid entries before BCE: NaN padding must not contaminate gradients.
    selected = F.binary_cross_entropy_with_logits(logits[mask], labels[mask].detach(), reduction='none')
    weights = mask.sum(-1).reciprocal().unsqueeze(-1).expand_as(logits)[mask]
    return (selected * weights).sum() / logits.shape[0]


def replay_with_danger(policy, head, episodes, targets, device):
    """One full-prefix unroll shared by PPO and the auxiliary prediction task."""
    if not episodes or len(episodes) != len(targets):
        raise ValueError('Need a complete aligned target batch')
    for episode, target in zip(episodes, targets):
        target.validate(episode)
    time_steps = max(len(e.features) for e in episodes)
    features = np.zeros((time_steps, len(episodes), CHANNELS, 8, 8), dtype=np.float32)
    for i, e in enumerate(episodes):
        features[:len(e.features), i] = e.features
    states, spatial = policy.sequence(torch.as_tensor(features, device=device))
    times = np.concatenate([e.decision_steps for e in episodes])
    players = np.concatenate([np.full(len(e.selected), i, dtype=np.int64) for i, e in enumerate(episodes)])
    width = max(len(a) for e in episodes for a in e.actions)
    count = len(times)
    actions = np.zeros((count, width, 3), dtype=np.int64)
    mask = np.zeros((count, width), dtype=np.bool_)
    labels = np.zeros((count, width), dtype=np.float32)
    row = 0
    for e, target in zip(episodes, targets):
        for legal, values in zip(e.actions, target.labels):
            actions[row, :len(legal)] = legal
            mask[row, :len(legal)] = True
            labels[row, :len(legal)] = values
            row += 1
    times = torch.as_tensor(times, device=device); players = torch.as_tensor(players, device=device)
    hidden, encoded = states[times, players], spatial[times, players]
    actions = torch.as_tensor(actions, device=device); mask = torch.as_tensor(mask, device=device)
    logits, values = policy.decision(hidden, encoded, actions, mask)
    danger = head(policy, hidden, encoded, actions)
    selected = torch.as_tensor(np.concatenate([e.selected for e in episodes]), device=device)
    return logits, values, selected, danger, torch.as_tensor(labels, device=device), mask


def update(policy, optimizer, episodes, expected_digest, rng, device, *, head=None,
           targets=None, coefficient=0., epochs=4, batch_players=4, lam=.95,
           clip=.2, entropy_weight=.01, max_kl=.03):
    """Opt-in PPO plus danger prediction; no auxiliary inference-time guard."""
    if not math.isfinite(coefficient) or coefficient < 0:
        raise ValueError('Auxiliary coefficient must be finite and nonnegative')
    if coefficient == 0:
        return ppo_update(policy, optimizer, episodes, expected_digest, rng, device,
            epochs=epochs, batch_players=batch_players, lam=lam, clip=clip,
            entropy_weight=entropy_weight, max_kl=max_kl)
    if head is None or targets is None or len(targets) != len(episodes):
        raise ValueError('Positive auxiliary coefficient requires a head and aligned labels')
    if epochs < 1 or batch_players < 1:
        raise ValueError('Invalid optimization schedule')
    parameters = list(policy.parameters()) + list(head.parameters())
    optimized = [p for group in optimizer.param_groups for p in group['params']]
    if len(optimized) != len(parameters) or {id(p) for p in optimized} != {id(p) for p in parameters}:
        raise ValueError('Optimizer must own exactly policy and auxiliary-head parameters')
    for episode, target in zip(episodes, targets):
        target.validate(episode)
    audit = audit_behavior(policy, episodes, expected_digest, device, batch_players=batch_players)
    returns = []; all_adv = []
    for e in episodes:
        reward = np.zeros(len(e.selected)); reward[-1] = e.reward
        done = np.zeros(len(reward), dtype=np.bool_); done[-1] = True
        adv, ret = advantages(reward, e.values, done, 0., gamma=1., lam=lam)
        returns.append((adv, ret)); all_adv.extend(adv)
    mean = float(np.mean(all_adv)); std = max(float(np.std(all_adv)), 1e-8)
    records = []; stopped = False; head_before = state_digest(head)
    policy.train(); head.train()
    for epoch in range(epochs):
        order = rng.permutation(len(episodes))
        for start in range(0, len(order), batch_players):
            ids = order[start:start+batch_players]
            group = [episodes[int(i)] for i in ids]; labels = [targets[int(i)] for i in ids]
            logits, values, selected, danger, binary, mask = replay_with_danger(policy, head, group, labels, device)
            old = torch.as_tensor(np.concatenate([e.logprob for e in group]), device=device)
            adv = torch.as_tensor(np.concatenate([(returns[int(i)][0]-mean)/std for i in ids]), device=device)
            ret = torch.as_tensor(np.concatenate([returns[int(i)][1] for i in ids]), device=device)
            base, metrics = ppo_loss(logits, selected, values, old, adv, ret, clip=clip, entropy_weight=entropy_weight)
            auxiliary = prediction_loss(danger, binary, mask)
            loss = base + coefficient * auxiliary
            if not torch.isfinite(loss):
                raise ValueError('Nonfinite combined loss')
            row = {k: float(v) for k, v in metrics.items()}
            row.update(epoch=epoch, players=len(group), decisions=len(selected),
                loss=float(loss.detach()), ppoLoss=float(base.detach()),
                dangerLoss=float(auxiliary.detach()), dangerActions=int(mask.sum()),
                positiveDangerActions=int(binary[mask].sum()), auxiliaryCoefficient=coefficient)
            if row['approximateKl'] > max_kl:
                row.update(applied=False, reason='KL stop before applying minibatch')
                records.append(row); stopped = True; break
            optimizer.zero_grad(set_to_none=True); loss.backward()
            norm = torch.nn.utils.clip_grad_norm_(parameters, .5, error_if_nonfinite=True)
            optimizer.step()
            if not all(torch.isfinite(p).all() for p in parameters):
                raise ValueError('Nonfinite model after auxiliary update')
            row.update(applied=True, gradientNorm=float(norm)); records.append(row)
        if stopped:
            break
    policy.eval(); head.eval()
    return dict(behaviorAudit=audit, minibatches=records, klStopped=stopped,
        optimizerSteps=sum(r['applied'] for r in records), beforeDigest=expected_digest,
        afterDigest=state_digest(policy), auxiliaryBeforeDigest=head_before,
        auxiliaryAfterDigest=state_digest(head), decisions=len(all_adv),
        advantageMean=mean, advantageStd=std, auxiliaryCoefficient=coefficient,
        trainingMetricOnly=True, inferenceGuard=False)
