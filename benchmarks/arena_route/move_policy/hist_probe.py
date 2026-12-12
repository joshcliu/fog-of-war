#!/usr/bin/env python3
"""What would the mover's own last two moves add to the move table? (offline probe, nothing shipped)

  python hist_probe.py PREFIX TABLE.bin [--every 7] [--steps 300] [--l2 20] [--weights OUT.npy] [--apply IN.npy] [--bin OUT.bin]

PREFIX.pos / .cand / .meta.tsv are extract.cpp's rows and PREFIX.hist the categories from hist_extract.cpp.
The table stays as it is; one weight per history category is fitted on top of it on six games in seven
(bots capped as in train.py) and scored on the seventh: nats per move above an even spread among the moves
the other side could not tell apart, table alone and table plus history. --apply scores weights fitted
elsewhere (for example on arena games) on this set without fitting. --engine VALUES.f32 adds the worker's
engine terms to the base ("table" in the report is then table plus engine terms), to see what history adds
on the boards where the worker uses both. --every 0 fits on every game (the
weights to ship; the report is then on the fitted games) and --bin writes them as the worker reads them
(float32, policy::HISTORY entries). --l2 pulls entries with few moves behind them towards zero.
"""
import argparse
import collections
import math

import numpy as np
import torch

SLOTS = 11
NAMES = ('unrelated', 'takes back last move', 'same man, elsewhere', 'takes back move before last', 'that man, elsewhere')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('table')
    parser.add_argument('--every', type=int, default=7)
    parser.add_argument('--steps', type=int, default=300)
    parser.add_argument('--weights', default='')
    parser.add_argument('--apply', default='')
    parser.add_argument('--l2', type=float, default=20.)
    parser.add_argument('--bin', default='')
    parser.add_argument('--engine', default='', help='engine values (PREFIX.engine.f32 of engine_values.cpp): the base becomes table plus engine terms')
    parser.add_argument('--engine-terms', default='2.816,-7.948,0.032,0.358')
    args = parser.parse_args()
    pos = np.fromfile(args.prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    cand = np.fromfile(args.prefix + '.cand', dtype=np.int32).reshape(-1, SLOTS + 1)
    hist = np.fromfile(args.prefix + '.hist', dtype=np.int32)
    check = np.fromfile(args.prefix + '.hist.pos', dtype=np.int32).reshape(-1, 2)
    assert len(check) == len(pos) and (check == pos[:, :2]).all() and len(hist) == len(cand), 'history rows do not line up'
    table = np.fromfile(args.table, dtype=np.float32)
    meta = [line.rstrip('\n').split('\t') for line in open(args.prefix + '.meta.tsv')]
    game = np.array([int(meta[i][0]) for i in pos[:, 0]])
    ply = np.array([int(meta[i][1]) for i in pos[:, 0]])
    name = np.array([meta[i][2] for i in pos[:, 0]])
    count = pos[:, 1].astype(np.int64)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    held = game % args.every == 0 if args.every else np.zeros(len(pos), dtype=bool)
    per_bot = collections.Counter(name[~held])
    cap = per_bot.most_common(2)[1][1] if len(per_bot) > 1 else max(per_bot.values())
    weight = np.array([min(1., cap / per_bot[x]) if per_bot[x] else 0. for x in name]) * ~held

    base = torch.from_numpy(table.astype(np.float64))[torch.from_numpy(cand[:, :SLOTS].astype(np.int64))].sum(1)
    same = torch.from_numpy(cand[:, SLOTS].astype(bool))
    if args.engine:   # the worker's score on the heaviest boards: table plus the four engine terms
        v = torch.from_numpy(np.fromfile(args.engine, dtype=np.float32).astype(np.float64))
        assert len(v) == len(cand), (len(v), len(cand))
        seg = torch.from_numpy(np.repeat(np.arange(len(pos)), count))
        best = torch.full((len(pos),), -2., dtype=torch.float64).scatter_reduce(0, seg, v, 'amax', include_self=True)[seg]
        b = [float(x) for x in args.engine_terms.split(',')]
        base = base + b[0] * v + b[1] * torch.clamp(best - v, max=.3) + b[2] * (v >= best - 1e-6).double() + b[3] * (v >= best - .03).double()
        print(f'base: table plus engine terms {b}')
    h = torch.from_numpy(hist.astype(np.int64))
    segment = torch.from_numpy(np.repeat(np.arange(len(pos)), count))
    played = torch.from_numpy(start + pos[:, 2])
    n, size = len(pos), int(hist.max()) + 1
    fit_weight = torch.from_numpy(weight)
    denominator = fit_weight.sum()

    def log_prob(z, mask=None):
        if mask is not None:
            z = torch.where(mask, z, torch.full_like(z, -1e9))
        top = torch.full((n,), -1e9, dtype=z.dtype).scatter_reduce(0, segment, z, 'amax', include_self=True)
        z = z - top[segment]
        norm = torch.zeros(n, dtype=z.dtype).index_add_(0, segment, torch.exp(z))
        return z[played] - torch.log(norm)

    w = torch.zeros(size, dtype=torch.float64)
    if args.apply:
        loaded = torch.from_numpy(np.load(args.apply))
        w[:min(size, len(loaded))] = loaded[:size]
    else:
        optimizer = torch.optim.Adam([w], lr=.1)
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, args.steps, eta_min=.003)
        row_weight = (fit_weight / denominator)[segment]
        for step in range(args.steps):
            z = base + w[h]
            top = torch.full((n,), -1e9, dtype=z.dtype).scatter_reduce(0, segment, z, 'amax', include_self=True)
            z = z - top[segment]
            e = torch.exp(z)
            norm = torch.zeros(n, dtype=z.dtype).index_add_(0, segment, e)
            residual = e / norm[segment]
            nll = -((z[played] - torch.log(norm)) * fit_weight).sum() / denominator
            residual[played] -= 1.
            residual *= row_weight
            grad = torch.zeros(size, dtype=z.dtype).index_add_(0, h, residual) + args.l2 * w / denominator
            grad[0] = 0.
            w.grad = grad
            optimizer.step()
            schedule.step()
            if step % 50 == 0 or step == args.steps - 1:
                print(f'  step {step:4d}  fit loss {nll.item():.4f}', flush=True)
        if args.weights:
            np.save(args.weights, w.numpy())
    if args.bin:
        out = np.zeros(361, dtype=np.float32)
        out[:size] = w.numpy()[:361]
        out[0] = 0.
        out.tofile(args.bin)
        print(f'wrote {args.bin}: {len(out)} weights, largest magnitude {np.abs(out).max():.2f}')
    if not held.any():
        held = np.ones(len(pos), dtype=bool)
        print('no games held out: the report below is on the fitted games themselves')
    plain = log_prob(base, same).numpy()
    with_history = log_prob(base + w[h], same).numpy()
    plain_all = log_prob(base).numpy()
    history_all = log_prob(base + w[h]).numpy()
    even_same = -np.log(np.maximum(pos[:, 3], 1))
    even_all = -np.log(count)
    own_move = ply // 2 + 1

    def report(label, rows):
        rows = rows & (pos[:, 3] >= 2)
        if rows.sum() < 50:
            return
        a, b = (plain - even_same)[rows].mean(), (with_history - even_same)[rows].mean()
        c, d = (plain_all - even_all)[rows].mean(), (history_all - even_all)[rows].mean()
        print(f'  {label:30s} n={rows.sum():7d}  among indistinguishable: table {a:+.3f}  with history {b:+.3f} ({b - a:+.3f})'
              f'   over all legal: {c:+.3f} -> {d:+.3f} ({d - c:+.3f})')

    print(f'{size} weights' + (' (rows: relation; columns: pawn knight bishop rook queen king), not in a shuffle / in a shuffle:' if size <= 61 else ''))
    for shuffle in (0, 1) if size <= 61 else ():
        for relation in range(5):
            cells = [w[1 + piece + 6 * (relation + 5 * shuffle)].item() if 1 + piece + 6 * (relation + 5 * shuffle) < size else 0. for piece in range(6)]
            print(f'  {"shuffle " if shuffle else "        "}{NAMES[relation]:28s}' + ' '.join(f'{x:+6.2f}' for x in cells))
    print('held-out games, positions with at least two moves the other side could not tell apart:')
    report('all', held)
    for low, high in ((1, 5), (6, 10), (11, 20), (21, 40), (41, 999)):
        report(f"mover's move {low}-{high}", held & (own_move >= low) & (own_move <= high))
    for bot, _ in collections.Counter(name[held]).most_common(12):
        report(bot, held & (name == bot))
    if size > 61:
        return
    # How often the played move falls in each relation, held-out games.
    relation = (np.maximum(hist[start + pos[:, 2]], 1) - 1) // 6 % 5
    shares = collections.Counter(relation[held & (own_move >= 3)])
    total = sum(shares.values())
    print('played move by relation (mover\'s move 3 on, held-out): ' + ', '.join(f'{NAMES[k]} {shares[k] / total:.1%}' for k in range(5)))


if __name__ == '__main__':
    main()
