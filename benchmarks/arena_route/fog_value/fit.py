#!/usr/bin/env python3
"""How much better than the engine's leaf value can the result of a fog game be told from the board?

  python fit.py [--epochs N] [--hidden H]

Train: fog_value/own (our December games), groups (run and pair) split 85/15 by hash. Report on the held-out groups, on
the games against the board-told opponent (spar) and on the saved arena games. Loss: log loss of White's points, each
game counting the same. Every model is for the side to move and has no name, colour or intercept in it other than the
move itself.
"""
import argparse, json, sys, time, zlib
import numpy as np, torch
torch.set_num_threads(8); torch.manual_seed(1); np.random.seed(1)
a = argparse.ArgumentParser(); a.add_argument('--epochs', type=int, default=3); a.add_argument('--hidden', type=int, default=32)
a = a.parse_args()
D = '/mnt/md0/jcliu/fow-arena-route/fog_value/'
T = np.dtype([('game', '<i4'), ('ply', '<u2'), ('turn', 'u1'), ('castle', 'u1'), ('sf', '<f4'), ('board', 'i1', 64), ('vis', '<u8', 2), ('kat', '<u8', 2), ('att', '<u8', 2)])
FLIP = np.arange(64) ^ 56


def bits(x):
    return np.unpackbits(x[..., None].view('u1'), axis=-1, bitorder='little')


T0 = time.time()
def say(x): print('   %5.0f s %s' % (time.time() - T0, x), flush=True)


