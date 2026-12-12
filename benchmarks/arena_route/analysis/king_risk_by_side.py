#!/usr/bin/env python3
"""Is a side's own estimate of losing its king at once right, by opponent? For either side of a study.

  python king_risk_by_side.py RUN ARM[,ARM] candidate|opponent

Every logged turn of that side carries kingRiskWhole: the chance, over its whole weighted belief, that the move it
searched leaves its king capturable. A turn is fatal when it is the side's last turn in a game it lost with its
king capturable. By band of the estimate: turns, mean estimate, share fatal, and the ratio of the two. Then the
same for king moves only (the move's piece is the king, from the game record), and the estimate summed over a
game against the kings actually lost. Arms in which the king check replaces many moves describe the searched
move, not the played one: read them with that in mind.
"""
import collections
import gzip
import json
import os
import sys

BANDS = ((0, 1e-9, 'none'), (1e-9, .01, 'under 1%'), (.01, .03, '1-3%'), (.03, .07, '3-7%'), (.07, .15, '7-15%'),
         (.15, .3, '15-30%'), (.3, 1.01, 'over 30%'))


def band(x):
    for low, high, name in BANDS:
        if low <= x < high:
            return name
    return 'none'


def main():
    run, arms, who = sys.argv[1], sys.argv[2].split(','), sys.argv[3]
    rows = [json.loads(l) for l in open(run + '/rows.jsonl')]
    for arm in arms:
        t = collections.defaultdict(lambda: [0, 0., 0])
        tk = collections.defaultdict(lambda: [0, 0., 0])
        games = lost = 0
        total = 0.
        for r in rows:
            if r['arm'] != arm or r.get('infra'):
                continue
            name = '%s-%03d-%s' % (arm, r['pair'], r['color'])
            f = f'{run}/metrics/{name}.{who}.jsonl'
            if not os.path.exists(f):
                continue
            ms = [json.loads(l) for l in open(f) if l.strip()]
            ms = [m for m in ms if 'kingRiskWhole' in m]
            if not ms:
                continue
            side_white = (r['color'] == 'white') == (who == 'candidate')
            side_lost = r['reason'] == 'King capturable' and ((r['result'] == '0-1') == side_white)
            games += 1
            lost += side_lost
            kings = set()
            try:
                g = json.load(gzip.open(f'{run}/games/{name}.json.gz', 'rt'))
                frames = g['frames'] if isinstance(g, dict) else g
                turn = 0
                for k in range(len(frames) - 1):
                    if (k % 2 == 0) != side_white:
                        continue
                    turn += 1
                    mv = frames[k + 1].get('move')
                    if mv:
                        sq = (ord(mv[0]) - 97) + 8 * (int(mv[1]) - 1)
                        if frames[k]['board'][sq].lower() == 'k':
                            kings.add(turn)
            except (OSError, ValueError, KeyError):
                pass
            for i, m in enumerate(ms):
                x = m['kingRiskWhole']
                fatal = side_lost and i == len(ms) - 1
                total += x
                for table, use in ((t, True), (tk, m.get('turn', i + 1) in kings)):
                    if use:
                        b = table[band(x)]
                        b[0] += 1; b[1] += x; b[2] += fatal
        print(f'{run} {arm} {who}: {games} games, kings lost {lost}; estimates summed over all turns {total:.1f}'
              + (f' = {total / lost:.2f} of the kings lost' if lost else ''))
        for title, table in (('all turns', t), ('king moves', tk)):
            print(f'   {title}:  band        turns   mean estimate   fatal   ratio')
            for _, _, name in BANDS:
                n, s, fa = table[name]
                if n:
                    print(f'      {name:>10s}  {n:6d}   {100 * s / n:6.2f}%        {100 * fa / n:6.2f}%  ' + (f'{fa / s:5.1f}' if s > 0 else '   -') + f'   ({fa})')
            n = sum(v[0] for v in table.values()); s = sum(v[1] for v in table.values()); fa = sum(v[2] for v in table.values())
            if n:
                print(f'      {"all":>10s}  {n:6d}   {100 * s / n:6.2f}%        {100 * fa / n:6.2f}%  ' + (f'{fa / s:5.1f}' if s > 0 else '   -') + f'   ({fa})')


if __name__ == '__main__':
    main()
