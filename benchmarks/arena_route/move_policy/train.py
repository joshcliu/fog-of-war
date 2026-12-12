#!/usr/bin/env python3
"""Fit the move-model table on rows written by extract.cpp and score it on held-out games.

A move's score is the sum of its table entries; the played move's probability is the softmax over the
legal moves of the position. Every seventh game is held out. Bots with many games are down-weighted so
that no bot counts for more than the second most common one. Reported in nats per move against an even
spread over the legal moves, and (what a belief update needs) over the moves the other side could not
tell apart from the played one.

  python train.py PREFIX OUT.bin [--l2 1.0] [--steps 400] [--without NAME,NAME] [--exclude GAMES.txt] [--every 7] [--device cuda:0]
                  [--recent-from GAME [--recent-weight W]] [--score TABLE.bin] [--init TABLE.bin] [--only NAME,NAME]

--without leaves those bots' moves out of the fit and reports them separately: how well the table
predicts a bot it has never seen. --exclude names a file of game numbers to leave out of the fit as well
(the games that replay test sets were cut from). --every 0 fits on every game: the table to ship.
--recent-from names the first game of a newer set appended to the older one (the bots' live versions): its
held-out games are reported on their own, and --recent-weight multiplies its moves' weight in the fit.
--score skips the fit and reports an existing table on the same held-out games (nothing is written).
--init starts from an existing table and pulls the fit towards it instead of towards zero (an expert as a
correction to the general table); --only fits on those bots' moves alone and still reports every bot.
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
    parser.add_argument('out')
    parser.add_argument('--l2', type=float, default=1.)
    parser.add_argument('--steps', type=int, default=400)
    parser.add_argument('--without', default='')
    parser.add_argument('--exclude', default='')
    parser.add_argument('--every', type=int, default=7)
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--recent-from', type=int, default=-1)
    parser.add_argument('--recent-weight', type=float, default=1.)
    parser.add_argument('--score', default='')
    parser.add_argument('--init', default='')
    parser.add_argument('--only', default='')
    args = parser.parse_args()
    pos = np.fromfile(args.prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    cand = np.fromfile(args.prefix + '.cand', dtype=np.int32).reshape(-1, SLOTS + 1)
    meta = [line.rstrip('\n').split('\t') for line in open(args.prefix + '.meta.tsv')]
    game = np.array([int(meta[i][0]) for i in pos[:, 0]])
    ply = np.array([int(meta[i][1]) for i in pos[:, 0]])
    name = np.array([meta[i][2] for i in pos[:, 0]])
    count = pos[:, 1].astype(np.int64)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    assert count.sum() == len(cand)
    total = int(cand[:, :SLOTS].max()) + 1      # the worker checks the file against its own table size; keep the last entry in the data
    excluded = {x for x in args.without.split(',') if x}
    held = game % args.every == 0 if args.every else np.zeros(len(pos), dtype=bool)
    if args.exclude:
        left_out = np.isin(game, [int(x) for x in open(args.exclude).read().split()])
        print(f'{left_out.sum()} positions from games named in {args.exclude} are left out of the fit')
    else:
        left_out = np.zeros(len(pos), dtype=bool)
    out = np.isin(name, sorted(excluded)) if excluded else np.zeros(len(pos), dtype=bool)
    fit = ~held & ~out & ~left_out
    if args.only:
        fit &= np.isin(name, [x for x in args.only.split(',') if x])
    per_bot = collections.Counter(name[fit])
    cap = per_bot.most_common(2)[1][1] if len(per_bot) > 1 else max(per_bot.values())
    weight = np.array([min(1., cap / per_bot[x]) if per_bot[x] else 0. for x in name])
    recent = game >= args.recent_from if args.recent_from >= 0 else np.zeros(len(pos), dtype=bool)
    weight = weight * np.where(recent, args.recent_weight, 1.)
    if recent.any():
        print(f'{recent.sum()} positions are from the recent games ({(recent & fit).sum()} fitted, weight x{args.recent_weight:g})')
    print(f'{len(pos)} positions, {len(cand)} legal moves, table of {total}; fitting on {fit.sum()}, holding out {held.sum()} '
          f'(every seventh game); most common bots {per_bot.most_common(4)}, each capped at {cap}')

    dev = torch.device(args.device)
    feats = torch.from_numpy(cand[:, :SLOTS].astype(np.int64)).to(dev)
    same = torch.from_numpy(cand[:, SLOTS].astype(bool)).to(dev)
    segment = torch.from_numpy(np.repeat(np.arange(len(pos)), count)).to(dev)
    played = torch.from_numpy(start + pos[:, 2]).to(dev)
    n = len(pos)
    w = torch.zeros(total, device=dev, requires_grad=True)
    anchor = torch.zeros(total, device=dev)
    if args.init:
        start = np.fromfile(args.init, dtype=np.float32)
        anchor[:min(total, len(start))] = torch.from_numpy(start[:total]).to(dev)
        with torch.no_grad():
            w.copy_(anchor)
    fit_weight = torch.from_numpy(weight * fit).float().to(dev)

    def log_prob(table, mask=None):
        z = table[feats].sum(1)
        if mask is not None:
            z = torch.where(mask, z, torch.full_like(z, -1e9))
        top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z.detach(), 'amax', include_self=True)
        z = z - top[segment]
        norm = torch.zeros(n, device=dev).index_add_(0, segment, torch.exp(z))
        return z[played] - torch.log(norm)

    # The gradient is written out by hand (probability minus the played move, added up per table entry):
    # autograd's indexed-gather backward sorts every index on each step and is about 30 times slower.
    optimizer = torch.optim.Adam([w], lr=.1)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.steps, eta_min=.003)
    denominator = fit_weight.sum()
    flat = feats.reshape(-1)
    row_weight = (fit_weight / denominator)[segment]
    if args.score:
        shipped = np.fromfile(args.score, dtype=np.float32)
        assert len(shipped) <= total or not shipped[total:].any(), (len(shipped), total)
        with torch.no_grad():
            w[:min(total, len(shipped))] = torch.from_numpy(shipped[:total]).to(dev)
    for step in range(0 if args.score else args.steps):
        with torch.no_grad():
            z = w[feats].sum(1)
            top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z, 'amax', include_self=True)
            z = z - top[segment]
            e = torch.exp(z)
            norm = torch.zeros(n, device=dev).index_add_(0, segment, e)
            residual = e / norm[segment]
            nll = -((z[played] - torch.log(norm)) * fit_weight).sum() / denominator
            residual[played] -= 1.
            residual *= row_weight
            grad = torch.zeros(total, device=dev).index_add_(0, flat, residual.repeat_interleave(SLOTS))
            grad += args.l2 * (w - anchor) / denominator
            grad[0] = 0.
            w.grad = grad
        optimizer.step()
        schedule.step()
        with torch.no_grad():
            w[0] = 0.
        if step % 50 == 0 or step == args.steps - 1:
            print(f'  step {step:4d}  fit loss {nll.item():.4f}', flush=True)
    with torch.no_grad():
        table = w.detach()
        everything = log_prob(table).cpu().numpy()
        among = log_prob(table, same).cpu().numpy()
    even_all = -np.log(count)
    even_same = -np.log(np.maximum(pos[:, 3], 1))
    own_move = ply // 2 + 1

    def report(label, rows):
        rows = rows & (pos[:, 3] >= 2)
        if rows.sum() < 50:
            return
        gain_all = (everything - even_all)[rows].mean()
        gain = (among - even_same)[rows].mean()
        print(f'  {label:34s} n={rows.sum():7d}  indistinguishable moves {np.exp(-even_same[rows].mean()):5.1f}  '
              f'gain over even {gain:+.3f} nats ({math.exp(gain):.2f}x)   over all legal moves {gain_all:+.3f} ({math.exp(gain_all):.2f}x)')
        return gain

    if not held.any():
        held = left_out if left_out.any() else np.ones(len(pos), dtype=bool)
        print('no games held out: the report below is on ' + ('the games left out by --exclude' if left_out.any() else 'the fitted games themselves'))
    print('held-out games, positions with at least two moves the other side could not tell apart:')
    result = {'heldOut': report('all', held & ~out)}
    for low, high in ((1, 5), (6, 10), (11, 20), (21, 40), (41, 999)):
        report(f'mover\'s move {low}-{high}', held & ~out & (own_move >= low) & (own_move <= high))
    for low, high in ((2, 5), (6, 15), (16, 999)):
        report(f'{low}-{high} indistinguishable moves', held & ~out & (pos[:, 3] >= low) & (pos[:, 3] <= high))
    for bot, _ in collections.Counter(name[held]).most_common(14):
        report(bot + (' (not fitted)' if bot in excluded else ''), held & (name == bot))
    if excluded:
        result['unseenBots'] = report('all bots left out of the fit', out)
    if recent.any():
        print('of those, the recent games:')
        result['recent'] = report('all', held & recent & ~out)
        for low, high in ((1, 10), (11, 20), (21, 40), (41, 999)):
            report(f'mover\'s move {low}-{high}', held & recent & ~out & (own_move >= low) & (own_move <= high))
        for bot, _ in collections.Counter(name[held & recent]).most_common(20):
            report(bot, held & recent & (name == bot))
    if args.score:
        return
    table = table.cpu().numpy().astype(np.float32)
    table[0] = 0.
    table.tofile(args.out)
    json.dump({'total': total, 'l2': args.l2, 'steps': args.steps, 'without': sorted(excluded), **{k: float(v) for k, v in result.items() if v is not None}},
              open(args.out + '.json', 'w'), indent=1)
    print(f'wrote {args.out} ({total} weights, largest magnitude {np.abs(table).max():.2f})')


if __name__ == '__main__':
    main()
