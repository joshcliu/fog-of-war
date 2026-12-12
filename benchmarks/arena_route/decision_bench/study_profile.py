#!/usr/bin/env python3
"""Per arm of a game study: how the candidate loses and wins material and kings (the arena team profile's counts).

  python study_profile.py RUN [RUN ...] [--arms A,B]        (needs python-chess; arena_review.py beside it)

Reads RUN/games/ARM-PAIR-COLOR.json.gz with its .row.json and applies analysis/arena_review.py's review to the
candidate's side. Per arm, per 100 games, with a standard error over games in brackets:

  lost       exchanges that cost the candidate two or more points
  cap-unseen of those, the candidate had just captured on that square and had not seen the taker
  mov-unseen of those, it had just moved there and had not seen the taker
  std-unseen of those, the man stood there and the taker was unseen
  won        exchanges that won it two or more points
  K walked   games it lost its king with no attack on the king the move before (it walked in or left it there)
  K attacked games it lost its king to an attack that already stood
  took K att games it took the king after an attack the opponent left standing
  took K wlk games it took a king that walked in
"""
import collections
import glob
import gzip
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_review import review  # noqa: E402

COLUMNS = ('lost', 'cap-unseen', 'mov-unseen', 'std-unseen', 'won', 'K walked', 'K attacked', 'took K att', 'took K wlk')


def main():
    args = sys.argv[1:]
    arms = None
    if '--arms' in args:
        i = args.index('--arms')
        arms = set(args[i + 1].split(','))
        del args[i:i + 2]
    per = collections.defaultdict(list)      # arm -> list of per-game dicts
    score = collections.defaultdict(list)
    for run in args:
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            name = os.path.basename(path)
            arm = name.split('-')[0]
            if arms and arm not in arms:
                continue
            row_path = path[:-len('.json.gz')] + '.row.json'
            try:
                game = json.load(gzip.open(path, 'rt'))
                row = json.load(open(row_path))
            except (ValueError, OSError):
                continue
            if row.get('infra') or row.get('result') not in ('1-0', '0-1', '1/2-1/2') or len(game.get('frames', [])) < 4:
                continue
            try:
                r = review(game, dict(color=row['color'], result=row['result'], reason=row.get('reason') or ''))
            except Exception:
                continue
            c = collections.Counter()
            for e in r['events']:
                if e['kind'] == 'won':
                    c['won'] += 1
                    continue
                c['lost'] += 1
                if not e['capturer_seen']:
                    c['cap-unseen' if e['took'] else 'mov-unseen' if e['stood'] == 0 else 'std-unseen'] += 1
            end = r['end']
            if end:
                if end['ours']:
                    c['K attacked' if end['attacked_before'] else 'K walked'] += 1
                else:
                    c['took K att' if end['attacked_before'] else 'took K wlk'] += 1
            per[arm].append(c)
            score[arm].append(r['score'])
    print(f"{'arm':<7}{'games':>6}{'score':>7}  " + ''.join(f'{name:>17}' for name in COLUMNS))
    for arm in sorted(per):
        games = per[arm]
        n = len(games)
        cells = []
        for name in COLUMNS:
            values = [g[name] for g in games]
            mean = sum(values) / n
            se = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1) / n) if n > 1 else float('nan')
            cells.append(f'{100 * mean:10.1f} ({100 * se:4.1f})')
        print(f'{arm:<7}{n:>6}{100 * sum(score[arm]) / n:>6.1f}%  ' + ''.join(cells))


if __name__ == '__main__':
    main()
