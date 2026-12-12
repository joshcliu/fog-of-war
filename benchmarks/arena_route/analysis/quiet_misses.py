#!/usr/bin/env python3
"""What the "quiet" large errors are (arena_accuracy.py's move file and the replays): the unforced errors after
which the reply neither takes a man nor ends the game. An engine that sees the board names the move that was
there and what the played move allows.

  python quiet_misses.py ACCURACY.jsonl SIZE MIN_LIVE DEPTH "TEAM,TEAM,..."|* DIR [DIR ...] [--list "TEAM"]

Same set as big_errors.py's kinds "quiet" and "king attacked": a live own move (score before above -0.7) giving
away SIZE or more after an opponent move that gave away less than 0.15, the king not left to be taken, and the
reply played not a capture. Each is put into one kind, the first that fits:
  missed take, seen     the engine's move takes a man that stood in our view (by the man: queen, rook, minor, pawn)
  missed take, unseen   the engine's move takes a man we did not see (not a miss a fog player could avoid)
  missed mate           the score before was a forced mate for us and the played move let it go
  left a man            after the played move the engine's reply takes one of our men (the opponent did not):
                        the man just moved / another man; with the taker in our view or not
  let in a mate         after the played move the engine has a forced mate against us
  let in a check        the engine's reply gives check (no capture)
  slow                  none of these
Beside each kind: the share "punished" (two plies on we are 0.2 or more below the score before the move).
Per team and version with MIN_LIVE live moves: every kind per 100 live own moves.
With --list TEAM: one line per error of that team (game, ply, move played, engine's move, kind, scores).
Needs python-chess and Stockfish.
"""
import collections
import glob
import gzip
import json
import os
import sys

import chess
import chess.engine

SF = '/mnt/md0/jcliu/fow-arena-route/sf-fast-sse2/src/stockfish'
NAME = {'q': 'queen', 'r': 'rook', 'n': 'minor', 'b': 'minor', 'p': 'pawn', 'k': 'king'}


def board_of(text, white_to_move):
    b = chess.Board(None)
    for q, c in enumerate(text):
        if c not in '-?':
            b.set_piece_at(q, chess.Piece.from_symbol(c))
    b.turn = white_to_move
    return b


def main():
    args = sys.argv[1:]
    listed = None
    if '--list' in args:
        k = args.index('--list'); listed = set(args[k + 1].split(',')); del args[k:k + 2]
    acc, size, least, depth, teams, dirs = args[0], float(args[1]), int(args[2]), int(args[3]), args[4], args[5:]
    only = None if teams == '*' else set(teams.split(','))
    games = collections.defaultdict(dict)
    for line in open(acc):
        m = json.loads(line)
        games[m['game']][m['ply']] = m
    paths = {}
    for d in dirs:
        for f in glob.glob(d + '/*.json*'):
            paths.setdefault(os.path.basename(f), f)
    engine = chess.engine.SimpleEngine.popen_uci(SF)
    engine.configure({'Threads': 1, 'Hash': 64})
    S = collections.defaultdict(collections.Counter)
    lines = []
    for gid, mv in sorted(games.items()):
        if gid not in paths:
            continue
        g = None
        for ply, m in sorted(mv.items()):
            key = (m['team'], m['version'])
            if only and m['team'] not in only:
                continue
            if m['before'] <= -.7:
                continue
            S[key]['live'] += 1
            prev = mv.get(ply - 1)
            if m['error'] < size or (prev and prev['error'] >= .15) or m.get('fatal'):
                continue
            if g is None:
                f = paths[gid]
                g = json.load(gzip.open(f, 'rt') if f.endswith('.gz') else open(f))
            fr = g['frames']; L = len(fr) - 1
            white = ply % 2 == 0
            colour = 'white' if white else 'black'
            view0 = fr[ply].get(colour) or ''
            mine = fr[ply + 1]['move']
            after = fr[ply + 1]['board']
            if ply + 2 <= L and fr[ply + 2].get('move'):
                reply = fr[ply + 2]['move']
                if after[chess.parse_square(reply[2:4])] != '-':
                    continue                        # the reply took a man: big_errors.py's other kinds
            b0 = board_of(fr[ply]['board'], white)
            if not b0.is_valid():
                continue
            try:
                i0 = engine.analyse(b0, chess.engine.Limit(depth=depth))
            except Exception:
                continue
            best = (i0.get('pv') or [None])[0]
            s0 = i0['score'].pov(white)
            kind = None
            if best is not None and fr[ply]['board'][best.to_square] != '-':
                man = fr[ply]['board'][best.to_square].lower()
                seen = len(view0) == 64 and view0[best.to_square] != '?'
                kind = f"missed take, {'seen' if seen else 'unseen'} ({NAME.get(man, 'man')})"
                group = 'missed take, seen' if seen else 'missed take, unseen'
            elif s0.is_mate() and s0.mate() > 0:
                kind = group = 'missed mate'
            reply_best = None
            if kind is None:
                b1 = board_of(after, not white)
                group = kind = 'slow'
                if b1.is_valid():
                    try:
                        i1 = engine.analyse(b1, chess.engine.Limit(depth=depth))
                    except Exception:
                        i1 = None
                    if i1 is not None:
                        reply_best = (i1.get('pv') or [None])[0]
                        s1 = i1['score'].pov(not white)
                        if reply_best is not None and after[reply_best.to_square] != '-':
                            moved = reply_best.to_square == chess.parse_square(mine[2:4])
                            seen = len(view0) == 64 and view0[reply_best.from_square] != '?'
                            group = 'left a man'
                            kind = f"left {'the moved man' if moved else 'another man'}, taker {'seen' if seen else 'unseen'}"
                        elif s1.is_mate() and s1.mate() > 0:
                            kind = group = 'let in a mate'
                        elif reply_best is not None and b1.gives_check(reply_best):
                            kind = group = 'let in a check'
            later = mv.get(ply + 2)
            punished = later is not None and later['before'] <= m['before'] - .2
            S[key]['all'] += 1
            S[key][group] += 1
            S[key]['kind ' + kind] += 1
            S[key]['punished ' + group] += punished
            if listed and m['team'] in listed:
                lines.append(f"{m['team']} v{m['version']} {gid} ply {ply} against {m['against']}: played {mine}, engine {best.uci() if best else '-'}"
                             f"{', reply ' + reply_best.uci() if reply_best else ''}: {kind}; before {m['before']:+.2f}, gave {m['error']:.2f}, {'punished' if punished else 'not punished'}")
    engine.quit()
    groups = ('missed take, seen', 'missed take, unseen', 'missed mate', 'left a man', 'let in a mate', 'let in a check', 'slow')
    for key, s in sorted(S.items(), key=lambda kv: kv[1]['all'] / max(1, kv[1]['live'])):
        live = s['live']
        if live < least:
            continue
        print(f"{key[0]} v{key[1]}: {live} live moves; quiet unforced errors of {size} or more: {s['all']} = {100 * s['all'] / live:.2f} per 100")
        print('     ' + '; '.join(f"{gname} {100 * s[gname] / live:.2f} (punished {s['punished ' + gname]} of {s[gname]})" for gname in groups if s[gname]))
        print('     ' + '; '.join(f"{k[5:]} {v}" for k, v in sorted(s.items()) if k.startswith('kind ')))
    for line in lines:
        print(line)


if __name__ == '__main__':
    main()
