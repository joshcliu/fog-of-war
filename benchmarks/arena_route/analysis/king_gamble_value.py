#!/usr/bin/env python3
"""Do the king gambles pay? (the candidate's own decisions in finished studies)

  python king_gamble_value.py RUN[:ARM,ARM] [RUN[:ARM] ...]

A gamble is a decision whose played move the king check rated at 10% or more to lose the king at once
(kingRiskWhole) while another move was rated far safer (kingRiskLeast at most 2%, or a third of it).
First the yardstick: how the game ended (the candidate's points) by the search's value of the move it played
(kingRereadSearched, -1 to 1), over decisions with no stated king risk. Then the gambles: what the search
thought they were worth, what that value earns on the yardstick, and what they earned.
"""
import collections
import json
import os
import sys


def main():
    plain = collections.defaultdict(lambda: [0, 0.])          # value bin -> decisions, points
    groups = collections.defaultdict(list)                     # kind -> (value, points, fatal, risk, least, first)
    for spec in sys.argv[1:]:
        run, _, arms = spec.partition(':')
        arms = set(arms.split(',')) if arms else None
        for line in open(os.path.join(run, 'rows.jsonl')):
            row = json.loads(line)
            if (arms and row['arm'] not in arms) or row.get('infra'):
                continue
            path = os.path.join(run, 'metrics', f'{row["arm"]}-{row["pair"]:03d}-{row["color"]}.candidate.jsonl')
            if not os.path.exists(path):
                continue
            rows = [json.loads(x) for x in open(path) if x.strip()]
            rows = [r for r in rows if 'kingRiskWhole' in r and 'kingRereadSearched' in r]
            died = row['reason'] == 'King capturable' and row['points'] == 0
            seen = set()
            for k, r in enumerate(rows):
                risk, least, value = r['kingRiskWhole'], r['kingRiskLeast'], r['kingRereadSearched']
                fatal = died and k == len(rows) - 1
                if risk < .001:
                    cell = plain[min(9, max(0, int((value + 1) * 5)))]
                    cell[0] += 1
                    cell[1] += row['points']
                elif risk >= .1:
                    kind = 'gamble' if least <= max(.02, risk / 3) else 'no safe move'
                    groups[kind].append((value, row['points'], fatal, risk, least, kind not in seen))
                    seen.add(kind)
    print('yardstick: decisions with no stated king risk')
    curve = {}
    for b in range(10):
        n, p = plain[b]
        curve[b] = p / n if n else float('nan')
        print(f'  value {-1 + b * .2:+.1f} to {-1 + (b + 1) * .2:+.1f}: {n:7d} decisions, the game then scored {100 * curve[b]:5.1f}%')
    for kind in ('gamble', 'no safe move'):
        for label, rows in ((kind + ', every such decision', groups[kind]), (kind + ', the first in a game', [x for x in groups[kind] if x[5]])):
            if not rows:
                continue
            n = len(rows)
            expected = sum(curve[min(9, max(0, int((x[0] + 1) * 5)))] for x in rows) / n
            fatal = sum(x[2] for x in rows)
            alive = [x for x in rows if not x[2]]
            print(f'{label}: {n} decisions; stated risk {100 * sum(x[3] for x in rows) / n:.1f}% (safest other move {100 * sum(x[4] for x in rows) / n:.1f}%); '
                  f'search value {sum(x[0] for x in rows) / n:+.3f}, which on the yardstick earns {100 * expected:.1f}%; '
                  f'earned {100 * sum(x[1] for x in rows) / n:.1f}%; king lost at once {fatal} ({100 * fatal / n:.1f}%); the others went on to {100 * sum(x[1] for x in alive) / max(1, len(alive)):.1f}%')


if __name__ == '__main__':
    main()
