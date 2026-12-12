#!/usr/bin/env python3
"""Main effects and two-factor interactions of a full factorial study whose arm names spell the levels:
one letter per factor, capital = second level (for example bAvT).

  python factorial_report.py RUN [LABELS]      LABELS like "b=hybrid even,a=attack credit,v=aversion,t=faster clock"

Games are grouped by pair (both colours on the same seeds). An effect is the mean score of the arms with the
factor at its second level minus the mean of the others, over pairs that every arm has finished, with a
bootstrap interval over pairs; pairs not yet complete in every arm are reported and used only in the per-arm
table. A game recorded twice counts once (first record).
"""
import collections
import json
import random
import sys


def main():
    run = sys.argv[1]
    labels = dict(item.split('=', 1) for item in sys.argv[2].split(',')) if len(sys.argv) > 2 else {}
    seen, scores = set(), collections.defaultdict(lambda: collections.defaultdict(list))
    for line in open(f'{run}/rows.jsonl'):
        r = json.loads(line)
        key = (r['arm'], r['pair'], r['color'])
        if r.get('infra') or key in seen:
            continue
        seen.add(key)
        scores[r['arm']][r['pair']].append(r['points'])
    arms = sorted(scores)
    letters = [c.lower() for c in arms[0]]
    print(f'{len(seen)} games, {len(arms)} arms')
    for arm in arms:
        games = [x for v in scores[arm].values() for x in v]
        print(f'  {arm}: {100 * sum(games) / len(games):5.1f}% over {len(games)} games')
    whole = sorted(set.intersection(*(set(p for p, v in scores[a].items() if len(v) == 2) for a in arms)))
    print(f'pairs finished in every arm: {len(whole)} ({len(whole) * 2 * len(arms)} games)')
    if len(whole) < 4:
        return
    cell = {a: {p: sum(scores[a][p]) / 2 for p in whole} for a in arms}
    overall = sum(cell[a][p] for a in arms for p in whole) / (len(arms) * len(whole))
    print(f'all arms together: {100 * overall:.1f}%')
    random.seed(7)

    def contrast(sign):
        per_pair = []
        for p in whole:
            plus = [cell[a][p] for a in arms if sign(a) > 0]
            minus = [cell[a][p] for a in arms if sign(a) < 0]
            per_pair.append(sum(plus) / len(plus) - sum(minus) / len(minus))
        boots = sorted(sum(random.choice(per_pair) for _ in per_pair) / len(per_pair) for _ in range(4000))
        return 100 * sum(per_pair) / len(per_pair), 100 * boots[100], 100 * boots[3900]

    print('main effects (second level minus first):')
    for i, letter in enumerate(letters):
        mean, low, high = contrast(lambda a, i=i: 1 if a[i].isupper() else -1)
        on = [cell[a][p] for a in arms if a[i].isupper() for p in whole]
        off = [cell[a][p] for a in arms if not a[i].isupper() for p in whole]
        print(f"  {labels.get(letter, letter):22s} {mean:+5.1f} [{low:+5.1f}, {high:+5.1f}]   with {100 * sum(on) / len(on):.1f}%, without {100 * sum(off) / len(off):.1f}%")
    print('two-factor interactions (both or neither, minus exactly one):')
    for i in range(len(letters)):
        for j in range(i + 1, len(letters)):
            mean, low, high = contrast(lambda a, i=i, j=j: 1 if a[i].isupper() == a[j].isupper() else -1)
            print(f"  {labels.get(letters[i], letters[i])} x {labels.get(letters[j], letters[j])}: {mean:+5.1f} [{low:+5.1f}, {high:+5.1f}]")


if __name__ == '__main__':
    main()
