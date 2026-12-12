#!/usr/bin/env python3
"""The recognition trial: does the wrapper name the opponent from its clock, and does the switch end our line?

  python switch_report.py RUN_DIR [EXPECTED_TEAM]

Reads the candidate's and the opponent's metric rows of every finished game (RUN_DIR/metrics/ARM-PAIR-COLOUR.*).
EXPECTED_TEAM (default fogitos) is the class the opponent should be given. Per arm and colour:

  named by move 3      games in which opponentTeam is EXPECTED_TEAM at one of our first three moves
  first named at       our move number at which a name first appears (median, latest)
  other name           games in which any other name appears at any move
  switched             games with lineOff set; scripted moves after the switch (must be none)
  scripted moves       our scripted moves a game (openingLine set)
  estimate             opponentSeconds against the opponent's own replySeconds for the same move: samples, share
                       within 0.15 s, largest error (Black's first sample left out: it holds the start-up)

and each arm's score. The four pass marks of the plan are printed at the end.
"""
import collections
import glob
import json
import os
import sys


def rows_of(path):
    return [json.loads(line) for line in open(path)] if os.path.exists(path) else []


def main():
    run = sys.argv[1]
    expected = sys.argv[2] if len(sys.argv) > 2 else 'fogitos'
    done = {}
    for line in open(run + '/rows.jsonl'):
        r = json.loads(line)
        if not r.get('infra'):
            done[(r['arm'], r['pair'], r['color'])] = r
    stats = collections.defaultdict(lambda: collections.defaultdict(list))
    for (arm, pair, colour), r in sorted(done.items()):
        base = f'{run}/metrics/{arm}-{pair:03d}-{colour}'
        mine, theirs = rows_of(base + '.candidate.jsonl'), rows_of(base + '.opponent.jsonl')
        s = stats[(arm, colour)]
        s['points'].append(r['points'])
        names = [m.get('opponentTeam') for m in mine]
        first = next((i + 1 for i, n in enumerate(names) if n), None)
        s['named'].append(any(n == expected for n in names[:3]))
        s['first'].append(first)
        s['other'].append(any(n not in (None, expected) for n in names))
        off = next((i for i, m in enumerate(mine) if m.get('lineOff')), None)
        s['switched'].append(off is not None)
        s['after'].append(sum(1 for m in mine[off + 1:] if m.get('openingLine')) if off is not None else 0)
        s['scripted'].append(sum(1 for m in mine if m.get('openingLine')))
        shift = 1 if colour == 'white' else 0
        for i, m in enumerate(mine):
            j = i - shift
            if m.get('opponentSeconds') is None or j < 0 or j >= len(theirs) or theirs[j].get('replySeconds') is None:
                continue
            if colour == 'black' and i == 0:
                continue
            s['error'].append(abs(m['opponentSeconds'] - theirs[j]['replySeconds']))
    print(f'{run}: {len(done)} games; expected class {expected}')
    print('  arm   colour games  score | named by move 3 | first named at (median, latest) | other name | switched, scripted after '
          '| scripted moves a game | estimate: samples, within 0.15 s, largest error')
    marks = dict(named=True, other=True, after=True, estimate=True)
    for (arm, colour), s in sorted(stats.items()):
        n = len(s['points'])
        firsts = sorted(f for f in s['first'] if f)
        err = s['error']
        within = sum(e <= .15 for e in err) / len(err) if err else 0.
        print(f"  {arm:5s} {colour:5s} {n:5d} {100 * sum(s['points']) / n:5.1f}% | {sum(s['named']):3d} ({100 * sum(s['named']) / n:5.1f}%) | "
              f"{firsts[len(firsts) // 2] if firsts else '-'}, {firsts[-1] if firsts else '-'} | {sum(s['other']):3d} | "
              f"{sum(s['switched']):3d}, {sum(s['after'])} | {sum(s['scripted']) / n:4.1f} | {len(err)}, {100 * within:5.1f}%, "
              f"{max(err) if err else 0:.3f} s")
        marks['named'] &= sum(s['named']) / n >= .95
        marks['other'] &= not any(s['other'])
        marks['after'] &= not any(s['after'])
        marks['estimate'] &= within >= .95
    print('pass marks: named by our third move in 95% or more of each colour:', 'yes' if marks['named'] else 'NO',
          '| no other name:', 'yes' if marks['other'] else 'NO', '| no scripted move after a switch:', 'yes' if marks['after'] else 'NO',
          '| estimate within 0.15 s in 95% or more:', 'yes' if marks['estimate'] else 'NO')


if __name__ == '__main__':
    main()
