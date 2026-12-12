#!/usr/bin/env python3
"""Before a king is lost: what an engine that sees the whole board says, beside our own search value.

  python true_eval_path.py study RUN ARM candidate|opponent [DEPTH]
  python true_eval_path.py arena TEAM VERSIONS "OPPONENT,OPPONENT" DIR [DIR ...]      (VERSIONS and the list may be *)

For every game the side lost with its king capturable (42 plies or more), at its own turns 1, 2, 3, 4, 6, 8,
12, 16 and 24 before the end: Stockfish on the true board at fixed depth (ordinary chess, from the side's point
of view, as a score between -1 and 1 by 2/(1+10^(-cp/400))-1; mates count as -1 or 1), the material balance,
and in a study the search's own value on that turn (kingValueSearched). Positions ordinary chess does not
allow (the side not to move is attacked on its king) are skipped. Then, for the turn 12 before the end, the
games by engine score and search value side by side.

The engine knows the board and plays ordinary chess: it does not say what a fog player could know. It answers
one thing: was the position still sound when our search already called it lost?
"""
import collections
import glob
import gzip
import json
import os
import statistics
import sys

import chess
import chess.engine

SF = '/mnt/md0/jcliu/fow-arena-route/sf-fast-sse2/src/stockfish'
VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
BACK = [1, 2, 3, 4, 6, 8, 12, 16, 24]


def balance(text, white):
    return sum(VAL[c.lower()] * (1 if c.isupper() == white else -1) for c in text if c not in '-?')


def board_of(text, white_to_move):
    b = chess.Board(None)
    for q, c in enumerate(text):
        if c not in '-?':
            b.set_piece_at(q, chess.Piece.from_symbol(c))
    b.turn = white_to_move
    return b


def score(engine, text, white, depth):
    b = board_of(text, white)
    if b.king(chess.WHITE) is None or b.king(chess.BLACK) is None or not b.is_valid():
        return None
    try:
        info = engine.analyse(b, chess.engine.Limit(depth=depth))
    except Exception:
        return None
    s = info['score'].pov(chess.WHITE if white else chess.BLACK)
    if s.is_mate():
        return 1. if s.mate() > 0 else -1.
    return 2. / (1. + 10. ** (-s.score() / 400.)) - 1.


def med(xs):
    return '%6.2f' % statistics.median(xs) if xs else '     -'


