"""Terms of the worker's fog_value.hpp against the fit's, on saved games (engine value set to .37 for the side to move)."""
import sys, glob, gzip, json, subprocess, numpy as np
R = '/mnt/md0/jcliu/fow-arena-route/'
src = open(R + 'fog_value/fit3.py').read(); src = src[:src.index("FRAC = {")]
src = src.replace("r = np.fromfile(D + name + '.bin', dtype=T)", "r = REC")
ns = {}
games = sorted(glob.glob(R + 'runs/v12rc15-fresh-def/games/RC15-01*.json.gz'))[:20]; feed = []
for i, p in enumerate(games):
    fr = json.load(gzip.open(p))['frames']; feed.append(f'GAME {i}\n' + '\n'.join(f"{b['move']} {a['white']} {a['black']}" for a, b in zip(fr, fr[1:])))
feed = '\n'.join(feed) + '\n'
out = subprocess.run([R + 'fog_value/parity'], input=feed, capture_output=True, text=True).stdout.split('\n')[:-1]
rec = subprocess.run([R + 'fog_value/probe', R + 'v7-fast91/bin/stockfish14'], input=feed.encode(), capture_output=True).stdout
exec(src, ns)
r = np.frombuffer(rec, dtype=ns['T']).copy(); r['sf'] = np.where(r['turn'] == 1, .37, -.37)
ns['REC'] = r; ns['FRAC'] = {}
json.dump({str(i): ['x', 'x', .5, 'a', 'b', 1] for i in range(len(games))}, open(R + 'fog_value/par.games.json', 'w'))
d = ns['load']('par'); W = json.load(open(R + 'fog_value/weights.json')); Xp = ns['design'](d, W['names'][1:])
Xc = np.array([list(map(float, l.split()[2:])) for l in out]); print(Xp.shape, Xc.shape)
dif = np.abs(Xp - Xc[:, :39]); print('largest difference by term', {n: round(float(x), 5) for n, x in zip(W['names'], dif.max(0)) if x > 1e-4} or 'none')
z = Xp @ np.array(W['fog']); sign = np.where(r['turn'] == 1, 1, -1)
zc = 2 * np.arctanh(np.clip(Xc[:, 39], -.9999, .9999)); print('white seat: mean |z| %.3f' % np.abs(z).mean())
same = r['turn'] == 1; print('learned value for a white mover, python against worker: largest difference %.6f' % np.abs(np.clip(np.tanh(z[same] / 2), -.999, .999) - Xc[same, 39]).max())
