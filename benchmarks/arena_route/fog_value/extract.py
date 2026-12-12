#!/usr/bin/env python3
"""Replay saved games through probe and write OUT.bin (records) and OUT.games.json (one entry a game index).

  python extract.py OUT PROCS study RUN [RUN ...]
  python extract.py OUT PROCS arena DIR [DIR ...]

A games entry: [source, group, white score, white name, black name, plies]. group: run and pair, so that all arms of a
seed stay on one side of a split; in the arena, the game id.
"""
import glob, gzip, json, multiprocessing, os, subprocess, sys
R = '/mnt/md0/jcliu/fow-arena-route'
out, procs, kind, sources = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4:]
SCORE = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}


def work(args):
    part, files = args
    games = []
    with open(f'{out}.{part}.bin', 'wb') as sink:
        p = subprocess.Popen([f'{R}/fog_value/probe', f'{R}/v7-fast91/bin/stockfish14'], stdin=subprocess.PIPE, stdout=sink, stderr=subprocess.PIPE, text=True)
        for idx, path, source, group in files:
            try:
                g = json.load(gzip.open(path) if path.endswith('.gz') else open(path))
                fr = g['frames']; s = SCORE[g['result']]
            except Exception:
                continue
            if len(fr) < 12: continue
            games.append([idx, source, group, s, g.get('white'), g.get('black'), len(fr) - 1])
            p.stdin.write(f'GAME {idx}\n' + '\n'.join(f"{b['move']} {a['white']} {a['black']}" for a, b in zip(fr, fr[1:]) if b.get('move')) + '\n')
        p.stdin.close(); err = p.stderr.read(); p.wait()
    return games, err.strip()[-200:]


files = []
for s in sources:
    if kind == 'study':
        for path in sorted(glob.glob(f'{s}/games/*.json.gz')):
            stem = os.path.basename(path).split('.json')[0]; arm, pair, colour = stem.rsplit('-', 2)
            files.append((len(files), path, os.path.basename(s) + ':' + arm, os.path.basename(s) + ':' + pair))
    else:
        for path in sorted(glob.glob(f'{s}/**/*.json', recursive=True) + glob.glob(f'{s}/**/*.json.gz', recursive=True)):
            files.append((len(files), path, os.path.basename(s), os.path.basename(path)))
parts = [(i, files[i::procs]) for i in range(procs)]
with multiprocessing.Pool(procs) as pool:
    results = pool.map(work, parts)
games = {g[0]: g[1:] for r, _ in results for g in r}
json.dump(games, open(out + '.games.json', 'w'))
with open(out + '.bin', 'wb') as sink:
    for i in range(procs):
        sink.write(open(f'{out}.{i}.bin', 'rb').read()); os.unlink(f'{out}.{i}.bin')
print(out, 'files', len(files), 'games', len(games), 'positions', os.path.getsize(out + '.bin') // 124, [e for _, e in results])
