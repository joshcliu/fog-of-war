#!/usr/bin/env python3
"""Replay cases from the moves our lost arena games turned on, and control cases from all our arena games.

  python turn_cases.py ACCURACY.jsonl TEAM VERSIONS COPIES CONTROL_EVERY REPLAY_DIR [REPLAY_DIR ...] > cases.jsonl

ACCURACY.jsonl is analysis/arena_accuracy.py's move file (an engine that sees the board, every move scored).
Set "turn": for every saved game TEAM (one of VERSIONS) lost, its last own move made from a score above -0.3
that gave away 0.3 or more, the score before an own move never coming back above -0.3 afterwards; the tenth own
move or later. The case replays TEAM's private history up to that move and asks the bot for it (arena_case.py).
Set "control": from every saved game of TEAM, won, drawn or lost, the own moves from the tenth on whose score
before the move lies between -0.7 and 0.9 and whose ply p has (p // 2) % CONTROL_EVERY == a number fixed by the
game's id; the turn move itself left out. One copy each. They price a setting: what it gives up where the game
went on normally.

Each case carries the game's own move, its error by the engine, the score before it, the man moved, whether it
was a capture, the opponent and the version. Marked by decision_bench/true_regret.py (DEPTH=10). Run next to
arena_case.py and referee.py; the summary goes to stderr.
"""
import collections
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    acc, team, versions, copies, every = sys.argv[1], sys.argv[2], set(sys.argv[3].split(',')), sys.argv[4], int(sys.argv[5])
    moves = collections.defaultdict(dict)
    for line in open(acc):
        m = json.loads(line)
        if m['team'] == team:
            moves[m['game']][m['ply']] = m
    seen = set()
    turns = controls = lost = 0
    kinds = collections.Counter()
    for d in sys.argv[6:]:
        for f in sorted(os.listdir(d)):
            if f.startswith('.') or not f.endswith('.json') or f in ('fingerprints.json', 'holes.json', 'meta.json') or f in seen or f not in moves:
                continue
            path = os.path.join(d, f)
            g = json.load(open(path))
            if not isinstance(g, dict) or 'frames' not in g:
                continue
            seen.add(f)
            for colour, other, losing in (('white', 'black', '0-1'), ('black', 'white', '1-0')):
                if g.get(colour) != team or str(g.get(colour + 'Version')) not in versions:
                    continue
                white = colour == 'white'
                own = sorted(k for k in moves[f] if (k % 2 == 0) == white)
                turn = None
                if g.get('result') == losing:
                    lost += 1
                    for k in reversed(own):
                        m = moves[f][k]
                        if m['before'] > -.3:
                            if m['error'] >= .3 and k // 2 + 1 >= 10:
                                turn = k
                            break

                def emit(ply, name, n):
                    m = moves[f][ply]
                    out = subprocess.run([sys.executable, '-B', os.path.join(HERE, 'arena_case.py'), path, team, str(n), str(ply), name + '-'],
                                         capture_output=True, text=True, check=True).stdout
                    for line in out.splitlines():
                        case = json.loads(line)
                        case.update(set=name, opponent=g[other], version=g.get(colour + 'Version'), result=g.get('result'),
                                    gameError=m['error'], gameBefore=m['before'], gameMan=m['man'], gameCapture=m['capture'], gameFatal=m.get('fatal', False))
                        print(json.dumps(case))
                if turn is not None:
                    emit(turn, 'turn', int(copies))
                    turns += 1
                    m = moves[f][turn]
                    kinds[('king' if m['man'] == 'k' else 'queen' if m['man'] == 'q' else 'other') + (' capture' if m['capture'] else '')] += 1
                pick = int(hashlib.sha256(g['id'].encode()).hexdigest(), 16) % every
                for k in own:
                    m = moves[f][k]
                    if k == turn or k // 2 + 1 < 10 or not (-.7 < m['before'] < .9) or (k // 2) % every != pick:
                        continue
                    emit(k, 'control', 1)
                    controls += 1
    print(f'{lost} lost games seen, {turns} turn cases ({copies} copies each) {dict(kinds)}; {controls} control cases', file=sys.stderr)


if __name__ == '__main__':
    main()
