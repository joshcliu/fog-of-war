#!/usr/bin/env python3
"""Replay cases for criterion 3 of TOP5_GOAL.md: our last decision in arena games lost to a top team's unseen man.

  python top12_cases.py TEAM VERSIONS "TOP_NAME,TOP_NAME,..." COPIES REPLAY_DIR [REPLAY_DIR ...] > cases.jsonl

A saved replay is taken when TEAM (one of VERSIONS, a comma list) lost it to a team of the TOP list by leaving
its king to be taken, the taker stood on a square TEAM did not see, a move that kept the king existed (kinds
"blind check" and "blind walk-in" of analysis/arena_loss_kinds.py), and the losing move was TEAM's tenth or
later. Each case replays TEAM's private history up to that move and asks the bot for it (arena_case.py builds
it; set "top12", with the kind and the opponent added); the share of replies that leave the king to be taken
is the build's mark. COPIES of each case give the bot's own variation. Run next to arena_case.py and referee.py,
with analysis/ beside them; the summary goes to stderr.
"""
import collections
import json
import os
import subprocess
import sys

import chess

HERE = os.path.dirname(os.path.abspath(__file__))
for folder in (os.path.join(HERE, 'analysis'), os.path.join(HERE, '..', 'analysis')):
    if os.path.exists(os.path.join(folder, 'arena_loss_kinds.py')):
        sys.path.insert(0, folder)
from arena_loss_kinds import kind_of  # noqa: E402


def main():
    team, versions, top, copies = sys.argv[1], set(sys.argv[2].split(',')), set(sys.argv[3].split(',')), sys.argv[4]
    seen, kinds, taken = set(), collections.Counter(), 0
    for d in sys.argv[5:]:
        for f in sorted(os.listdir(d)):
            if f.startswith('.') or not f.endswith('.json') or f in ('fingerprints.json', 'holes.json') or f in seen:
                continue
            seen.add(f)
            path = os.path.join(d, f)
            g = json.load(open(path))
            if not isinstance(g, dict) or 'frames' not in g or g.get('reason') != 'King capturable':
                continue
            for colour, other, lost in (('white', 'black', '0-1'), ('black', 'white', '1-0')):
                if g.get(colour) != team or str(g.get(colour + 'Version')) not in versions or g.get('result') != lost:
                    continue
                if g.get(other) not in top:
                    continue
                frames = g['frames']
                moves = [x['move'] for x in frames if x.get('move')]
                us = chess.WHITE if colour == 'white' else chess.BLACK
                board = chess.Board()
                for m in moves[:-1]:
                    board.push(chess.Move.from_uci(m))
                if board.turn != us:
                    continue
                kind = kind_of(board, frames[-2][colour], chess.Move.from_uci(moves[-1]), us)
                kinds[kind] += 1
                if kind not in ('blind check', 'blind walk-in') or (len(moves) + 1) // 2 < 10:
                    continue
                out = subprocess.run([sys.executable, '-B', os.path.join(HERE, 'arena_case.py'), path, team, copies],
                                     capture_output=True, text=True, check=True).stdout
                for line in out.splitlines():
                    case = json.loads(line)
                    case.update(set='top12', kind=kind, opponent=g[other], version=g.get(colour + 'Version'))
                    print(json.dumps(case))
                taken += 1
    print(f'{taken} games taken ({copies} copies each); kinds of all lost games seen: {dict(kinds)}', file=sys.stderr)


if __name__ == '__main__':
    main()
