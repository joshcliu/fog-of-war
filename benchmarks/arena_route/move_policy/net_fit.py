#!/usr/bin/env python3
"""Does a network predict opponent moves better than the table and the engine terms?

  python net_fit.py PREFIX TABLE.bin [--arch attn|mlp] [--base engine|table|none] [--epochs 12] [--save OUT.pt]

PREFIX.pos / .cand / .meta.tsv are extract.cpp's rows, PREFIX.engine.f32 engine_values.cpp's values and
PREFIX.net.board / .net.move net_extract.cpp's inputs (the board from the mover's side with what each side sees
of it, and the from and to square of every legal move). The network gives every from-to pair a score; a move's
score is added to the base (the frozen table, or the table and its four engine terms, or nothing), and the
whole is fitted by the probability of the move played among the legal moves.

Games are split by number: every seventh is the test (table-all.bin was fitted without them), the next of
every seven chooses the epoch, the rest are fitted (bots capped as in train.py). Reported, as everywhere in
this folder: nats per move above an even spread among the moves the other side could not tell apart.

  attn  a small transformer over the 64 squares (what a network can reach)
  mlp   one sum of per-square rows and two layers (what the worker could afford on every board)

--history K marks the from and to squares of the K moves before this one (both sides' moves, newest first; read
from PREFIX.tsv, whose lines follow each game in order). --dropout for the transformer.
"""
import argparse
import collections
import math
import time

import numpy as np
import torch
import torch.nn as nn

SLOTS = 11
CODES = 26
STAGES = 6


class Attn(nn.Module):
    def __init__(self, d, layers, heads, dh, marks, dropout):
        super().__init__()
        self.piece = nn.Embedding(CODES, d)
        self.square = nn.Parameter(torch.randn(64, d) * .02)
        self.mark = nn.Parameter(torch.zeros(marks, d))
        self.context = nn.Linear(4 + STAGES + 1, d)
        layer = nn.TransformerEncoderLayer(d, heads, 2 * d, dropout=dropout, activation='gelu', batch_first=True, norm_first=True)
        self.body = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(d)
        self.q = nn.Linear(d, dh)
        self.k = nn.Linear(d, dh)
        self.dh = dh

    def forward(self, codes, marks, context):
        x = self.piece(codes) + self.square + marks @ self.mark + self.context(context)[:, None, :]
        x = self.norm(self.body(x))
        return (self.q(x) @ self.k(x).transpose(1, 2) / math.sqrt(self.dh)).flatten(1)


