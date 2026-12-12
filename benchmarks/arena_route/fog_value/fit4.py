#!/usr/bin/env python3
"""Do the learned leaf values rc18 plays with still tell the results of the newest builds' own games, and does a refit tell
them better? (fog_value/recent: games of rc17 and rc18 of 2026-12-11.) Five folds over run and pair; arena games are not
fitted on here. Nothing is written but the log and weights4.json."""
import argparse, json, sys, time, zlib
import numpy as np, torch
torch.set_num_threads(8); torch.manual_seed(1); np.random.seed(1)
D = '/mnt/md0/jcliu/fow-arena-route/fog_value/'
T = np.dtype([('game', '<i4'), ('ply', '<u2'), ('turn', 'u1'), ('castle', 'u1'), ('sf', '<f4'), ('board', 'i1', 64), ('vis', '<u8', 2), ('kat', '<u8', 2), ('att', '<u8', 2)])
FLIP = np.arange(64) ^ 56


def bits(x):
    return np.unpackbits(x[..., None].view('u1'), axis=-1, bitorder='little')


T0 = time.time()
def say(x): print('   %5.0f s %s' % (time.time() - T0, x), flush=True)


def load(name):
    r = np.fromfile(D + name + '.bin', dtype=T); say('read')
    full = len(r); r = r[np.random.rand(len(r)) < FRAC.get(name, 1.)]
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
    kr = np.zeros((64, 64), 'u1')
    for q in range(64):
        for d in range(64):
            if d != q and abs(q % 8 - d % 8) <= 1 and abs(q // 8 - d // 8) <= 1: kr[q, d] = 1
    ro, rt = kr[(b == 6).argmax(1)], kr[(b == -6).argmax(1)]
    F['ring_att'] = (ro * at).sum(1).astype('f4') - (rt * ao).sum(1)
    F['ring_esc'] = (ro * (1 - at) * ~own).sum(1).astype('f4') - (rt * (1 - ao) * ~their).sum(1)
    for key in ('vis', 'seenK', 'seenQ', 'ring_att', 'hangQ', 'hangR'): F[key + '_st'] = F[key] * stage
    # more terms
    P, p = (b == 1), (b == -1)
    G = b.reshape(n, 8, 8)
    def passed(g):
        """Per square: 1 where a pawn of +1 (moving up the ranks) meets no -1 pawn ahead on its file or the next ones."""
        out = np.zeros((n, 8, 8), 'u1'); block = np.zeros((n, 8), bool)
        for r in range(7, -1, -1):
            out[:, r] = (g[:, r] == 1) & ~block
            e = g[:, r] == -1; wide = e.copy(); wide[:, 1:] |= e[:, :-1]; wide[:, :-1] |= e[:, 1:]; block |= wide
        return out
    po = passed(G).reshape(n, 64); pt = passed(-G[:, ::-1])[:, ::-1].reshape(n, 64)
    rank = np.arange(64) // 8; adv = np.clip(rank - 2, 0, 5) ** 2 / 10.; advt = np.clip(5 - rank, 0, 5) ** 2 / 10.
    F['pass_seen'] = (po * vt * adv).sum(1) - (pt * vo * advt).sum(1); F['pass_unseen'] = (po * (1 - vt) * adv).sum(1) - (pt * (1 - vo) * advt).sum(1)
    F['pass_seen_st'] = F['pass_seen'] * stage; F['pass_unseen_st'] = F['pass_unseen'] * stage
    def lines(sgn, vis):
        k = (b == 6 * sgn).argmax(1); r, f = k // 8, k % 8; ar = np.arange(n); tot, dark = np.zeros(n), np.zeros(n)
        for dr, df in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            live = np.ones(n, bool)
            for s in range(1, 8):
                rr, ff = r + dr * s, f + df * s; live &= (rr >= 0) & (rr < 8) & (ff >= 0) & (ff < 8)
                q = np.where(live, rr * 8 + ff, 0); live &= b[ar, q] == 0
                tot += live; dark += live & (vis[ar, q] == 0)
        return tot, dark
    lo, do = lines(1, vo); lt, dt = lines(-1, vt)
    qo, qt = (b == 5).any(1), (b == -5).any(1)
    F['lines'] = lo * qt - lt * qo; F['dark'] = do * qt - dt * qo; F['lines_noq'] = lo * ~qt - lt * ~qo
    kro, krt = (b == 6).argmax(1) // 8, 7 - (b == -6).argmax(1) // 8
    F['king_up'] = (kro - krt).astype('f4'); F['king_up_st'] = F['king_up'] * stage
    for k, c in enumerate('PNBRQ', 1):
        F['loose' + c] = (((b == k) & (ao == 0) & (at == 0)).sum(1).astype('f4') - ((b == -k) & (at == 0) & (ao == 0)).sum(1))
        F['n' + c + '_st'] = F['n' + c] * stage
    F['hang_unseen'] = (val[np.abs(b)] * (at * (1 - ao) * own)).sum(1) * 0.
    F['bpair'] = ((b == 3).sum(1) >= 2).astype('f4') - ((b == -3).sum(1) >= 2)
    F['lg_abs'] = lg * np.abs(lg); F['lg2'] = np.clip(lg, -2, 2); F['lg2_stage'] = F['lg2'] * stage; F['vis_lg'] = lg * (vo.sum(1) + vt.sum(1).astype('f4')) / 60
    X = np.stack([v.astype("f4") for v in F.values()], 1); say('terms')
    return dict(y=ys.astype('f8'), w=w.astype('f8'), lg=lg, X=X, names=list(F), grp=grp, game=r['game'].astype(int), ply=r['ply'].astype(int), lev=np.abs(sf), unseen=F['check_unseen'] > 0)


def design(d, names): return np.column_stack([d['lg']] + [d['X'][:, d['names'].index(k)] for k in names]).astype('f8')


def newton(X, y, w, ridge=2.):
    s = X.std(0); s[s < 1e-9] = 1.; Z = X / s; b = np.zeros(Z.shape[1])
    for _ in range(25):
        p = 1 / (1 + np.exp(-np.clip(Z @ b, -40, 40))); g = Z.T @ (w * (p - y)) + ridge * b; H = (Z * (w * p * (1 - p))[:, None]).T @ Z + ridge * np.eye(len(b))
        d = np.linalg.solve(H, g); b -= d
        if abs(d).max() < 1e-7: break
    return b / s


def loss(X, b, y):
    z = X @ b
    return np.logaddexp(0, z) - y * z


def report(label, d, rows, models, ref):
    w = d['w'][rows]; y = d['y'][rows]; _, gi = np.unique(d['game'][rows], return_inverse=True); G = gi.max() + 1
    rng = np.random.default_rng(3); counts = np.stack([np.bincount(rng.integers(0, G, G), minlength=G) for _ in range(300)]); wg = np.bincount(gi, w, minlength=G)
    L = {k: loss(design(d, names)[rows], b, y) for k, (names, b) in models.items()}; R = np.bincount(gi, L[ref] * w, minlength=G); out = []
    for k in models:
        pg = np.bincount(gi, L[k] * w, minlength=G); dif = pg - R; q = counts @ dif / (counts @ wg)
        out.append(f"   {k:34} {pg.sum() / wg.sum():.4f}  against {ref}: {dif.sum() / wg.sum():+.4f} [{np.quantile(q, .025):+.4f}, {np.quantile(q, .975):+.4f}]")
    print('== ' + label); print('\n'.join(out), flush=True)


FRAC = {'own': .25, 'spar': .25}
own = load('own'); spar = load('spar'); rec = load('recent'); arena = load('arena')
NAMES = ['tempo', 'tempo_stage', 'lg2', 'lg2_stage', 'vis_lg'] + ['n' + c for c in 'PNBRQ'] + ['n' + c + '_st' for c in 'PNBRQ'] + ['check_seen', 'check_unseen', 'check_unseen_lg', 'check_seen_lg', 'vis', 'vis_st'] + ['seen' + c for c in 'PNBRQK'] + ['seenK_st', 'seenQ_st'] + ['hang' + c for c in 'PNBRQ'] + ['hangQ_st', 'hangR_st', 'ring_att', 'ring_att_st']
ships = json.load(open(D + 'weights.json')); assert ships['names'] == ['lg'] + NAMES
Xr, Xo, Xs, Xa = (design(d, NAMES) for d in (rec, own, spar, arena)); fold = rec['grp'] % 5
so, ss = own['w'].sum(), spar['w'].sum(); print('games', int(so), int(ss), int(rec['w'].sum()), int(arena['w'].sum()))
def cv(k):
    """Refit with the recent games counting k times, on top of the older ones; each recent game is told by a fit that has not seen its fold."""
    z = np.zeros(len(rec['y'])); B = []
    for f in range(5):
        m = fold != f
        if k is None: b = newton(Xr[m], rec['y'][m], rec['w'][m], 5.)
        else: b = newton(np.vstack([Xo, Xs, Xr[m]]), np.concatenate([own['y'], spar['y'], rec['y'][m]]), np.concatenate([own['w'], spar['w'], k * rec['w'][m]]))
        z[~m] = Xr[~m] @ b; B.append(b)
    return z, np.mean(B, 0)
Z = {'engine': rec['lg'].astype('f8'), 'rc17 form': Xr @ np.array(ships['plain']), 'rc18 form': Xr @ np.array(ships['fog'])}; A = {'engine': arena['lg'].astype('f8'), 'rc18 form (saw these)': Xa @ np.array(ships['fog'])}; B = {}
for name, k in (('older games only', 0.), ('older and recent', 1.), ('recent x5', 5.), ('recent x20', 20.), ('recent only', None)):
    Z[name], B[name] = cv(k); A[name] = Xa @ B[name]
def table(label, d, Z, ref, rows):
    w, y = d['w'][rows], d['y'][rows]; _, gi = np.unique(d['game'][rows], return_inverse=True); G = gi.max() + 1; rng = np.random.default_rng(3); C = np.stack([np.bincount(rng.integers(0, G, G), minlength=G) for _ in range(300)]); wg = np.bincount(gi, w, minlength=G)
    L = {k: np.logaddexp(0, z[rows]) - y * z[rows] for k, z in Z.items()}; R = np.bincount(gi, L[ref] * w, minlength=G); print('== ' + label, 'games', G)
    for k in L:
        pg = np.bincount(gi, L[k] * w, minlength=G); q = C @ (pg - R) / (C @ wg); print(f'   {k:24} {pg.sum() / wg.sum():.4f}  against {ref}: {(pg - R).sum() / wg.sum():+.4f} [{np.quantile(q, .025):+.4f}, {np.quantile(q, .975):+.4f}]')
    sys.stdout.flush()
allr = np.arange(len(rec['y'])); table('recent games', rec, Z, 'rc18 form', allr)
G = {int(k): v for k, v in json.load(open(D + 'recent.games.json')).items()}; src = np.array([G[i][0] for i in rec['game']])
for tag, sel in (('against the board-told opponent', np.char.startswith(src, 'cross-told')), ('against v12-def', np.char.startswith(src, 'cross-def') | np.char.startswith(src, 'rc18-spar')), ('rc18 family', np.char.startswith(src, 'day') | np.char.startswith(src, 'night2') | np.char.startswith(src, 'rc18-nl'))):
    if sel.any(): table(tag, rec, Z, 'rc18 form', np.nonzero(sel)[0])
for tag, sel in (('ply < 40', rec['ply'] < 40), ('40 to 80', (rec['ply'] >= 40) & (rec['ply'] < 80)), ('80 on', rec['ply'] >= 80)): table(tag, rec, {k: Z[k] for k in ('rc18 form', 'recent x5', 'recent only')}, 'rc18 form', np.nonzero(sel)[0])
table('arena (the refits have not seen it)', arena, A, 'older games only', np.arange(len(arena['y'])))
# calibration of what rc18 plays with, on recent games
z = Z['rc18 form']; p = 1 / (1 + np.exp(-z))
for lo in np.arange(0, 1, .1):
    s = (p >= lo) & (p < lo + .1)
    if s.any(): print('   said %.2f, was %.3f, share %.3f' % (np.average(p[s], weights=rec['w'][s]), np.average(rec['y'][s], weights=rec['w'][s]), rec['w'][s].sum() / rec['w'].sum()))
print({n: (round(float(a), 2), round(float(b), 2)) for n, a, b in zip(['lg'] + NAMES, ships['fog'], B['recent x5'])})
json.dump(dict(names=['lg'] + NAMES, **{k: list(map(float, v)) for k, v in B.items()}), open(D + 'weights4.json', 'w')); print('done')
