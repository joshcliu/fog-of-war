#!/usr/bin/env python3
"""Which of the boards in the belief is the true one? A score for how natural a candidate board looks, fitted
next to the belief's own weight (offline; decides whether such a score is worth building into the worker).

  python rerank_fit.py --train DUMP.bin [...] --test DUMP.bin [...] [--model linear|mlp] [--hidden 256]
                       [--epochs 12] [--device cuda:0] [--save OUT.pt]

The dumps come from belief_check with CHECK_DUMP: at every turn of a replayed game side the heaviest boards of
the belief, some drawn evenly from the rest, and the true board. A board's score is a * log(weight share) +
f(board); the fit maximises the true board's share after rescoring, softmax over the turn's boards, a drawn
board standing for all the boards it was drawn from. f sees the board from the player's side (own men, enemy
men the player sees, enemy men it does not see: only these differ between the boards of a turn), the ply and the
board's weight. "alpha" fits only the exponent a (per stage of the game): is the belief too flat or too sharp?
"linear" is one weight per unseen enemy man, square and stage of the game; "mlp" a small network over all men.

Report, on the test game sides and by size of the belief: the true board's mean log share before and after,
and how often it is among the 8, 32 and 128 best-scored boards (estimated from the dumped boards).
"""
import argparse
import math

import numpy as np
import torch

HEAD = np.dtype([('game', 'S16'), ('side', '<i4'), ('ply', '<i4'), ('boards', '<i4'), ('entries', '<i4'), ('truth_at', '<i4'),
                 ('truth_rank', '<i4'), ('top', '<i4'), ('sampled', '<i4'), ('seen', '<u8')])
ENTRY = np.dtype([('share', '<f4'), ('rank', '<i4'), ('board', 'u1', 64)])
CODES = 19          # empty; own pawn..king; seen enemy pawn..king; unseen enemy pawn..king
STAGES = 6


def load(paths):
    heads, entries = [], []
    for path in paths:
        raw = np.fromfile(path, dtype=np.uint8)
        at = 0
        while at + HEAD.itemsize <= len(raw):
            head = raw[at:at + HEAD.itemsize].view(HEAD)[0]
            at += HEAD.itemsize
            size = int(head['entries']) * ENTRY.itemsize
            if at + size > len(raw):
                break                                   # a file still being written
            heads.append(head)
            entries.append(raw[at:at + size].view(ENTRY))
            at += size
    heads = np.array(heads, dtype=HEAD)
    count = heads['entries'].astype(np.int64)
    entries = np.concatenate(entries)
    turn = np.repeat(np.arange(len(heads)), count)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    within = np.arange(len(entries)) - start[turn]
    # squares from the player's side: a black player's board is flipped and the colours swapped
    board = entries['board']
    white = heads['side'][turn] == 1
    squares = np.arange(64)
    flipped = board[:, squares ^ 56]
    flipped = np.where(flipped == 0, 0, np.where(flipped <= 6, flipped + 6, flipped - 6)).astype(np.uint8)
    board = np.where(white[:, None], board, flipped)
    seen_bits = ((heads['seen'][:, None] >> squares[None, :].astype(np.uint64)) & 1).astype(bool)
    seen_bits = np.where((heads['side'] == 1)[:, None], seen_bits, seen_bits[:, squares ^ 56])
    seen = seen_bits[turn]
    code = np.where((board > 6) & ~seen, board + 6, board).astype(np.uint8)        # unseen enemy men: 13..18
    # what one entry stands for: itself, or for a drawn board its share of the boards it was drawn from
    top, sampled, boards = heads['top'][turn], heads['sampled'][turn], heads['boards'][turn]
    drawn = (within >= top) & (within < top + sampled)
    factor = np.where(drawn, (boards - top) / np.maximum(sampled, 1), 1.)
    return dict(heads=heads, turn=turn, start=start, count=count, code=code,
                share=entries['share'].astype(np.float64), rank=entries['rank'].astype(np.int64), factor=factor,
                truth=np.where(heads['truth_at'] >= 0, start + heads['truth_at'], -1))


