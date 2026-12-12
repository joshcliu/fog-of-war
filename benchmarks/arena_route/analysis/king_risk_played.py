#!/usr/bin/env python3
"""How often does the bot lose its king with a move its own king check rated risky, and was a safer move there?

  python king_risk_played.py RUN[:ARM,ARM] [RUN[:ARM] ...]

Reads each study's rows.jsonl and the candidate's per-decision metrics. A decision is fatal when it is the
candidate's last one in a game it lost with its king capturable. Per band of the king check's stated chance
that the played move loses the king at once (kingRiskWhole, over the whole belief): decisions, how many were
fatal, and for the fatal ones the least stated chance among the other moves (kingRiskLeast).
"""
import collections
import json
import os
import sys

BANDS = ((-1, 1e-9, 'none'), (1e-9, .001, 'under 0.1%'), (.001, .01, '0.1-1%'), (.01, .03, '1-3%'), (.03, .1, '3-10%'), (.1, .3, '10-30%'), (.3, 1.01, 'over 30%'))


def band(x):
    for low, high, name in BANDS:
        if low <= x < high:
            return name
    return 'none'


def main():
    decisions, fatal, escapes, stated = collections.Counter(), collections.Counter(), collections.Counter(), collections.defaultdict(float)
    games = lost = no_row = overrides = 0
    fatal_rows = []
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
            games += 1
            rows = [json.loads(x) for x in open(path) if x.strip()]
            rows = [r for r in rows if 'kingRiskWhole' in r]
            died = row['reason'] == 'King capturable' and row['points'] == 0
            lost += died
            for k, r in enumerate(rows):
                b = band(r['kingRiskWhole'])
                decisions[b] += 1
                stated[b] += r['kingRiskWhole']
                overrides += bool(r.get('kingOverride'))
            if died:
                if not rows:
                    no_row += 1
                    continue
                r = rows[-1]
                b = band(r['kingRiskWhole'])
                fatal[b] += 1
                escapes[b] += r['kingRiskLeast'] <= max(.02, r['kingRiskWhole'] / 3)
                fatal_rows.append((r['kingRiskWhole'], r['kingRiskLeast'], r.get('kingRiskSample', -1), r.get('positions', -1), row['arm']))
    print(f'{games} games, {lost} lost with the king capturable ({no_row} without a king-check row at the end); {sum(decisions.values())} decisions, {overrides} king-check overrides')
    print(f'{"stated chance of the played move":34s} {"decisions":>10s} {"mean stated":>12s} {"fatal":>6s} {"rate":>7s} {"fatal with a far safer move rated":>34s}')
    for _, _, name in BANDS:
        if decisions[name]:
            print(f'{name:34s} {decisions[name]:10d} {100 * stated[name] / decisions[name]:11.2f}% {fatal[name]:6d} {100 * fatal[name] / decisions[name]:6.2f}% {escapes[name]:34d}')
    risky = [x for x in fatal_rows if x[0] >= .1]
    print(f'fatal moves rated 10% or more: {len(risky)}; least stated chance among the other moves, sorted: ' + ' '.join(f'{100 * x[1]:.0f}' for x in sorted(risky, key=lambda x: x[1])))


if __name__ == '__main__':
    main()