def load(name):
    r = np.fromfile(D + name + '.bin', dtype=T); say('read')
    full = len(r); r = r[np.random.rand(len(r)) < {'own': .3, 'spar': .3}.get(name, 1.)]
    g = {int(k): v for k, v in json.load(open(D + name + '.games.json')).items()}
    r = r[np.isin(r['game'], np.fromiter(g, int))]
    y = np.array([g[i][2] for i in r['game']], 'f4')
    grp = np.array([zlib.crc32(g[i][1].encode()) % 100 for i in r['game']])
    _, inv, cnt = np.unique(r['game'], return_inverse=True, return_counts=True)
    w = (1. / cnt[inv]).astype('f4')
    say('labels'); turn = r['turn'].astype(int); n = len(r)
    b = r['board'].copy(); black = turn == 0
    b[black] = -b[black][:, FLIP]                      # own men positive, own side at the bottom
    def mask(field, side_is_mover):
        s = np.where(black, 0, 1) if side_is_mover else np.where(black, 1, 0)
        m = bits(np.ascontiguousarray(r[field][np.arange(n), s]))
        m[black] = m[black][:, FLIP]
        return m
    vo, vt, ao, at = mask('vis', True), mask('vis', False), mask('att', True), mask('att', False)
    ko = mask('kat', True)                             # enemy men attacking the mover's king
    say('masks'); ys = np.where(black, 1 - y, y).astype("f4"); sf = np.where(black, -r['sf'], r['sf']).clip(-.9993, .9993)
    own, their = b > 0, b < 0
    lg = (2 * np.arctanh(sf.astype("f8"))).astype('f4')
    val = np.array([0, 1, 3, 3, 5, 9, 0]); mo = (val[np.abs(b)] * own).sum(1); mt = (val[np.abs(b)] * their).sum(1)
    stage = ((mo + mt) / 78.).astype('f4')
    F = {}
    F['tempo'] = np.ones(n, 'f4'); F['tempo_stage'] = stage
    F['lg_stage'] = lg * stage
    for k, p in enumerate('PNBRQ', 1): F['n' + p] = ((b == k).sum(1) - (b == -k).sum(1)).astype('f4')
    base = len(F)
    F['check_seen'] = ((ko & vo).sum(1) > 0).astype('f4'); F['check_unseen'] = ((ko.sum(1) > 0) & ((ko & vo).sum(1) == 0)).astype('f4')
    F['check_unseen_lg'] = F['check_unseen'] * lg; F['check_seen_lg'] = F['check_seen'] * lg
    F['vis'] = (vo.sum(1).astype('f4') - vt.sum(1)) / 10
    for k, p in enumerate('PNBRQK', 1):
        F['seen' + p] = ((vt * (b == k)).sum(1).astype('f4') - (vo * (b == -k)).sum(1))
        F['hang' + p] = ((at * (1 - ao) * (b == k)).sum(1).astype('f4') - (ao * (1 - at) * (b == -k)).sum(1))
    hid_att_o = ((at * (b == 0)).sum(1).astype('f4'))
    kr = np.zeros((64, 64), 'u1')
    for q in range(64):
        for d in range(64):
            if d != q and abs(q % 8 - d % 8) <= 1 and abs(q // 8 - d // 8) <= 1: kr[q, d] = 1
    ro, rt = kr[(b == 6).argmax(1)], kr[(b == -6).argmax(1)]
    F['ring_att'] = (ro * at).sum(1).astype('f4') - (rt * ao).sum(1)
    F['ring_esc'] = (ro * (1 - at) * ~own).sum(1).astype('f4') - (rt * (1 - ao) * ~their).sum(1)
    for key in ('vis', 'seenK', 'seenQ', 'ring_att', 'hangQ', 'hangR'): F[key + '_st'] = F[key] * stage
    say('terms'); X = np.stack([v.astype("f4") for v in F.values()], 1)
    # men as indices: [own/their][kind][square][seen by the other side] from the mover's seat
    idx = np.full((n, 32), 1536, 'i2')
    occ_r, occ_q = np.nonzero(b); pc = b[occ_r, occ_q].astype(int)
    seen = np.where(pc > 0, vt[occ_r, occ_q], vo[occ_r, occ_q]).astype(int)
    code = np.where(pc > 0, pc - 1, 5 - pc) * 64 + occ_q + 768 * seen
    start = np.searchsorted(occ_r, np.arange(n)); idx[occ_r, np.arange(len(occ_r)) - start[occ_r]] = code
    print(name, 'positions', n, 'games', len(cnt), 'points for the mover %.3f' % np.average(ys, weights=w), flush=True)
    return dict(y=torch.tensor(ys), w=torch.tensor(w), lg=torch.tensor(lg), X=torch.tensor(X), idx=torch.tensor(idx), grp=grp, game=r['game'].astype(int), names=list(F), base=base,
                lev=np.abs(sf), ply=r['ply'].astype(int), unseen=F['check_unseen'] > 0)


def other_seat(i):
    """The same men from the other side's seat."""
    i = i.long(); pad = i == 1536; seen = i >= 768; k = torch.where(seen, i - 768, i); kind, q = k // 64, k % 64
    return torch.where(pad, i, ((kind + 6) % 12) * 64 + (q ^ 56) + 768 * seen)


class Net(torch.nn.Module):
    def __init__(self, h, nx):
        super().__init__()
        self.emb = torch.nn.EmbeddingBag(1537, h, mode='sum', padding_idx=1536); torch.nn.init.normal_(self.emb.weight, std=.02)
        self.l1 = torch.nn.Linear(2 * h + nx, 32); self.l2 = torch.nn.Linear(32, 1); self.lin = torch.nn.Linear(nx, 1, bias=False); self.drop = torch.nn.Dropout(.1)
        self.psq = torch.nn.EmbeddingBag(1537, 1, mode='sum', padding_idx=1536)
        torch.nn.init.zeros_(self.lin.weight); torch.nn.init.zeros_(self.psq.weight); torch.nn.init.zeros_(self.l2.weight); torch.nn.init.zeros_(self.l2.bias)
        self.lg = torch.nn.Parameter(torch.tensor(1.)); self.h = h
    def forward(self, idx, X, lg):
        if self.use_psq or self.h: j = other_seat(idx); idx = idx.long()
        out = self.lg * lg + self.lin(X)[:, 0]
        if self.use_psq: out = out + self.psq(idx)[:, 0] - self.psq(j)[:, 0]
        if self.h: out = out + self.l2(self.drop(torch.relu(self.l1(torch.cat([torch.relu(self.emb(idx)), torch.relu(self.emb(j)), X], 1)))))[:, 0]
        return out


def logloss(z, y):
    return torch.nn.functional.binary_cross_entropy_with_logits(z, y, reduction='none')


own = load('own'); spar = load('spar'); arena = load('arena')
pick = np.random.rand(len(own['grp'])); tr = torch.tensor(np.nonzero((own['grp'] < 85) & (pick < 2))[0]); te = np.nonzero((own['grp'] >= 85) & (pick < 2))[0]
sets = {'own held out': (own, torch.tensor(te)), 'spar': (spar, torch.tensor(np.nonzero(np.random.rand(len(spar['y'])) < 2)[0])), 'arena': (arena, torch.arange(len(arena['y'])))}
std = own['X'][tr].std(0); std = torch.where(std < 1e-3, torch.ones_like(std), std)
P = {}


def predict(f, d, rows):
    with torch.no_grad(): return torch.cat([f(d, c) for c in rows.split(65536)])


def train(name, cols, h, psq, epochs, lr=3e-3):
    cols = torch.tensor(cols); m = Net(h, len(cols)); m.use_psq = psq; sd = std[cols]
    if not psq: m.psq.weight.requires_grad_(False)
    opt = torch.optim.AdamW([x for x in m.parameters() if x.requires_grad], lr=lr, weight_decay=1e-4)
    n = len(tr); bs = 8192; steps = epochs * n // bs; sched = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=steps + 2)
    t0 = time.time(); k = 0
    for e in range(epochs):
        perm = tr[torch.randperm(n)]
        for c in perm.split(bs):
            if k > steps: break
            m.train(); z = m(own['idx'][c], own['X'][c][:, cols] / sd, own['lg'][c]); w = own['w'][c]
            loss = (logloss(z, own['y'][c]) * w).sum() / w.sum(); opt.zero_grad(); loss.backward(); opt.step(); sched.step(); k += 1
    m.eval(); P[name] = lambda d, c, m=m: m(d['idx'][c], d['X'][c][:, cols] / sd, d['lg'][c])
    torch.save(dict(state=m.state_dict(), cols=cols, names=own['names'], std=std, h=h), D + 'model-' + name.replace(' ', '_') + '.pt')
    print(name, dict(zip([own['names'][i] for i in cols], [round(x, 3) for x in (m.lin.weight[0] / sd).tolist()])), 'fitted in %.0f s' % (time.time() - t0), 'engine weight %.3f' % m.lg.item(), flush=True)
    return m


P['raw'] = lambda d, c: d['lg'][c]
nx, base = len(own['names']), own['base']
train('engine rescaled', [own['names'].index('lg_stage')], 0, False, 1, 1e-2)
train('plain chess terms', list(range(base)), 0, False, 1, 1e-2)
m = train('fog terms', list(range(nx)), 0, False, 2, 1e-2)
train('fog terms and squares', list(range(nx)), 0, True, 2, 1e-2)
train('net', list(range(nx)), a.hidden, True, a.epochs)
for label, (d, rows) in sets.items():
    print('\n==', label)
    w = d['w'][rows].numpy(); y = d['y'][rows]; game = d['game'][rows.numpy()]; ref = None
    _, gi = np.unique(game, return_inverse=True); G = gi.max() + 1; rng = np.random.default_rng(3)
    draws = rng.integers(0, G, (400, G)); counts = np.stack([np.bincount(x, minlength=G) for x in draws])
    lev = d['lev'][rows.numpy()]; ply = d['ply'][rows.numpy()]; uns = d['unseen'][rows.numpy()]
    for name, f in P.items():
        L = logloss(predict(f, d, rows), y).numpy()
        pg = np.bincount(gi, L * w, minlength=G); wg = np.bincount(gi, w, minlength=G)
        line = f'{name:24} {pg.sum() / wg.sum():.4f}'
        if name == 'plain chess terms': refp = pg; refL = L
        elif name not in ('raw', 'engine rescaled'):
            dif = pg - refp; b = counts @ dif / (counts @ wg)
            line += f'  against plain chess terms {dif.sum() / wg.sum():+.4f} [{np.quantile(b, .025):+.4f}, {np.quantile(b, .975):+.4f}]'
            for tag, sel in (('level', lev < .3), ('ply<40', ply < 40), ('40-80', (ply >= 40) & (ply < 80)), ('80+', ply >= 80), ('unseen check', uns)):
                if sel.sum(): line += f' | {tag} {np.average(L[sel] - refL[sel], weights=w[sel]):+.4f}'
        print(line, flush=True)
