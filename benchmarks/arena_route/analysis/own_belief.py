"""Our own arena games replayed through the belief update: when did the true board drop out, and did the game turn there?

  python own_belief.py GAMES.jsonl.gz CHECK.txt TEAM
"""
import gzip, json, sys, collections
VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}
def lead(board, white):
    t = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board)
    return t if white else -t
games = [json.loads(l) for l in gzip.open(sys.argv[1], 'rt')]
team = sys.argv[3]
turns = collections.defaultdict(list); lost = {}
for line in open(sys.argv[2]):
    t = line.split()
    if len(t) < 9: continue
    key = (int(t[0]), t[1])
    if t[2] == '-1': lost[key] = t[-1]; continue
    turns[key].append((int(t[2]), int(t[3]), t[4] == '1', int(t[6])))
summary = collections.Counter(); pts = collections.defaultdict(float)
for n, g in enumerate(games):
    white = g['players']['white']['name'] == team; side = 'w' if white else 'b'
    rows = sorted(turns.get((n, side), []))
    if not rows: continue
    res = g['result']; score = .5 if res == '1/2-1/2' else float((res == '1-0') == white)
    leads = [lead(f['board'], white) for f in g['frames']]
    behind = next((i for i in range(len(leads)) if all(x <= -3 for x in leads[i:])), None)
    gone = next((p for p, b, f, r in rows if not f), None)
    worst = max((r for p, b, f, r in rows if f), default=-1)
    peak = max(b for p, b, f, r in rows)
    last = rows[-1][0]
    own_last = max(k for k in range(0 if white else 1, len(g['frames']) - 1, 2))
    blind = (n, side) in lost and last < own_last      # the final observation of a finished game fits no board by design
    kind = 'no board left before the end' if blind else 'true board dropped' if gone is not None else 'tracked throughout'
    summary[kind] += 1; pts[kind] += score
    flag = ''
    if gone is not None and behind is not None: flag = 'dropped BEFORE the lasting deficit' if gone <= behind else 'dropped after the deficit'
    print(f"{g['id']} {'W' if white else 'B'} vs {g['players']['black' if white else 'white']['name']:22s} {'win ' if score == 1 else 'loss' if score == 0 else 'draw'} plies {len(g['frames']) - 1:3d}  most boards {peak:7d}  "
          f"true board dropped at ply {gone}  {'NO BOARD LEFT after ply ' + str(last) if blind else ''}  worst rank while tracked {worst}  behind for good from ply {behind}  {flag}")
print()
for kind in summary:
    print(f'{kind}: {summary[kind]} games, score {100 * pts[kind] / summary[kind]:.0f}%')
