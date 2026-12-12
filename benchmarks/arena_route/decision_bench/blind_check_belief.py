#!/usr/bin/env python3
"""Does the belief hold the true board when the opponent has just attacked our king from the fog?

  python blind_check_belief.py GATE_DIR ARM [ARM ...]

GATE_DIR holds events.txt (per game side: G id side; then O observation, T true FEN and A our move per turn) and the
belief replay's outputs ARM-0.txt .. ARM-9.txt (game side ply boards tracked weight-against-even rank ...). A turn is
a blind check when, on the true board, our king is attacked and every attacker stands on a square the observation
shows as unseen. Per arm, for blind-check turns and for all other turns from ply 20 on: turns, share still tracked,
the geometric mean of the true board's weight against an even share (tracked turns), share among the 32 and the 256
heaviest, and share at under a tenth of an even share or lost.
"""
import collections
import glob
import math
import sys

import chess


def main():
    gate, arms = sys.argv[1], sys.argv[2:]
    kind = {}
    game = side = None
    obs = None
    for line in open(f'{gate}/events.txt'):
        t = line.split(None, 1)
        if not t:
            continue
        if t[0] == 'G':
            game, side = t[1].split()[:2]
        elif t[0] == 'O':
            obs = t[1].strip()
        elif t[0] == 'T':
            board = chess.Board(t[1].strip())
            me = chess.WHITE if side == 'w' else chess.BLACK
            if board.turn != me:
                continue
            ply = 2 * (board.fullmove_number - 1) + (0 if me == chess.WHITE else 1)
            king = board.king(me)
            attackers = list(board.attackers(not me, king)) if king is not None else []
            # the observation is written rank 1 first from White's side? decide by where our king shows
            blind = False
            if attackers and obs and len(obs) >= 64:
                def seen(sq):
                    for index in (sq, sq ^ 56):
                        pass
                    return None
                # find the orientation in which our king's square holds a king letter
                orient = None
                for flip in (0, 56):
                    ch = obs[king ^ flip]
                    if ch in 'Kk':
                        orient = flip
                        break
                if orient is not None:
                    blind = all(obs[a ^ orient] == '?' for a in attackers)
            kind[(game, side, ply)] = 2 if blind else 1 if attackers else 0
    names = {2: 'blind check (all attackers unseen)', 1: 'king attacked, attacker seen', 0: 'king not attacked'}
    print('turns in events:', collections.Counter(names[v] for v in kind.values()))
    for arm in arms:
        stats = collections.defaultdict(lambda: [0, 0, 0., 0, 0, 0])
        for path in sorted(glob.glob(f'{gate}/{arm}-[0-9].txt')):
            for line in open(path):
                t = line.split()
                if len(t) < 7 or t[0] in 'RQK' or not t[2].lstrip('-').isdigit():
                    continue
                ply = int(t[2])
                key = (t[0], t[1], ply)
                if ply < 20 or key not in kind:
                    continue
                s = stats[kind[key]]
                n, tracked, weight, rank = int(t[3]), t[4] == '1', float(t[5]), int(t[6])
                s[0] += 1
                if tracked and weight > 0:
                    s[1] += 1; s[2] += math.log(weight); s[3] += rank < 32; s[4] += rank < 256
                    s[5] += weight < .1
                else:
                    s[5] += 1
        print(arm)
        for k in (2, 1, 0):
            s = stats[k]
            if s[0]:
                print(f"  {names[k]:36s} turns {s[0]:6d}  tracked {100 * s[1] / s[0]:5.1f}%  weight against even {math.exp(s[2] / max(1, s[1])):6.2f}  "
                      f"among 32 {100 * s[3] / s[0]:5.1f}%  among 256 {100 * s[4] / s[0]:5.1f}%  under a tenth of even or lost {100 * s[5] / s[0]:5.1f}%")


if __name__ == '__main__':
    main()
