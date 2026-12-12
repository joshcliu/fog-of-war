#!/usr/bin/env python3
"""Do opponent moves follow the engine's values on the true board, or on the board as the mover can believe it?

  python view_fit.py PREFIX TABLE.bin NAME=VALUES.f32 [NAME=VALUES.f32 ...] [--models true,ghost,true+ghost] [--save OUT.json]

PREFIX.pos / .cand / .meta.tsv are extract.cpp's rows; each VALUES file has one engine value per legal move in
the same order (engine_values.cpp for the true board, view_values.cpp for the mover's view of it). The table
stays as it is. For every model (a "+"-joined set of value files; default: each alone and all together) the four
engine terms of each file are fitted on six games in seven (bots capped as in train.py) and scored on the
seventh: nats per move above an even spread among the moves the other side could not tell apart.
--all fits on every game (the terms to ship) and reports on the fitted games.

Engine terms of a move, with v its value and best the highest value in the position: v; best - v capped at 0.3;
whether it is the best move; whether it is within 0.03 of the best.
"""
import argparse
import collections
import json
import math

import numpy as np
import torch

SLOTS = 11


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('table')
    parser.add_argument('values', nargs='+')
    parser.add_argument('--models', default='')
    parser.add_argument('--steps', type=int, default=300)
    parser.add_argument('--every', type=int, default=7)
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--save', default='')
    args = parser.parse_args()
    dev = torch.device(args.device)
    pos = np.fromfile(args.prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    cand = np.fromfile(args.prefix + '.cand', dtype=np.int32).reshape(-1, SLOTS + 1)
    table = torch.from_numpy(np.fromfile(args.table, dtype=np.float32)).to(dev)
    meta = [line.rstrip('\n').split('\t') for line in open(args.prefix + '.meta.tsv')]
    game = np.array([int(meta[i][0]) for i in pos[:, 0]])
    ply = np.array([int(meta[i][1]) for i in pos[:, 0]])
    name = np.array([meta[i][2] for i in pos[:, 0]])
    count = pos[:, 1].astype(np.int64)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    n = len(pos)
    held = np.zeros(n, dtype=bool) if args.all else game % args.every == 0
    per_bot = collections.Counter(name[~held])
    cap = per_bot.most_common(2)[1][1]
    weight = np.array([min(1., cap / per_bot[x]) if per_bot[x] else 0. for x in name]) * ~held

    base = torch.zeros(len(cand), device=dev)
    for a in range(0, len(cand), 4_000_000):       # in pieces: the whole index tensor need not sit on the card
        base[a:a + 4_000_000] = table[torch.from_numpy(cand[a:a + 4_000_000, :SLOTS].astype(np.int64)).to(dev)].sum(1)
    same = torch.from_numpy(cand[:, SLOTS].astype(bool)).to(dev)
    segment = torch.from_numpy(np.repeat(np.arange(n), count)).to(dev)
    played = torch.from_numpy(start + pos[:, 2]).to(dev)
    del cand

    terms = {}
    for item in args.values:
        label, path = item.split('=', 1)
        v = torch.from_numpy(np.fromfile(path, dtype=np.float32)).to(dev)
        assert len(v) == len(base), (path, len(v), len(base))
        best = torch.full((n,), -2., device=dev).scatter_reduce(0, segment, v, 'amax', include_self=True)[segment]
        terms[label] = torch.stack([v, torch.clamp(best - v, max=.3), (v >= best - 1e-6).float(), (v >= best - .03).float()], 1)
    labels = list(terms)
    models = args.models.split(',') if args.models else labels + (['+'.join(labels)] if len(labels) > 1 else [])

    fit_weight = torch.from_numpy(weight).float().to(dev)
    denominator = fit_weight.sum()
    row_weight = (fit_weight / denominator)[segment]

    def log_prob(z, mask=None):
        if mask is not None:
            z = torch.where(mask, z, torch.full_like(z, -1e9))
        top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z, 'amax', include_self=True)
        z = z - top[segment]
        norm = torch.zeros(n, device=dev).index_add_(0, segment, torch.exp(z))
        return z[played] - torch.log(norm)

    def fit(x):
        b = torch.zeros(x.shape[1], device=dev)
        optimizer = torch.optim.Adam([b], lr=.1)
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.steps, eta_min=.003)
        for _ in range(args.steps):
            z = base + x @ b
            top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z, 'amax', include_self=True)
            e = torch.exp(z - top[segment])
            norm = torch.zeros(n, device=dev).index_add_(0, segment, e)
            residual = e / norm[segment]
            residual[played] -= 1.
            residual *= row_weight
            b.grad = x.T @ residual
            optimizer.step()
            schedule.step()
        return b

    even_same = -np.log(np.maximum(pos[:, 3], 1))
    own_move = ply // 2 + 1
    scored = (held if held.any() else np.ones(n, dtype=bool)) & (pos[:, 3] >= 2)
    if not held.any():
        print('fitted on every game: the report is on the fitted games')
    parts = [('all', scored)]
    for low, high in ((1, 10), (11, 20), (21, 40), (41, 999)):
        parts.append((f'move {low}-{high}', scored & (own_move >= low) & (own_move <= high)))
    for bot, _ in collections.Counter(name[scored]).most_common(10):
        parts.append((bot, scored & (name == bot)))
    print(f'{n} positions, {len(base)} legal moves; scored on {scored.sum()} positions')
    results = {}
    plain = (log_prob(base, same).cpu().numpy() - even_same)
    results['table'] = dict(terms=[], parts={label: float(plain[rows].mean()) for label, rows in parts})
    for model in models:
        x = torch.cat([terms[label] for label in model.split('+')], 1)
        b = fit(x)
        gain = log_prob(base + x @ b, same).cpu().numpy() - even_same
        results[model] = dict(terms=b.tolist(), parts={label: float(gain[rows].mean()) for label, rows in parts})
        del x
    order = ['table'] + models
    print(f'{"":24s}' + ''.join(f'{m:>18s}' for m in order))
    for label, rows in parts:
        print(f'{label[:23]:24s}' + ''.join(f'{results[m]["parts"][label]:+18.3f}' for m in order) + f'   n={rows.sum()}')
    for m in models:
        print(f'{m}: terms ' + '  |  '.join(' '.join(f'{x:+.3f}' for x in results[m]['terms'][k:k + 4]) for k in range(0, len(results[m]['terms']), 4)))
    if args.save:
        json.dump(results, open(args.save, 'w'), indent=1)


if __name__ == '__main__':
    main()
