"""Legal hidden-move proposals conditioned on the private transcript through the query."""

import hashlib
import json
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
import numpy as np
from benchmarks.short_stretches.proposal import Transcript, Net, features

OLD = ROOT / "results/sketch5-short-stretch-proposal-2026-11-17-v1/model.json"


def number(value):
    return int.from_bytes(hashlib.sha256(value.encode()).digest()[:8], "big")


def candidates(board, history, s, observer):
    side_view = history.views[s + 1]
    out = []
    for m in referee.fow_moves(board):
        if board.piece_type_at(m.to_square) == chess.KING:
            continue
        board.push(m)
        try:
            if referee.observation(board, observer) == side_view:
                out.append(m)
        finally:
            board.pop()
    return sorted(out, key=lambda m: m.uci())


def row_features(board, m, history, s, q):
    x = features(board, m, history, s, q)
    symbol = board.piece_at(m.from_square).symbol()
    # Extra evidence away from the two endpoints: last-known same-piece locations,
    # relation to the observing king, and sightings along the move's path.
    last = history.last[q]
    seen = history.seen[q]
    sqs = [i for i, piece in enumerate(last) if piece == symbol]
    for sq in (m.from_square, m.to_square):
        d = min((chess.square_distance(sq, i) for i in sqs), default=8)
        king = board.king(not board.turn)
        x.extend(
            [
                d / 8,
                min(
                    (q - seen[i] for i in sqs if chess.square_distance(sq, i) == d),
                    default=32,
                )
                / max(32, q),
                chess.square_distance(sq, king) / 7 if king is not None else 1.0,
            ]
        )
    path = list(chess.SquareSet(chess.between(m.from_square, m.to_square)))
    for v in (history.views[s], history.views[s + 1], history.views[q]):
        x.extend([sum(v[i] != "?" for i in path) / 7, v.count("?") / 64])
    return x


def private_history(frames, observer, q):
    h = Transcript()
    name = "white" if observer else "black"
    for frame in frames[: q + 1]:
        h.append(frame[name])
    return h


def encode_game(arg):
    game, split, group = arg
    moves = [chess.Move.from_uci(u) for u in game["moves"]]
    frames = game["frames"]
    rng = random.Random(number(game["key"]))
    # Sample by phase without looking at the actual move, class or outcome.
    requested = {}
    for lo, hi in ((0, 24), (24, 64), (64, len(moves))):
        indices = list(range(lo, min(hi, len(moves) - 5)))
        for s in rng.sample(indices, min(3, len(indices))):
            requested[s] = s + rng.choice((3, 5))
    examples = []
    b = referee.FowBoard()
    h = {side: Transcript() for side in (False, True)}
    for side in h:
        for frame in frames:
            h[side].append(frame["white" if side else "black"])
    for s, move in enumerate(moves):
        mover = "white" if b.turn else "black"
        if s in requested and (
            split != "teams" or game["players"][mover]["name"] in ("duck", "TUM")
        ):
            observer = not b.turn
            q = requested[s]
            options = candidates(b, h[observer], s, observer)
            if len(options) > 1:
                assert move in options
                x = np.asarray(
                    [row_features(b, m, h[observer], s, q) for m in options],
                    dtype=np.float32,
                )
                examples.append((x, options.index(move), s))
        b.push(move)
    return split, group, game["key"], examples


def network(width, old):
    import torch
    from torch import nn

    class ProposalNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.embed = nn.Sequential(
                nn.Linear(width, 64), nn.ReLU(), nn.Linear(64, 48), nn.ReLU()
            )
            self.score = nn.Sequential(nn.Linear(96, 48), nn.ReLU(), nn.Linear(48, 1))
            self.score[-1].weight.data.zero_()
            self.score[-1].bias.data.zero_()
            for name, a in zip(("w", "b", "v", "c"), (old.w, old.b, old.v, old.c)):
                self.register_buffer(
                    name, torch.as_tensor(a.copy(), dtype=torch.float32)
                )

        def forward(self, x, mask):
            base = (
                (x[:, :, : self.w.shape[0]] @ self.w + self.b).relu() @ self.v + self.c
            ).squeeze(-1)
            e = self.embed(x)
            pooled = (e * mask.unsqueeze(-1)).sum(1) / mask.sum(
                1, keepdim=True
            ).clamp_min(1)
            delta = self.score(
                torch.cat((e, pooled[:, None, :].expand_as(e)), dim=-1)
            ).squeeze(-1)
            return (base + delta).masked_fill(~mask, -1e9)

    return ProposalNet()
