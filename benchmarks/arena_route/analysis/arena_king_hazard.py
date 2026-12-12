#!/usr/bin/env python3
"""King hazard in saved arena replays: who survives an attack from the fog, and what did the loser last know?

  python arena_king_hazard.py TEAM VERSIONS "TOP_NAME,TOP_NAME,..." REPLAY_DIR [REPLAY_DIR ...]

A game ends when the mover leaves its king to be taken. Before each move of each side the true position and that
side's view (both in the replay) say whether its king is attacked, and whether every attacker stands on a square
the side does not see ("blind check": nothing tells the side, there is no check call). Counted for every team in
the folders, all its versions together (part 1), and for TEAM's VERSIONS against the TOP list and the reverse
(part 2):

  blind checks faced    with at least one move that keeps the king; how many it survived (moved out of it)
  walk-ins              moves that put a king that was not attacked where an unseen man takes it, per 100 moves
  blind checks given    per 100 of its own moves

Part 3, TEAM's lost games only: what it last knew of the man that took the king. The man is followed through the
game; "in view n plies before" is the last position (after either side's move) in which TEAM saw its square,
counted back from TEAM's last move (1 = it was in view until the opponent's last move). With it: the man, how far
from the king it stood, whether it gave the attack itself or uncovered it, TEAM's own move (king or another man),
its clock, and the seconds it spent on the move.

Reads saved replays only (no request). Folders chosen by outcome (quick losses) bias part 1: leave them out.
"""
import collections
import gzip
import json
import os
import sys

import chess

NAMES = {chess.PAWN: 'pawn', chess.KNIGHT: 'knight', chess.BISHOP: 'bishop', chess.ROOK: 'rook',
         chess.QUEEN: 'queen', chess.KING: 'king'}


def takers(board, side):
    """Moves of the other side that take SIDE's king, as if it were the other side's turn."""
    b = board.copy(stack=False)
    b.turn = not side
    king = b.king(side)
    return [] if king is None else [m for m in b.pseudo_legal_moves if m.to_square == king]


def has_safe(board, side):
    for m in board.pseudo_legal_moves:
        nxt = board.copy(stack=False)
        nxt.push(m)
        if nxt.king(side) is not None and not takers(nxt, side):
            return True
    return False


def step(ids, board, move):
    """Carry the men's identities over a move (ids: square -> number), before the move is pushed."""
    pid = ids.pop(move.from_square)
    if board.is_en_passant(move):
        ids.pop(chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square)), None)
    if board.is_castling(move):
        rank = chess.square_rank(move.from_square)
        if chess.square_file(move.to_square) > chess.square_file(move.from_square):
            ids[chess.square(5, rank)] = ids.pop(chess.square(7, rank))
        else:
            ids[chess.square(3, rank)] = ids.pop(chess.square(0, rank))
    ids[move.to_square] = pid


def bucket(n):
    if n is None:
        return 'never in view'
    if n <= 1:
        return 'in view until its last move'
    if n <= 6:
        return 'in view 2-6 plies before'
    if n <= 20:
        return 'in view 7-20 plies before'
    return 'in view more than 20 plies before'


def games_in(dirs):
    """Every finished game in these folders: arena replays (ID.json) or a study's games (NAME.json.gz)."""
    seen = set()
    for d in dirs:
        for f in sorted(os.listdir(d)):
            if f.startswith('.') or f in seen or f in ('fingerprints.json', 'holes.json') or f.endswith('.row.json'):
                continue
            if f.endswith('.json.gz'):
                g = json.load(gzip.open(os.path.join(d, f), 'rt'))
            elif f.endswith('.json'):
                g = json.load(open(os.path.join(d, f)))
            else:
                continue
            seen.add(f)
            if isinstance(g, dict) and 'frames' in g and g.get('result') in ('1-0', '0-1', '1/2-1/2'):
                yield g


