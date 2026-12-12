#!/usr/bin/env python3
"""Blind checks on offer and taken, and how much each team moves its king, from saved arena replays.

  python arena_check_offers.py TEAM VERSIONS "TOP_NAME,TOP_NAME,..." REPLAY_DIR [REPLAY_DIR ...]

A "blind check" is a move after which the mover attacks the other king from squares the other side does not see
(the referee's view rule, taken from lines_dry.view and checked here against every view in the replays). Nothing
tells the other side, and a man it cannot see is a man it cannot take: it survives only if its belief makes it
move the king or block by its own judgement. For every position of every game, from the true board:

  on offer   positions in which the mover has at least one blind check that does not leave its own king to be
             taken; split by whether the mover saw the other king at that moment
  taken      how often the move played was one of them

and per team: king moves per 100 moves, and its fatal moves that were not answers to an attack (king or another
man, capture or not). Printed for every team with 10 games or more (all versions together) and for TEAM's
VERSIONS against the TOP list with the reverse. Reads saved replays only (no request).
"""
import collections
import gzip
import json
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lines_dry import view  # noqa: E402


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
    checked = collections.Counter()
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
            for k, uci in enumerate(moves, 1):
                side = board.turn
                key = 'white' if side == chess.WHITE else 'black'
                mine = frames[k - 1][key]
                checked['views'] += 1
                checked['views that differ'] += view(board, side) != mine
                move = chess.Move.from_uci(uci)
                their_king = board.king(not side)
                attacked = bool(board.attackers(not side, board.king(side))) if board.king(side) is not None else False
                offers = set()
                for m in list(board.pseudo_legal_moves):
                    board.push(m)
                    tk, ok = board.king(not side), board.king(side)
                    if tk is not None and ok is not None and not board.attackers(not side, ok):
                        hitters = board.attackers(side, tk)
                        if hitters:
                            v = view(board, not side)
                            if all(v[sq] == '?' for sq in hitters):
                                offers.add(m)
                    board.pop()
                mover = board.piece_type_at(move.from_square)
                capture = board.piece_at(move.to_square) is not None
                board.push(move)
                fatal = board.king(side) is not None and bool(board.attackers(not side, board.king(side)))
                king_seen = their_king is not None and mine[their_king] != '?'
                for c in tallies[side]:
                    c['moves'] += 1
                    c['king moves'] += mover == chess.KING
                    if offers:
                        tag = 'king seen' if king_seen else 'king unseen'
                        c['offer'] += 1
                        c['offer ' + tag] += 1
                        if move in offers:
                            c['taken'] += 1
                            c['taken ' + tag] += 1
                    if fatal and not attacked:
                        c['walk-in ' + ('king' if mover == chess.KING else 'other') + (' capture' if capture else '')] += 1

    def line(label, c):
        m = max(c['moves'], 1)
        pct = lambda a, b: f'{100 * c[a] / c[b]:5.1f}%' if c[b] else '    - '
        return (f"  {label[:22]:22s} {c['games']:4d} {c['moves']:6d} | {c['offer']:5d} {100 * c['offer'] / m:5.1f} {pct('taken', 'offer')} "
                f"| {c['offer king seen']:5d} {pct('taken king seen', 'offer king seen')} | {c['offer king unseen']:5d} "
                f"{pct('taken king unseen', 'offer king unseen')} | {100 * c['king moves'] / m:5.1f} | "
                f"{c['walk-in king']:3d} {c['walk-in king capture']:3d} {c['walk-in other'] + c['walk-in other capture']:3d}")

    head = ('  team                  games  moves | blind check on offer: positions, per 100 moves, taken | with the king seen, taken '
            '| king unseen, taken | king moves per 100 | fatal unforced: king step, king capture, other man')
    print(f"views recomputed {checked['views']}, differing from the replay {checked['views that differ']}")
    print('\n1. Every team in these folders, all versions together (teams with 10 games or more)')
    print(head)
    for name, c in sorted(by_team.items(), key=lambda kv: -kv[1]['games']):
        if c['games'] >= 10:
            print(line(name + ('*' if name in top else ''), c))
    print(f'\n2. {team} v{"/".join(sorted(versions))} against the listed top teams, and those teams in the same games')
    print(head)
    print(line(team, duel['us']))
    print(line('the top teams', duel['them']))


if __name__ == '__main__':
    main()
