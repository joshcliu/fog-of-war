#!/usr/bin/env python3
"""Our arena games against the top teams, one by one: how each was decided.

  python arena_review.py DIR [TOP_N]          (DIR as written by arena_fetch.py; needs python-chess)

For each game against a team ranked TOP_N (10) or better: result, material lead over time, clocks, the
exchanges in which we came off two or more points worse or better (what was taken, by what, whether we
had seen the capturer, whether our man had just moved there or had been standing, whether it was
guarded), and how the king was lost. Then the same counted over all losses and all wins.
"""
import collections
import json
import os
import sys

import chess

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def lead(board, white):
    total = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board if c != '-')
    return total if white else -total


def to_board(text, white_to_move):
    board = chess.Board(None)
    for i, c in enumerate(text):
        if c != '-':
            board.set_piece_at(i, chess.Piece.from_symbol(c))
    board.turn = chess.WHITE if white_to_move else chess.BLACK
    return board


def review(game, row):
    frames = game['frames']
    if isinstance(frames, str):
        frames = json.loads(frames)
    white = row['color'] == 'white'
    me = row['color']
    side = chess.WHITE if white else chess.BLACK
    boards = [f['board'] for f in frames]
    leads = [lead(b, white) for b in boards]
    n = len(frames) - 1
    score = .5 if row['result'] == '1/2-1/2' else float((row['result'] == '1-0') == white)
    moved_at = {}           # square -> ply at which our man arrived there
    events = []
    for i in range(1, n + 1):
        move = frames[i]['move']
        frm, to = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
        ours = (i % 2 == 1) == white          # ply i is ours when odd and we are White
        before = boards[i - 1]
        if ours:
            moved_at.pop(frm, None)
            moved_at[to] = i
            if before[to] != '-' and before[to].isupper() != white and i + 1 <= n:
                gain = leads[min(i + 1, n)] - leads[i - 1]      # after their reply
                if gain >= 2:
                    seen_us = frames[i - 1]['black' if white else 'white'][frm] != '?'
                    events.append(dict(ply=i, kind='won', swing=gain, piece=before[to].lower(), by=before[frm].lower(), capturer_seen=seen_us))
            continue
        victim = before[to]
        if victim == '-' or victim.isupper() != white:
            continue
        # Net over the whole exchange: from before our own move to after our reply, so that an even trade counts as nothing.
        swing = leads[min(i + 1, n)] - leads[max(i - 2, 0)]
        if swing > -2:
            continue
        position = to_board(before, not white)                  # they are to move
        capturer_seen = i >= 2 and frames[i - 2][me][frm] != '?' and boards[i - 2][frm] == before[frm]      # in our view when we chose our move
        guarded = bool(position.attackers(side, to))
        arrived = moved_at.get(to)
        stood = (i - 1 - arrived) // 2 if arrived is not None else 99     # own moves since it came to that square
        # Was the capturer already bearing on that square before its own previous move (an old attack), or did that move create it?
        older = to_board(boards[i - 3], not white) if i >= 3 else None
        hit_before = bool(older and older.piece_at(frm) and older.piece_at(frm).color != side and frm in older.attackers(not side, to))
        took = boards[max(i - 2, 0)][to] != '-' and boards[max(i - 2, 0)][to].isupper() != white and arrived == i - 1      # our man had just captured there
        events.append(dict(ply=i, kind='lost', swing=swing, piece=victim.lower(), by=before[frm].lower(), capturer_seen=capturer_seen, guarded=guarded,
                           stood=stood, hit_before=hit_before, took=took, lead_before=leads[max(i - 2, 0)]))
    behind = next((i for i in range(len(leads)) if all(x <= -3 for x in leads[i:])), None)
    ahead = next((i for i in range(len(leads)) if all(x >= 3 for x in leads[i:])), None)
    end = {}
    if row['reason'] == 'King capturable':
        loser_white = row['result'] == '0-1'
        final = to_board(boards[-1], not ((n % 2 == 1)))
        king = final.king(chess.WHITE if loser_white else chess.BLACK)
        prev = to_board(boards[-2], n % 2 == 1)
        king_before = prev.king(chess.WHITE if loser_white else chess.BLACK)
        view = frames[-2]['white' if loser_white else 'black']
        attackers_before = list(prev.attackers(not (chess.WHITE if loser_white else chess.BLACK), king_before)) if king_before is not None else []
        safe = 0
        for m in prev.pseudo_legal_moves:
            prev.push(m)
            k = prev.king(chess.WHITE if loser_white else chess.BLACK)
            if k is not None and not prev.is_attacked_by(not (chess.WHITE if loser_white else chess.BLACK), k):
                safe += 1
            prev.pop()
        takers = list(final.attackers(not (chess.WHITE if loser_white else chess.BLACK), king)) if king is not None else []
        end = dict(ours=loser_white == white, attacked_before=bool(attackers_before), attacker_seen=any(view[s] != '?' for s in attackers_before),
                   king_moved=chess.parse_square(frames[-1]['move'][:2]) == king_before, safe_moves=safe, lead=leads[-2],
                   taker_seen=any(view[s] != '?' and boards[-2][s] == boards[-1][s] for s in takers),
                   takers=''.join(sorted(final.piece_at(s).symbol().lower() for s in takers)), move=frames[-1]['move'])
    clocks = frames[-1].get('clocks') or [0, 0]
    return dict(score=score, plies=n, leads=leads, events=events, behind=behind, ahead=ahead, end=end, clock=clocks[0 if white else 1], their_clock=clocks[1 if white else 0])


