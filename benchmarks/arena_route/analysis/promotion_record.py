#!/usr/bin/env python3
"""Promotions in long games, per team: who gets a pawn through first and what it is worth.

  python promotion_record.py DIR [DIR ...] [--teams A,B] [--min-games N] [--from-ply 80] [--versus]

Games that reach FROM-PLY. A promotion is a pawn move to the last rank (read from the move text or the board).
Per team: such games and the score in them; share where the team promotes first, the opponent does, nobody
does, with the score in each; ply of the first promotion; was the promoting pawn in the other side's view on
the move before (seen) or not; furthest own pawn rank (1 to 6 steps from its start) at plies 60, 80, 100, and
own pawns left there. Reads saved files only.
"""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in  # noqa: E402


def promotions(frames):
    """[(frame, white?, seen by the other side before the move)]"""
    out = []
    for i in range(1, len(frames)):
        mv = frames[i].get('move')
        if not mv or len(mv) < 4:
            continue
        f0 = (ord(mv[0]) - 97) + 8 * (int(mv[1]) - 1)
        t0 = (ord(mv[2]) - 97) + 8 * (int(mv[3]) - 1)
        man = frames[i - 1]['board'][f0]
        if man == 'P' and t0 >= 56 or man == 'p' and t0 < 8:
            white = man == 'P'
            view = frames[i - 1].get('black' if white else 'white')
            out.append((i, white, None if not view else view[f0] != '?'))
    return out


def pawn_state(board, white):
    ranks = [(s // 8 - 1) if white else (6 - s // 8) for s, c in enumerate(board) if c == ('P' if white else 'p')]
    return (max(ranks) if ranks else 0), len(ranks)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dirs = [a for a in args if os.path.isdir(a)]
    teams, min_games, from_ply, versus = None, 20, 80, '--versus' in sys.argv
    for i, a in enumerate(sys.argv):
        if a == '--teams':
            teams = set(sys.argv[i + 1].split(','))
        if a == '--min-games':
            min_games = int(sys.argv[i + 1])
        if a == '--from-ply':
            from_ply = int(sys.argv[i + 1])
    T = collections.defaultdict(collections.Counter)
    for g in games_in(dirs):
        frames = g['frames']
        n = len(frames)
        res = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[g['result']]
        pr = promotions(frames)
        for colour in ('white', 'black'):
            white = colour == 'white'
            name = g[colour]
            if teams and name not in teams:
                continue
            ver = g.get(colour + 'Version')
            other = g['black' if white else 'white']
            key = f"{name} against {other}" if versus else (f"{name} v{ver}" if ver is not None else name)
            c = T[key]
            score = res if white else 1. - res
            c['all games'] += 1
            c['all score'] += score
            if n - 1 < from_ply:
                continue
            c['games'] += 1
            c['score'] += score
            c['plies'] += n - 1
            first = pr[0] if pr else None
            tag = 'none' if first is None else 'us' if first[1] == white else 'them'
            c[tag] += 1
            c[tag + ' score'] += score
            if first is not None:
                c[tag + ' ply'] += first[0]
                c[tag + ' unseen'] += first[2] is False
            c['our promotions'] += sum(1 for p in pr if p[1] == white)
            c['their promotions'] += sum(1 for p in pr if p[1] != white)
            for ply in (60, 80, 100):
                if ply < n:
                    far, left = pawn_state(frames[ply]['board'], white)
                    far2, left2 = pawn_state(frames[ply]['board'], not white)
                    c[f'n{ply}'] += 1
                    c[f'far{ply}'] += far
                    c[f'left{ply}'] += left
                    c[f'ofar{ply}'] += far2
                    c[f'oleft{ply}'] += left2
    order = sorted((k for k in T if T[k]['games'] >= min_games), key=lambda k: -T[k]['all score'] / T[k]['all games'])
    print(f"Games reaching ply {from_ply}. Per team: all games and score | such games, score | first promotion ours / theirs / none: share (score), mean ply, promoting pawn unseen by the other side | promotions per game ours, theirs | furthest pawn (steps from start) and pawns left at plies 60, 80, 100: ours / theirs")
    for key in order:
        c = T[key]
        n = c['games']

        def part(tag):
            k = c[tag]
            if not k:
                return "  0% (  -)"
            extra = '' if tag == 'none' else f" ply {c[tag + ' ply'] / k:3.0f} unseen {100 * c[tag + ' unseen'] / k:3.0f}%"
            return f"{100 * k / n:3.0f}% ({100 * c[tag + ' score'] / k:3.0f}%)" + extra
        pawns = ' '.join(f"{c[f'far{p}'] / max(1, c[f'n{p}']):3.1f}/{c[f'ofar{p}'] / max(1, c[f'n{p}']):3.1f} {c[f'left{p}'] / max(1, c[f'n{p}']):3.1f}/{c[f'oleft{p}'] / max(1, c[f'n{p}']):3.1f}" for p in (60, 80, 100))
        print(f"  {key:30s} {c['all games']:4d} {100 * c['all score'] / c['all games']:5.1f}% | {n:4d} {100 * c['score'] / n:5.1f}% | ours {part('us')} | theirs {part('them')} | none {part('none')} | {c['our promotions'] / n:4.2f} {c['their promotions'] / n:4.2f} | {pawns}")


if __name__ == '__main__':
    main()
