#!/usr/bin/env python3
"""How well do a fitted table and engine terms predict the moves of the bots in another set of games?

  python engine_terms_eval.py PREFIX TABLE.bin [--terms a,b,c,d] [--device cuda:0]

PREFIX.pos/.cand/.meta.tsv come from extract.cpp and PREFIX.engine.f32 from engine_values.cpp. Per bot, on every
seventh game, in nats per move over an even spread among the moves the other side could not tell apart: the table
alone; the table with the given engine terms (default: those fitted on arena games); the given terms scaled by the
single factor that fits the bot's other games best; and four terms fitted freely on the bot's other games. The
scale says how much more closely than the arena's bots a bot follows the engine's values.
"""
import argparse
import collections

import numpy as np
import torch

SLOTS = 11
SCALES = (0., .5, 1., 1.5, 2., 3., 4., 6., 8.)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('table')
    parser.add_argument('--terms', default='1.408,-3.974,0.016,0.179')
    parser.add_argument('--device', default='cuda:0')
    args = parser.parse_args()
    dev = torch.device(args.device)
    pos = np.fromfile(args.prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    cand = np.fromfile(args.prefix + '.cand', dtype=np.int32).reshape(-1, SLOTS + 1)
    value = np.fromfile(args.prefix + '.engine.f32', dtype=np.float32)
    assert len(value) == len(cand), (len(value), len(cand))
    meta = [line.rstrip('\n').split('\t') for line in open(args.prefix + '.meta.tsv')]
    game = np.array([int(meta[i][0]) for i in pos[:, 0]])
    name = np.array([meta[i][2].split(':')[0] for i in pos[:, 0]])
    count = pos[:, 1].astype(np.int64)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    n = len(pos)
    table = torch.from_numpy(np.fromfile(args.table, dtype=np.float32)).to(dev)
    feats = torch.from_numpy(cand[:, :SLOTS].astype(np.int64)).to(dev)
    same = torch.from_numpy(cand[:, SLOTS].astype(bool)).to(dev)
    segment = torch.from_numpy(np.repeat(np.arange(n), count)).to(dev)
    played = torch.from_numpy(start + pos[:, 2]).to(dev)
    v = torch.from_numpy(value).to(dev)
    best = torch.full((n,), -2., device=dev).scatter_reduce(0, segment, v, 'amax', include_self=True)[segment]
    terms = torch.stack([v, torch.clamp(best - v, max=.3), (v >= best - 1e-6).float(), (v >= best - .03).float()], 1)
    base = table[feats].sum(1)
    given = torch.tensor([float(x) for x in args.terms.split(',')], device=dev)
    even = torch.from_numpy(-np.log(np.maximum(pos[:, 3], 1))).float().to(dev)
    usable = torch.from_numpy(pos[:, 3] >= 2).to(dev)
    held = torch.from_numpy(game % 7 == 0).to(dev)

    def gain(b, rows):
        z = base + terms @ b
        z = torch.where(same, z, torch.full_like(z, -1e9))
        top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z, 'amax', include_self=True)
        z = z - top[segment]
        norm = torch.zeros(n, device=dev).index_add_(0, segment, torch.exp(z))
        log_p = z[played] - torch.log(norm)
        rows = rows & usable
        return ((log_p - even)[rows].mean().item(), int(rows.sum()))

    def fit_free(rows):
        b = given.clone().requires_grad_(True)
        optimizer = torch.optim.Adam([b], lr=.1)
        weight = (rows & usable).float()
        for _ in range(250):
            optimizer.zero_grad()
            z = base + terms @ b
            z = torch.where(same, z, torch.full_like(z, -1e9))
            top = torch.full((n,), -1e9, device=dev).scatter_reduce(0, segment, z.detach(), 'amax', include_self=True)
            z = z - top[segment]
            norm = torch.zeros(n, device=dev).index_add_(0, segment, torch.exp(z))
            loss = -((z[played] - torch.log(norm)) * weight).sum() / weight.sum()
            loss.backward()
            optimizer.step()
        return b.detach()

    zero = torch.zeros(4, device=dev)
    print(f'{n} positions; held-out gain over even among indistinguishable moves, nats per move')
    print(f"  {'bot':22s}{'moves':>8s}{'table':>8s}{'+ terms':>9s}{'best scale':>12s}{'+ scaled':>10s}{'+ own terms':>13s}   own terms")
    for bot, _ in collections.Counter(name).most_common(12):
        mine = torch.from_numpy(name == bot).to(dev)
        test, fit = mine & held, mine & ~held
        if int((test & usable).sum()) < 200:
            continue
        scale = max(SCALES, key=lambda k: gain(given * k, fit)[0])
        own = fit_free(fit)
        g0, m = gain(zero, test)
        print(f"  {bot:22s}{m:8d}{g0:+8.3f}{gain(given, test)[0]:+9.3f}{scale:12.1f}{gain(given * scale, test)[0]:+10.3f}{gain(own, test)[0]:+13.3f}   "
              + ','.join(f'{x:.2f}' for x in own.tolist()))


if __name__ == '__main__':
    main()
