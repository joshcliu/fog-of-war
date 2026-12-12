#!/usr/bin/env python3
"""On a bench of positions: what kind of move is chosen, on features the full-sight engine's cost does not see.

  python seat_style.py CASES.jsonl.gz RUN [RUN ...] [--from-ply N] [--against TEAM]
      (run next to referee.py; GAME = the game's own move; the first run is the reference, the others are
       pooled as "ours" and compared with it position by position)

Per chosen move, on the true board (referee truth, for audit only):
  capture        the move takes a man
  king / pawn    the man moved is the king / a pawn
  lands seen     the square moved to is in the opponent's view after the move (the opponent sees the man arrive)
  shown +        change in the number of the mover's men in the opponent's view
  sees +         change in the number of the opponent's men in the mover's view
  near king +    change in the number of the mover's men attacking the enemy king's square or a square next to it
  fog near +     the same, counting only men the opponent cannot see after the move
  unseen attack  after the move a man the opponent cannot see could take the enemy king, and none could before
  closer         the man moved ends nearer the enemy king (king-move distance)
  forward        ranks advanced towards the enemy side (negative = retreat)
  guarded        the man moved stands on a square defended by another of the mover's men
  en prise       the man moved can be taken by an enemy man on the true board
"""
import collections
import gzip
import json
import random
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves, observation  # noqa: E402

FEATURES = ('capture', 'king', 'pawn', 'lands seen', 'shown +', 'sees +', 'near king +', 'fog near +',
            'unseen attack', 'closer', 'forward', 'guarded', 'en prise')


def zone_attackers(board, us):
    king = board.king(not us)
    if king is None:
        return set()
    squares = set()
    for z in [king] + list(chess.SquareSet(chess.BB_KING_ATTACKS[king])):
        squares |= set(board.attackers(us, z))
    return squares


def king_takers(board, us):
    king = board.king(not us)
    if king is None:
        return set()
    saved = board.turn
    board.turn = us
    squares = {m.from_square for m in fow_moves(board) if m.to_square == king}
    board.turn = saved
    return squares


def count_seen(board, viewer, owner):
    view = observation(board, viewer)
    return sum(1 for s in chess.SquareSet(board.occupied_co[owner]) if view[s] != '?')


def features(fen, us, uci):
    board = FowBoard(fen)
    try:
        move = board.parse_uci(uci)
    except Exception:
        return None
    enemy_king = board.king(not us)
    if enemy_king is None or board.king(us) is None:
        return None
    piece = board.piece_type_at(move.from_square)
    if piece is None:
        return None
    f = {}
    f['capture'] = float(board.is_capture(move))
    f['king'] = float(piece == chess.KING)
    f['pawn'] = float(piece == chess.PAWN)
    shown_before = count_seen(board, not us, us)
    sees_before = count_seen(board, us, not us)
    near_before = zone_attackers(board, us)
    view_before = observation(board, not us)
    fog_before = sum(1 for s in near_before if view_before[s] == '?')
    takers_before = [s for s in king_takers(board, us) if view_before[s] == '?']
    distance_before = chess.square_distance(move.from_square, enemy_king)
    board.push(move)
    if board.king(not us) is None:        # the move took the king
        board.pop()
        return None
    view_after = observation(board, not us)
    f['lands seen'] = float(view_after[move.to_square] != '?')
    f['shown +'] = count_seen(board, not us, us) - shown_before
    f['sees +'] = count_seen(board, us, not us) - sees_before
    near_after = zone_attackers(board, us)
    f['near king +'] = len(near_after) - len(near_before)
    f['fog near +'] = sum(1 for s in near_after if view_after[s] == '?') - fog_before
    takers_after = [s for s in king_takers(board, us) if view_after[s] == '?']
    f['unseen attack'] = float(bool(takers_after) and not takers_before)
    f['closer'] = float(chess.square_distance(move.to_square, board.king(not us)) < distance_before)
    step = chess.square_rank(move.to_square) - chess.square_rank(move.from_square)
    f['forward'] = float(step if us else -step)
    f['guarded'] = float(bool(board.attackers(us, move.to_square)))
    f['en prise'] = float(bool(board.attackers(not us, move.to_square)))
    board.pop()
    return f


def interval(values, rng, rounds=2000):
    n = len(values)
    if n < 2:
        return (float('nan'), float('nan'))
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(rounds))
    return means[int(.025 * rounds)], means[int(.975 * rounds)]


def main():
    args = sys.argv[1:]
    from_ply, against = 0, None
    if '--from-ply' in args:
        i = args.index('--from-ply')
        from_ply = int(args[i + 1])
        del args[i:i + 2]
    if '--against' in args:
        i = args.index('--against')
        against = args[i + 1]
        del args[i:i + 2]
    cases = {}
    for line in gzip.open(args[0], 'rt'):
        c = json.loads(line)
        if c.get('ply', 0) < from_ply:
            continue
        if against is not None and against not in (c.get('opponent') or ''):
            continue
        cases[c['id']] = c
    runs = args[1:]
    choices = {}
    for run in runs:
        if run == 'GAME':
            choices[run] = {i: c['recordedMove'] for i, c in cases.items()}
            continue
        d = {}
        for line in open(run + '/rows.jsonl'):
            r = json.loads(line)
            if r.get('choice') and r['id'] in cases:
                d[r['id']] = r['choice']
        choices[run] = d
    reference, others = runs[0], runs[1:]
    rows = []          # per position: (reference features, mean of our features, any of ours differs)
    for i, c in cases.items():
        if any(i not in choices[r] for r in runs):
            continue
        us = c['color'] == 'white'
        a = features(c['fen'], us, choices[reference][i])
        bs = [features(c['fen'], us, choices[r][i]) for r in others]
        if a is None or any(b is None for b in bs):
            continue
        mean = {k: sum(b[k] for b in bs) / len(bs) for k in FEATURES}
        same = sum(choices[r][i] == choices[reference][i] for r in others) / len(others)
        rows.append((a, mean, same))
    rng = random.Random(7)
    label = f"{args[0]}: {len(rows)} positions" + (f" from ply {from_ply}" if from_ply else '') + (f" against {against}" if against else '')
    print(label + f"; ours = {', '.join(r.rsplit('/', 1)[-1] for r in others)}; same move as {reference} {100 * sum(r[2] for r in rows) / len(rows):.1f}%")
    print(f"  {'feature':<14}{reference:>9}{'ours':>9}   {'ours minus ' + reference:<34}{'where the moves differ':<30}")
    differing = [r for r in rows if r[2] < 1]
    for k in FEATURES:
        ref = sum(r[0][k] for r in rows) / len(rows)
        our = sum(r[1][k] for r in rows) / len(rows)
        diffs = [r[1][k] - r[0][k] for r in rows]
        low, high = interval(diffs, rng)
        d2 = [(r[1][k] - r[0][k]) / (1 - r[2]) for r in differing]      # per differing replay
        w2 = [1 - r[2] for r in differing]
        ref2 = sum(r[0][k] * w for r, w in zip(differing, w2)) / sum(w2)
        our2 = ref2 + sum(d * w for d, w in zip(d2, w2)) / sum(w2)
        star = ' *' if low > 0 or high < 0 else ''
        print(f"  {k:<14}{ref:>9.3f}{our:>9.3f}   {our - ref:+.3f} [{low:+.3f}, {high:+.3f}]{star:<3}        {reference} {ref2:.3f}  ours {our2:.3f}")


if __name__ == '__main__':
    main()