def main():
    mode = sys.argv[1]
    jobs = []        # (frames, white, metrics or None)
    if mode == 'study':
        run, arm, who = sys.argv[2:5]
        depth = int(sys.argv[5]) if len(sys.argv) > 5 else 10
        for r in map(json.loads, open(run + '/rows.jsonl')):
            if r['arm'] != arm or r['reason'] != 'King capturable':
                continue
            if r['points'] != (0 if who == 'candidate' else 1):
                continue
            name = '%s-%03d-%s' % (arm, r['pair'], r['color'])
            g = json.load(gzip.open(f'{run}/games/{name}.json.gz', 'rt'))
            f = f'{run}/metrics/{name}.{who}.jsonl'
            ms = [json.loads(l) for l in open(f) if l.strip()] if os.path.exists(f) else []
            ms = [m for m in ms if 'kingValueSearched' in m]
            white = (r['color'] == 'white') == (who == 'candidate')
            jobs.append((g['frames'], white, ms))
        title = f'{run} {arm} {who}'
    else:
        team, vers, opp = sys.argv[2:5]
        depth = 10
        seen = set()
        for d in sys.argv[5:]:
            for f in sorted(glob.glob(d + '/*.json*')):
                base = os.path.basename(f)
                if base in seen:
                    continue
                try:
                    g = json.load(gzip.open(f, 'rt') if f.endswith('.gz') else open(f))
                except Exception:
                    continue
                if not (isinstance(g, dict) and 'frames' in g):
                    continue
                seen.add(base)
                for colour in ('white', 'black'):
                    other = 'black' if colour == 'white' else 'white'
                    if g[colour] != team or (opp != '*' and g[other] not in opp.split(',')):
                        continue
                    if vers != '*' and str(g.get(colour + 'Version')) not in vers.split(','):
                        continue
                    white = colour == 'white'
                    if g.get('reason') != 'King capturable' or g['result'] == '1/2-1/2' or (g['result'] == '1-0') == white:
                        continue
                    jobs.append((g['frames'], white, None))
        title = f'{team} v{vers} against {opp}'
    engine = chess.engine.SimpleEngine.popen_uci(SF)
    engine.configure({'Threads': 1, 'Hash': 64})
    E = {b: [] for b in BACK}; M = {b: [] for b in BACK}; V = {b: [] for b in BACK}
    cross = collections.Counter()
    drop = []        # largest fall of the engine score between consecutive own turns in the last 24, and how far from the end
    n = 0
    for frames, white, ms in jobs:
        L = len(frames) - 1
        if L < 42:
            continue
        own = [k for k in range(L) if (k % 2 == 0) == white]        # positions in which the side is to move
        if len(own) < 26:
            continue
        n += 1
        path = {}
        for b in range(1, 25):
            k = own[-b]
            path[b] = score(engine, frames[k]['board'], white, depth)
        for b in BACK:
            k = own[-b]
            if path[b] is not None:
                E[b].append(path[b])
            M[b].append(balance(frames[k]['board'], white))
            if ms and len(ms) >= b:
                V[b].append(ms[-b]['kingValueSearched'])
        falls = [(path[b + 1] - path[b], b) for b in range(1, 24) if path[b] is not None and path[b + 1] is not None]
        if falls:
            drop.append(max(falls))
        if path[12] is not None:
            eb = 'engine: winning (over 0.3)' if path[12] > .3 else 'engine: level (-0.3 to 0.3)' if path[12] >= -.3 else 'engine: worse (-0.3 to -0.7)' if path[12] >= -.7 else 'engine: lost (under -0.7)'
            vb = ''
            if ms and len(ms) >= 12:
                v = ms[-12]['kingValueSearched']
                vb = 'search: -0.2 or better' if v >= -.2 else 'search: -0.2 to -0.6' if v >= -.6 else 'search: under -0.6'
            cross[(eb, vb)] += 1
    engine.quit()
    print(f'{title}: {n} lost kings in games of 42 plies or more; engine depth {depth}')
    print('   own turns before the end     : ' + ' '.join('%6d' % b for b in BACK))
    print('   engine on the true board, med: ' + ' '.join(med(E[b]) for b in BACK))
    print('   share the engine calls level or better (-0.3 up): ' + ' '.join('%5.0f%%' % (100 * sum(x >= -.3 for x in E[b]) / len(E[b])) if E[b] else '     -' for b in BACK))
    print('   share the engine calls lost (under -0.7)        : ' + ' '.join('%5.0f%%' % (100 * sum(x < -.7 for x in E[b]) / len(E[b])) if E[b] else '     -' for b in BACK))
    print('   material balance, mean       : ' + ' '.join('%6.1f' % statistics.mean(M[b]) if M[b] else '     -' for b in BACK))
    if any(V.values()):
        print('   our search value, median     : ' + ' '.join(med(V[b]) for b in BACK))
        print('   share our search calls under -0.6: ' + ' '.join('%5.0f%%' % (100 * sum(x < -.6 for x in V[b]) / len(V[b])) if V[b] else '     -' for b in BACK))
    print('   twelve own turns before the end:')
    for key in sorted(cross):
        print(f'      {key[0]:30s} {key[1]:24s} {cross[key]:4d}')
    if drop:
        big = [d for d in drop if d[0] >= .5]
        print(f'   largest one-turn fall of the engine score in the last 24 own turns: median {statistics.median([d[0] for d in drop]):.2f}; '
              f'a fall of 0.5 or more in {len(big)} of {len(drop)} games, at a median {statistics.median([d[1] for d in big]) if big else 0:.0f} own turns before the end')
        hist = collections.Counter('1-2' if d[1] <= 2 else '3-5' if d[1] <= 5 else '6-10' if d[1] <= 10 else '11-23' for d in big)
        print('      where those falls happen (own turns before the end):', dict(sorted(hist.items())))


if __name__ == '__main__':
    main()
