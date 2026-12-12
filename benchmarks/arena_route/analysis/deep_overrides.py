#!/usr/bin/env python3
"""Deep check in games: how often it replaced the move, and what happened on the moves it chose.

  python deep_overrides.py RUN [ARM ...]

Per arm: games, score, turns with a deep check, share replaced, deep-check seconds a game, and for the games
the candidate lost with its king capturable: was its last move one the deep check put in place of the search's?
Also the material balance two plies after replaced and unreplaced moves relative to before (a crude check
that replacements do not shed material).
"""
import collections
import glob
import gzip
import json
import os
import sys

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}


def lead(board, white):
    total = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in board)
    return total if white else -total


def main():
    run, arms = sys.argv[1], set(sys.argv[2:])
    rows = [json.loads(line) for line in open(f'{run}/rows.jsonl')]
    stats = collections.defaultdict(lambda: collections.Counter())
    swing = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rows:
        if arms and r['arm'] not in arms:
            continue
        key = f"{r['arm']}-{r['pair']:03d}-{r['color']}"
        path = f'{run}/metrics/{key}.candidate.jsonl'
        if not os.path.exists(path):
            continue
        turns = []
        for line in open(path):
            try:
                turns.append(json.loads(line))
            except ValueError:
                pass
        s = stats[r['arm']]
        s['games'] += 1
        s['points2'] += int(2 * r['points'])
        checked = [t for t in turns if 'deepBoards' in t]
        s['checked'] += len(checked)
        s['replaced'] += sum(bool(t.get('deepOverride')) for t in checked)
        s['fromScan'] += sum(bool(t.get('deepFromScan')) for t in checked)
        s['seconds100'] += int(100 * sum(t.get('deepSeconds', 0.) for t in checked))
        s['failed'] += sum(bool(t.get('deepCheckFailed')) for t in turns)
        lost_king = r['points'] == 0 and r['reason'] == 'King capturable'
        if lost_king and turns:
            s['kingLosses'] += 1
            s['kingLossOnReplaced'] += bool(turns[-1].get('deepOverride'))
        game_path = f'{run}/games/{key}.json.gz'
        if os.path.exists(game_path):
            frames = json.load(gzip.open(game_path, 'rt'))['frames']
            white = r['color'] == 'white'
            for index, t in enumerate(turns):
                ply = 2 * index + (0 if white else 1)          # the candidate's move is frames[ply + 1]
                if ply + 2 < len(frames) and 'deepBoards' in t:
                    swing[r['arm']]['replaced' if t.get('deepOverride') else 'kept'].append(lead(frames[ply + 2]['board'], white) - lead(frames[ply]['board'], white))
    for arm in sorted(stats):
        s = stats[arm]
        n = max(s['games'], 1)
        line = (f"{arm}: {s['games']} games, {50 * s['points2'] / n:.1f}%; deep checks {s['checked']}, replaced {s['replaced']} "
                f"({100 * s['replaced'] / max(s['checked'], 1):.1f}%), from the scan {s['fromScan']}, {s['seconds100'] / 100 / n:.1f} s a game, failures {s['failed']}; "
                f"king losses {s['kingLosses']}, on a replaced move {s['kingLossOnReplaced']}")
        for kind in ('replaced', 'kept'):
            v = swing[arm][kind]
            if v:
                line += f"; material two plies after {kind} moves {sum(v) / len(v):+.3f} (n={len(v)})"
        print(line)


if __name__ == '__main__':
    main()
