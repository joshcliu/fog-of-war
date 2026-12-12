#!/usr/bin/env python3
"""How a team's versions differ in play: king, material, vision, clock. From saved replays (true boards and views).

  python arena_version_profile.py MIN_GAMES REPLAY_DIR [REPLAY_DIR ...] [--only "TEAM,TEAM"] [--against "TEAM,TEAM"]

One block per team and version with MIN_GAMES games or more in the folders (with --only: those teams; with
--against: only its games against the listed teams). Everything is counted over the side's own turns.

  record        games, wins-draws-losses, score, median plies
  king          king moves per 100 own moves; share of games in which it castled and the median ply;
                from ply 30 on: share of turns with the king on its first rank, own pawns on the three squares in
                front of it, own men next to it
  exposure      from ply 30 on: of the king's square and the squares next to it that it could step to (not held
                by an own man), the share attacked by an enemy man, and by enemy men the side does not see
  king steps    steps of a king that was not attacked: share that land on a square attacked only by unseen men
                ("walk-in"), and the same per 100 own moves
  blind checks  faced (king attacked, every attacker unseen) per 100 turns and the share survived; given per 100
  material      own and opponent's men (pawn 1, knight and bishop 3, rook 5, queen 9) at plies 40, 60, 80, and the
                share of games in which both queens are still on at ply 40 and 60
  vision        from ply 30 on: squares in view, and the share of the opponent's men in view
  moves         per 100 own moves: captures, pawn moves, moves of the queen
  clock         seconds a move in own moves 1-10, 11-20, 21-30, 31-45, 46 on; median clock left at the end

Reads saved replays only (no request). Needs python-chess.
"""
import collections
import gzip
import json
import os
import statistics
import sys

import chess

WORTH = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
STAGES = ((1, 10), (11, 20), (21, 30), (31, 45), (46, 9999))


def games_in(dirs):
    seen = set()
    for d in dirs:
        for f in sorted(os.listdir(d)):
            if f in seen or f in ('fingerprints.json', 'holes.json', 'meta.json') or f.endswith('.row.json'):
                continue
            path = os.path.join(d, f)
            try:
                if f.endswith('.json.gz'):
                    g = json.load(gzip.open(path, 'rt'))
                elif f.endswith('.json'):
                    g = json.load(open(path))
                else:
                    continue
            except (OSError, ValueError):
                continue
            seen.add(f)
            if isinstance(g, dict) and 'frames' in g and g.get('result') in ('1-0', '0-1', '1/2-1/2'):
                yield g


def board_of(text, white_to_move):
    b = chess.Board(None)
    for q, c in enumerate(text):
        if c not in '-?':
            b.set_piece_at(q, chess.Piece.from_symbol(c))
    b.turn = white_to_move
    return b


def mean(xs):
    return sum(xs) / len(xs) if xs else float('nan')


