#!/usr/bin/env python3
"""Game numbers (line numbers in the saved arena games file) of the games that replay cases were cut from.

  python case_games.py GAMES.jsonl.gz CASES.jsonl.gz [CASES.jsonl.gz ...] > case-games.txt
"""
import gzip
import json
import sys

wanted = set()
for path in sys.argv[2:]:
    with gzip.open(path, 'rt') as handle:
        for line in handle:
            wanted.add(json.loads(line)['arenaId'])
found = 0
with gzip.open(sys.argv[1], 'rt') as handle:
    for number, line in enumerate(handle):
        if json.loads(line).get('arenaId') in wanted:
            print(number)
            found += 1
print(f'{len(wanted)} case games, {found} found in {sys.argv[1]}', file=sys.stderr)