def main():
    team, versions, top = sys.argv[1], set(sys.argv[2].split(',')), set(sys.argv[3].split(','))
    by_team = collections.defaultdict(collections.Counter)
    duel = {'us': collections.Counter(), 'them': collections.Counter()}
    losses = []
    for g in games_in(sys.argv[4:]):
        if True:
            frames = g['frames']
            moves = [x['move'] for x in frames if x.get('move')]
            names = {chess.WHITE: g['white'], chess.BLACK: g['black']}
            vers = {chess.WHITE: str(g.get('whiteVersion')), chess.BLACK: str(g.get('blackVersion'))}
            ours = {s: names[s] == team and vers[s] in versions for s in (chess.WHITE, chess.BLACK)}
            tallies = {}
            for s in (chess.WHITE, chess.BLACK):
                t = [by_team[names[s]]]
                if ours[s] and names[not s] in top:
                    t.append(duel['us'])
                if ours[not s] and names[s] in top:
                    t.append(duel['them'])
                tallies[s] = t
                for c in t:
                    c['games'] += 1
            board = chess.Board()
            ids = {sq: n for n, sq in enumerate(sorted(board.piece_map()))}
            last_view = {}   # (side, man) -> frame index at which SIDE last saw the man
            last_move = {}   # man -> frame index of its last move
            for k, uci in enumerate(moves, 1):
                side = board.turn
                key = 'white' if side == chess.WHITE else 'black'
                view = frames[k - 1][key]
                move = chess.Move.from_uci(uci)
                before = takers(board, side)
                blind = bool(before) and all(view[m.from_square] == '?' for m in before)
                safe = has_safe(board, side) if before else True
                mover = board.piece_type_at(move.from_square)
                snapshot = dict(ids)
                step(ids, board, move)
                last_move[ids[move.to_square]] = k
                board.push(move)
                after = takers(board, side)
                for c in tallies[side]:
                    c['moves'] += 1
                    if before and safe:
                        c['blind checks' if blind else 'seen checks'] += 1
                        if not after:
                            c['blind survived' if blind else 'seen survived'] += 1
                    elif before:
                        c['no way out'] += 1
                    elif after:
                        c['walk-ins'] += 1
                for c in tallies[not side]:
                    if before and safe and blind:
                        c['blind checks given'] += 1
                        c['blind checks that won'] += bool(after)
                if after and ours[side] and k == len(moves):
                    hit = min(after, key=lambda m: board.piece_type_at(m.from_square))
                    man = snapshot.get(hit.from_square, ids.get(hit.from_square))
                    seen_at = last_view.get((side, man))
                    king = board.king(side)
                    before_bank = frames[k - 1]['clocks'][0 if side == chess.WHITE else 1]
                    after_bank = frames[k]['clocks'][0 if side == chess.WHITE else 1]
                    inc = (g.get('timeControl') or {}).get('increment', 2) if isinstance(g.get('timeControl'), dict) else 2
                    losses.append(dict(
                        opp=names[not side], top=names[not side] in top, id=g['id'], plies=len(moves),
                        kind=('no way out' if not safe else 'blind check' if before and blind else 'seen check'
                              if before else 'walk-in'),
                        visible=view[hit.from_square] != '?',
                        man=NAMES[board.piece_type_at(hit.from_square)],
                        distance=chess.square_distance(hit.from_square, king),
                        ago=None if seen_at is None else (k - 1) - seen_at,
                        still=last_move.get(man, 0) <= (seen_at or 0) if seen_at is not None else False,
                        direct=last_move.get(man) == k - 1,
                        own='king' if mover == chess.KING else 'other man',
                        bank=before_bank, spent=before_bank + inc - after_bank))
                # What each side sees after this move.
                for s, name in ((chess.WHITE, 'white'), (chess.BLACK, 'black')):
                    v = frames[k][name]
                    for sq, man in ids.items():
                        if v[sq] != '?' and board.color_at(sq) != s:
                            last_view[(s, man)] = k

    def line(label, c):
        m = max(c['moves'], 1)
        bc, sc = max(c['blind checks'], 1), max(c['blind checks given'], 1)
        return (f"  {label[:22]:22s} {c['games']:4d} {c['moves']:6d} | {c['blind checks']:4d} {100 * c['blind survived'] / bc:5.1f}% "
                f"| {c['walk-ins']:3d} {100 * c['walk-ins'] / m:5.2f} | {c['blind checks given']:4d} {100 * c['blind checks given'] / m:5.2f} "
                f"{100 * c['blind checks that won'] / sc:5.1f}% | {c['no way out']:3d}")

    head = ('  team                  games  moves | blind checks faced, survived | walk-ins, per 100 moves | blind checks given, '
            'per 100 moves, won at once | no way out')
    print('1. Every team in these folders, all versions together (teams with 10 games or more)')
    print(head)
    for name, c in sorted(by_team.items(), key=lambda kv: -kv[1]['games']):
        if c['games'] >= 10:
            print(line(name + ('*' if name in top else ''), c))
    print(f'\n2. {team} v{"/".join(sorted(versions))} against the listed top teams, and those teams in the same games')
    print(head)
    print(line(team, duel['us']))
    print(line('the top teams', duel['them']))

    print(f'\n3. {team} v{"/".join(sorted(versions))}: the man that took the king, in its lost games')
    for label, group in (('against the listed top teams', [x for x in losses if x['top']]),
                         ('against the others', [x for x in losses if not x['top']])):
        if not group:
            continue
        print(f'\n  {label}: {len(group)} lost')
        for kind in ('blind check', 'walk-in', 'seen check', 'no way out'):
            sub = [x for x in group if x['kind'] == kind]
            if not sub:
                continue
            n = len(sub)
            print(f'   {kind}: {n}')
            print('     last known: ' + ', '.join(f'{k} {v}' for k, v in collections.Counter(bucket(x['ago']) for x in sub).most_common()))
            print(f"     it had not moved since we last saw it: {sum(x['still'] for x in sub)}; it stood in view at the end: {sum(x['visible'] for x in sub)}")
            print('     the man: ' + ', '.join(f'{k} {v}' for k, v in collections.Counter(x['man'] for x in sub).most_common())
                  + f"; three or more squares from the king: {sum(x['distance'] >= 3 for x in sub)}")
            if kind == 'blind check':
                print(f"     the attack was given by the man's own move: {sum(x['direct'] for x in sub)}, uncovered or older: {sum(not x['direct'] for x in sub)}")
            print('     our last move: ' + ', '.join(f'{k} {v}' for k, v in collections.Counter(x['own'] for x in sub).most_common()))
            banks = sorted(x['bank'] for x in sub)
            spent = sorted(x['spent'] for x in sub)
            print(f'     our clock before the move: median {banks[n // 2]:.0f} s, under 45 s in {sum(b < 45 for b in banks)}; '
                  f'seconds spent on it: median {spent[n // 2]:.1f}, under 1.5 s in {sum(s < 1.5 for s in spent)}')


if __name__ == '__main__':
    main()
