#!/usr/bin/env python3
"""How much each team gives away per move, by an engine that sees the whole board. Saved replays or a study's games.

  python arena_accuracy.py MIN_GAMES DEPTH OUT.jsonl DIR [DIR ...] [--only "TEAM,TEAM"]

Every position of every game is scored once by Stockfish at fixed depth as ordinary chess, from the mover's
point of view, as 2/(1+10^(-cp/400))-1 (mate: 1 or -1). A position in which the mover can take the king counts
1; a move that leaves the own king to be taken ends at -1. The error of a move is the score before it minus the
score after it (from the mover's side): what the move gave away against an opponent who sees everything.

Per team and version (MIN_GAMES or more), over "live" own moves (score before the move above -0.7):
  error         mean error per move (hundredths), and moves with an error of 0.3 / 0.6 or more per 100
  by stage      the 0.3 rate for own moves 1-15, 16-30, 31-45, 46 on
  kinds         of the errors of 0.3 or more: king lost at once; another king move; a capture; a pawn move;
                another move of a piece. With each, the share in which the man that then takes (the next move's
                capturer) stood on a square the side did not see
  punished      of the errors of 0.3 or more that did not end the game: the share after which the side is still
                0.2 or more worse at its next turn (the opponent took what was offered)
  takes         of the opponent's errors of 0.3 or more (the side's chances): the share the side kept, its own
                reply giving away less than 0.15

Every move goes to OUT.jsonl (game, ply, team, version, opponent, piece, capture, score before, error) for
later reading. The engine plays ordinary chess with the board in sight: an "error" is not a mistake a fog
player could have known to avoid. The rates compare teams playing the same game under the same fog.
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
STAGES = ((1, 15), (16, 30), (31, 45), (46, 9999))


def board_of(text, white_to_move):
    b = chess.Board(None)
    for q, c in enumerate(text):
        if c not in '-?':
            b.set_piece_at(q, chess.Piece.from_symbol(c))
    b.turn = white_to_move
    return b


def score(engine, text, white, depth):
    """Score for the mover; 1 if it can take the king; None if the board cannot be scored."""
    b = board_of(text, white)
    mine, yours = b.king(white), b.king(not white)
    if mine is None:
        return -1.
    if yours is None:
        return 1.
    if b.attackers(white, yours):
        return 1.
    if not b.is_valid():
        return None
    try:
        info = engine.analyse(b, chess.engine.Limit(depth=depth))
    except Exception:
        return None
    s = info['score'].pov(white)
    if s.is_mate():
        return 1. if s.mate() > 0 else -1.
    return 2. / (1. + 10. ** (-s.score() / 400.)) - 1.


def main():
    args = sys.argv[1:]
    only = None
    if '--only' in args:
        k = args.index('--only'); only = set(args[k + 1].split(',')); del args[k:k + 2]
    least, depth, out, dirs = int(args[0]), int(args[1]), args[2], args[3:]
    engine = chess.engine.SimpleEngine.popen_uci(SF)
    engine.configure({'Threads': 1, 'Hash': 64})
    S = collections.defaultdict(lambda: collections.defaultdict(float))
    seen = set()
    sink = open(out, 'w')
    for d in dirs:
        for f in sorted(glob.glob(d + '/*.json*')):
            base = os.path.basename(f)
            if base in seen or base in ('meta.json', 'fingerprints.json', 'holes.json') or base.endswith('.row.json'):
                continue
            try:
                g = json.load(gzip.open(f, 'rt') if f.endswith('.gz') else open(f))
            except Exception:
                continue
            if not (isinstance(g, dict) and 'frames' in g and g.get('result') in ('1-0', '0-1', '1/2-1/2')):
                continue
            seen.add(base)
            if only and g['white'] not in only and g['black'] not in only:
                continue
            fr = g['frames']
            L = len(fr) - 1
            e = [score(engine, fr[k]['board'], k % 2 == 0, depth) for k in range(L + 1)]
            err = [None] * L
            for k in range(L):
                if e[k] is None or e[k + 1] is None:
                    continue
                err[k] = max(0., e[k] + e[k + 1])       # e[k+1] is the opponent's score after our move
            for k in range(L):
                white = k % 2 == 0
                colour, other = ('white', 'black') if white else ('black', 'white')
                key = (g[colour], g.get(colour + 'Version'))
                if only and g[colour] not in only:
                    continue
                s = S[key]
                if k == 0 or k == 1:
                    s['games'] += 1
                move = fr[k + 1].get('move')
                if not move or err[k] is None:
                    continue
                text, view = fr[k]['board'], fr[k].get(colour) or ''
                frm = chess.parse_square(move[:2]); to = chess.parse_square(move[2:4])
                man = text[frm].lower()
                capture = text[to] != '-'
                fatal = e[k + 1] >= 1. and k + 1 == L
                turn = k // 2 + 1
                sink.write(json.dumps({'game': base, 'ply': k, 'team': key[0], 'version': key[1], 'against': g[other],
                                       'man': man, 'capture': capture, 'before': round(e[k], 3), 'error': round(err[k], 3),
                                       'fatal': fatal}) + '\n')
                if e[k] > -.7:
                    s['live'] += 1
                    s['error sum'] += err[k]
                    s['e3'] += err[k] >= .3
                    s['e6'] += err[k] >= .6
                    for lo, hi in STAGES:
                        if lo <= turn <= hi:
                            s[f'live {lo}'] += 1
                            s[f'e3 {lo}'] += err[k] >= .3
                    if err[k] >= .3:
                        kind = 'king lost at once' if fatal else 'king move' if man == 'k' else 'capture' if capture else 'pawn move' if man == 'p' else 'piece move'
                        s['kind ' + kind] += 1
                        # the man that takes next, if the opponent's reply is a capture: did we see its square?
                        if k + 2 <= L and fr[k + 2].get('move'):
                            reply = fr[k + 2]['move']
                            rf, rt = chess.parse_square(reply[:2]), chess.parse_square(reply[2:4])
                            after = fr[k + 1]['board']
                            if after[rt] != '-':
                                s['kind taken ' + kind] += 1
                                view_after = fr[k + 1].get(colour) or ''
                                if len(view_after) == 64 and view_after[rf] == '?':
                                    s['kind unseen ' + kind] += 1
                        elif fatal:
                            s['kind taken ' + kind] += 1
                        if not fatal and k + 2 < L and e[k + 2] is not None:
                            s['offered'] += 1
                            s['punished'] += e[k + 2] <= e[k] - .2
                # the opponent's error just before this move: a chance for us
                if k >= 1 and err[k - 1] is not None and err[k - 1] >= .3 and e[k - 1] is not None and e[k - 1] > -.7 and e[k] < 1.:
                    s['chances'] += 1
                    s['chances kept'] += err[k] < .15
                if k >= 1 and e[k] >= 1.:
                    s['king on offer'] += 1
                    s['king taken'] += err[k] < .5
    engine.quit()
    sink.close()
    for key, s in sorted(S.items(), key=lambda kv: (kv[0][0], -(kv[0][1] or 0))):
        n = int(s['games'])
        if n < least:
            continue
        live = max(1., s['live'])
        print(f"{key[0]} v{key[1]}: {n} games, {int(s['live'])} live own moves")
        print(f"  error         mean {100 * s['error sum'] / live:.1f} hundredths a move; 0.3 or more: {100 * s['e3'] / live:.2f} per 100; 0.6 or more: {100 * s['e6'] / live:.2f} per 100")
        print('  by stage      ' + ', '.join(f"moves {lo}{'-' + str(hi) if hi < 9999 else ' on'}: {100 * s[f'e3 {lo}'] / max(1., s[f'live {lo}']):.2f}" for lo, hi in STAGES))
        kinds = ('king lost at once', 'king move', 'capture', 'pawn move', 'piece move')
        print('  kinds         ' + '; '.join(f"{kd} {100 * s['kind ' + kd] / live:.2f} per 100 (taker unseen {int(s['kind unseen ' + kd])} of {int(s['kind taken ' + kd])})" for kd in kinds))
        print(f"  punished      {100 * s['punished'] / max(1., s['offered']):.0f}% of {int(s['offered'])}")
        print(f"  takes         {100 * s['chances kept'] / max(1., s['chances']):.0f}% of {int(s['chances'])} chances; king on offer {int(s['king on offer'])}, taken {100 * s['king taken'] / max(1., s['king on offer']):.0f}%")
        print()


if __name__ == '__main__':
    main()