class Scorer(torch.nn.Module):
    def __init__(self, kind, hidden):
        super().__init__()
        self.kind = kind
        self.alpha = torch.nn.Parameter(torch.ones(1))
        if kind == 'alpha':
            self.by_stage = torch.nn.Parameter(torch.zeros(STAGES))      # the exponent may differ by stage of the game
        elif kind == 'linear':
            self.table = torch.nn.Parameter(torch.zeros(STAGES, 6 * 64))
        else:
            self.first = torch.nn.Linear(CODES * 64 + STAGES + 3, hidden)
            self.second = torch.nn.Linear(hidden, 64)
            self.last = torch.nn.Linear(64, 1)
            torch.nn.init.zeros_(self.last.weight)
            torch.nn.init.zeros_(self.last.bias)

    def forward(self, code, logshare, stage, ply, logboards):
        n = code.shape[0]
        if self.kind == 'alpha':
            return (self.alpha + self.by_stage[stage]) * logshare
        if self.kind == 'linear':
            hidden_men = code >= 13
            index = torch.where(hidden_men, (code - 13) * 64 + torch.arange(64, device=code.device)[None, :], torch.zeros_like(code))
            f = (self.table[stage][torch.arange(n, device=code.device)[:, None], index] * hidden_men).sum(1)
        else:
            x = torch.zeros(n, CODES * 64 + STAGES + 3, device=code.device)
            x.scatter_(1, code * 64 + torch.arange(64, device=code.device)[None, :], 1.)
            x[:, :64] = 0.                                   # empty squares carry nothing
            x[torch.arange(n, device=code.device), CODES * 64 + stage] = 1.
            x[:, -3] = logshare / 10.
            x[:, -2] = ply / 100.
            x[:, -1] = logboards / 10.
            f = self.last(torch.relu(self.second(torch.relu(self.first(x))))).squeeze(1)
        return self.alpha * logshare + f


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--train', nargs='+', required=True)
    parser.add_argument('--test', nargs='+', required=True)
    parser.add_argument('--model', default='mlp')
    parser.add_argument('--hidden', type=int, default=256)
    parser.add_argument('--epochs', type=int, default=12)
    parser.add_argument('--batch', type=int, default=384, help='turns per step')
    parser.add_argument('--lr', type=float, default=1e-3)
    parser.add_argument('--decay', type=float, default=1e-4)
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--save', default='')
    args = parser.parse_args()
    dev = torch.device(args.device)
    torch.manual_seed(1)

    def tensors(d):
        t = dict(code=torch.from_numpy(d['code']), logshare=torch.from_numpy(np.log(np.maximum(d['share'], 1e-30))).float(),
                 logfactor=torch.from_numpy(np.log(d['factor'])).float(), turn=torch.from_numpy(d['turn']),
                 ply=torch.from_numpy(d['heads']['ply'][d['turn']].astype(np.float32)),
                 logboards=torch.from_numpy(np.log(d['heads']['boards'][d['turn']].astype(np.float32))))
        t['stage'] = torch.clamp((t['ply'] / 16).long(), max=STAGES - 1)
        return t

    def scores(model, t, rows):
        return model(t['code'][rows].to(dev).long(), t['logshare'][rows].to(dev), t['stage'][rows].to(dev), t['ply'][rows].to(dev), t['logboards'][rows].to(dev))

    def turn_loss(model, d, t, turns):
        # the true board's log share among the boards of each of these turns
        rows = np.concatenate([np.arange(d['start'][k], d['start'][k] + d['count'][k]) for k in turns])
        local = torch.from_numpy(np.repeat(np.arange(len(turns)), d['count'][turns])).to(dev)
        s = scores(model, t, rows)
        z = s + t['logfactor'][rows].to(dev)
        top = torch.full((len(turns),), -1e30, device=dev).scatter_reduce(0, local, z, 'amax', include_self=True)
        norm = torch.zeros(len(turns), device=dev).index_add_(0, local, torch.exp(z - top[local]))
        offset = np.concatenate([[0], np.cumsum(d['count'][turns])[:-1]])
        truth = torch.from_numpy(offset + d['heads']['truth_at'][turns]).to(dev)
        return s[truth] - top - torch.log(norm), s, local, truth

    train, test = load(args.train), load(args.test)
    tt, te = tensors(train), tensors(test)
    usable = np.flatnonzero(train['heads']['truth_at'] >= 0)
    print(f"train: {len(train['heads'])} turns ({len(usable)} with the true board tracked), {len(train['turn'])} boards; "
          f"test: {len(test['heads'])} turns, {len(test['turn'])} boards")
    model = Scorer(args.model, args.hidden).to(dev)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.decay if args.model == 'mlp' else 0.)
    steps = args.epochs * math.ceil(len(usable) / args.batch)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimizer, max_lr=args.lr, total_steps=steps)

    def evaluate(model, d, t, label):
        model.eval()
        heads = d['heads']
        usable = np.flatnonzero(heads['truth_at'] >= 0)
        after, before, new_rank = np.zeros(len(heads)), np.zeros(len(heads)), np.full(len(heads), 1e9)
        with torch.no_grad():
            for a in range(0, len(usable), 512):
                turns = usable[a:a + 512]
                logp, s, local, truth = turn_loss(model, d, t, turns)
                after[turns] = logp.cpu().numpy()
                rows = np.concatenate([np.arange(d['start'][k], d['start'][k] + d['count'][k]) for k in turns])
                above = (s > s[truth][local]).double() * torch.exp(t['logfactor'][rows].to(dev)).double()
                new_rank[turns] = torch.zeros(len(turns), device=dev, dtype=torch.double).index_add_(0, local, above).cpu().numpy()
                share = torch.from_numpy(d['share'][rows] * d['factor'][rows]).to(dev)
                total = torch.zeros(len(turns), device=dev, dtype=torch.double).index_add_(0, local, share)
                before[turns] = np.log(d['share'][d['truth'][turns]]) - np.log(total.cpu().numpy())
        old_rank = np.where(heads['truth_at'] >= 0, heads['truth_rank'], 1e9)
        print(f'{label}: the true board among the best-scored boards, before -> after rescoring')
        print(f'  {"boards in the belief":22s} {"turns":>6s} {"tracked":>8s} {"log share":>20s} {"best 8":>16s} {"best 32":>16s} {"best 128":>16s}')
        for name, rows in (('up to 100', heads['boards'] <= 100), ('101 to 10k', (heads['boards'] > 100) & (heads['boards'] <= 10000)),
                           ('over 10k', heads['boards'] > 10000), ('all', np.ones(len(heads), dtype=bool))):
            if not rows.any():
                continue
            ok = rows & (heads['truth_at'] >= 0)
            line = f'  {name:22s} {rows.sum():6d} {ok.sum() / rows.sum():8.1%} {before[ok].mean():+9.3f} -> {after[ok].mean():+7.3f}'
            for k in (8, 32, 128):         # ranks past the dumped heaviest boards are too coarse to report
                line += f' {(old_rank[rows] < k).mean():7.1%} -> {(new_rank[rows] < k).mean():5.1%}'
            print(line)
        model.train()
        return after[heads['truth_at'] >= 0].mean() - before[heads['truth_at'] >= 0].mean()

    evaluate(model, test, te, 'test, before fitting (weight alone)')
    step = 0
    for epoch in range(args.epochs):
        order = np.random.default_rng(epoch).permutation(usable)
        total, batches = 0., 0
        for a in range(0, len(order), args.batch):
            turns = np.sort(order[a:a + args.batch])
            logp, _, _, _ = turn_loss(model, train, tt, turns)
            loss = -logp.mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            schedule.step()
            total += loss.item()
            batches += 1
            step += 1
        gain = evaluate(model, test, te, f'epoch {epoch + 1} (train loss {total / batches:.4f}, weight exponent {model.alpha.item():.3f}); test') \
            if epoch + 1 == args.epochs or (epoch + 1) % 4 == 0 else None
        if gain is None:
            print(f'epoch {epoch + 1}: train loss {total / batches:.4f}', flush=True)
        else:
            print(f'  gain in the true board\'s log share on the test sides: {gain:+.3f} nats', flush=True)
    if args.model == 'alpha':
        print('weight exponent by stage (16 plies each): ' + ' '.join(f'{model.alpha.item() + x:.3f}' for x in model.by_stage.tolist()))
    if args.save:
        torch.save(model.state_dict(), args.save)


if __name__ == '__main__':
    main()
