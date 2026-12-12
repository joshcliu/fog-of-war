"""Batched move policy over each acting player's private board history."""
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


def private_features(history, legal):
    white = history.white
    orient = 0 if white else 56
    seen = history.seen[:64]
    elapsed = np.maximum(history.ply - seen, 0)
    # Zero denotes never seen. Increasing buckets retain exact recent sightings.
    age = np.where(seen < 0, 0, 1 + np.searchsorted([0, 1, 2, 4, 8, 16, 32], elapsed))
    observation = np.stack((history.view, history.memory[:64], age)).astype(np.uint8)
    moves = np.array([(m.from_square ^ orient, m.to_square ^ orient, m.promotion or 0)
                      for m in legal], dtype=np.uint8)
    return observation, min(history.ply // 16, 15), moves


class SearchStudent(nn.Module):
    def __init__(self):
        super().__init__()
        self.view = nn.Embedding(14, 8)
        self.memory = nn.Embedding(14, 6)
        self.age = nn.Embedding(9, 4)
        self.square = nn.Embedding(64, 6)
        self.phase = nn.Embedding(16, 4)
        self.register_buffer("indices", torch.arange(64))
        self.input = nn.Conv2d(24, 32, 3, padding=1)
        self.residual = nn.Sequential(nn.Conv2d(32, 32, 3, padding=1), nn.ReLU(),
                                      nn.Conv2d(32, 32, 3, padding=1))
        self.offset = nn.Embedding(225, 12)
        self.promotion = nn.Embedding(7, 4)
        self.head = nn.Sequential(nn.Linear(32*3+12+4+4, 64), nn.ReLU(), nn.Linear(64, 2))

    def forward(self, board, phase, menu):
        batch = board.shape[0]
        squares = torch.cat((self.view(board[:, 0]), self.memory(board[:, 1]),
                              self.age(board[:, 2]), self.square(self.indices).expand(batch, -1, -1)), dim=-1)
        h = F.relu(self.input(squares.transpose(1, 2).reshape(batch, -1, 8, 8)))
        h = F.relu(h + self.residual(h)).flatten(2).transpose(1, 2)
        rows = torch.arange(batch, device=board.device)[:, None]
        source, target, promo = menu.unbind(dim=2)
        delta = (target//8 - source//8 + 7)*15 + target%8 - source%8 + 7
        global_state = torch.cat((h.mean(dim=1), self.phase(phase)), dim=-1)
        features = torch.cat((h[rows, source], h[rows, target],
                              global_state[:, None].expand(-1, source.shape[1], -1),
                              self.offset(delta), self.promotion(promo)), dim=-1)
        scores = self.head(features)
        return scores[:, :, 0], scores[:, :, 1]
