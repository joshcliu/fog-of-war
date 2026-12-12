#!/usr/bin/env python3
"""How often the king check changes an opening move, per arm: python defence_triggers.py RUN [TURNS]

Reads rows.jsonl and the candidate's metrics. Per arm: games, games in which the king check replaced a move in
turns 1 to TURNS (default 12), replacements a game, the score of the games with and without a replacement, the
search's own value of the move it gave up and of the move played instead (kingValueSearched; the replacing move's
value is not logged, so the re-read gap kingRereadBest - kingRereadSearched is shown), the largest trap exposure
seen, and the commonest replacements.
"""
import collections
import json
import os
import sys


def main():
    run = sys.argv[1]
    turns = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    table = collections.defaultdict(lambda: dict(games=0, hit=0, swaps=0, with_points=0., without_points=0., risk=[], gap=[], trap=[], moves=collections.Counter(), seconds=[]))
    for text in open(os.path.join(run, 'rows.jsonl')):
        row = json.loads(text)
        path = os.path.join(run, 'metrics', f'{row["arm"]}-{row["pair"]:03d}-{row["color"]}.candidate.jsonl')
        if not os.path.exists(path):
            continue
        cell = table[row['arm']]
        cell['games'] += 1
        swaps = 0
        for line in open(path):
            if not line.strip():
                continue
            m = json.loads(line)
            if m.get('decision', 99) > turns:
                break
            if m.get('kingTrap') is not None:
                cell['trap'].append(m['kingTrap'])
                cell['seconds'].append(m.get('kingTrapSeconds', 0.))
            if m.get('kingOverride'):
                swaps += 1
                cell['risk'].append(m.get('kingRiskUsed', 0.))
                cell['gap'].append(m.get('kingRereadBest', 0.) - m.get('kingRereadSearched', 0.))
                cell['moves'][f'{m.get("kingSearchedMove")}>{m.get("move")} t{m.get("decision")}'] += 1
        cell['swaps'] += swaps
        cell['hit'] += swaps > 0
        cell['with_points' if swaps else 'without_points'] += row['points']
    for arm, c in sorted(table.items()):
        n, hit = c['games'], c['hit']
        mean = lambda xs: sum(xs) / len(xs) if xs else 0.
        print(f'{arm}: {n} games; a move replaced in turns 1-{turns} in {hit} ({100 * hit / max(1, n):.1f}%), {c["swaps"] / max(1, n):.2f} a game; '
              f'score with {100 * c["with_points"] / hit if hit else 0:.1f}% ({hit}), without {100 * c["without_points"] / max(1, n - hit):.1f}% ({n - hit}); '
              f'risk of the replaced move {100 * mean(c["risk"]):.2f}%, re-read gap {mean(c["gap"]):.3f}; '
              f'exposure above 1% in {sum(x >= .01 for x in c["trap"])} of {len(c["trap"])} turns, exposure scan {1000 * mean(c["seconds"]):.1f} ms, longest {1000 * max(c["seconds"], default=0):.0f} ms')
        print('   ', ', '.join(f'{k} x{v}' for k, v in c['moves'].most_common(14)))


if __name__ == '__main__':
    main()
