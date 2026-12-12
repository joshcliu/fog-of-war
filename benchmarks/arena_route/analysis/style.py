#!/usr/bin/env python3
"""How bots differ in the positions they keep: defence, exposure and what each side can see.

For each bot, averaged over its positions at a few plies (the position before that ply's move):

  defended      share of its knights, bishops, rooks and queens protected by another own piece
  loose         its pieces (not pawns, not king) attacked by an enemy piece and not defended
  loose unseen  the same, counting only attackers it cannot see
  en prise      its pieces attacked by a cheaper enemy piece
  seen by opp   share of its men the opponent sees;  sees opp: share of the opponent's men it sees
  aims unseen   enemy pieces (not pawns) it attacks with a piece the opponent cannot see
  advanced      mean rank of its pieces (not pawns, not king) counted from its own back rank (0-7)

and, over whole games, what happens when an unseen piece captures one of its men:

  exchanges per game, and the share it loses, breaks even on or wins.

  .venv/bin/python style.py data/quality-games-2026-11-23 [NAME ...]
"""
import collections
import gzip
import json
from pathlib import Path
import sys

import chess

sys.path.insert(0, str(Path.cwd() / 'vendor' / 'mit-starter'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from referee import FowBoard  # noqa: E402
from material_flow import exchanges, FILES, VALUE  # noqa: E402

PLIES = (16, 30, 44, 60, 80)
PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def snapshot(board, frame, color):
    side, other = ('white', 'black') if color else ('black', 'white')
    truth, mine_view, their_view = frame['board'], frame[side], frame[other]
    own = [s for s, p in board.piece_map().items() if p.color == color]
    enemy = [s for s, p in board.piece_map().items() if p.color != color]
    pieces = [s for s in own if board.piece_type_at(s) in PIECES]
    defended = loose = loose_unseen = en_prise = 0
    for s in pieces:
        guard = bool(board.attackers(color, s))
        attackers = list(board.attackers(not color, s))
        defended += guard
        if attackers and not guard:
            loose += 1
            if all(mine_view[a] != truth[a] for a in attackers):
                loose_unseen += 1
        if any(VALUE[board.piece_type_at(a)] < VALUE[board.piece_type_at(s)] for a in attackers):
            en_prise += 1
    aims = 0
    for s in enemy:
        if board.piece_type_at(s) not in PIECES:
            continue
        if any(their_view[a] != truth[a] for a in board.attackers(color, s)):
            aims += 1
    rank = [chess.square_rank(s) if color else 7 - chess.square_rank(s) for s in pieces]
    return dict(
        defended=defended / len(pieces) if pieces else None, loose=loose, looseUnseen=loose_unseen, enPrise=en_prise,
        seenByOpp=sum(their_view[s] == truth[s] for s in own) / len(own),
        seesOpp=sum(mine_view[s] == truth[s] for s in enemy) / len(enemy) if enemy else None,
        aimsUnseen=aims, advanced=sum(rank) / len(rank) if rank else None, pieces=len(pieces))


def main():
    corpus = Path(sys.argv[1])
    names = sys.argv[2:] or ['Greek Gift', 'Fogitos']
    stats = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list)))
    hits = collections.defaultdict(lambda: collections.Counter())
    played = collections.Counter()
    for name in FILES:
        with gzip.open(corpus / name, 'rt') as handle:
            for line in handle:
                game = json.loads(line)
                players, moves, frames = game['players'], game['moves'], game['frames']
                keys = {}
                for side in ('white', 'black'):
                    p = players[side]
                    k = [p['name'] if p['name'] in names else None, 'field' if p['name'] != 'Greek Gift' else None]
                    if p['name'] == 'Fogitos' and p['version'] >= 7:
                        k.append('Fogitos v7+')
                    keys[side] = [x for x in k if x]
                    for x in keys[side]:
                        played[x] += 1
                board = FowBoard()
                for ply, uci in enumerate(moves):
                    if ply in PLIES:
                        for side, color in (('white', True), ('black', False)):
                            snap = snapshot(board, frames[ply], color)
                            for x in keys[side]:
                                for field, value in snap.items():
                                    if value is not None:
                                        stats[x][ply][field].append(value)
                    board.push(board.parse_uci(uci))
                events, _ = exchanges(game)
                for e in events:
                    if e.get('seen') is not False:
                        continue
                    victim = 'white' if e['victim'] else 'black'
                    for x in keys[victim]:
                        hits[x]['lost' if e['net'] < 0 else 'even' if e['net'] == 0 else 'won'] += 1
                        hits[x]['pawns'] += e['net']
    fields = ('defended', 'loose', 'looseUnseen', 'enPrise', 'seenByOpp', 'seesOpp', 'aimsUnseen', 'advanced', 'pieces')
    for x in names + ['Fogitos v7+', 'field']:
        if not played[x]:
            continue
        print(f'\n{x}: {played[x]} games')
        print(f"  {'ply':>4s}" + ''.join(f'{f:>13s}' for f in fields))
        for ply in PLIES:
            row = stats[x][ply]
            print(f'  {ply:4d}' + ''.join(f'{sum(row[f]) / max(len(row[f]), 1):13.3f}' for f in fields))
        h = hits[x]
        total = h['lost'] + h['even'] + h['won']
        print(f"  unseen capturers started {total / played[x]:.2f} exchanges per game against it: "
              f"lost {100 * h['lost'] / total:.0f}%, even {100 * h['even'] / total:.0f}%, won {100 * h['won'] / total:.0f}%; "
              f"net {h['pawns'] / played[x]:+.2f} pawns per game")


if __name__ == '__main__':
    main()
