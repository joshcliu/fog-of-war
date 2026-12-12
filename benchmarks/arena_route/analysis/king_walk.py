"""Where is each side's king when a game is decided, and when does the loser's king leave its first two ranks?

  python king_walk.py study RUN            (candidate's wins and losses from RUN/games)
  python king_walk.py arena GAMES.jsonl.gz [NAME]   (every decisive saved arena game; NAME: only that team's games)
"""
import gzip, json, sys, collections, os
VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}
def king_rank(board, white):
    i = board.find('K' if white else 'k')
    if i < 0: return None
    r = i // 8
    return r if white else 7 - r          # 0 = own back rank
def lead(board, white):
    t = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board)
    return t if white else -t
def heavy(board, white):                # enemy men other than pawns and king
    return sum(1 for c in board if c != '-' and c.lower() in 'nbrq' and c.isupper() != white)
stats = collections.defaultdict(list)
def take(frames, white, kind):
    boards = [f['board'] for f in frames]
    # the board before the losing move, so the king is still on it
    final = boards[-2] if len(boards) > 1 else boards[-1]
    r = king_rank(final, white)
    if r is None: return
    first = next((i for i, b in enumerate(boards) if (king_rank(b, white) or 0) >= 2), None)
    far = max((king_rank(b, white) or 0) for b in boards)
    stats[kind].append(dict(rank=r, far=far, first=first, plies=len(boards) - 1, lead_at=lead(boards[first], white) if first is not None else None,
                            heavy_at=heavy(boards[first], white) if first is not None else None, lead_end=lead(final, white)))
mode = sys.argv[1]
if mode == 'study':
    run = sys.argv[2]
    for line in open(f'{run}/rows.jsonl'):
        r = json.loads(line)
        if r['points'] == .5: continue
        path = f"{run}/games/{r['arm']}-{r['pair']:03d}-{r['color']}.json.gz"
        if not os.path.exists(path): continue
        frames = json.load(gzip.open(path, 'rt'))['frames']
        take(frames, r['color'] == 'white', 'candidate wins' if r['points'] == 1 else 'candidate losses')
        take(frames, r['color'] != 'white', 'opponent wins' if r['points'] == 0 else 'opponent losses')
else:
    name = sys.argv[3] if len(sys.argv) > 3 else None
    with gzip.open(sys.argv[2], 'rt') as handle:
        for line in handle:
            g = json.loads(line)
            if g.get('result') not in ('1-0', '0-1'): continue
            frames = g['frames']
            for white in (True, False):
                who = g['players']['white' if white else 'black']['name']
                if name and who != name: continue
                won = (g['result'] == '1-0') == white
                take(frames, white, ('wins' if won else 'losses'))
for kind in sorted(stats):
    v = stats[kind]; n = len(v)
    dist = collections.Counter(min(x['rank'], 4) for x in v)
    out = [x for x in v if x['far'] >= 3]
    print(f"{kind:17s} games {n:5d}  king's rank at the end (0 = back rank): " + ' '.join(f"{k if k < 4 else '4+'}:{100 * dist[k] / n:4.1f}%" for k in range(5))
          + f"   ever on its 4th rank or beyond: {100 * len(out) / n:4.1f}%")
    lv = [x for x in v if x['first'] is not None]
    if lv:
        fp = sorted(x['first'] for x in lv); la = sorted(x['lead_at'] for x in lv); hv = sorted(x['heavy_at'] for x in lv)
        print(f"{'':17s} left its first two ranks in {100 * len(lv) / n:4.1f}% of games; median ply {fp[len(fp) // 2]}, material lead then {la[len(la) // 2]:+d}, enemy pieces then {hv[len(hv) // 2]}")
