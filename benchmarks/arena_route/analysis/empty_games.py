"""How often does the candidate lose its belief (no compatible board left) in a study's games, and what happens then?

  python empty_games.py RUN [LETTER_INDEX]
"""
import json, sys, glob, os, collections
run = sys.argv[1]; index = int(sys.argv[2]) if len(sys.argv) > 2 else None
points = {}
for line in open(f'{run}/rows.jsonl'):
    r = json.loads(line); points[f"{r['arm']}-{r['pair']:03d}-{r['color']}"] = r
groups = collections.defaultdict(lambda: dict(games=0, empty=0, pts=0., pts_empty=0., first=[], approx=0, pts_approx=0., turns=0, empty_turns=0, reserve=0, reserve_ok=0, overflow=0, pts_overflow=0.))
for path in glob.glob(f'{run}/metrics/*.candidate.jsonl'):
    key = os.path.basename(path).replace('.candidate.jsonl', '')
    if key not in points: continue
    r = points[key]; arm = r['arm']
    g = groups['all' if index is None else ('on' if arm[index].isupper() else 'off')]
    first = None; approx = False; turns = 0; et = 0; ra = rs = 0; over = False
    for line in open(path):
        try: m = json.loads(line)
        except Exception: continue
        turns += 1
        if m.get('empty'):
            et += 1
            if first is None: first = m.get('seq', turns)
        approx = approx or bool(m.get('approximateBelief'))
        ra = max(ra, m.get('reserveAttempts', 0)); rs = max(rs, m.get('reserveSuccesses', 0)); over = over or m.get('overflowUpdates', 0) > 0
    g['games'] += 1; g['pts'] += r['points']; g['turns'] += turns; g['empty_turns'] += et; g['reserve'] += ra; g['reserve_ok'] += rs
    if first is not None: g['empty'] += 1; g['pts_empty'] += r['points']; g['first'].append(first)
    if approx: g['approx'] += 1; g['pts_approx'] += r['points']
    if over: g['overflow'] += 1; g['pts_overflow'] += r['points']
for name, g in sorted(groups.items()):
    n = g['games']; e = g['empty']
    f = sorted(g['first'])
    print(f"{name}: games {n}, score {100 * g['pts'] / n:.1f}%; belief lost at some point in {e} ({100 * e / n:.1f}%), score in those {100 * g['pts_empty'] / max(e, 1):.0f}%, in the rest {100 * (g['pts'] - g['pts_empty']) / max(n - e, 1):.1f}%;"
          f" first lost at own move (median) {f[len(f) // 2] if f else None}; turns without a belief {g['empty_turns']} of {g['turns']};"
          f" belief trimmed at some point in {g['overflow']} games (score {100 * g['pts_overflow'] / max(g['overflow'], 1):.1f}%, others {100 * (g['pts'] - g['pts_overflow']) / max(n - g['overflow'], 1):.1f}%); reserve tries {g['reserve']}, successes {g['reserve_ok']}")
