"""Games of a study by how they ended: the candidate's material lead on the final board and at ply 60.

  python draw_material.py RUN
"""
import gzip, json, sys, collections, os
VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}
def lead(board, color):
    total = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board)
    return total if color == 'white' else -total
run = sys.argv[1]
rows = [json.loads(l) for l in open(f'{run}/rows.jsonl')]
by = collections.defaultdict(list); mid = collections.defaultdict(list); bands = collections.Counter(); plies = []
for r in rows:
    path = f"{run}/games/{r['arm']}-{r['pair']:03d}-{r['color']}.json.gz"
    if not os.path.exists(path): continue
    frames = json.load(gzip.open(path, 'rt'))['frames']
    bal = lead(frames[-1]['board'], r['color'])
    kind = 'draw' if r['points'] == .5 else ('win' if r['points'] == 1 else 'loss')
    by[kind].append(bal)
    if len(frames) > 60: mid[kind].append(lead(frames[60]['board'], r['color']))
    if kind == 'draw':
        bands['candidate ahead 3+' if bal >= 3 else 'candidate behind 3+' if bal <= -3 else 'within 2'] += 1; plies.append(r['plies'])
print({k: len(v) for k, v in by.items()})
print('draws by final material:', dict(bands), '; median plies', sorted(plies)[len(plies) // 2] if plies else None, '; shortest', min(plies) if plies else None)
for k, v in by.items():
    v = sorted(v); m = sorted(mid[k])
    print(f'{k:5s} final lead: median {v[len(v) // 2]:+d}, quartiles {v[len(v) // 4]:+d} {v[3 * len(v) // 4]:+d};  lead at ply 60 (games that long: {len(m)}): median {m[len(m) // 2] if m else 0:+d}')
decided = [(m60, k) for k in ('win', 'loss') for m60 in mid[k]]
for name, low, high in (('behind 3+', -99, -3), ('within 2', -2, 2), ('ahead 3+', 3, 99)):
    allk = [(m60, k) for k in mid for m60 in mid[k] if low <= m60 <= high]
    n = len(allk)
    if n: print(f'  lead at ply 60 {name:10s}: games {n:4d}  win {100 * sum(k == "win" for _, k in allk) / n:4.0f}%  draw {100 * sum(k == "draw" for _, k in allk) / n:4.0f}%  loss {100 * sum(k == "loss" for _, k in allk) / n:4.0f}%')
