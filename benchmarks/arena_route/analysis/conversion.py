#!/usr/bin/env python3
"""Do teams win the games they stand to win? (arena_accuracy.py's move file and the replays' results.)

  python conversion.py ACCURACY.jsonl MIN_GAMES LEVEL RUN DIR [DIR ...] [--against "TEAM,TEAM"] [--list "TEAM,TEAM"]

A side "stood to win" a game if the full-board engine's score before its move was LEVEL or more (for example 0.8)
on RUN own turns in a row; it "stood to lose" if the score was -LEVEL or less on RUN own turns in a row. The
first of the two to happen names the game. Per team and version with MIN_GAMES games:
  stood to win    share of games; of them won, drawn, lost; the own turn it was first reached (median)
  stood to lose   share of games; of them won, drawn, lost
  neither         share of games; won, drawn, lost
  reached both    games in which the side stood to win and later stood to lose (thrown), and the reverse (saved)
With --against: only games against the listed teams.
With --list: for the listed teams one line per game that stood to win and was not won: the result, the plies,
the own turn it first stood to win, and the largest own error after that (ply, move, score before, what it gave
away, and what followed on the board: king lost, the moved man taken, another man taken, or nothing taken; with
"unseen" when the taker's square was not in our view before the move).
"""
import collections
import glob
import gzip
import json
import os
import statistics
import sys

SQ = {f + r: 8 * j + i for i, f in enumerate('abcdefgh') for j, r in enumerate('12345678')}

def main():
    args = sys.argv[1:]
    against = listed = None
    if '--list' in args:
        k = args.index('--list'); listed = set(args[k + 1].split(',')); del args[k:k + 2]
    if '--against' in args:
        k = args.index('--against'); against = set(args[k + 1].split(',')); del args[k:k + 2]
    acc, least, level, run, dirs = args[0], int(args[1]), float(args[2]), int(args[3]), args[4:]
    paths = {}
    for d in dirs:
        for f in glob.glob(d + '/*.json*'):
            paths.setdefault(os.path.basename(f), f)
    games = collections.defaultdict(lambda: collections.defaultdict(list))
    who = {}
    for line in open(acc):
        m = json.loads(line)
        side = m['ply'] % 2
        games[m['game']][side].append((m['ply'], m['before'], m['error'], m.get('fatal')))
        who[(m['game'], side)] = (m['team'], m['version'], m['against'])
    S = collections.defaultdict(collections.Counter)
    T = collections.defaultdict(list)
    notes = []
    for gid, sides in games.items():
        if gid not in paths:
            continue
        f = paths[gid]
        try:
            g = json.load(gzip.open(f, 'rt') if f.endswith('.gz') else open(f))
        except Exception:
            continue
        result = g.get('result')
        if result not in ('1-0', '0-1', '1/2-1/2'):
            continue
        for side, moves in sides.items():
            team, version, other = who[(gid, side)]
            if against and other not in against:
                continue
            key = (team, version)
            out = 'drawn' if result == '1/2-1/2' else 'won' if (result == '1-0') == (side == 0) else 'lost'
            moves.sort()
            up = down = 0
            first = None
            events = []
            first_ply = None
            for turn, (ply, before, _, _) in enumerate(moves, 1):
                up = up + 1 if before >= level else 0
                down = down + 1 if before <= -level else 0
                if up == run and (not events or events[-1] != 'win'):
                    events.append('win')
                    if first is None:
                        first = turn; first_ply = ply
                if down == run and (not events or events[-1] != 'lose'):
                    events.append('lose')
            s = S[key]
            s['games'] += 1
            name = 'neither' if not events else 'stood to ' + events[0]
            s[name] += 1
            s[name + ' ' + out] += 1
            if events and events[0] == 'win':
                T[key].append(first)
                s['thrown'] += 'lose' in events
            if events and events[0] == 'lose':
                s['saved'] += 'win' in events
            if listed and team in listed and events and events[0] == 'win' and out != 'won':
                fr = g['frames']; L = len(fr) - 1
                later = [mv for mv in moves if mv[0] >= first_ply]
                ply, before, error, fatal = max(later, key=lambda mv: mv[2])
                colour = 'white' if side == 0 else 'black'
                view0 = fr[ply].get(colour) or ''
                mine = fr[ply + 1]['move']
                what = 'nothing taken'
                if fatal:
                    what = 'king lost'
                elif ply + 2 <= L and fr[ply + 2].get('move'):
                    reply = fr[ply + 2]['move']
                    rf, rt = SQ[reply[:2]], SQ[reply[2:4]]
                    if fr[ply + 1]['board'][rt] != '-':
                        what = ('the moved man' if rt == SQ[mine[2:4]] else 'another man') + ' (' + fr[ply + 1]['board'][rt].lower() + ') taken' \
                               + (', taker unseen' if len(view0) == 64 and view0[rf] == '?' else ', taker seen')
                big = sum(1 for mv in later if mv[2] >= .3)
                notes.append(f"{team} v{version} {gid} against {other}: {out} in {L} plies; stood to win from own turn {first}; largest error after: ply {ply} "
                             f"{fr[ply]['board'][SQ[mine[:2]]]}{mine} from {before:+.2f} gave {error:.2f}, {what}; errors of 0.3 or more after: {big}")
    for key, s in sorted(S.items(), key=lambda kv: -(kv[1]['stood to win won'] / max(1, kv[1]['stood to win']))):
        n = s['games']
        if n < least:
            continue
        print(f"{key[0]} v{key[1]}: {n} games")
        for name in ('stood to win', 'stood to lose', 'neither'):
            k = s[name]
            tail = ''
            if name == 'stood to win' and T[key]:
                tail = f"; first reached at own turn {statistics.median(T[key]):.0f} (median); later stood to lose in {s['thrown']}"
            if name == 'stood to lose':
                tail = f"; later stood to win in {s['saved']}"
            print(f"  {name:14s} {100 * k / n:5.1f}% of games ({k}): won {s[name + ' won']}, drawn {s[name + ' drawn']}, lost {s[name + ' lost']}"
                  f" = {100 * (s[name + ' won'] + s[name + ' drawn'] / 2) / max(1, k):.0f}%{tail}")
    for line in sorted(notes):
        print(line)


if __name__ == '__main__':
    main()
