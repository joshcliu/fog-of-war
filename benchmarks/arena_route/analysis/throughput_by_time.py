#!/usr/bin/env python3
"""Search throughput of a run's games that ended before one time of day and after another (UTC, today's date of
the files): were the bots short of CPU in the later games?

  python throughput_by_time.py RUN HH:MM HH:MM
"""
import collections
import glob
import json
import os
import statistics
import sys
import time

run, early, late = sys.argv[1:4]


def minutes(text):
    h, m = text.split(':')
    return int(h) * 60 + int(m)


agg = collections.defaultdict(lambda: collections.defaultdict(list))
games = collections.Counter()
for f in sorted(glob.glob(run + '/metrics/*.jsonl')):
    t = time.gmtime(os.path.getmtime(f))
    m = t.tm_hour * 60 + t.tm_min
    when = f'ended before {early}' if m < minutes(early) else f'ended after {late}' if m > minutes(late) else None
    if not when:
        continue
    side = 'candidate' if '.candidate.' in f else 'v11'
    games[(when, side)] += 1
    for line in open(f):
        try:
            r = json.loads(line)
        except Exception:
            continue
        s = r.get('searchSeconds') or 0
        if s <= 0.5 or not r.get('expansions'):
            continue
        a = agg[(when, side)]
        a['expansions per second'].append(r['expansions'] / s)
        a['expansions'].append(r['expansions'])
        a['iterations'].append(r.get('iterations') or 0)
        a['engine calls per second'].append((r.get('stockfishCalls') or 0) / s)
        a['search seconds'].append(s)
for key in sorted(agg):
    a = agg[key]
    print(f'{key[0]:20s} {key[1]:10s} games {games[key]:4d} searches {len(a["expansions"]):6d}  '
          + '  '.join(f'{k} median {statistics.median(v):.{2 if k == "search seconds" else 0}f}' for k, v in a.items()))