def main():
    args = sys.argv[1:]
    only = against = None
    if '--only' in args:
        k = args.index('--only'); only = set(args[k + 1].split(',')); del args[k:k + 2]
    if '--against' in args:
        k = args.index('--against'); against = set(args[k + 1].split(',')); del args[k:k + 2]
    least, dirs = int(args[0]), args[1:]
    S = collections.defaultdict(lambda: collections.defaultdict(float))
    L = collections.defaultdict(lambda: collections.defaultdict(list))
    for g in games_in(dirs):
        frames = g['frames']
        for colour in ('white', 'black'):
            other = 'black' if colour == 'white' else 'white'
            if only and g[colour] not in only:
                continue
            if against and g[other] not in against:
                continue
            key = (g[colour], g.get(colour + 'Version'))
            s, l = S[key], L[key]
            white = colour == 'white'
            side = chess.WHITE if white else chess.BLACK
            result = g['result']
            s['games'] += 1
            s['won' if (result == '1-0') == white and result != '1/2-1/2' else 'drawn' if result == '1/2-1/2' else 'lost'] += 1
            l['plies'].append(len(frames) - 1)
            castled = None
            own_turn = 0
            last_clock = None
            for k, fr in enumerate(frames[:-1]):
                # frames[k] is the position before move k (0-based); white moves at even k.
                if (k % 2 == 0) != white:
                    continue
                move = frames[k + 1].get('move')
                if not move:
                    continue
                own_turn += 1
                text, view = fr['board'], fr.get(colour) or ''
                b = board_of(text, white)
                king = b.king(side)
                if king is None:
                    continue
                s['moves'] += 1
                frm, to = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
                man = text[frm].lower()
                s['king moves'] += man == 'k'
                s['pawn moves'] += man == 'p'
                s['queen moves'] += man == 'q'
                s['captures'] += text[to] != '-'
                if man == 'k' and abs(chess.square_file(to) - chess.square_file(frm)) == 2 and castled is None:
                    castled = k
                unseen = [q for q in range(64) if len(view) == 64 and view[q] == '?']
                hidden = set(unseen)
                attackers = b.attackers(not side, king)
                in_check = bool(attackers)
                if in_check and all(a in hidden for a in attackers):
                    s['blind faced'] += 1
                    after = frames[k + 1]['board']
                    nb = board_of(after, not white)
                    nk = nb.king(side)
                    s['blind survived'] += nk is not None and not nb.attackers(not side, nk)
                # blind check given: after the move the opponent's king is attacked only from squares it does not see
                nxt = frames[k + 1]
                nb = board_of(nxt['board'], not white)
                ok = nb.king(not side)
                their_view = nxt.get(other) or ''
                if ok is not None and len(their_view) == 64:
                    theirs = nb.attackers(side, ok)
                    if theirs and all(their_view[a] == '?' for a in theirs):
                        s['blind given'] += 1
                if man == 'k' and not in_check:
                    s['king steps'] += 1
                    nk = to
                    takers = nb.attackers(not side, nk)
                    if takers and all(a in hidden and a != to for a in takers):
                        s['walk-ins'] += 1
                if k >= 30:
                    s['late turns'] += 1
                    rank = chess.square_rank(king)
                    s['king home'] += rank == (0 if white else 7)
                    ahead = rank + (1 if white else -1)
                    if 0 <= ahead < 8:
                        for df in (-1, 0, 1):
                            f = chess.square_file(king) + df
                            if 0 <= f < 8:
                                p = b.piece_at(chess.square(f, ahead))
                                s['shield'] += p is not None and p.color == side and p.piece_type == chess.PAWN
                    zone = [king] + [q for q in chess.SquareSet(chess.BB_KING_ATTACKS[king])
                                     if not (b.piece_at(q) and b.piece_at(q).color == side)]
                    s['next men'] += sum(1 for q in chess.SquareSet(chess.BB_KING_ATTACKS[king])
                                         if b.piece_at(q) and b.piece_at(q).color == side)
                    for q in zone:
                        hit = b.attackers(not side, q)
                        s['zone'] += 1
                        s['zone hit'] += bool(hit)
                        s['zone blind'] += bool(hit) and all(a in hidden for a in hit)
                    if len(view) == 64:
                        s['seen'] += 64 - len(unseen)
                        theirs = [q for q in range(64) if text[q] != '-' and text[q].isupper() != white]
                        s['their men'] += len(theirs)
                        s['their men seen'] += sum(1 for q in theirs if view[q] != '?')
                clocks = fr.get('clocks')
                nclocks = frames[k + 1].get('clocks')
                if isinstance(clocks, dict):
                    clocks, nclocks = clocks.get(colour), (nclocks or {}).get(colour)
                elif isinstance(clocks, (list, tuple)):
                    clocks, nclocks = clocks[0 if white else 1], (nclocks or [None, None])[0 if white else 1]
                if isinstance(clocks, (int, float)) and isinstance(nclocks, (int, float)):
                    spent = clocks - nclocks + 2.
                    for lo, hi in STAGES:
                        if lo <= own_turn <= hi:
                            l[f'clock {lo}'].append(spent)
                    last_clock = nclocks
            if last_clock is not None:
                l['final clock'].append(last_clock)
            s['castled'] += castled is not None
            if castled is not None:
                l['castle ply'].append(castled + 1)
            for ply in (40, 60, 80):
                if len(frames) > ply:
                    text = frames[ply]['board']
                    mine = sum(WORTH[c.lower()] for c in text if c != '-' and c.isupper() == white)
                    yours = sum(WORTH[c.lower()] for c in text if c != '-' and c.isupper() != white)
                    l[f'mine {ply}'].append(mine)
                    l[f'yours {ply}'].append(yours)
                    l[f'queens {ply}'].append('Q' in text and 'q' in text)
    for key, s in sorted(S.items(), key=lambda kv: (kv[0][0], -(kv[0][1] or 0))):
        n = int(s['games'])
        if n < least:
            continue
        l = L[key]
        moves, late = max(1., s['moves']), max(1., s['late turns'])
        print(f"{key[0]} v{key[1]}: {n} games, {int(s['won'])}-{int(s['drawn'])}-{int(s['lost'])}, "
              f"{100 * (s['won'] + s['drawn'] / 2) / n:.1f}%, drawn {100 * s['drawn'] / n:.1f}%, median plies {statistics.median(l['plies']):.0f}")
        print(f"  king          moves per 100: {100 * s['king moves'] / moves:.1f}; castled {100 * s['castled'] / n:.0f}%"
              + (f" (median ply {statistics.median(l['castle ply']):.0f})" if l['castle ply'] else '')
              + f"; from ply 30: on its first rank {100 * s['king home'] / late:.0f}%, pawns in front {s['shield'] / late:.2f}, own men next to it {s['next men'] / late:.2f}")
        print(f"  exposure      squares at the king attacked {100 * s['zone hit'] / max(1., s['zone']):.1f}%, by unseen men only {100 * s['zone blind'] / max(1., s['zone']):.1f}%")
        print(f"  king steps    {int(s['king steps'])} unattacked steps, walk-ins {int(s['walk-ins'])} = {100 * s['walk-ins'] / max(1., s['king steps']):.1f}% of steps, {100 * s['walk-ins'] / moves:.2f} per 100 moves")
        print(f"  blind checks  faced {100 * s['blind faced'] / moves:.2f} per 100 turns, survived {100 * s['blind survived'] / max(1., s['blind faced']):.0f}% of {int(s['blind faced'])}; given {100 * s['blind given'] / moves:.2f} per 100")
        print('  material      ' + '; '.join(f"ply {p}: own {mean(l[f'mine {p}']):.1f}, opponent {mean(l[f'yours {p}']):.1f}" for p in (40, 60, 80) if l[f'mine {p}'])
              + '; both queens on at ply 40 ' + (f"{100 * mean(l['queens 40']):.0f}%" if l['queens 40'] else '-')
              + ', at ply 60 ' + (f"{100 * mean(l['queens 60']):.0f}%" if l['queens 60'] else '-'))
        print(f"  vision        squares in view {s['seen'] / late:.1f}; opponent's men in view {100 * s['their men seen'] / max(1., s['their men']):.1f}%")
        print(f"  moves         per 100: captures {100 * s['captures'] / moves:.1f}, pawn moves {100 * s['pawn moves'] / moves:.1f}, queen moves {100 * s['queen moves'] / moves:.1f}")
        print('  clock         ' + ', '.join(f"moves {lo}{'-' + str(hi) if hi < 9999 else ' on'}: {mean(l[f'clock {lo}']):.1f} s" for lo, hi in STAGES if l[f'clock {lo}'])
              + (f"; left at the end {statistics.median(l['final clock']):.0f} s" if l['final clock'] else ''))
        print()


if __name__ == '__main__':
    main()
