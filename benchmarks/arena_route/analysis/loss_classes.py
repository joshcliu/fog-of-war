"""Our arena games against top-20 teams: how each was decided.

For every game: result, material lead at plies 30/50/70 and before the last move, the first ply at which the
loser fell 3+ behind for good, where our king stood, and whether it had left its first two ranks of its own
accord (not attacked at that moment) while the opponent still had three or more pieces.

  python loss_classes.py TEAM DIR
"""
import json, sys, os, collections
import chess
VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}
def to_board(text, white_to_move):
    b = chess.Board(None)
    for i, c in enumerate(text):
        if c != '-': b.set_piece_at(i, chess.Piece.from_symbol(c))
    b.turn = chess.WHITE if white_to_move else chess.BLACK
    return b
def lead(board, white):
    t = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board)
    return t if white else -t
def pieces(board, white):   # enemy pieces other than pawns and king
    return sum(1 for c in board if c != '-' and c.lower() in 'nbrq' and c.isupper() != white)
def krank(board, white):
    i = board.find('K' if white else 'k'); r = i // 8
    return r if white else 7 - r
team, folder = sys.argv[1], sys.argv[2]
rows = []
for name in sorted(os.listdir(folder)):
    g = json.load(open(os.path.join(folder, name))); frames = g['frames']
    if isinstance(frames, str): frames = json.loads(frames)
    white = g['white'] == team; me = 'white' if white else 'black'; side = chess.WHITE if white else chess.BLACK
    version = g['whiteVersion'] if white else g['blackVersion']
    res = g['result']; score = .5 if res == '1/2-1/2' else float((res == '1-0') == white)
    boards = [f['board'] for f in frames]; leads = [lead(b, white) for b in boards]
    n = len(boards) - 1
    walk = None; forced_walk = None
    for k in range(0 if white else 1, n, 2):
        b = boards[k]; kr = krank(b, white)
        after = boards[k + 1]; kr2 = krank(after, white) if ('K' if white else 'k') in after else kr
        if kr2 >= 2 and kr2 > kr and pieces(b, white) >= 3:
            attacked = bool(to_board(b, white).attackers(not side, to_board(b, white).king(side)))
            if not attacked and walk is None: walk = k
            if attacked and forced_walk is None: forced_walk = k
    behind = next((i for i in range(len(leads)) if all(x <= -3 for x in leads[i:])), None)
    final_rank = krank(boards[-2], white)
    far = max(krank(b, white) for b in boards if ('K' if white else 'k') in b)
    rows.append(dict(id=g['id'], v=version, opp=g['black'] if white else g['white'], color=me, score=score, plies=n, l30=leads[min(30, n)], l50=leads[min(50, n)], l70=leads[min(70, n)],
                     before=leads[-2], behind=behind, walk=walk, forced=forced_walk, final_rank=final_rank, far=far))
def show(sub, title):
    n = len(sub)
    if not n: return
    print(f"{title}: {n} games, score {100 * sum(r['score'] for r in sub) / n:.0f}%")
for v in (9, 10):
    sub = [r for r in rows if r['v'] == v]
    show(sub, f'v{v} against top-20 teams')
    losses = [r for r in sub if r['score'] == 0]; wins = [r for r in sub if r['score'] == 1]
    for label, part in (('losses', losses), ('wins', wins)):
        if not part: continue
        n = len(part)
        print(f"  {label:6s} {n:3d}: king left its first two ranks unforced with 3+ enemy pieces on: {sum(r['walk'] is not None for r in part)} ({100 * sum(r['walk'] is not None for r in part) / n:.0f}%);"
              f" driven out by an attack: {sum(r['forced'] is not None and r['walk'] is None for r in part)}; king ever on 4th rank or beyond: {sum(r['far'] >= 3 for r in part)};"
              f" lead before the last move: ahead 3+ {sum(r['before'] >= 3 for r in part)}, within 2 {sum(abs(r['before']) <= 2 for r in part)}, behind 3+ {sum(r['before'] <= -3 for r in part)}")
    walkers = [r for r in sub if r['walk'] is not None and (r['behind'] is None or r['walk'] < r['behind']) and r['walk'] <= 60]
    others = [r for r in sub if r not in walkers]
    show(walkers, '  games where our king stepped out unforced by ply 60, before any lasting deficit')
    show(others, '  all other games')
print()
for r in sorted(rows, key=lambda r: (r['v'], r['score'], r['id'])):
    if r['score'] == 0:
        print(f"v{r['v']} LOSS {r['id']} {r['color']:5s} vs {r['opp']:20s} plies {r['plies']:3d} lead@30/50/70 {r['l30']:+d}/{r['l50']:+d}/{r['l70']:+d} before last {r['before']:+3d} behind-for-good ply {r['behind']} "
              f"king out unforced ply {r['walk']} driven ply {r['forced']} far {r['far']} final rank {r['final_rank']}")
