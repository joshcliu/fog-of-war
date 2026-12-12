#!/usr/bin/env python3
"""The first lasting leads a team LOST, one line each, and a summary of the exchanges behind them.

  python lead_cases.py TEAMS DIR [DIR ...] [--lead 3] [--show 40] [--kind "capture answered"] [--seen]

TEAMS: comma-separated team (or arm) names. For each game in which one of them lost the first lasting lead (as
lead_origin.py defines it): ply, class, whether the capturing man was in our view, the man lost, material from
our seat two frames before / before / after, and the moves around the capture. For "capture answered" also what
our own capture took and with what, so that a knowing losing exchange (rook takes defended pawn) can be told
from a trade that only crossed the line. Summary: counts by (what we took, what we lost), by material before
our capture, and by ply band. Reads saved files only.
"""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in  # noqa: E402
from lead_origin import classify, material, V  # noqa: E402


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    teams = set(args[0].split(','))
    dirs = [a for a in args[1:] if os.path.isdir(a)]
    lead, show, only_kind, only_seen = 3, 40, None, '--seen' in sys.argv
    for i, a in enumerate(sys.argv):
        if a == '--lead':
            lead = int(sys.argv[i + 1])
        if a == '--show':
            show = int(sys.argv[i + 1])
        if a == '--kind':
            only_kind = sys.argv[i + 1]
    S = collections.Counter()
    pairs = collections.Counter()
    before = collections.Counter()
    shown = 0
    games = 0
    for g in games_in(dirs):
        fr = g['frames']
        n = len(fr)
        if n < 12:
            continue
        ours = [c for c in ('white', 'black') if g[c] in teams]
        if not ours:
            continue
        games += len(ours)
        m = [material(f['board']) for f in fr]
        first = None
        for i in range(1, n):
            if abs(m[i]) >= lead and abs(m[i - 1]) < lead:
                j = min(n - 1, i + 4)
                if all(abs(m[k]) >= lead and (m[k] > 0) == (m[i] > 0) for k in range(i, j + 1)):
                    first = i
                    break
        if first is None:
            continue
        for colour in ours:
            white = colour == 'white'
            if (m[first] > 0) == white:
                continue                       # we won this lead
            S['leads lost'] += 1
            c = classify(fr, first, not white)
            if not c:
                S['unclassified'] += 1
                continue
            kind, seen, x = c
            S[f"{kind} ({'seen' if seen else 'unseen'})"] += 1
            sign = 1 if white else -1
            mat = [sign * m[k] for k in (max(0, first - 3), first - 2, first - 1, first)]
            took = ''
            if kind == 'capture answered':
                gone = sign * (m[first - 1] - m[first - 2])       # what our capture won
                took = f"we took {gone} with {x.upper()} ({V[x]}): net {gone - V[x]:+d}"
                pairs[(gone, V[x], 'seen' if seen else 'unseen')] += 1
                before['ahead by 1+' if mat[1] >= 1 else 'level' if mat[1] == 0 else 'behind by 1-2' if mat[1] >= -2 else 'behind by 3+'] += 1
            band = 'ply 1-39' if first < 40 else 'ply 40-79' if first < 80 else 'ply 80+'
            S[band] += 1
            if (only_kind and kind != only_kind) or (only_seen and not seen):
                continue
            if shown < show:
                shown += 1
                moves = ' '.join((fr[k].get('move') or '-') for k in range(max(1, first - 4), min(n, first + 3)))
                opp = g['black' if white else 'white']
                print(f"  ply {first:3d} {kind:16s} {'seen  ' if seen else 'unseen'} lost {x.upper()} | material {mat[0]:+d} {mat[1]:+d} {mat[2]:+d} -> {mat[3]:+d} | {took:34s} | {moves} | vs {str(opp)[:16]} {g['result']} {'W' if white else 'B'}")
    print(f"{sorted(teams)}: {games} games, {S['leads lost']} first leads lost ({100 * S['leads lost'] / max(1, games):.0f} per 100 games)")
    for k in sorted(S, key=lambda k: -S[k]):
        if k != 'leads lost':
            print(f"    {k:28s} {S[k]:4d}  {100 * S[k] / max(1, games):5.1f} per 100 games")
    if pairs:
        print("  capture answered: (points our capture took, value of the man we lost, capturer seen) -> count")
        for k in sorted(pairs, key=lambda k: -pairs[k]):
            print(f"    took {k[0]} with a man worth {k[1]}, retaken by a {k[2]} man: {pairs[k]}")
        print("  material before our capture:", dict(before))


if __name__ == '__main__':
    main()