class Mlp(nn.Module):
    def __init__(self, hidden, rank, marks):
        super().__init__()
        self.first = nn.Embedding(CODES * 64 + marks * 64, hidden)        # one row per (square, code) and per marked square
        self.context = nn.Linear(4 + STAGES + 1, hidden)
        self.second = nn.Linear(hidden, hidden // 2)
        self.out = nn.Linear(hidden // 2, 2 * 64 * rank)
        self.rank = rank
        self.register_buffer('offset', torch.arange(64) * CODES)

    def forward(self, codes, marks, context):
        x = self.first(codes + self.offset).sum(1) + marks.flatten(1) @ self.first.weight[CODES * 64:] + self.context(context)
        x = torch.relu(self.second(torch.relu(x)))
        y = self.out(x).view(-1, 2, 64, self.rank)
        return (y[:, 0] @ y[:, 1].transpose(1, 2) / math.sqrt(self.rank)).flatten(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('prefix')
    parser.add_argument('table')
    parser.add_argument('--arch', default='attn')
    parser.add_argument('--base', default='engine')
    parser.add_argument('--epochs', type=int, default=12)
    parser.add_argument('--batch', type=int, default=1024)
    parser.add_argument('--lr', type=float, default=1e-3)
    parser.add_argument('--decay', type=float, default=.05)
    parser.add_argument('--width', type=int, default=160)
    parser.add_argument('--layers', type=int, default=5)
    parser.add_argument('--hidden', type=int, default=1024)
    parser.add_argument('--rank', type=int, default=24)
    parser.add_argument('--every', type=int, default=7)
    parser.add_argument('--history', type=int, default=0)
    parser.add_argument('--dropout', type=float, default=0.)
    parser.add_argument('--blind', action='store_true', help='hide which men and squares each side sees')
    parser.add_argument('--limit', type=int, default=0, help='use only the first positions (a quick try)')
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--save', default='')
    args = parser.parse_args()
    dev = torch.device(args.device)
    torch.manual_seed(1)

    pos = np.fromfile(args.prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    if args.limit:
        pos = pos[:args.limit]
    n = len(pos)
    count = pos[:, 1].astype(np.int64)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    total = int(count.sum())
    cand = np.memmap(args.prefix + '.cand', dtype=np.int32, mode='r').reshape(-1, SLOTS + 1)[:total]
    board = np.fromfile(args.prefix + '.net.board', dtype=np.uint8).reshape(-1, 72)[:n]
    move = np.fromfile(args.prefix + '.net.move', dtype=np.uint8).reshape(-1, 3)[:total]
    assert len(board) == n and len(move) == total, (len(board), n, len(move), total)
    meta = [line.rstrip('\n').split('\t') for line in open(args.prefix + '.meta.tsv')]
    game = np.array([int(meta[i][0]) for i in pos[:, 0]])
    ply = np.array([int(meta[i][1]) for i in pos[:, 0]])
    name = np.array([meta[i][2] for i in pos[:, 0]])
    test = game % args.every == 0
    valid = game % args.every == 1
    fitted = ~test & ~valid
    per_bot = collections.Counter(name[fitted])
    cap = per_bot.most_common(2)[1][1]
    weight = np.array([min(1., cap / per_bot[x]) if per_bot[x] else 0. for x in name]) * fitted

    table = torch.from_numpy(np.fromfile(args.table, dtype=np.float32)).to(dev)
    table_sum = torch.zeros(total, device=dev)
    same = torch.zeros(total, dtype=torch.bool, device=dev)
    for a in range(0, total, 4_000_000):
        piece = torch.from_numpy(np.ascontiguousarray(cand[a:a + 4_000_000])).to(dev)
        table_sum[a:a + 4_000_000] = table[piece[:, :SLOTS].long()].sum(1)
        same[a:a + 4_000_000] = piece[:, SLOTS] != 0
    del cand
    segment_all = torch.from_numpy(np.repeat(np.arange(n), count)).to(dev)
    played_all = torch.from_numpy(start + pos[:, 2]).to(dev)

    def spread(z, segment, rows):                  # log of the sum of exp(z) in each position
        top = torch.full((rows,), -1e9, device=dev).scatter_reduce(0, segment, z, 'amax', include_self=True)
        return top + torch.log(torch.zeros(rows, device=dev).index_add_(0, segment, torch.exp(z - top[segment])))

    base = torch.zeros(total, device=dev)
    if args.base in ('table', 'engine'):
        base += table_sum
    if args.base == 'engine':
        v = torch.from_numpy(np.fromfile(args.prefix + '.engine.f32', dtype=np.float32)[:total]).to(dev)
        best = torch.full((n,), -2., device=dev).scatter_reduce(0, segment_all, v, 'amax', include_self=True)[segment_all]
        x = torch.stack([v, torch.clamp(best - v, max=.3), (v >= best - 1e-6).float(), (v >= best - .03).float()], 1)
        b = torch.zeros(4, device=dev, requires_grad=True)
        row_weight = torch.from_numpy(weight / weight.sum()).float().to(dev)
        optimizer = torch.optim.Adam([b], lr=.1)
        for _ in range(300):
            optimizer.zero_grad()
            z = table_sum + x @ b
            loss = -((z[played_all] - spread(z, segment_all, n)) * row_weight).sum()
            loss.backward()
            optimizer.step()
        b = b.detach()
        print('engine terms on the frozen table: ' + ' '.join(f'{t:+.3f}' for t in b.tolist()))
        base += x @ b
        del x, v, best

    even_same = torch.from_numpy(-np.log(np.maximum(pos[:, 3], 1))).float().to(dev)

    codes = torch.from_numpy(board[:, :64].copy()).to(dev)
    if args.blind:
        codes = torch.where(codes == 19, torch.zeros_like(codes), codes)
        codes = torch.where(codes >= 20, codes - 19, codes)
        codes = torch.where((codes >= 13) & (codes <= 18), codes - 6, codes)
    extra = torch.from_numpy(board[:, 64:67].copy()).to(dev)
    marks_n = 2 + 2 * args.history
    if args.history:
        # The moves before each position, from the game's lines; squares turned to the mover's side like the board.
        lines = [line.split('\t') for line in open(args.prefix + '.tsv')]
        def square(text):
            return (ord(text[1]) - 49) * 8 + ord(text[0]) - 97
        line_from = np.array([square(x[1][:2]) for x in lines], dtype=np.int64)
        line_to = np.array([square(x[1][2:4]) for x in lines], dtype=np.int64)
        line_game = np.array([int(m[0]) for m in meta])
        line_ply = np.array([int(m[1]) for m in meta])
        at = pos[:, 0].astype(np.int64)
        flip = np.array([0 if lines[i][0].split(' ')[1] == 'w' else 56 for i in at])
        got = move[start + pos[:, 2]]
        assert (got[:, 0] == (line_from[at] ^ flip)).all() and (got[:, 1] == (line_to[at] ^ flip)).all(), 'square numbering'
        past = np.full((n, 2 * args.history), 255, dtype=np.uint8)
        for k in range(1, args.history + 1):
            before = at - k
            ok = (before >= 0) & (line_game[np.maximum(before, 0)] == line_game[at]) & (line_ply[np.maximum(before, 0)] == line_ply[at] - k)
            past[ok, 2 * k - 2] = (line_from[before[ok]] ^ flip[ok])
            past[ok, 2 * k - 1] = (line_to[before[ok]] ^ flip[ok])
        print(f'history: {args.history} moves back; positions with the move before known {float((past[:, 0] < 64).mean()):.1%}')
        extra_marks = torch.from_numpy(past).to(dev)
        del lines
    stage = torch.from_numpy(np.minimum(ply // 16, STAGES - 1)).to(dev)
    ply_t = torch.from_numpy(np.minimum(ply, 200) / 100.).float().to(dev)
    flat = (torch.from_numpy(move[:, 0].astype(np.int64)) * 64 + torch.from_numpy(move[:, 1].astype(np.int64))).to(dev)
    promo = torch.from_numpy(move[:, 2].astype(np.int64)).to(dev)
    start_t = torch.from_numpy(start).to(dev)
    count_t = torch.from_numpy(count).to(dev)
    played_in = torch.from_numpy(pos[:, 2].astype(np.int64)).to(dev)
    weight_t = torch.from_numpy(weight).float().to(dev)

    net = (Attn(args.width, args.layers, 4, 64, marks_n, args.dropout) if args.arch == 'attn' else Mlp(args.hidden, args.rank, marks_n)).to(dev)
    promo_bias = nn.Parameter(torch.zeros(5, device=dev))
    params = list(net.parameters()) + [promo_bias]
    print(f'{args.arch}: {sum(p.numel() for p in net.parameters()):,} weights; base {args.base}; '
          f'{int(fitted.sum())} positions fitted, {int(valid.sum())} to choose the epoch, {int(test.sum())} test')

    def scores(rows):                               # rows: positions (tensor). Returns z per legal move, segment, played index
        c = count_t[rows]
        segment = torch.repeat_interleave(torch.arange(len(rows), device=dev), c)
        first = torch.cumsum(c, 0) - c
        moves = start_t[rows][segment] + torch.arange(int(c.sum()), device=dev) - first[segment]
        e = extra[rows].long()
        marks = torch.zeros(len(rows), 64, marks_n, device=dev)
        for k in range(2):
            have = e[:, k] < 64
            marks[have.nonzero()[:, 0], e[have, k], k] = 1.
        if args.history:
            h = extra_marks[rows].long()
            for k in range(2 * args.history):
                have = h[:, k] < 64
                marks[have.nonzero()[:, 0], h[have, k], 2 + k] = 1.
        context = torch.cat([torch.stack([(e[:, 2] >> k) & 1 for k in range(4)], 1).float(),
                             nn.functional.one_hot(stage[rows], STAGES).float(), ply_t[rows, None]], 1)
        with torch.autocast('cuda', dtype=torch.bfloat16, enabled=dev.type == 'cuda'):
            logits = net(codes[rows].long(), marks, context)
        z = base[moves] + logits.float()[segment, flat[moves]] + promo_bias[promo[moves]]
        return z, segment, first + played_in[rows], moves

    def measure(mask):
        rows_all = torch.from_numpy(np.nonzero(mask)[0]).to(dev)
        out = torch.zeros(n, device=dev)
        net.eval()
        with torch.no_grad():
            for a in range(0, len(rows_all), 4096):
                rows = rows_all[a:a + 4096]
                z, segment, played, moves = scores(rows)
                z = torch.where(same[moves], z, torch.full_like(z, -1e9))
                out[rows] = z[played] - spread(z, segment, len(rows)) - even_same[rows]
        net.train()
        return out.cpu().numpy()

    def mean(values, mask):
        mask = mask & (pos[:, 3] >= 2)
        return float(values[mask].mean())

    with torch.no_grad():
        z0 = torch.where(same, base, torch.full_like(base, -1e9))
        plain = (z0[played_all] - spread(z0, segment_all, n) - even_same).cpu().numpy()
        zt = torch.where(same, table_sum, torch.full_like(base, -1e9))
        plain_table = (zt[played_all] - spread(zt, segment_all, n) - even_same).cpu().numpy()
    print(f'table alone: valid {mean(plain_table, valid):+.3f} test {mean(plain_table, test):+.3f};  base: valid {mean(plain, valid):+.3f} test {mean(plain, test):+.3f}')

    train_rows = torch.from_numpy(np.nonzero(fitted & (weight > 0))[0]).to(dev)
    steps = args.epochs * math.ceil(len(train_rows) / args.batch)
    optimizer = torch.optim.AdamW(params, lr=args.lr, weight_decay=args.decay)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, args.lr, total_steps=steps, pct_start=.05)
    best_valid, best_state, best_epoch = -1e9, None, 0
    began = time.time()
    for epoch in range(1, args.epochs + 1):
        order = train_rows[torch.randperm(len(train_rows), device=dev)]
        total_loss = total_weight = 0.
        for a in range(0, len(order), args.batch):
            rows = order[a:a + args.batch]
            z, segment, played, _ = scores(rows)
            w = weight_t[rows]
            loss = -((z[played] - spread(z, segment, len(rows))) * w).sum() / w.sum()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(params, 1.)
            optimizer.step()
            schedule.step()
            total_loss += float(loss) * float(w.sum())
            total_weight += float(w.sum())
        got = measure(valid | test)
        v, t = mean(got, valid), mean(got, test)
        print(f'epoch {epoch:2d}  fit loss {total_loss / total_weight:.4f}  valid {v:+.4f}  test {t:+.4f}  ({time.time() - began:.0f} s)', flush=True)
        if v > best_valid:
            best_valid, best_epoch = v, epoch
            best_state = {k: x.detach().clone() for k, x in net.state_dict().items()}, promo_bias.detach().clone()
    net.load_state_dict(best_state[0])
    with torch.no_grad():
        promo_bias.copy_(best_state[1])
    got = measure(test)
    print(f'chosen epoch {best_epoch}')
    own_move = ply // 2 + 1
    parts = [('all', test)]
    for low, high in ((1, 10), (11, 20), (21, 40), (41, 999)):
        parts.append((f'move {low}-{high}', test & (own_move >= low) & (own_move <= high)))
    for bot, _ in collections.Counter(name[test]).most_common(10):
        parts.append((bot, test & (name == bot)))
    print(f'{"test games":24s}{"table":>10s}{"base":>10s}{"with net":>10s}')
    for label, mask in parts:
        print(f'{label[:23]:24s}{mean(plain_table, mask):+10.3f}{mean(plain, mask):+10.3f}{mean(got, mask):+10.3f}   n={int((mask & (pos[:, 3] >= 2)).sum())}')
    if args.save:
        torch.save(dict(arch=args.arch, args=vars(args), net=best_state[0], promo=best_state[1].cpu()), args.save)


if __name__ == '__main__':
    main()
