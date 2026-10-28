"""Small private-history move policy. No referee board is accepted by its API."""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import chess
import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from uniform_random import ObservationTracker, OBSERVATION_CHARACTERS

CHANNELS = 32
SYMBOLS = 'PNBRQKpnbrqk'
PROMOTIONS = [None, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT]


class PrivateMemory:
    """Last sightings are uncertain history, never asserted as current pieces."""
    def __init__(self, side):
        self.side = side
        self.tracker = ObservationTracker(side)
        self.last = ['?'] * 64
        self.age = np.zeros(64, dtype=np.int32)
        self.own_move = None
        self.observations = 0

    def observe(self, view):
        self.tracker.observe(view)
        self.age += 1
        self.observations += 1
        for square, piece in enumerate(view):
            if piece != '?':
                self.last[square] = piece
                self.age[square] = 0

    def record_move(self, move):
        self.tracker.record_move(move)
        self.own_move = move

    def canonical(self, square):
        return square if self.side else square ^ 56

    def features(self):
        out = np.zeros((CHANNELS, 64), dtype=np.float32)
        for square, char in enumerate(self.tracker.current):
            dst = self.canonical(square)
            current = char if self.side else char.swapcase()
            memory = self.last[square] if self.side else self.last[square].swapcase()
            if current in SYMBOLS: out[SYMBOLS.index(current), dst] = 1
            out[12, dst] = char != '?'
            if memory in SYMBOLS: out[13 + SYMBOLS.index(memory), dst] = 1
            out[25, dst] = self.last[square] != '?'
            out[26, dst] = min(self.age[square], 32) / 32
        if self.own_move:
            out[27, self.canonical(self.own_move.from_square)] = 1
            out[28, self.canonical(self.own_move.to_square)] = 1
        rank = 0 if self.side else 7
        for channel, file in [(29, 0), (30, 7)]:
            out[channel, :] = bool(self.tracker.rights & chess.BB_SQUARES[chess.square(file, rank)])
        out[31, :] = min(self.observations, 200) / 200
        return out.reshape(CHANNELS, 8, 8)

    def actions(self):
        moves = sorted(self.tracker.legal_moves(), key=lambda m: m.uci())
        actions = np.array([[self.canonical(m.from_square), self.canonical(m.to_square),
                             PROMOTIONS.index(m.promotion)] for m in moves], dtype=np.int64)
        if not moves: raise ValueError('No private legal action at a nonterminal decision')
        return moves, actions


class Policy(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(nn.Conv2d(CHANNELS, 32, 3, padding=1), nn.ReLU(),
                                  nn.Conv2d(32, 32, 3, padding=1), nn.ReLU())
        self.global_net = nn.Sequential(nn.Flatten(), nn.Linear(32 * 64, 96), nn.ReLU())
        self.promotion = nn.Embedding(5, 8)
        self.actor = nn.Sequential(nn.Linear(32 * 2 + 96 + 8, 96), nn.ReLU(), nn.Linear(96, 1))
        self.value = nn.Sequential(nn.Linear(96, 64), nn.ReLU(), nn.Linear(64, 1), nn.Tanh())

    def forward(self, features, actions, mask):
        spatial = self.conv(features)
        global_state = self.global_net(spatial)
        flat = spatial.flatten(2).transpose(1, 2)
        origin = flat.gather(1, actions[:, :, 0, None].expand(-1, -1, 32))
        target = flat.gather(1, actions[:, :, 1, None].expand(-1, -1, 32))
        combined = torch.cat((origin, target, global_state[:, None, :].expand(-1, actions.shape[1], -1),
                              self.promotion(actions[:, :, 2])), -1)
        logits = self.actor(combined).squeeze(-1).masked_fill(~mask, -1e9)
        return logits, self.value(global_state).squeeze(-1)


def batch(rows, device):
    width = max(len(row['actions']) for row in rows)
    actions = np.zeros((len(rows), width, 3), dtype=np.int64)
    mask = np.zeros((len(rows), width), dtype=np.bool_)
    for i, row in enumerate(rows):
        n = len(row['actions']); actions[i, :n] = row['actions']; mask[i, :n] = True
    return (torch.as_tensor(np.stack([r['features'] for r in rows]), device=device),
            torch.as_tensor(actions, device=device), torch.as_tensor(mask, device=device))


def load_model(path):
    model = Policy()
    model.load_state_dict(torch.load(path, map_location='cpu', weights_only=True)['state'])
    model.eval()
    return model


@torch.no_grad()
def decide(model, memory, rng):
    moves, actions = memory.actions()
    row = {'features': memory.features(), 'actions': actions}
    logits, value = model(*batch([row], 'cpu'))
    probs = logits.softmax(-1)[0].numpy().astype(np.float64)
    probs /= probs.sum()
    selected = int(rng.choice(len(moves), p=probs))
    row.update(selected=selected, logprob=float(logits.log_softmax(-1)[0, selected]), value=float(value[0]))
    return moves[selected], row


def main():
    p = argparse.ArgumentParser(); p.add_argument('--model', required=True)
    p.add_argument('--seed', type=int, required=True); p.add_argument('--metrics', required=True)
    args = p.parse_args()
    torch.set_num_threads(1)
    model = load_model(args.model); rng = np.random.default_rng(args.seed)
    if sys.stdin.readline().strip() != 'fow': raise ValueError('Missing FOW header')
    side, _, _ = sys.stdin.readline().split(); memory = PrivateMemory(side == 'w')
    print('ready', flush=True)
    with open(args.metrics, 'x') as metrics:
        for raw in sys.stdin:
            line = raw.strip()
            if len(line) == 64 and set(line) <= OBSERVATION_CHARACTERS:
                memory.observe(line); continue
            remaining = float(line); started = time.monotonic()
            move, row = decide(model, memory, rng)
            memory.record_move(move)
            metrics.write(json.dumps({'move': move.uci(), 'decisionSeconds': time.monotonic()-started,
                'clockAtPrompt': remaining, 'fallback': False, 'legalActions': len(row['actions'])})+'\n')
            metrics.flush()
            print('move '+move.uci(), flush=True)


if __name__ == '__main__': main()
