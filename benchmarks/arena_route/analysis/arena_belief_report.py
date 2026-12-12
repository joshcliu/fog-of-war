#!/usr/bin/env python3
"""How good was our belief in our arena games against the top teams? Tracking, king risk, piece risk.

  python arena_belief_report.py DIR LABEL=CHECK.txt [LABEL=CHECK.txt ...] [--top 10]

DIR as written by arena_fetch.py; each CHECK.txt is belief_check's output for the games of DIR/meta.json
against teams ranked --top or better, in that order (events from belief_events.py --every 1 --risk; it
replays both seats, and only ours is read here). Per label: where the true board stands at our turns (tracked, among the 256 heaviest boards), by opponent and
by stage of the game; the chance the belief gave that our played move loses the king against how often it
did; and, for our piece moves, the chance it gave that the piece is attacked on its new square against
how often it was taken at once and what the move netted in material by our next move.
"""
import collections
import json
import statistics
import sys

import chess

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
RISK = [(0, .005), (.005, .02), (.02, .05), (.05, .1), (.1, .2), (.2, .4), (.4, 1.01)]
MOVE = [(0, .05), (.05, .2), (.2, .4), (.4, .7), (.7, 1.01)]


def lead(text, white):
    total = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in text if c != '-')
    return total if white else -total


def band(bands, x):
    return next(i for i, (low, high) in enumerate(bands) if low <= x < high)


def name(bands, i):
    return f'{bands[i][0] * 100:4.1f}-{min(bands[i][1], 1) * 100:5.1f}%'


def read(check):
    turns, kings, men = collections.defaultdict(list), collections.defaultdict(list), {}
    for line in open(check):
        t = line.split()
        if not t:
            continue
        if t[0] == 'K':
            kings[(int(t[1]), t[2])].append((int(t[3]), float(t[5]), float(t[6])))
        elif t[0] == 'Q':
            men[(int(t[1]), t[2], int(t[3]), int(t[4]))] = (float(t[7]), float(t[8]), int(t[6]))
        elif t[0] != 'R' and len(t) >= 13 and t[2] != '-1':
            turns[(int(t[0]), t[1])].append((int(t[2]), int(t[3]), t[4] == '1', int(t[6])))
    return turns, kings, men


def tracking(label, items):
    if not items:
        return
    big = [x for x in items if x[1] > 256]
    ranks = [x[3] for x in big if x[2]]
    print(f"   {label:24s} {len(items):5d} turns: tracked {sum(x[2] for x in items) / len(items):6.1%}, among the 256 heaviest {sum(x[2] and x[3] < 256 for x in items) / len(items):6.1%}; "
          f"with more than 256 boards ({len(big)} turns) {sum(x[2] and x[3] < 256 for x in big) / max(len(big), 1):6.1%}, median rank {statistics.median(ranks) if ranks else 0:.0f}")


def report(folder, rows, label, check):
    turns, kings, men = read(check)
    print(f'== {label} ({check})')
    print('where the true board stands at our turns')
    by_opponent, by_stage, everything = collections.defaultdict(list), collections.defaultdict(list), []
    for number, row in enumerate(rows):
        for x in turns.get((number, row['color'][0]), []):
            everything.append(x)
            by_opponent[(row['opponentRank'], row['opponent'])].append(x)
            move = x[0] // 2 + 1
            by_stage['moves 1-15' if move <= 15 else 'moves 16-30' if move <= 30 else 'moves 31-50' if move <= 50 else 'moves 51+'].append(x)
    tracking('all', everything)
    for key in sorted(by_opponent):
        tracking(f'{key[0]} {key[1]}', by_opponent[key])
    for key in sorted(by_stage):
        tracking(key, by_stage[key])
    print('chance the belief gave (by weight) that our played move loses the king, against how often it did')
    tally, total = collections.defaultdict(lambda: [0, 0., 0]), [0, 0., 0]
    for number, row in enumerate(rows):
        score = .5 if row['result'] == '1/2-1/2' else float((row['result'] == '1-0') == (row['color'] == 'white'))
        moves = kings.get((number, row['color'][0]), [])
        last = max((m[0] for m in moves), default=-1)
        for ply, weight, _ in moves:
            hit = score == 0 and row['reason'] == 'King capturable' and ply == last
            for t in (tally[band(RISK, weight)], total):
                t[0] += 1
                t[1] += weight
                t[2] += hit
    for b in sorted(tally):
        print(f'   {name(RISK, b)}: {tally[b][0]:5d} moves, predicted {tally[b][1]:6.2f} lost kings, actual {tally[b][2]}')
    print(f'   all: {total[0]} moves, predicted {total[1]:.2f}, actual {total[2]}')
    print('our piece moves (not pawn or king) by the chance the belief gave that the piece is attacked on its new square;')
    print('net = our material lead after our next move minus the lead before this one')
    table = collections.defaultdict(lambda: [0, 0, 0., 0, 0.])
    for number, row in enumerate(rows):
        game = json.load(open(f"{folder}/games/{row['id']}.json"))
        frames = game['frames']
        if isinstance(frames, str):
            frames = json.loads(frames)
        white = row['color'] == 'white'
        for i in range(1, len(frames) - 2):
            if (i % 2 == 1) != white:
                continue
            move = frames[i]['move']
            frm, to = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
            before = frames[i - 1]['board']
            if before[frm].lower() in 'pk':
                continue
            risk = men.get((number, row['color'][0], i - 1, to))
            if risk is None:
                continue
            kind = 'capture' if before[to] != '-' else 'quiet move'
            net = lead(frames[i + 2]['board'], white) - lead(before, white)
            t = table[(kind, band(MOVE, risk[0]))]
            t[0] += 1
            t[1] += chess.parse_square(frames[i + 1]['move'][2:4]) == to
            t[2] += net
            t[3] += net <= -2
            t[4] += risk[0]
    for kind in ('quiet move', 'capture'):
        for b in range(len(MOVE)):
            t = table.get((kind, b))
            if t:
                print(f'   {kind:10s} {name(MOVE, b)}: {t[0]:4d} moves ({t[0] / len(rows):.2f} a game), mean belief {t[4] / t[0]:5.1%}, taken at once {t[1] / t[0]:5.1%}, '
                      f'net {t[2] / t[0]:+.2f} a move, two or more points lost in {t[3]}')


def main():
    args = sys.argv[1:]
    top = 10
    if '--top' in args:
        top = int(args[args.index('--top') + 1])
        del args[args.index('--top'):args.index('--top') + 2]
    folder = args[0]
    meta = json.load(open(folder + '/meta.json'))
    rows = [g for g in meta['games'] if g['opponentRank'] <= top]
    print(f'{len(rows)} games against teams ranked {top} or better')
    for item in args[1:]:
        label, _, check = item.partition('=')
        report(folder, rows, label, check)


if __name__ == '__main__':
    main()
