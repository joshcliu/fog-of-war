"""Learn alternative joint outcomes of a move from one player's observation history."""
import torch
from torch import nn
from torch.nn import functional as F


class PrivateDynamics(nn.Module):
    def __init__(self, hidden=64, outcomes=4):
        super().__init__()
        self.outcomes = outcomes
        self.symbol = nn.Embedding(14, 4)
        self.square = nn.Embedding(65, 8)
        self.promotion = nn.Embedding(5, 4)
        self.view = nn.Linear(64 * 4 + 20, hidden)
        self.history = nn.GRU(hidden, hidden, batch_first=True)
        self.policy = nn.Linear(hidden, 64 + 64 + 5)
        self.after = nn.Sequential(nn.Linear(hidden + 20, hidden), nn.Tanh())
        self.chance = nn.Linear(hidden, outcomes)
        self.transition = nn.Linear(hidden, hidden * outcomes)
        self.views = nn.Linear(hidden, 2 * 64 * 14)
        self.terminal = nn.Linear(hidden, 1)
        self.value = nn.Linear(hidden, 1)

    def action_features(self, a):
        return torch.cat((self.square(a[..., 0]), self.square(a[..., 1]), self.promotion(a[..., 2])), -1)

    def encode(self, obs, previous, lengths):
        x = torch.cat((self.symbol(obs).flatten(-2), self.action_features(previous)), -1)
        sequence = nn.utils.rnn.pack_padded_sequence(self.view(x).tanh(), lengths.cpu(),
                                                       batch_first=True, enforce_sorted=False)
        _, state = self.history(sequence)
        return state[0]

    def branches(self, state, action):
        after = self.after(torch.cat((state, self.action_features(action)), -1))
        next_states = self.transition(after).reshape(len(after), self.outcomes, -1).tanh()
        return (self.chance(after).log_softmax(-1), next_states,
                self.terminal(next_states).squeeze(-1), self.value(next_states).squeeze(-1).sigmoid())

    def loss(self, obs, previous, lengths, action, future, terminal, points):
        state = self.encode(obs, previous, lengths)
        policy = self.policy(state).split((64, 64, 5), -1)
        behavior = sum(F.cross_entropy(logits, action[:, k]) for k, logits in enumerate(policy))
        weights, states, stop, values = self.branches(state, action)
        logits = self.views(states).reshape(len(obs), self.outcomes, 2, 64, 14)
        token = future[:, None, :, :, None].expand(-1, self.outcomes, -1, -1, -1)
        joint = logits.log_softmax(-1).gather(-1, token).squeeze(-1).sum((-1, -2))
        stop_ll = -F.binary_cross_entropy_with_logits(stop, terminal[:, None].expand_as(stop), reduction="none")
        # A single chance outcome explains every square and the stopping event.
        joint_nll = -torch.logsumexp(weights + joint + stop_ll, -1).mean() / 129
        expected = (weights.exp() * values).sum(-1)
        value_loss = F.mse_loss(expected, points)
        stop_prob = (weights.exp() * stop.sigmoid()).sum(-1)
        stop_loss = F.binary_cross_entropy(stop_prob, terminal)
        total = joint_nll + 0.2 * behavior + value_loss + 0.2 * stop_loss
        return total, torch.stack((joint_nll, behavior, value_loss, stop_loss))
