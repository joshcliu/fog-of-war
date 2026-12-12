"""Move preferences and hidden-board estimates from one player's stream of sightings."""
from collections import deque

import numpy as np
import torch
from torch import nn
from uniform_random import ObservationTracker
from research.full_menu_player import private_view

LAGS = (0, 1, 2, 4, 8, 16)


class PrivateHistory:
    def __init__(self, white):
        self.white = white
        self.tracker = ObservationTracker(white)
        self.views = deque(maxlen=max(LAGS) + 1)
        self.last = np.zeros(64, dtype=np.uint8)
        self.seen = np.full(64, -128)
        self.ply = -1
        self.own = np.zeros((2, 64), dtype=np.float32)

    def observe(self, text):
        self.tracker.observe(text)
        self.ply += 1
        view = private_view(text, self.white)
        self.views.appendleft(view)
        visible = view != 0
        self.seen[visible] = self.ply
        self.last[visible] = view[visible]

    def record_move(self, move):
        self.tracker.record_move(move)
        flip = 0 if self.white else 56
        self.own.fill(0)
        self.own[0, move.from_square ^ flip] = 1
        self.own[1, move.to_square ^ flip] = 1

    def encode(self, moves):
        unseen = np.zeros(64, dtype=np.uint8)
        tokens = np.stack([self.views[i] if i < len(self.views) else unseen for i in LAGS] + [self.last])
        age = np.minimum(self.ply - self.seen, 64) / 64
        context = np.vstack((age, self.own)).astype(np.float32)
        flip = 0 if self.white else 56
        actions = np.array([(m.from_square ^ flip, m.to_square ^ flip,
                             int(self.views[0][m.from_square ^ flip]) - 2, m.promotion or 0)
                            for m in moves], dtype=np.int64)
        if len(actions) == 0 or np.any((actions[:, 2] < 0) | (actions[:, 2] >= 6)):
            raise ValueError("Action originates on an unobserved or opposing piece")
        return tokens, context, actions


class JointPlayer(nn.Module):
    def __init__(self):
        super().__init__()
        self.symbol = nn.Embedding(14, 8)
        self.stem = nn.Conv2d(7 * 8 + 5, 24, 3, padding=1)
        self.local = nn.Conv2d(24, 24, 3, padding=1)
        self.distant = nn.Conv2d(24, 24, 3, padding=2, dilation=2)
        self.occupancy = nn.Conv2d(24, 7, 1)
        self.role = nn.Embedding(6, 8)
        self.promotion = nn.Embedding(6, 4)
        self.policy = nn.Sequential(nn.Linear(108, 64), nn.ReLU(), nn.Linear(64, 1))
        y, x = torch.meshgrid(torch.linspace(-1, 1, 8), torch.linspace(-1, 1, 8), indexing="ij")
        self.register_buffer("coordinates", torch.stack((y, x)))

    def forward(self, tokens, context, actions):
        n = len(tokens)
        inputs = self.symbol(tokens.long()).permute(0, 1, 3, 2).reshape(n, -1, 8, 8)
        x = torch.cat((inputs, context.reshape(n, 3, 8, 8), self.coordinates.expand(n, -1, -1, -1)), dim=1)
        state = self.stem(x).relu()
        state = (state + self.local(state)).relu()
        state = (state + self.distant(state)).relu()
        cells = state.flatten(2).transpose(1, 2)
        source, target, role, promotion = actions.unbind(-1)
        batch = torch.arange(n, device=state.device)[:, None]
        global_state = torch.cat((cells.mean(1), cells.amax(1)), dim=-1)[:, None].expand(-1, actions.size(1), -1)
        encoded = torch.cat((cells[batch, source], cells[batch, target], global_state, self.role(role),
                             self.promotion(promotion)), dim=-1)
        return self.policy(encoded).squeeze(-1), self.occupancy(state).flatten(2)

    @torch.no_grad()
    def rank(self, history, moves):
        tokens, context, actions = history.encode(moves)
        inputs = [torch.from_numpy(v)[None] for v in (tokens, context, actions)]
        scores = self(*inputs)[0][0].numpy()
        if not np.isfinite(scores).all():
            raise ValueError("Nonfinite policy score")
        return scores
