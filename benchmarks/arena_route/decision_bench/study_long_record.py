#!/usr/bin/env python3
"""Per arm of a game study: the candidate's material on the way and its score from there.

  python study_long_record.py RUN [RUN ...] [--arms A,B] [--color white|black]     (needs python-chess; arena_review.py beside it)

The study-game form of analysis/long_game_record.py, so that a local opponent can be compared with what the
arena's top teams do to us. Per arm, from the candidate's side:

  - mean material lead at plies 20, 40, 60, 80, 100 and the share of games ahead or behind by 3 or more there;
  - score by the lead at plies 60 and 80 (behind by 3 or more, within 2, ahead by 3 or more);
  - score by game length;
  - how lost games ended: a king step with no attack before, a king step with an attack standing, another
    move with an attack standing; and the candidate's material lead at the end of lost games.

Arena reference of 2026-12-09 (replays against the top 20): Greek Gift is ahead by 3 or more at ply 60 in 33%
of games and behind in 4%, and scores 68% from within 2; Fogitos (rc9) 14% and 16%, and 52% from within 2;
against the top seven Fogitos is within 2 at ply 60 in 17 of 21 games and scores 21% from there.
"""
import collections
import glob
import gzip
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_review import review  # noqa: E402

MARKS = (20, 40, 60, 80, 100)


def cell(games):
    if not games:
        return f"{'none':>22}"
    wins = sum(g['score'] == 1 for g in games)
    draws = sum(g['score'] == .5 for g in games)
    score = sum(g['score'] for g in games) / len(games)
    return f"{f'{wins}-{draws}-{len(games) - wins - draws}':>12} {100 * score:5.1f}%   "


def main():
    args = sys.argv[1:]
    arms = None
    if '--arms' in args:
        i = args.index('--arms')
        arms = set(args[i + 1].split(','))
        del args[i:i + 2]
    color = None
    if '--color' in args:
        i = args.index('--color')
        color = args[i + 1]
        del args[i:i + 2]
    per = collections.defaultdict(list)
    for run in args:
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            arm = os.path.basename(path).split('-')[0]
            if arms and arm not in arms:
                continue
            try:
                game = json.load(gzip.open(path, 'rt'))
                row = json.load(open(path[:-len('.json.gz')] + '.row.json'))
            except (ValueError, OSError):
                continue
            if color and row.get('color') != color:
                continue
            if row.get('infra') or row.get('result') not in ('1-0', '0-1', '1/2-1/2') or len(game.get('frames', [])) < 4:
                continue
            try:
                per[arm].append(review(game, dict(color=row['color'], result=row['result'], reason=row.get('reason') or '')))
            except Exception:
                continue
    for arm in sorted(per):
        games = per[arm]
        print(f"{arm}: {len(games)} games, {100 * sum(g['score'] for g in games) / len(games):.1f}%")
        print('  mean lead at ply ' + ', '.join(
            f"{m}: {statistics.mean(g['leads'][m] for g in games if g['plies'] >= m):+.2f}" for m in MARKS if any(g['plies'] >= m for g in games)))
        print('  ahead by 3+ / behind by 3+ at ply ' + ', '.join(
            f"{m}: {100 * sum(g['leads'][m] >= 3 for g in games if g['plies'] >= m) / max(1, sum(g['plies'] >= m for g in games)):.0f}% / "
            f"{100 * sum(g['leads'][m] <= -3 for g in games if g['plies'] >= m) / max(1, sum(g['plies'] >= m for g in games)):.0f}%" for m in MARKS))
        for ply in (60, 80):
            reach = [g for g in games if g['plies'] >= ply]
            print(f"  from ply {ply} ({len(reach)} games): behind by 3+ {cell([g for g in reach if g['leads'][ply] <= -3])}"
                  f"within 2 {cell([g for g in reach if -2 <= g['leads'][ply] <= 2])}ahead by 3+ {cell([g for g in reach if g['leads'][ply] >= 3])}")
        print('  by length: ' + ''.join(f"{label} {cell([g for g in games if low <= g['plies'] < high])}"
                                        for label, low, high in (('under 60', 0, 60), ('60-99', 60, 100), ('100-149', 100, 150), ('150+', 150, 10 ** 6))))
        lost = [g for g in games if g['score'] == 0 and g['end'] and g['end']['ours']]
        kinds = collections.Counter(
            ('king step' if g['end']['king_moved'] else 'other move') + (', attack stood' if g['end']['attacked_before'] else ', no attack before') for g in lost)
        if lost:
            print(f"  {len(lost)} kings lost: " + '; '.join(f'{k} {v}' for k, v in kinds.most_common())
                  + f"; lead at the end median {statistics.median(g['end']['lead'] for g in lost):+.0f}, behind by 3+ in {100 * sum(g['end']['lead'] <= -3 for g in lost) / len(lost):.0f}%")


if __name__ == '__main__':
    main()
