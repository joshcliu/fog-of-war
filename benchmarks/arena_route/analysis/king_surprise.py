#!/usr/bin/env python3
"""What the king losses cost, and how many the king check itself would have avoided.

  python king_surprise.py RUN[:ARM,ARM] [RUN[:ARM] ...]

Per band of the stated chance that the played move loses the king at once (kingRiskWhole): the fatal
decisions, what the search thought the position was worth (kingValueSearched), what positions of that value
earn when the king is not at risk (the yardstick, so the points the loss cost), and how often the king
check's own second reading preferred another, safer move (kingRereadBest above kingRereadSearched with
kingRiskBestWhole below kingRiskWhole) but the rule did not act, among fatal and among other decisions.
"""
import collections
import json
import os
import sys

BANDS = ((0, 'none'), (.001, 'under 0.1%'), (.01, '0.1-1%'), (.03, '1-3%'), (.1, '3-10%'), (.3, '10-30%'), (2, 'over 30%'))


def band(risk):
    if risk <= 0:
        return 0
    for k, (top, _) in enumerate(BANDS[1:], 1):
        if risk < top:
            return k
    return len(BANDS) - 1


def cell(value):
    return min(9, max(0, int((value + 1) * 5)))


def main():
    plain = collections.defaultdict(lambda: [0, 0.])
    rows_by_band = collections.defaultdict(list)
    games = 0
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
            rows = [r for r in rows if 'kingRiskWhole' in r and 'kingValueSearched' in r]
            died = row['reason'] == 'King capturable' and row['points'] == 0
            for k, r in enumerate(rows):
                risk = r['kingRiskWhole']
                fatal = died and k == len(rows) - 1
                if risk <= 0:
                    c = plain[cell(r['kingValueSearched'])]
                    c[0] += 1
                    c[1] += row['points']
                other = r['kingRereadBest'] > r['kingRereadSearched'] + 1e-9 and r.get('kingRiskBestWhole', risk) < risk - 1e-9
                rows_by_band[band(risk)].append((fatal, r['kingValueSearched'], other, r['kingRereadBest'] - r['kingRereadSearched'],
                                                 bool(r.get('kingUnderstated')), bool(r.get('kingOverride')), r.get('kingRiskBestWhole', risk), risk, row['points']))
    curve = {b: (plain[b][1] / plain[b][0] if plain[b][0] else 0.) for b in range(10)}
    print(f'{games} games')
    print('stated chance   decisions  fatal  value of the fatal ones  points they cost  | second reading prefers a safer move, rule did not act: fatal / others  (of those: gain under .02, not understated)  | overrides')
    total = 0.
    for k, (_, name) in enumerate(BANDS):
        rows = rows_by_band[k]
        if not rows:
            continue
        fatal = [x for x in rows if x[0]]
        cost = sum(curve[cell(x[1])] for x in fatal)
        total += cost
        value = sum(x[1] for x in fatal) / max(1, len(fatal))
        fo = [x for x in fatal if x[2] and not x[5]]
        oo = [x for x in rows if not x[0] and x[2] and not x[5]]
        print(f'{name:14s} {len(rows):9d} {len(fatal):6d} {value:+18.3f} {cost:18.1f}     | {len(fo):4d} / {len(oo):5d}  '
              f'(fatal: {sum(x[3] < .02 for x in fo)} small gain, {sum(not x[4] for x in fo)} not understated; others: {sum(x[3] < .02 for x in oo)}, {sum(not x[4] for x in oo)})'
              f'  | {sum(x[5] for x in rows)}')
        if fo:
            gains = sorted(round(x[3], 3) for x in fo)
            print(f'{"":14s} second-reading gain of those fatal ones: median {gains[len(gains) // 2]}, quartiles {gains[len(gains) // 4]} to {gains[3 * len(gains) // 4]}; '
                  f'mean risk of the preferred move {100 * sum(x[6] for x in fo) / len(fo):.2f}% against {100 * sum(x[7] for x in fo) / len(fo):.2f}%')
    print(f'points the fatal moves cost in all: {total:.1f} of {games} games ({100 * total / games:.1f} points of score)')
    low = [x for k in (1, 2, 3, 4) for x in rows_by_band[k] if x[0]]
    print(f'fatal moves rated under 10% (not none): {len(low)}, worth {sum(curve[cell(x[1])] for x in low):.1f} points ({100 * sum(curve[cell(x[1])] for x in low) / games:.1f} points of score)')
    for lo, hi in ((-1, -.6), (-.6, -.2), (-.2, .2), (.2, 1.01)):
        part = [x for x in low if lo <= x[1] < hi]
        print(f'  of them with search value {lo:+.1f} to {hi:+.1f}: {len(part)}')


if __name__ == '__main__':
    main()