def describe(e):
    if e['kind'] == 'won':
        return f"ply {e['ply']}: won {e['piece']} with {e['by']} (+{e['swing']}{'' if e['capturer_seen'] else ', they had not seen it'})"
    how = ('had just captured there' if e['took'] else 'had just moved there') if e['stood'] == 0 else f"stood {e['stood']} moves" if e['stood'] < 99 else 'never moved'
    return (f"ply {e['ply']}: lost {e['piece']} to {e['by']} (net {e['swing']}; capturer {'seen' if e['capturer_seen'] else 'UNSEEN'}, "
            f"{'old attack' if e['hit_before'] else 'attack made by its last move'}, {how}, {'guarded' if e['guarded'] else 'unguarded'}, lead before {e['lead_before']:+d})")


def main():
    folder = sys.argv[1]
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    meta = json.load(open(folder + '/meta.json'))
    rows = sorted((g for g in meta['games'] if g['opponentRank'] <= top), key=lambda g: (g['opponentRank'], g['version'], g['createdAt']))
    tally = collections.Counter()
    first_loss = collections.Counter()
    for row in rows:
        path = f"{folder}/games/{row['id']}.json"
        if not os.path.exists(path):
            continue
        r = review(json.load(open(path)), row)
        outcome = 'WIN ' if r['score'] == 1 else 'LOSS' if r['score'] == 0 else 'DRAW'
        marks = ' '.join(f"{r['leads'][min(p, r['plies'])]:+d}" for p in (20, 30, 40, 50, 60, 80, 100) if p <= r['plies'] + 19)
        print(f"{outcome} v{row['version']} {row['color']:5s} vs {row['opponent']} (rank {row['opponentRank']})  {row['id']}  {r['plies']} plies, clocks {r['clock']:.0f}/{r['their_clock']:.0f} s")
        print(f"     lead at plies 20/30/40/50/60/80/100: {marks}; behind for good from ply {r['behind']}, ahead for good from ply {r['ahead']}")
        for e in r['events'][:9]:
            print('     ' + describe(e))
        if r['end']:
            e = r['end']
            who = 'our' if e['ours'] else 'their'
            print(f"     end: {who} king lost with lead {e['lead']:+d} (ours); "
                  f"{'attacked before the move' if e['attacked_before'] else 'not attacked before the move'}"
                  f"{', attacker ' + ('seen' if e['attacker_seen'] else 'unseen') if e['attacked_before'] else ''}; {'king move' if e['king_moved'] else 'other move'} {e['move']}; "
                  f"taken by {e['takers']} ({'seen' if e['taker_seen'] else 'unseen'} when the move was chosen); safe moves available {e['safe_moves']}")
        kind = 'loss' if r['score'] == 0 else 'win' if r['score'] == 1 else 'draw'
        tally[kind] += 1
        if kind == 'loss':
            lost = [e for e in r['events'] if e['kind'] == 'lost']
            start = next((e for e in lost if r['behind'] is None or e['ply'] >= r['behind'] - 6), lost[0] if lost else None)
            if r['end'] and r['end']['ours'] and r['end']['lead'] > -3:
                first_loss['king lost while level or ahead'] += 1
            elif start is None:
                first_loss['no single exchange (drifted)'] += 1
            else:
                key = ('unseen capturer' if not start['capturer_seen'] else 'seen capturer') + ', ' + ('man had just captured there' if start['took'] else 'man had just moved there' if start['stood'] == 0 else 'man was standing')
                first_loss[key] += 1
            for e in lost:
                tally['lost exchanges'] += 1
                tally['lost exchanges: capturer unseen'] += not e['capturer_seen']
                tally['lost exchanges: man had just captured there'] += e['took']
                tally['lost exchanges: man had just moved there (no capture)'] += e['stood'] == 0 and not e['took']
                tally['lost exchanges: man was standing'] += e['stood'] > 0
                tally['lost exchanges: unguarded'] += not e['guarded']
                tally['lost exchanges: attack made by the capturer\'s last move'] += not e['hit_before']
                tally['points lost in them'] += -e['swing']
                tally['points lost to unseen capturers'] += -e['swing'] * (not e['capturer_seen'])
    print()
    print('games:', {k: tally[k] for k in ('win', 'draw', 'loss')})
    print('in the losses, exchanges that cost two or more points:', tally['lost exchanges'], '; points lost', tally['points lost in them'])
    print('   of those points, to capturers we had not seen:', tally['points lost to unseen capturers'])
    for k in ('lost exchanges: capturer unseen', 'lost exchanges: man had just captured there', 'lost exchanges: man had just moved there (no capture)', 'lost exchanges: man was standing',
              'lost exchanges: unguarded', "lost exchanges: attack made by the capturer's last move"):
        print(f"   {k.split(': ')[1]}: {tally[k]}")
    print('what started each loss:')
    for k, v in first_loss.most_common():
        print(f'   {k}: {v}')


if __name__ == '__main__':
    main()
