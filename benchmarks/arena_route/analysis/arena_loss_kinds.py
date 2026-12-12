#!/usr/bin/env python3
"""How a team's lost arena games ended, from saved public replays: what took the king, and could it be known?

  python arena_loss_kinds.py TEAM VERSIONS "TOP_NAME,TOP_NAME,..." REPLAY_DIR [REPLAY_DIR ...]

VERSIONS is a comma list (e.g. 11,12). A game here ends when the side that has just moved leaves its king to be
taken, so every loss has a last move of ours. That move is put into one of these kinds, from the true position
before it and our own view before it (both in the replay):

  blind check      our king was already attacked by a man on a square we did not see, a move that kept the king
                   existed, and we played something else: we did not know.
  seen check       the same with the attacker in view.
  blind walk-in    our king was not attacked; our move put it (or left it, by moving a shielding man) where a man
                   we did not see takes it.
  seen walk-in     the same with the taker in view.
  no way out       no move kept the king (mate, as far as taking the king goes).

With each loss: its length in plies, the material balance (ours minus theirs, pawns 1, knights and bishops 3,
rooks 5, queens 9) at the end and twenty plies earlier, and whether we were two or more points down for the last
ten plies ("already behind"). Printed for the opponents in the TOP list, for the others, and by opponent.
"""
import collections
import json
import os
import sys

import chess

VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def material(board, white):
    total = sum(VAL[c.lower()] * (1 if c.isupper() else -1) for c in board if c.lower() in VAL)
    return total if white else -total


def kind_of(before, view, move, us):
    """The kind of our last move: before = true position with us to move, view = what we saw then."""
    def takers(b):
        b = b.copy(stack=False)
        b.turn = not us
        king = b.king(us)
        return [m for m in b.pseudo_legal_moves if m.to_square == king]

    checked = takers(before)
    safe = False
    for m in before.pseudo_legal_moves:
        nxt = before.copy(stack=False)
        nxt.push(m)
        if nxt.king(us) is not None and not takers(nxt):
            safe = True
            break
    after = before.copy(stack=False)
    after.push(move)
    hits = takers(after)
    if not hits:
        return 'not a king loss'
    if not safe:
        return 'no way out'
    blind = all(view[m.from_square] == '?' for m in hits)
    if checked:
        return 'blind check' if blind else 'seen check'
    return 'blind walk-in' if blind else 'seen walk-in'


def main():
    team, versions, top = sys.argv[1], set(sys.argv[2].split(',')), set(sys.argv[3].split(','))
    seen, losses, record = set(), [], collections.defaultdict(lambda: [0, 0.])
    for d in sys.argv[4:]:
        for f in sorted(os.listdir(d)):
            if f.startswith('.') or not f.endswith('.json') or f in ('fingerprints.json', 'holes.json') or f in seen:
                continue
            seen.add(f)
            g = json.load(open(os.path.join(d, f)))
            if not isinstance(g, dict) or 'frames' not in g:
                continue
            for colour, other in (('white', 'black'), ('black', 'white')):
                if g.get(colour) != team or str(g.get(colour + 'Version')) not in versions:
                    continue
                if g.get('result') not in ('1-0', '0-1', '1/2-1/2'):
                    continue
                white = colour == 'white'
                score = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[g['result']]
                score = score if white else 1 - score
                record[g[other]][0] += 1
                record[g[other]][1] += score
                if score != 0:
                    continue
                frames = g['frames']
                moves = [x['move'] for x in frames if x.get('move')]
                board = chess.Board()
                for m in moves[:-1]:
                    board.push(chess.Move.from_uci(m))
                us = chess.WHITE if white else chess.BLACK
                if g.get('reason') != 'King capturable' or board.turn != us:
                    kind = 'other end (' + str(g.get('reason')) + ')'
                else:
                    kind = kind_of(board, frames[-2][colour], chess.Move.from_uci(moves[-1]), us)
                end = material(frames[-1]['board'], white)
                earlier = material(frames[max(0, len(frames) - 21)]['board'], white)
                behind = all(material(x['board'], white) <= -2 for x in frames[-11:-1]) if len(frames) > 12 else False
                losses.append(dict(opp=g[other], top=g[other] in top, kind=kind, plies=len(moves), end=end,
                                   earlier=earlier, behind=behind, colour=colour, id=g['id']))
    for label, group in (('against the listed top teams', [x for x in losses if x['top']]),
                         ('against the others', [x for x in losses if not x['top']])):
        games = sum(n for o, (n, s) in record.items() if (o in top) == (label.startswith('against the listed')))
        points = sum(s for o, (n, s) in record.items() if (o in top) == (label.startswith('against the listed')))
        if not games:
            continue
        print(f'\n{team} v{"/".join(sorted(versions))} {label}: {games} games, {100 * points / games:.1f}%, {len(group)} lost')
        kinds = collections.Counter(x['kind'] for x in group)
        for k, n in kinds.most_common():
            sub = [x for x in group if x['kind'] == k]
            print(f'  {n:3d}  {k:16s} already behind {sum(x["behind"] for x in sub):2d}; material at the end '
                  f'{sum(x["end"] for x in sub) / n:+5.1f}, twenty plies earlier {sum(x["earlier"] for x in sub) / n:+5.1f}; '
                  f'median length {sorted(x["plies"] for x in sub)[n // 2]} plies')
        level = [x for x in group if not x['behind']]
        print(f'  lost without being two points down over the last ten plies: {len(level)} of {len(group)} '
              f'({", ".join(f"{k} {n}" for k, n in collections.Counter(x["kind"] for x in level).most_common())})')
    print('\nby opponent: games, score, lost | kinds of the losses')
    for o, (n, s) in sorted(record.items(), key=lambda kv: -kv[1][0]):
        mine = [x for x in losses if x['opp'] == o]
        if n >= 4:
            print(f'  {o[:20]:20s}{"*" if o in top else " "} {n:3d} {100 * s / n:5.1f}% {len(mine):3d} | '
                  + ', '.join(f'{k} {c}' for k, c in collections.Counter(x['kind'] for x in mine).most_common()))


if __name__ == '__main__':
    main()
