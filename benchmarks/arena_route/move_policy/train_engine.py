#!/usr/bin/env python3
"""How much better are opponent moves predicted when the engine's value of each move is added to the table?

Uses the rows of extract.cpp and, line for line with PREFIX.cand, the engine values of engine_values.cpp
(PREFIX.engine.f32: the value of each legal move from the mover's side, in the search's units). Four models are
fitted on the same games and scored on every seventh game, in nats per move over an even spread among the
moves the other side could not tell apart:

  table      the move table alone (as train.py)
  engine     the engine terms alone
  both       table and engine terms fitted together
  frozen     the shipped kind of table held fixed, engine terms fitted on top (what a worker could add
             without refitting the table)

Engine terms of a move, with v its value and best the highest value in the position: v itself; best - v
capped at 0.3 (two pawns); whether it is the best move; whether it is within 0.03 of the best.

  python train_engine.py PREFIX [--steps 400] [--device cuda:0] [--save OUT.json]
  python train_engine.py PREFIX --table TABLE.bin        # the four engine-term weights to ship with a fitted table
"""
import argparse
import collections
import json
import math

import numpy as np
import torch

SLOTS = 11
TERMS = ('value', 'short of best (capped 0.3)', 'is best', 'within 0.03 of best')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('--l2', type=float, default=1.)
    parser.add_argument('--steps', type=int, default=400)
    parser.add_argument('--every', type=int, default=7)
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--save', default='')
    parser.add_argument('--values', default='', help='engine values file (default PREFIX.engine.f32); may cover only the first positions')
    parser.add_argument('--table', default='', help='only fit the engine terms on top of this table, on every game (the terms to ship with it)')
    args = parser.parse_args()
    pos = np.fromfile(args.prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    cand = np.fromfile(args.prefix + '.cand', dtype=np.int32).reshape(-1, SLOTS + 1)
    value = np.fromfile(args.values or args.prefix + '.engine.f32', dtype=np.float32)
    if len(value) < len(cand):                 # a values file for the first positions only: keep those
        keep = int(np.searchsorted(np.cumsum(pos[:, 1].astype(np.int64)), len(value), side='right'))
        assert pos[:keep, 1].sum() == len(value), 'values file does not end on a position'
        pos, cand = pos[:keep], cand[:len(value)]
        print(f'values for the first {keep} positions only')
    assert len(value) == len(cand), (len(value), len(cand))
    meta = [line.rstrip('\n').split('\t') for line in open(args.prefix + '.meta.tsv')]
    game = np.array([int(meta[i][0]) for i in pos[:, 0]])
    ply = np.array([int(meta[i][1]) for i in pos[:, 0]])
    name = np.array([meta[i][2] for i in pos[:, 0]])
    count = pos[:, 1].astype(np.int64)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    total = int(cand[:, :SLOTS].max()) + 1
    held = game % args.every == 0
    fit = ~held
    per_bot = collections.Counter(name[fit])
    cap = per_bot.most_common(2)[1][1]
    weight = np.array([min(1., cap / per_bot[x]) if per_bot[x] else 0. for x in name])
    n = len(pos)
    print(f'{n} positions, {len(cand)} legal moves; fitting on {fit.sum()}, holding out {held.sum()}')

    dev = torch.device(args.device)
    feats = torch.from_numpy(cand[:, :SLOTS].astype(np.int64)).to(dev)
    same = torch.from_numpy(cand[:, SLOTS].astype(bool)).to(dev)
    segment = torch.from_numpy(np.repeat(np.arange(n), count)).to(dev)
    played = torch.from_numpy(start + pos[:, 2]).to(dev)
    v = torch.from_numpy(value).to(dev)
    best = torch.full((n,), -2., device=dev).scatter_reduce(0, segment, v, 'amax', include_self=True)[segment]
    terms = torch.stack([v, torch.clamp(best - v, max=.3), (v >= best - 1e-6).float(), (v >= best - .03).float()], 1)
    fit_weight = torch.from_numpy(weight * fit).float().to(dev)
    denominator = fit_weight.sum()
    row_weight = (fit_weight / denominator)[segment]
    flat = feats.reshape(-1)

    def scores(w, b):
        z = terms @ b
        if w is not None:
            z = z + w[feats].sum(1)
        return z

    def log_prob(z, mask=None):
        if mask is not None:
            z = torch.where(mask, z, torch.full_like(z, -1e9))
        top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z, 'amax', include_self=True)
        z = z - top[segment]
        norm = torch.zeros(n, device=dev).index_add_(0, segment, torch.exp(z))
        return z[played] - torch.log(norm)

    def train(use_table, use_engine, frozen=None):
        w = torch.zeros(total, device=dev) if use_table else None
        if frozen is not None:
            w = frozen.clone()
        b = torch.zeros(terms.shape[1], device=dev)
        params = ([w] if use_table and frozen is None else []) + ([b] if use_engine else [])
        for p in params:
            p.requires_grad_(True)
        optimizer = torch.optim.Adam(params, lr=.1)
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.steps, eta_min=.003)
        for step in range(args.steps):
            with torch.no_grad():
                z = scores(w, b)
                top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z, 'amax', include_self=True)
                e = torch.exp(z - top[segment])
                norm = torch.zeros(n, device=dev).index_add_(0, segment, e)
                residual = e / norm[segment]
                residual[played] -= 1.
                residual *= row_weight
                if use_table and frozen is None:
                    grad = torch.zeros(total, device=dev).index_add_(0, flat, residual.repeat_interleave(SLOTS))
                    grad += args.l2 * w / denominator
                    grad[0] = 0.
                    w.grad = grad
                if use_engine:
                    b.grad = terms.T @ residual
            optimizer.step()
            schedule.step()
            if use_table and frozen is None:
                with torch.no_grad():
                    w[0] = 0.
        for p in params:
            p.requires_grad_(False)
        return w, b

    even_same = -np.log(np.maximum(pos[:, 3], 1))
    even_all = -np.log(count)
    rows_ok = pos[:, 3] >= 2
    own_move = ply // 2 + 1
    results = {}

    def report(label, w, b):
        with torch.no_grad():
            z = scores(w, b)
            among = log_prob(z, same).cpu().numpy()
            everything = log_prob(z).cpu().numpy()
        sel = held & rows_ok
        gain = (among - even_same)[sel].mean()
        line = f'{label:8s} gain over even among indistinguishable moves {gain:+.3f} nats ({math.exp(gain):.2f}x)   over all legal moves {(everything - even_all)[sel].mean():+.3f}'
        line += '   engine terms ' + ' '.join(f'{x:+.2f}' for x in b.tolist())
        print(line)
        parts = {}
        for low, high in ((1, 10), (11, 20), (21, 40), (41, 999)):
            part = sel & (own_move >= low) & (own_move <= high)
            parts[f'move {low}-{high}'] = float((among - even_same)[part].mean())
        for bot, _ in collections.Counter(name[held]).most_common(10):
            part = sel & (name == bot)
            parts[bot] = float((among - even_same)[part].mean())
        results[label] = dict(gain=float(gain), terms=b.tolist(), parts=parts)
        return among

    if args.table:
        shipped = torch.from_numpy(np.fromfile(args.table, dtype=np.float32)).to(dev)
        assert len(shipped) == total, (len(shipped), total)
        fit_weight = torch.from_numpy(weight).float().to(dev)          # every game
        denominator = fit_weight.sum()
        row_weight = (fit_weight / denominator)[segment]
        _, b = train(True, True, frozen=shipped)
        print('engine terms on top of', args.table, 'fitted on every game:', ','.join(f'{x:.3f}' for x in b.tolist()))
        return
    table, zero = train(True, False)
    a_table = report('table', table, zero)
    _, b_only = train(False, True)
    a_engine = report('engine', None, b_only)
    w_both, b_both = train(True, True)
    a_both = report('both', w_both, b_both)
    _, b_frozen = train(True, True, frozen=table)
    a_frozen = report('frozen', table, b_frozen)
    print('\nheld-out gain by part (table / engine / both / frozen):')
    for key in results['table']['parts']:
        print(f"  {key:24s} " + '  '.join(f"{results[m]['parts'][key]:+.3f}" for m in ('table', 'engine', 'both', 'frozen')))
    if args.save:
        json.dump(dict(terms=TERMS, results=results), open(args.save, 'w'), indent=1)


if __name__ == '__main__':
    main()
