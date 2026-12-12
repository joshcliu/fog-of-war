#!/usr/bin/env python3
"""Arena games: how often a king's diagonal is left open early, and what happens when a man attacks along it unseen.

  python arena_diagonals.py ARENA_PREFIX            (reads PREFIX.tsv and PREFIX.meta.tsv of the move-policy data)

Per team as Black: the diagonal a4-e8 (b5, c6, d7 empty, king on e8) after its move k; as White: a5-e1 (b4, c3, d2
empty, king on e1) after its move k. Then every position in the first eight moves where the mover's queen or
bishop stands on that diagonal with nothing between it and the enemy king after the mover's move: what the
other side played next (blocked or moved the king, or left it), by team. Also how often the two-move openings
that set such an attack up are played at all.
"""
import collections
import sys


def board(fen):
    out = {}
    for r, row in enumerate(fen.split()[0].split('/')):
        f = 0
        for ch in row:
            if ch.isdigit():
                f += int(ch)
            else:
                out[chr(97 + f) + str(8 - r)] = ch
                f += 1
    return out


def after(b, move):
    b = dict(b)
    man = b.pop(move[:2], None)
    if man:
        b[move[2:4]] = man if len(move) == 4 else (move[4].upper() if man.isupper() else move[4])
    return b


WHITE_RAY = ('a4', 'b5', 'c6', 'd7', 'e8')     # White's queen or bishop on a4 or b5 against e8
BLACK_RAY = ('a5', 'b4', 'c3', 'd2', 'e1')


def attack(b, ray, attackers, king):
    """True when one of `attackers` stands on the ray with only empty squares between it and `king` at the end."""
    if b.get(ray[-1]) != king:
        return False
    for i in range(len(ray) - 2, -1, -1):
        man = b.get(ray[i])
        if man:
            return man in attackers
    return False


def main():
    prefix = sys.argv[1]
    games = collections.OrderedDict()
    for m, p in zip(open(prefix + '.meta.tsv'), open(prefix + '.tsv')):
        g, ply, team, _, _ = m.rstrip('\n').split('\t')
        fen, move, _ = p.rstrip('\n').split('\t')
        games.setdefault(g, []).append((team, fen, move))
    print(len(games), 'games')
    open_b, open_w = collections.defaultdict(lambda: [0, 0]), collections.defaultdict(lambda: [0, 0])
    faced = collections.defaultdict(lambda: [0, 0])      # (victim team, colour) -> [left open, attacks]
    made = collections.Counter()
    lines_w, lines_b = collections.Counter(), collections.Counter()
    for v in games.values():
        if len(v) < 4:
            continue
        lines_w[(v[0][2], v[2][2])] += 1
        lines_b[(v[1][2], v[3][2])] += 1
        for k in range(1, 5):
            if 2 * k - 1 < len(v):                           # after Black's move k
                b = after(board(v[2 * k - 1][1]), v[2 * k - 1][2])
                c = open_b[(v[1][0], k)]
                c[1] += 1
                c[0] += b.get('e8') == 'k' and not any(b.get(s) for s in ('b5', 'c6', 'd7'))
            if 2 * k - 2 < len(v):                           # after White's move k
                b = after(board(v[2 * k - 2][1]), v[2 * k - 2][2])
                c = open_w[(v[0][0], k)]
                c[1] += 1
                c[0] += b.get('e1') == 'K' and not any(b.get(s) for s in ('b4', 'c3', 'd2'))
        for i in range(min(len(v) - 1, 16)):
            team, fen, move = v[i]
            b = after(board(fen), move)
            white = i % 2 == 0
            ray, men, king = (WHITE_RAY, 'QB', 'k') if white else (BLACK_RAY, 'qb', 'K')
            if not attack(b, ray, men, king):
                continue
            if attack(board(fen), ray, men, king):
                continue                                     # the attack already stood before this move
            victim, reply = v[i + 1][0], v[i + 1][2]
            still = attack(after(b, reply), ray, men, king)
            c = faced[(victim, 'black' if white else 'white')]
            c[1] += 1
            c[0] += still
            made[(team, 'white' if white else 'black')] += 1
    total = sum(lines_w.values())
    for label, lines, wanted in (('White', lines_w, (('c2c3', 'd1a4'), ('c2c4', 'd1a4'), ('e2e3', 'f1b5'), ('e2e4', 'f1b5'))),
                                 ('Black', lines_b, (('e7e6', 'f8b4'), ('c7c6', 'd8a5'), ('c7c5', 'd8a5'), ('e7e5', 'f8b4')))):
        print(label, 'first two moves, share of games:', ', '.join(f'{a} {b}: {lines[(a, b)]} ({100 * lines[(a, b)] / total:.2f}%)' for a, b in wanted))
        firsts = collections.Counter()
        for (a, b), n in lines.items():
            firsts[a] += n
        print('   first moves:', ', '.join(f'{a} {100 * n / total:.1f}%' for a, n in firsts.most_common(8)))
    teams = collections.Counter(v[1][0] for v in games.values() if len(v) > 1)
    print('\nteam (games as Black): a4-e8 open after its move 1..4 | (as White) a5-e1 open after its move 1..4 | attacked unseen along it: left open / times (as Black; as White)')
    for team, n in teams.most_common(24):
        ob = ' '.join(f'{100 * open_b[(team, k)][0] / max(1, open_b[(team, k)][1]):3.0f}' for k in range(1, 5))
        ow = ' '.join(f'{100 * open_w[(team, k)][0] / max(1, open_w[(team, k)][1]):3.0f}' for k in range(1, 5))
        fb, fw = faced[(team, 'black')], faced[(team, 'white')]
        print(f'  {team[:24]:24s} {n:5d} | {ob} | {ow} | {fb[0]:3d}/{fb[1]:3d}  {fw[0]:3d}/{fw[1]:3d} | made {made[(team, "white")]:3d} {made[(team, "black")]:3d}')
    allb = [sum(faced[(t, c)][i] for t in teams) for c in ('black', 'white') for i in (0, 1)]
    print(f'all teams: as Black left open {allb[0]}/{allb[1]}, as White {allb[2]}/{allb[3]}')


if __name__ == '__main__':
    main()
