#!/usr/bin/env python3
"""Arena games with results: score by first moves, raw and within team.

  python arena_openings.py GAMES.jsonl.gz [MAX_RANK]

White's score by White's first move and first two moves, Black's by Black's, and White's score by both first moves.
"Within team" compares a line with the same team's other games of that colour (the line's score minus the team's
score with that colour, averaged over teams by the number of games with the line), so that a line favoured by a
strong team is not credited with the team's strength. MAX_RANK keeps games in which both teams rank that or better.
"""
import collections
import gzip
import json
import sys


def stat(v):
    n = len(v)
    m = sum(v) / n
    sd = (sum((x - m) ** 2 for x in v) / max(1, n - 1)) ** .5
    return f'{100 * m:5.1f}% +/-{196 * sd / n ** .5:4.1f} (n={n:4d})'


def main():
    cap = int(sys.argv[2]) if len(sys.argv) > 2 else 10 ** 9
    tables = {k: collections.defaultdict(list) for k in ('W1', 'W2', 'B1', 'B2', 'both')}
    by_team = {k: collections.defaultdict(lambda: collections.defaultdict(list)) for k in ('W1', 'W2', 'B1', 'B2')}
    games = 0
    for line in gzip.open(sys.argv[1], 'rt'):
        g = json.loads(line)
        if g['result'] not in ('1-0', '0-1', '1/2-1/2') or len(g['moves']) < 4:
            continue
        w, b = g['players']['white'], g['players']['black']
        if max(w.get('rank') or 99, b.get('rank') or 99) > cap or w['name'] == b['name']:
            continue
        games += 1
        s = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[g['result']]
        m = g['moves']
        m = [x if isinstance(x, str) else x.get('move') for x in m]
        keys = dict(W1=m[0], W2=m[0] + ' ' + m[2], B1=m[1], B2=m[1] + ' ' + m[3])
        for k, line_ in keys.items():
            score, team = (s, w['name']) if k[0] == 'W' else (1 - s, b['name'])
            tables[k][line_].append(score)
            by_team[k][team][line_].append(score)
        tables['both'][(m[0], m[1])].append(s)
    print(games, 'games')
    for k in ('W1', 'W2', 'B1', 'B2'):
        print(f'\n{k}: line, raw score of the mover, and within team')
        for line_, v in sorted(tables[k].items(), key=lambda kv: -len(kv[1]))[:14]:
            num = den = 0.
            for team, lines in by_team[k].items():
                if line_ in lines:
                    rest = [x for l2, vs in lines.items() if l2 != line_ for x in vs]
                    if len(rest) >= 20:
                        n = len(lines[line_])
                        num += n * (sum(lines[line_]) / n - sum(rest) / len(rest))
                        den += n
            print(f'  {line_:14s} {stat(v)}   within team {100 * num / den if den else float("nan"):+5.1f} (n={int(den)})')
    ws = [w for w, _ in sorted(tables['W1'].items(), key=lambda kv: -len(kv[1]))[:5]]
    bs = [b for b, _ in sorted(tables['B1'].items(), key=lambda kv: -len(kv[1]))[:7]]
    print('\nWhite score by both first moves (rows White, columns Black)')
    print(' ' * 8 + ''.join(f'{b:>15s}' for b in bs))
    for w in ws:
        print(f'{w:8s}' + ''.join(f'{(f"{100 * sum(v) / len(v):5.1f}% ({len(v):4d})" if (v := tables["both"].get((w, b))) else ""):>15s}' for b in bs))


if __name__ == '__main__':
    main()
